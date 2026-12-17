"""组织范围内的内部系统目录、开关与访问审计。"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext, require_permission
from app.database import get_db
from app.models.access import SystemSetting
from app.services.system_connector import Snapshot, connector_status, sync_snapshot
from app.services.system_workspace import (
    SYSTEMS, SYSTEM_BY_CODE, UNKNOWN_SYSTEM, authorized_system,
    build_system_item, is_accessible, read_workspace, system_items,
)
from app.services.audit import record_audit


router = APIRouter(prefix="/api/systems", tags=["Systems"])
DbSession = Annotated[AsyncSession, Depends(get_db)]
ReadContext = Annotated[OrganizationContext, Depends(require_permission("systems:read"))]
AccessContext = Annotated[OrganizationContext, Depends(require_permission("systems:access"))]
ManageContext = Annotated[OrganizationContext, Depends(require_permission("systems:manage"))]


class SystemToggle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool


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
    item = await authorized_system(db, context, code)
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
    return await read_workspace(db, context, code)


@router.get("/{code}/connector", responses={
    403: {"description": "组织未授权或入口关闭"}, 404: {"description": "未知系统"},
})
async def get_connector(code: str, db: DbSession, context: ManageContext) -> dict:
    await authorized_system(db, context, code)
    return await connector_status(db, context.organization_id, code)


@router.put("/{code}/connector", responses={
    403: {"description": "组织未授权或入口关闭"}, 404: {"description": "未知系统"},
    409: {"description": "快照版本冲突"}, 422: {"description": "成员映射或数据无效"},
})
async def put_connector(code: str, payload: Snapshot, db: DbSession, context: ManageContext) -> dict:
    await authorized_system(db, context, code)
    return await sync_snapshot(db, context, code, payload)
