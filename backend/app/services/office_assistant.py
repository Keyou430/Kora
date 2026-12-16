"""本地中文意图识别。预览只存操作提案，确认时重新授权、核对路线并复用提交事务。"""

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import Field, StrictBool, ValidationError, field_validator
from sqlalchemy import select

from app.models import OfficeCommand
from app.schemas.office import BusinessInput, Input, LeaveInput, utc_time
from app.schemas.office_flow import Submit
from app.services import agent_tools as tools
from app.services import office_center, office_requests
from app.services.audit import record_audit
from app.services.office_commands import begin
from app.services.office_flow import chosen
from app.services.office_inbox import InboxQuery, list_inbox
from app.services.office_settings import approval_levels


class Instruction(Input):
    text: str = Field(min_length=1, max_length=500)


class Confirmation(Input):
    preview_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def explicit_confirmation(cls, value):
        if not value:
            raise ValueError("需要明确确认")
        return value


def parse_form(text):
    text = text.removeprefix("请").removeprefix("帮我").removeprefix("申请").strip()
    parts = text.split(maxsplit=3)
    if len(parts) == 4 and parts[0] in {"年假", "病假", "事假", "调休"}:
        types = {"年假": "annual", "病假": "sick", "事假": "personal", "调休": "compensatory"}
        return LeaveInput(leave_type=types[parts[0]], start_date=parts[1], end_date=parts[2], reason=parts[3])
    if len(parts) == 4 and parts[0] == "报销" and re.fullmatch(r"\d{1,8}(?:\.\d{1,2})?元?", parts[2], re.ASCII):
        amount = int(Decimal(parts[2].removesuffix("元")) * 100)
        return BusinessInput(kind="expense", reason=parts[3], fields={
            "category": parts[1], "amount_cents": amount, "purpose": parts[3],
        })
    fields = text.split(maxsplit=2)
    if len(fields) == 3 and fields[0] == "通用事项":
        return BusinessInput(kind="general", reason=fields[2], fields={"category": fields[1]})
    raise HTTPException(422, "请使用页面中的申请、进度查询或待办示例")


async def proposal(db, ctx, form):
    amount = getattr(form, "fields", {}).get("amount_cents", 0)
    route = await chosen(db, ctx.organization_id, form.kind, ctx.membership.id, amount)
    if route:
        return route["route_token"], [n["name"] for n in route["nodes"]], []
    levels = await approval_levels(db, ctx.organization_id)
    chain = await office_requests.resolve_chain(db, ctx, levels)
    return None, ["主管审批", "上级审批"][:levels], chain


async def preview(db, ctx, data):
    await tools.require_tool(db, ctx, tools.OFFICE, None)
    text = data.text
    if text in {"我的待办", "查看待办", "我有哪些待办", "待办摘要"}:
        inbox = await list_inbox(db, ctx, InboxQuery(limit=10))
        await db.commit()
        return {"intent": "inbox", **inbox.model_dump()}
    if text.startswith("查询进度"):
        number = text.removeprefix("查询进度").strip()
        if not number or len(number) > 32:
            raise HTTPException(422, "请填写有效的单据编号")
        result = await office_center.page(db, ctx, office_center.CenterQuery(number=number))
        await db.commit()
        return {"intent": "progress", **result}
    try:
        form = parse_form(text)
    except ValidationError as exc:
        raise HTTPException(422, "请核对日期、事由或金额") from exc
    token, nodes, chain = await proposal(db, ctx, form)
    code = uuid4().hex
    cmd = await begin(db, ctx, "agent_preview", None, data, code)
    saved = form.model_dump(mode="json")
    cmd.result = {"form": saved, "route_token": token, "chain": chain}
    await db.commit()
    return {"intent": "apply", "form": saved, "preview_id": code, "nodes": nodes}


async def confirm(db, ctx, data):
    await tools.require_tool(db, ctx, tools.OFFICE, None)
    cmd = await db.scalar(select(OfficeCommand).filter_by(
        organization_id=ctx.organization_id, actor_id=ctx.membership.id, action="agent_preview",
        idempotency_key=data.preview_id,
    ).with_for_update())
    if not cmd:
        raise HTTPException(404, "找不到预览")
    saved = cmd.result
    if "request_id" in saved:
        row = await office_requests.load_row(db, ctx, saved["request_id"])
        result = (await office_requests.views(db, ctx, [row]))[0]
        await db.commit()
        return result
    if datetime.now(UTC) - utc_time(cmd.created_at) >= timedelta(minutes=10):
        raise HTTPException(409, "预览已过期，请重新核对")
    model = LeaveInput if saved["form"]["kind"] == "leave" else BusinessInput
    form = model.model_validate(saved["form"])
    token, _, chain = await proposal(db, ctx, form)
    if token != saved["route_token"] or chain != saved["chain"]:
        raise HTTPException(409, "审批路径已变更，请重新预览")
    row = await office_requests.create_row(db, ctx, form)
    # 提案消费、实际申请、预算预占和审计一起提交。任何阶段失败都回滚。
    cmd.result = {"request_id": row.id}
    await record_audit(db, ctx.membership, action="agent.office.confirm", resource_type="office_request",
                       resource_id=str(row.id), details={"kind": form.kind})
    return await office_requests.submit(db, ctx, row.id, Submit(version=1, route_token=token),
                                        "agent-" + data.preview_id)
