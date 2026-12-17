"""督办与人事台账。登记、验收完成才归档，不能把审批通过视作全部办结。"""

from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select

from app.auth.data_scope import member_filter
from app.auth.dependencies import has_permission
from app.models import OfficeMessage, OfficeRequest, OrganizationMembership, User
from app.models.office_business import BusinessDetail
from app.models.office_flow import FlowRun
from app.schemas.office_flow import PERSONNEL
from app.services import flow_actions as flow
from app.services.office_commands import begin, finish
from app.services.office_delivery import enqueue
from app.services.office_requests import check_version, load_row


async def register_page(db, ctx, group, stage, offset, limit):
    org, mid = ctx.organization_id, ctx.membership.id
    r, d, run = OfficeRequest, BusinessDetail, FlowRun
    kinds = PERSONNEL if group == "personnel" else {"supervision"}
    denied = await flow.disqualified(db, org, mid)
    can_view = (r.applicant_id == mid) | r.id.in_(flow.office_ids(org, mid, denied=denied))
    stmt = (
        select(r, d.fields, run, func.coalesce(User.display_name, User.username), can_view)
        .join(d, (d.organization_id == org) & (d.request_id == r.id))
        .join(run, (run.organization_id == org) & (run.resource_id == r.id) & (run.kind == r.kind))
        .join(OrganizationMembership, (OrganizationMembership.organization_id == org)
              & (OrganizationMembership.id == r.applicant_id))
        .join(User, User.id == OrganizationMembership.user_id)
        .where(r.organization_id == org, r.kind.in_(kinds))
    )
    if has_permission(ctx.membership, "org:admin"):
        stmt = stmt.where(member_filter(ctx, r.organization_id, r.applicant_id))
    else:
        # 办理权限可跨部门，必须复用待办资格过滤，不把整部门人事资料暴露给经理。
        stmt = stmt.where(can_view)
    if stage != "all":
        stmt = stmt.where(run.status == ("completed" if stage == "archived" else stage))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await db.execute(stmt.order_by(r.id.desc()).offset(offset).limit(limit))
    items = []
    for row, fields, workflow, name, visible in rows:
        items.append({
            "id": row.id, "number": row.number, "kind": row.kind, "applicant_name": name,
            "title": fields.get("title") or fields.get("target_position"),
            "deadline": fields.get("deadline"), "feedback": fields.get("feedback"),
            "stage": "archived" if workflow.status == "completed" else workflow.status,
            "current": workflow.nodes[workflow.cursor]["name"] if workflow.status == "active" else None,
            "completed_at": fields.get("archived_at") or fields.get("registered_at"),
            "can_view": visible,
        })
    return {"items": items, "total": total}


async def urge(db, ctx, request_id, data, key):
    cmd = await begin(db, ctx, "urge", request_id, data, key)
    row = await load_row(db, ctx, request_id, lock=True)
    if row.kind != "supervision" or row.applicant_id != ctx.membership.id:
        raise HTTPException(403, "仅督办发起人可以催办")
    if cmd.result:
        return cmd.result
    check_version(row, data.version)
    run = await flow.get_run(db, ctx.organization_id, row.kind, row.id, lock=True)
    if not run or run.status != "active" or run.nodes[run.cursor]["action"] != "handover":
        raise HTTPException(409, "仅待反馈的督办任务可催办")
    tasks = [t for t in await flow.tasks(db, run) if t.state in flow.ACTIVE]
    denied = await flow.invalid_tasks(db, ctx.organization_id, [(t, run) for t in tasks])
    day = (datetime.now(UTC) + timedelta(hours=8)).date().isoformat()
    # 同一任务每天至多一次手动催办。复用到期消息前缀，任务完成时统一失效。
    recipients = {f"due/{t.id}/manual/{day}/{t.member_id}": t.member_id
                  for t in tasks if t.id not in denied}
    sent = set(await db.scalars(select(OfficeMessage.event_key).where(
        OfficeMessage.organization_id == ctx.organization_id,
        OfficeMessage.event_key.in_(recipients.keys()),
    )))
    for event_key in recipients.keys() - sent:
        target = recipients[event_key]
        db.add(OfficeMessage(organization_id=ctx.organization_id, recipient_id=target,
                             request_id=row.id, event_key=event_key, summary="督办催办 · 请及时反馈"))
        enqueue(db, ctx.organization_id, target, row.id, event_key)
    result = {"id": row.id, "notified": len(recipients) - len(sent)}
    return await finish(db, ctx, cmd, result, details={"notified": result["notified"]})
