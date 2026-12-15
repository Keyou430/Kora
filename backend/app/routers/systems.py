"""组织范围内的内部系统目录、开关与访问审计。"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext, has_permission, require_permission
from app.database import get_db
from app.models.access import SystemSetting
from app.models import KnowledgeEntry, Project, WorkItem
from app.services.knowledge_authorization import (
    AuthorizedKnowledgeEntryRepository,
    KnowledgeAuthorizationScope,
)
from app.services.project_authorization import visible_projects_filter_expression
from app.services.audit import record_audit


router = APIRouter(prefix="/api/systems", tags=["Systems"])
DbSession = Annotated[AsyncSession, Depends(get_db)]
ReadContext = Annotated[OrganizationContext, Depends(require_permission("systems:read"))]
AccessContext = Annotated[OrganizationContext, Depends(require_permission("systems:access"))]
ManageContext = Annotated[OrganizationContext, Depends(require_permission("systems:manage"))]


class SystemToggle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool


OFFICE_APPLY = "office:apply"
PROJECTS_READ = "projects:read"
KNOWLEDGE_READ = "knowledge:read"
WORK_ITEMS_READ = "work_items:read"
PEOPLE = "人力组织类"
BUSINESS = "经营业务类"
SUPPORT = "财资后勤 & 支撑类"
UNKNOWN_SYSTEM = "System not found"

# 每个领域在授权数据中检索，并提供对应的原生办理页。目标来自固定的内部路由。
ACTIONS = {
    OFFICE_APPLY: ("办事大厅", "/office"),
    "org:read": ("组织管理", "/organization"),
    PROJECTS_READ: ("项目协作", "/projects"),
    KNOWLEDGE_READ: ("知识文档", "/library"),
    WORK_ITEMS_READ: ("我的待办", "/inbox"),
    "portal:read": ("工作台", "/portal"),
}


def workspace_actions(code, permission, member):
    label, path = ACTIONS[permission]
    if not has_permission(member, OFFICE_APPLY):
        return []
    actions = [{"label": label, "path": path}]
    if code in {"finance", "fixed-assets", "repair", "property"}:
        actions.append({"label": "业务台账", "path": "/services"})
    if code == "data-hub":
        actions.append({"label": "数据概览", "path": "/insights"})
    return actions


_DOMAIN_ROWS = (
    ("oa", "OA", "办公行政类", "办公 流程 申请 审批", OFFICE_APPLY),
    ("supervision", "督办", "办公行政类", "督办 任务 重点工作", WORK_ITEMS_READ),
    ("hr", "HR 人事", PEOPLE, "人事 员工 组织 入转调离", "org:read"),
    ("recruit", "招聘", PEOPLE, "招聘 候选人 简历 面试", PROJECTS_READ),
    ("training", "培训", PEOPLE, "培训 课程 学习 教学", KNOWLEDGE_READ),
    ("care", "员工关怀", PEOPLE, "关怀 福利 健康 团建", KNOWLEDGE_READ),
    ("crm", "CRM", BUSINESS, "客户 CRM 销售 商机", PROJECTS_READ),
    ("erp", "ERP", BUSINESS, "ERP 采购 库存 生产", WORK_ITEMS_READ),
    ("ticket", "售后工单", BUSINESS, "售后 客诉 工单 客户", WORK_ITEMS_READ),
    ("supply-chain", "供应链生产", BUSINESS, "供应链 供应商 物流 生产", PROJECTS_READ),
    ("finance", "财务", SUPPORT, "财务 预算 报销 费用", OFFICE_APPLY),
    ("fixed-assets", "固定资产", SUPPORT, "固定资产 资产 设备 领用", OFFICE_APPLY),
    ("property", "厂区物业", SUPPORT, "物业 厂区 设施 环境", OFFICE_APPLY),
    ("repair", "报修", SUPPORT, "报修 维修 故障 设备", OFFICE_APPLY),
    ("data-hub", "数据中台", SUPPORT, "数据 指标 统计 看板", "portal:read"),
    ("party", "党建风控", SUPPORT, "党建 风控 合规 纪检", KNOWLEDGE_READ),
)
SYSTEMS: tuple[dict, ...] = tuple(
    {
        "code": code,
        "name": name,
        "category": category,
        "path": f"/systems?code={code}",
        "description": terms.replace(" ", " · "),
        "permission": permission,
        "terms": terms.split(),
    }
    for code, name, category, terms, permission in _DOMAIN_ROWS
)
SYSTEM_BY_CODE = {str(item["code"]): item for item in SYSTEMS}


def build_system_item(
    definition: dict, setting: SystemSetting | None
) -> dict:
    code = str(definition["code"])
    enabled = bool(setting.enabled) if setting is not None else True
    return {
        "code": code,
        "name": definition["name"],
        "category": definition["category"],
        "path": definition["path"],
        "enabled": enabled,
        "description": definition["description"],
    }


async def system_item(db: AsyncSession, organization_id: int, code: str) -> dict:
    definition = SYSTEM_BY_CODE.get(code)
    if definition is None:
        raise HTTPException(status_code=404, detail=UNKNOWN_SYSTEM)
    setting = await db.get(SystemSetting, (organization_id, code))
    return build_system_item(definition, setting)


async def system_items(db: AsyncSession, organization_id: int) -> list[dict]:
    rows = await db.scalars(
        select(SystemSetting).where(SystemSetting.organization_id == organization_id)
    )
    settings = {row.code: row for row in rows.all()}
    return [
        build_system_item(definition, settings.get(str(definition["code"])))
        for definition in SYSTEMS
    ]


def is_accessible(context: OrganizationContext, definition: dict) -> bool:
    permission = str(definition["permission"])
    return (
        has_permission(context.membership, "systems:read")
        and has_permission(context.membership, "systems:access")
        and has_permission(context.membership, permission)
    )


@router.get("")
async def list_systems(db: DbSession, context: ReadContext) -> dict[str, list[dict]]:
    resolved = await system_items(db, context.organization_id)
    items = []
    for definition, item in zip(SYSTEMS, resolved):
        if not is_accessible(context, definition):
            continue
        if item["enabled"]:
            items.append(item)
    return {"items": items}


@router.get("/manage")
async def list_manage_systems(db: DbSession, context: ManageContext) -> dict[str, list[dict]]:
    return {"items": await system_items(db, context.organization_id)}


@router.put("/{code}",
    responses={403: {"description": "当前成员无权操作"}, 404: {"description": "资源不存在"}, 409: {"description": "配置已变更或数据冲突"}},
)
async def update_system(
    code: str,
    payload: SystemToggle,
    db: DbSession,
    context: ManageContext,
) -> dict:
    definition = SYSTEM_BY_CODE.get(code)
    if definition is None:
        raise HTTPException(status_code=404, detail=UNKNOWN_SYSTEM)
    setting = await db.scalar(
        select(SystemSetting)
        .where(
            SystemSetting.organization_id == context.organization_id,
            SystemSetting.code == code,
        )
        .with_for_update()
    )
    if setting is None:
        setting = SystemSetting(
            organization_id=context.organization_id,
            code=code,
            enabled=payload.enabled,
        )
        db.add(setting)
    else:
        setting.enabled = payload.enabled
    await record_audit(
        db,
        context.membership,
        action="system.setting.update",
        resource_type="system_setting",
        resource_id=code,
        details={"enabled": payload.enabled},
    )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "入口配置已变更，请刷新后重试") from exc
    return build_system_item(definition, setting)


@router.post("/{code}/open",
    responses={403: {"description": "当前成员无权操作"}, 404: {"description": "资源不存在"}},
)
async def open_system(code: str, db: DbSession, context: AccessContext) -> dict:
    definition = SYSTEM_BY_CODE.get(code)
    if definition is None:
        raise HTTPException(status_code=404, detail=UNKNOWN_SYSTEM)
    if not is_accessible(context, definition):
        raise HTTPException(status_code=403, detail="Insufficient permission")
    item = await system_item(db, context.organization_id, code)
    if not item["enabled"]:
        raise HTTPException(status_code=403, detail="System is disabled")
    await record_audit(
        db,
        context.membership,
        action="system.open",
        resource_type="system",
        resource_id=code,
        details={"path": item["path"]},
    )
    await db.commit()
    return item


@router.get("/{code}/workspace",
    responses={403: {"description": "当前成员无权操作"}, 404: {"description": "资源不存在"}},
)
async def system_workspace(code: str, db: DbSession, context: AccessContext) -> dict:
    """在真实、已授权的任务/项目/知识数据中按旧门户领域词筛选。"""
    definition = SYSTEM_BY_CODE.get(code)
    if definition is None:
        raise HTTPException(status_code=404, detail=UNKNOWN_SYSTEM)
    item = await system_item(db, context.organization_id, code)
    if not item["enabled"] or not is_accessible(context, definition):
        raise HTTPException(status_code=403, detail="System is disabled or unavailable")

    terms = [str(term) for term in definition["terms"]]

    def keyword_clause(*columns):
        return or_(
            *(column.ilike(f"%{term}%") for column in columns for term in terms)
        )

    result: dict[str, list[dict]] = {
        "work_items": [], "projects": [], "knowledge": [], "people": []
    }
    membership = context.membership
    result["actions"] = workspace_actions(code, definition["permission"], membership)
    if has_permission(membership, WORK_ITEMS_READ):
        statement = select(WorkItem.id, WorkItem.title, WorkItem.status, WorkItem.description).where(
            WorkItem.organization_id == context.organization_id,
            WorkItem.assignee_membership_id == membership.id,
            keyword_clause(WorkItem.title, WorkItem.description),
        )
        if has_permission(membership, "org:admin"):
            statement = select(WorkItem.id, WorkItem.title, WorkItem.status, WorkItem.description).where(
                WorkItem.organization_id == context.organization_id,
                keyword_clause(WorkItem.title, WorkItem.description),
            )
        rows = (await db.execute(statement.order_by(WorkItem.updated_at.desc()).limit(250))).all()
        result["work_items"] = [
            {"id": row.id, "title": row.title, "status": row.status, "description": row.description}
            for row in rows
        ]

    if has_permission(membership, PROJECTS_READ):
        rows = (
            await db.scalars(
                select(Project.id, Project.name, Project.description)
                .where(
                    Project.organization_id == context.organization_id,
                    visible_projects_filter_expression(
                        organization_id=context.organization_id,
                        user_id=context.user_id,
                    ),
                    keyword_clause(Project.name, Project.description),
                )
                .order_by(Project.updated_at.desc())
                .limit(250)
            )
        ).all()
        result["projects"] = [
            {"id": row.id, "name": row.name, "description": row.description}
            for row in rows
        ]

    if has_permission(membership, KNOWLEDGE_READ):
        repository = AuthorizedKnowledgeEntryRepository(
            db,
            KnowledgeAuthorizationScope(
                organization_id=context.organization_id,
                user_id=context.user_id,
                membership_id=membership.id,
                member_type=context.member_type,
            ),
        )
        entries = await db.execute(
            select(KnowledgeEntry.id, KnowledgeEntry.title, KnowledgeEntry.type)
            .where(
                *repository.visible_predicate(),
                keyword_clause(KnowledgeEntry.title, KnowledgeEntry.content),
            )
            .order_by(KnowledgeEntry.updated_at.desc(), KnowledgeEntry.id.desc())
            .limit(250)
        )
        result["knowledge"] = [
            {"id": row.id, "title": row.title, "type": row.type}
            for row in entries.all()
        ]
    return {"system": item, **result}
