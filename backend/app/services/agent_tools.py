"""平台工具按服务端固定名称授权，不采信消息里的角色、权限和组织。"""

import re
from types import MappingProxyType

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.data_scope import Scope, role_scope
from app.auth.dependencies import OrganizationContext, has_permission
from app.services.audit import record_audit
from app.services.system_workspace import read_workspace

KNOWLEDGE = "knowledge.retrieve"
MEMORY = "memory.retrieve"
SKILLS = "skills.project"
LINKS = "links.read"
DRAFT = "pipeline.draft"
RUN_DRAFT = "pipeline.run_draft"
APPROVE = "hermes.approve_once"
WORKSPACE = "system.summary"
OFFICE = "office.request"

# 工具名只能来自服务端调用点。空权限和未登记工具均拒绝，包括管理员。
RULES = MappingProxyType({
    KNOWLEDGE: ("knowledge:read",),
    MEMORY: ("memory:read",),
    SKILLS: ("skills:read",),
    LINKS: ("knowledge:read",),
    DRAFT: ("pipeline:write",),
    RUN_DRAFT: ("pipeline:write", "pipeline:run"),
    APPROVE: ("chat:route",),
    WORKSPACE: ("systems:read", "systems:access"),
    OFFICE: ("office:apply",),
})


def permitted(ctx: OrganizationContext, tool: str) -> bool:
    required = RULES.get(tool)
    member = ctx.membership
    return bool(
        required and role_scope(member) != Scope.DENY
        and has_permission(member, "chat:use")
        and all(has_permission(member, code) for code in required)
    )


async def audit_decision(db, ctx, tool, session_id, allowed):
    await record_audit(
        db, ctx.membership, action="agent.tool.authorize", resource_type="agent_tool",
        resource_id=tool if tool in RULES else "unknown",
        details={"session_id": session_id, "allowed": allowed},
        outcome="success" if allowed else "denied",
    )


async def require_tool(db, ctx, tool, session_id):
    # 调用方在业务写入前进行检查，拒绝日志单独提交，允许日志随调用方事务提交。
    allowed = permitted(ctx, tool)
    await audit_decision(db, ctx, tool, session_id, allowed)
    if not allowed:
        await db.commit()
        raise HTTPException(403, "当前账号无权使用该工具")


def workspace_code(content: str):
    command = content.strip()
    if not command.startswith("/工作台"):
        return None
    match = re.fullmatch(r"/工作台[ \t]+([a-z][a-z0-9-]{0,63})", command)
    if not match:
        raise HTTPException(422, "请输入 /工作台 和系统编码，例如 /工作台 crm")
    return match[1]


async def workspace_summary(db: AsyncSession, ctx: OrganizationContext, session_id: int, code: str):
    # 直接复用 Web 的权限、开关及各资源过滤，禁止把记录或外部文本送入模型。
    try:
        if not permitted(ctx, WORKSPACE):
            raise HTTPException(403, "当前账号无权使用该工具")
        result = await read_workspace(db, ctx, code)
    except HTTPException:
        await audit_decision(db, ctx, WORKSPACE, session_id, False)
        await db.commit()
        raise
    await audit_decision(db, ctx, WORKSPACE, session_id, True)
    await db.commit()
    office = result.get("office_requests")
    count = f"业务单据 {office['total']}（含本人草稿）。" if office is not None else ""
    return (
        f"{result['system']['name']} · {count}当前展示的记录包括"
        f"工作项 {len(result['work_items'])}，项目 {len(result['projects'])}，"
        f"知识条目 {len(result['knowledge'])}，同步记录 {len(result['records'])}。"
    )
