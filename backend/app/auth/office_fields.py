"""单据字段范围，查询、搜索、下载与详情共用。"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select

from app.models import OfficeCommand, OfficeRequest
from app.schemas.office import utc_time
from app.models.office_flow import FlowRun, FlowTask
from app.services.flow_actions import ACTIVE, disqualified

PRIVATE = {
    "candidate": {"profile", "interview_location"},
    "training": {"assessment"},
}


async def current_scope(db, ctx):
    org, actor = ctx.organization_id, ctx.membership.id
    denied = await disqualified(db, org, actor)
    current = (select(FlowRun.resource_id).join(FlowTask, FlowTask.run_id == FlowRun.id)
               .where(FlowRun.organization_id == org, FlowRun.kind == OfficeRequest.kind,
                      FlowRun.status == "active", FlowTask.organization_id == org,
                      FlowTask.member_id == actor, FlowTask.state.in_(ACTIVE), FlowTask.id.not_in(denied))
               .correlate(OfficeRequest))
    return or_(OfficeRequest.applicant_id == actor, OfficeRequest.id.in_(current))


def visible_fields(kind, fields, private):
    if private:
        return fields
    return {key: value for key, value in fields.items() if key not in PRIVATE.get(kind, set())}


def export_open(row):
    return (row.status == "approved" and row.completed_at is not None
            and datetime.now(UTC) - utc_time(row.completed_at) < timedelta(days=1))


def export_grants(ctx, ids):
    return select(OfficeCommand).filter_by(
        organization_id=ctx.organization_id, actor_id=ctx.membership.id, action="export_access",
    ).where(OfficeCommand.result["id"].as_integer().in_(ids))


async def downloadable(db, ctx, rows):
    ids = [row.id for row in rows if row.kind == "data_export"
           and row.applicant_id == ctx.membership.id and export_open(row)]
    if not ids:
        return set()
    grants = await db.scalars(export_grants(ctx, ids))
    return {cmd.result["id"] for cmd in grants if cmd.result.get("ids")}


def mask_history(kind, workflow, private):
    # 培训评价也写入了节点意见，不能通过历史轨迹绕过字段范围。
    if kind == "training" and workflow and not private:
        for task in workflow["tasks"]:
            if task["action"] == "assess":
                task["comment"] = None
