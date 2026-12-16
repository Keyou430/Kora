"""人才库和培训档案始终按原单详情权限查询。"""

from datetime import UTC, datetime

from fastapi import HTTPException
from pydantic import AwareDatetime, Field
from sqlalchemy import case, func, or_, select

from app.auth.office_fields import current_scope, visible_fields

from app.models import OfficeRequest as Request, OrganizationMembership as Member, User
from app.models.office_business import BusinessDetail as Detail
from app.schemas.office import Version
from app.services import office_requests as requests
from app.services.office_center import detail_scope
from app.services.office_recruit import used_offers
from app.services.office_commands import begin, finish, notify


class Interview(Version):
    at: AwareDatetime
    location: str = Field(min_length=1, max_length=120)


async def schedule(db, ctx, request_id, data, key):
    cmd = await begin(db, ctx, "interview", request_id, data, key)
    row, steps = await requests.load(db, ctx, request_id, lock=True)
    view = (await requests.views(db, ctx, [row]))[0]
    if cmd.result:
        return cmd.result
    if row.kind != "candidate" or not steps or steps[0].status != "active" or "approve" not in view["allowed_actions"]:
        raise HTTPException(409, "仅当前面试节点的审批人可以安排面试")
    requests.check_version(row, data.version)
    if data.at <= datetime.now(UTC):
        raise HTTPException(422, "面试时间须晚于当前时间")
    detail = await db.scalar(select(Detail).filter_by(organization_id=ctx.organization_id, request_id=request_id))
    detail.fields = {**detail.fields, "interview_at": data.at.astimezone(UTC).isoformat(),
                     "interview_location": data.location}
    row.version += 1
    notify(db, row, row.applicant_id, "面试安排已更新，请查看应聘单")
    return await finish(db, ctx, cmd, {"id": row.id, "version": row.version})


async def records(db, ctx, kind, term, offset):
    org = ctx.organization_id
    name = func.coalesce(User.display_name, User.username)
    fields = Detail.fields
    title = fields["target_position" if kind == "candidate" else "title"].as_string()
    private = await current_scope(db, ctx)
    stmt = (select(Request.id, Request.number, name.label("name"), Request.status, title.label("title"),
                   Request.applicant_id, fields, private.label("can_read_private"))
            .select_from(Request)
            .join(Detail, (Detail.request_id == Request.id) & (Detail.organization_id == org))
            .join(Member, (Member.id == Request.applicant_id) & (Member.organization_id == org))
            .join(User, User.id == Member.user_id)
            .where(Request.organization_id == org, Request.kind == kind, Request.submitted_at.is_not(None),
                   await detail_scope(db, ctx)))
    if term.strip():
        columns = [name, title, Request.number]
        if kind == "candidate":
            columns.append(case((private, fields["profile"].as_string())))
        stmt = stmt.where(or_(*(col.icontains(term.strip(), autoescape=True) for col in columns)))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = []
    keys = (("profile", "interview_at", "interview_location") if kind == "candidate"
            else ("date", "instructor", "checked_in_at", "score", "assessment"))
    rows = (await db.execute(stmt.order_by(Request.id.desc()).limit(30).offset(offset))).all()
    # 档案可见不表示可以代办入职，入口只发给持有本人未用录用记录的成员。
    offers = {r.id for r in rows if kind == "candidate" and r.status == "approved"
              and r.applicant_id == ctx.membership.id}
    offers -= await used_offers(db, org, ctx.membership.id, offers)
    for r in rows:
        allowed = visible_fields(kind, r.fields, r.can_read_private)
        items.append({"id": r.id, "number": r.number, "name": r.name, "status": r.status, "title": r.title,
                      **{k: allowed.get(k) for k in keys}})
        if r.id in offers:
            items[-1]["onboard_position_id"] = r.fields["position_id"]
    return {"items": items, "total": total}
