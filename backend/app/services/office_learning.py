"""课程目录和开班计划。以审批中及已核准报名计算占用，驳回后自动释放。"""

from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import OfficeRequest as Request
from app.models.office_business import BusinessDetail as Detail, Course, TrainingPlan as Plan
from app.schemas.office import Input
from app.services.office_commands import begin, finish


class CourseInput(Input):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=500)


class PlanInput(Input):
    course_id: int = Field(strict=True, gt=0)
    date: date
    capacity: int = Field(strict=True, gt=0, le=10000)
    instructor: str = Field(min_length=1, max_length=80)


def today():
    return (datetime.now(UTC) + timedelta(hours=8)).date().isoformat()


async def create(db, ctx, data, key):
    org = ctx.organization_id
    is_plan = isinstance(data, PlanInput)
    cmd = await begin(db, ctx, "training_plan" if is_plan else "course", None, data, key)
    if cmd.result:
        return cmd.result
    common = {"organization_id": org, "author_id": ctx.membership.id}
    if is_plan:
        if data.date.isoformat() < today():
            raise HTTPException(422, "开课日期不能早于今天")
        if not await db.scalar(select(Course.id).filter_by(organization_id=org, id=data.course_id)):
            raise HTTPException(404, "课程不存在")
        row = Plan(**common, course_id=data.course_id, day=data.date.isoformat(),
                   capacity=data.capacity, instructor=data.instructor)
    else:
        row = Course(**common, **data.model_dump())
    db.add(row)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "课程名或当日开班计划重复") from exc
    return await finish(db, ctx, cmd, {"id": row.id}, {"created": True})


def enrollments(org):
    return (select(Detail.fields["plan_id"].as_integer().label("plan_id"), Request.applicant_id)
            .select_from(Request).join(Detail, (Detail.organization_id == org) & (Detail.request_id == Request.id))
            .where(Request.organization_id == org, Request.kind == "training",
                   Request.status.in_(("processing", "approved"))))


async def catalog(db, org):
    courses = (await db.execute(select(Course.id, Course.title, Course.description)
                               .where(Course.organization_id == org).order_by(Course.title))).mappings()
    entries = enrollments(org).subquery()
    counts = (select(entries.c.plan_id, func.count().label("used"))
              .group_by(entries.c.plan_id).subquery())
    query = (select(Plan.id, Course.title, Plan.day.label("date"), Plan.capacity, Plan.instructor,
                    (Plan.capacity - func.coalesce(counts.c.used, 0)).label("available"))
             .select_from(Plan).join(Course, (Course.id == Plan.course_id) & (Course.organization_id == org))
             .outerjoin(counts, counts.c.plan_id == Plan.id)
             .where(Plan.organization_id == org, Plan.day >= today()).order_by(Plan.day, Plan.id))
    return {"items": [dict(r) for r in courses], "plans": [dict(r) for r in (await db.execute(query)).mappings()]}


async def enroll(db, row, detail):
    org = row.organization_id
    fields = detail.fields
    pair = (await db.execute(select(Plan, Course.title).join(
        Course, (Course.id == Plan.course_id) & (Course.organization_id == org)
    ).where(Plan.organization_id == org, Plan.id == fields["plan_id"]).with_for_update(of=Plan))).one_or_none()
    if not pair:
        raise HTTPException(404, "培训计划不存在")
    plan, title = pair
    if plan.day < today():
        raise HTTPException(409, "开课日期已过，请重新选择培训计划")
    if title != fields["title"] or plan.day != fields["date"]:
        raise HTTPException(409, "课程或日期已变化，请重新选择")
    # 同一计划的提交先锁计划行，再读最新报名数，防止最后一个席位被并发占用。
    entries = enrollments(org).subquery()
    count, mine = (await db.execute(select(
        func.count(), func.count().filter(entries.c.applicant_id == row.applicant_id)
    ).where(entries.c.plan_id == plan.id))).one()
    if mine or count >= plan.capacity:
        raise HTTPException(409, "已报名或培训名额已满")
    detail.fields = {**fields, "instructor": plan.instructor}
