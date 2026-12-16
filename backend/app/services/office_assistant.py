"""本地中文意图识别。预览只存操作提案，确认时重新授权、核对路线并复用提交事务。"""

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import Field, StrictBool, ValidationError, field_validator
from sqlalchemy import delete, select

from app.models import OfficeCommand
from app.schemas.office import BusinessInput, Input, LeaveInput, utc_time
from app.schemas.office_flow import Submit
from app.services import agent_tools as tools
from app.services import office_center, office_learning, office_requests
from app.services.audit import record_audit
from app.services.office_commands import begin
from app.services.office_flow import chosen
from app.services.office_inbox import InboxQuery, list_inbox
from app.services.office_settings import approval_levels


DIALOGUE = "agent_dialogue"
PREVIEW = "agent_preview"
LIFETIME = timedelta(minutes=10)
LEAVES = {"年假": "annual", "病假": "sick", "事假": "personal", "调休": "compensatory"}
MONEY = re.compile(r"\d{1,8}(?:\.\d{1,2})?元?", re.ASCII)


class Instruction(Input):
    context_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    text: str = Field(min_length=1, max_length=500)


class Confirmation(Input):
    preview_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    confirmed: StrictBool
    verified_cents: int | None = Field(None, strict=True, ge=1, le=2147483647)

    @field_validator("confirmed")
    @classmethod
    def explicit_confirmation(cls, value):
        if not value:
            raise ValueError("需要明确确认")
        return value


def application_text(text):
    return text.removeprefix("请").removeprefix("帮我").removeprefix("申请").strip()


def missing_field(text):
    parts = text.split(maxsplit=3)
    if not parts:
        raise HTTPException(422, "请填写业务类型")
    fields = {"报销": ["费用科目", "金额（元）", "事由"], "通用事项": ["类别", "事由"]}
    if parts[0] in LEAVES:
        fields[parts[0]] = ["开始日期（YYYY-MM-DD）", "结束日期（YYYY-MM-DD）", "事由"]
        for day in parts[1:3]:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
                raise HTTPException(422, "请按 YYYY-MM-DD 填写日期")
    if parts[0] == "报销" and len(parts) >= 3 and not MONEY.fullmatch(parts[2]):
        raise HTTPException(422, "请填写有效金额")
    prompts = fields.get(parts[0], [])
    return prompts[len(parts) - 1] if len(parts) <= len(prompts) else None


async def cleanup(db, org=None, actor=None):
    # 已确认记录只含单据编号，须保留以保证重试幂等。仅清除超时且未确认的正文。
    cmd = OfficeCommand
    stmt = delete(cmd).where(cmd.action.in_((DIALOGUE, PREVIEW)),
                             cmd.created_at <= datetime.now(UTC) - LIFETIME,
                             cmd.result["request_id"].as_integer().is_(None))
    if org is not None:
        stmt = stmt.where(cmd.organization_id == org, cmd.actor_id == actor)
    await db.execute(stmt.execution_options(synchronize_session=False))


async def continuation(db, ctx, data):
    if not data.context_id:
        return data.text
    previous = await db.scalar(select(OfficeCommand).filter_by(
        organization_id=ctx.organization_id, actor_id=ctx.membership.id, action=DIALOGUE,
        idempotency_key=data.context_id,
    ).with_for_update())
    if not previous:
        raise HTTPException(404, "补充会话不存在或已过期，请重新开始")
    text = previous.result["text"] + " " + data.text
    if len(text) > 500:
        raise HTTPException(422, "申请指令总长不得超过 500 字")
    # 只有成功的下一轮才提交删除，输入校验失败时仍可在同一轮纠正。
    await db.delete(previous)
    return text


async def clarify(db, ctx, data, text, field):
    code = uuid4().hex
    cmd = await begin(db, ctx, DIALOGUE, None, data, code)
    cmd.result = {"text": text}
    await db.commit()
    return {"intent": "clarify", "field": field, "context_id": code, "summary": text}


def parse_form(text):
    parts = text.split(maxsplit=3)
    if len(parts) == 4 and parts[0] in LEAVES:
        return LeaveInput(leave_type=LEAVES[parts[0]], start_date=parts[1], end_date=parts[2], reason=parts[3])
    if len(parts) == 4 and parts[0] == "报销" and MONEY.fullmatch(parts[2]):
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
    if form.kind == "training":
        raise HTTPException(409, "请管理员先发布培训审批模板")
    levels = await approval_levels(db, ctx.organization_id)
    chain = await office_requests.resolve_chain(db, ctx, levels)
    return None, ["主管审批", "上级审批"][:levels], chain


async def briefing(db, ctx):
    # 连续查询复用同一组织上下文，不把正文、履历或成绩拼进联合摘要。
    inbox = await list_inbox(db, ctx, InboxQuery(limit=5))
    report = await office_center.report(db, ctx, office_center.ReportQuery(group="stage"))
    catalog = await office_learning.catalog(db, ctx.organization_id)
    plans = [p for p in catalog["plans"] if p["available"] > 0][:5]
    await db.commit()
    return {"intent": "briefing", "inbox": inbox.model_dump(), "stages": report["items"], "plans": plans}


async def training_form(db, ctx, text):
    parts = text.split(maxsplit=2)
    if len(parts) != 3 or not re.fullmatch(r"[1-9]\d{0,9}", parts[1]):
        raise HTTPException(422, "请填写培训计划编号和报名事由")
    catalog = await office_learning.catalog(db, ctx.organization_id)
    plan = next((p for p in catalog["plans"] if p["id"] == int(parts[1])), None)
    if not plan or plan["available"] < 1:
        raise HTTPException(409, "培训计划不可用或已满员")
    return BusinessInput(kind="training", reason=parts[2], fields={
        "title": plan["title"], "date": plan["date"], "plan_id": plan["id"],
    })


async def preview(db, ctx, data):
    await tools.require_tool(db, ctx, tools.OFFICE, None)
    await cleanup(db, ctx.organization_id, ctx.membership.id)
    text = await continuation(db, ctx, data)
    if text == "我的办公简报":
        return await briefing(db, ctx)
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
    text = application_text(text)
    if field := missing_field(text):
        return await clarify(db, ctx, data, text, field)
    try:
        form = await training_form(db, ctx, text) if text.startswith("报名培训 ") else parse_form(text)
    except ValidationError as exc:
        raise HTTPException(422, "请核对日期、事由或金额") from exc
    token, nodes, chain = await proposal(db, ctx, form)
    code = uuid4().hex
    cmd = await begin(db, ctx, PREVIEW, None, data, code)
    saved = form.model_dump(mode="json")
    cmd.result = {"form": saved, "route_token": token, "chain": chain}
    await db.commit()
    return {"intent": "apply", "form": saved, "preview_id": code, "nodes": nodes}


async def confirm(db, ctx, data):
    await tools.require_tool(db, ctx, tools.OFFICE, None)
    cmd = await db.scalar(select(OfficeCommand).filter_by(
        organization_id=ctx.organization_id, actor_id=ctx.membership.id, action=PREVIEW,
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
    if datetime.now(UTC) - utc_time(cmd.created_at) >= LIFETIME:
        raise HTTPException(409, "预览已过期，请重新核对")
    model = LeaveInput if saved["form"]["kind"] == "leave" else BusinessInput
    form = model.model_validate(saved["form"])
    if form.kind == "expense" and data.verified_cents != form.fields["amount_cents"]:
        raise HTTPException(422, "请重新输入并核对报销金额")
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
