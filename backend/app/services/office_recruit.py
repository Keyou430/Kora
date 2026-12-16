"""招聘需求和录用名额。候选人绑定当前成员，不能代他人申请或借用录用记录。"""

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from app.models import OfficeRequest as Request
from app.models.office_business import BusinessDetail as Detail
from app.services.office_personnel import target_position


def joined(org, kind):
    return select(Request, Detail).join(
        Detail, (Detail.organization_id == org) & (Detail.request_id == Request.id)
    ).where(Request.organization_id == org, Request.kind == kind, Request.status == "approved")


def filled(org, exclude_id=0):
    candidate = aliased(Request)
    detail = aliased(Detail)
    return (
        select(func.count(candidate.id))
        .join(detail, (detail.organization_id == org) & (detail.request_id == candidate.id))
        .where(candidate.organization_id == org, candidate.kind == "candidate",
               candidate.id != exclude_id, candidate.status == "approved", detail.fields["vacancy_id"].as_integer() == Request.id)
        .correlate(Request).scalar_subquery()
    )


async def vacancies(db, org):
    # 只公开核准的岗位与余量，不对候选人公开原始招聘理由、其他申请人或面试评价。
    remaining = Detail.fields["slots"].as_integer() - filled(org)
    query = joined(org, "vacancy").add_columns(remaining).where(remaining > 0).order_by(Request.id.desc())
    return {"items": [
        {"id": row.id, "label": f"{row.number} · {detail.fields['target_position']} · 余 {slots} 人"}
        for row, detail, slots in await db.execute(query)
    ]}


async def require_slot(db, org, vacancy_id, exclude_id=0):
    # 锁需求行后单独统计已录用人数，保证并发录用最后一个名额时只有一人成功。
    pair = (await db.execute(joined(org, "vacancy").where(Request.id == vacancy_id)
                             .with_for_update())).one_or_none()
    if not pair:
        raise HTTPException(404, "找不到有效招聘需求")
    count = await db.scalar(select(filled(org, exclude_id)).select_from(Request).where(Request.id == vacancy_id))
    fields = pair[1].fields
    if count >= fields["slots"]:
        raise HTTPException(409, "招聘名额已满")
    await target_position(db, org, fields["position_id"])
    return fields


async def used_offers(db, org, member, offer_ids):
    if not offer_ids:
        return set()
    # 办理中和已通过的入职单占用录用记录。草稿和已驳回单据允许重新提交。
    offer = Detail.fields["candidate_id"].as_integer()
    stmt = select(offer).select_from(Request).join(
        Detail, (Detail.organization_id == org) & (Request.id == Detail.request_id)
    ).where(Request.organization_id == org, Request.kind == "onboard", Request.applicant_id == member,
            Request.status.in_(("processing", "approved")), offer.in_(offer_ids))
    return set(await db.scalars(stmt))


async def prepare(db, row, detail):
    fields, org = detail.fields, row.organization_id
    if row.kind == "vacancy":
        target = await target_position(db, org, fields["position_id"])
        detail.fields = {**fields, "target_position": f"{target.name} · {target.title}"}
    elif row.kind == "candidate":
        vacancy = await require_slot(db, org, fields["vacancy_id"])
        duplicate = await db.scalar(select(Request.id).join(
            Detail, (Detail.organization_id == org) & (Request.id == Detail.request_id)
        ).where(Request.organization_id == org, Request.kind == "candidate",
                Request.applicant_id == row.applicant_id, Request.status.in_(("processing", "approved")),
                Detail.fields["vacancy_id"].as_integer() == fields["vacancy_id"]).limit(1))
        if duplicate:
            raise HTTPException(409, "已申请该招聘岗位")
        detail.fields = {**fields, "position_id": vacancy["position_id"],
                         "target_position": vacancy["target_position"]}
    elif fields.get("candidate_id"):
        candidate = await db.scalar(joined(org, "candidate").where(
            Request.id == fields["candidate_id"], Request.applicant_id == row.applicant_id,
            Detail.fields["position_id"].as_integer() == fields["position_id"],
        ))
        if not candidate:
            raise HTTPException(404, "找不到本人对应岗位的录用记录")
        # 人事提交已通过 prepare_personnel 锁住本人成员行，同一人的入职请求依次检查。
        if await used_offers(db, org, row.applicant_id, [candidate.id]):
            raise HTTPException(409, "该录用记录已经使用")
