"""权限管理接口。仅平台管理员可在当前组织授权，管理员和访客角色固定。"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.data_scope import EDITABLE, FIXED, Scope
from app.auth.dependencies import OrganizationContext, require_permission
from app.database import get_db
from app.models import Permission, Role
from app.models.access import AccessGrant, AccessPolicy
from app.services.access_matrix import role_matrix
from app.services.audit import record_audit

router = APIRouter(prefix="/api/access", tags=["Access"])
DbSession = Annotated[AsyncSession, Depends(get_db)]
Read = Annotated[OrganizationContext, Depends(require_permission(
    "roles:read", "permissions:read", "data_scope:read"
))]
Manage = Annotated[OrganizationContext, Depends(require_permission(
    "roles:manage", "permissions:assign", "data_scope:manage"
))]


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    permissions: list[str] = Field(max_length=53)
    scope: Scope
    revision: int = Field(ge=0, strict=True)


@router.get("/matrix")
async def get_matrix(db: DbSession, ctx: Read):
    codes = await db.scalars(select(Permission).order_by(Permission.code))
    return {
        "roles": await role_matrix(db, ctx),
        "permissions": [
            {"code": p.code, "description": p.description, "assignable": p.code not in FIXED}
            for p in codes
        ],
    }


async def validate_grants(db, name, ctx, payload):
    if ctx.role.name != "admin" or name not in EDITABLE:
        raise HTTPException(403, "该角色不可修改")
    current = next((r for r in await role_matrix(db, ctx) if r["name"] == name), None)
    if current is None:
        raise HTTPException(404, "角色不存在")
    codes = set(payload.permissions)
    known = set(await db.scalars(select(Permission.code)))
    if len(codes) != len(payload.permissions) or codes - known or "*" in codes:
        raise HTTPException(422, "权限码重复或无效")
    if codes & FIXED != set(current["permissions"]) & FIXED:
        raise HTTPException(403, "禁止修改受保护权限")
    return current


def stale():
    return HTTPException(409, "权限配置已变化，请刷新后重试")


async def save_policy(db, org, role, payload):
    key = {"organization_id": org, "role_id": role}
    # 首次写入通过复合主键竞争，后续修改通过带版本号的原子更新，避免后写覆盖。
    if payload.revision == 0:
        db.add(AccessPolicy(**key, scope=payload.scope, revision=1))
        try:
            await db.flush()
        except IntegrityError as exc:
            await db.rollback()
            raise stale() from exc
    else:
        changed = await db.execute(
            update(AccessPolicy).filter_by(**key, revision=payload.revision)
            .values(revision=payload.revision + 1, scope=payload.scope)
        )
        if changed.rowcount != 1:
            raise stale()
        await db.execute(delete(AccessGrant).filter_by(**key))
    db.add_all(AccessGrant(**key, code=code) for code in payload.permissions if code not in FIXED)


@router.put("/matrix/{role}",
    responses={403: {"description": "当前成员无权操作"}, 404: {"description": "资源不存在"}, 409: {"description": "配置已变更或数据冲突"}, 422: {"description": "参数无效"}},
)
async def update_matrix(role: str, payload: RoleChange, db: DbSession, ctx: Manage):
    current = await validate_grants(db, role, ctx, payload)
    if payload.revision != current["revision"]:
        raise stale()
    role_id = await db.scalar(select(Role.id).filter_by(name=role))
    await save_policy(db, ctx.organization_id, role_id, payload)
    before, after = set(current["permissions"]), set(payload.permissions)
    await record_audit(
        db, ctx.membership, action="access.policy.update", resource_type="role",
        resource_id=role, details={
            "revision": payload.revision + 1, "old_scope": current["scope"],
            "scope": payload.scope, "added": ",".join(sorted(after - before)),
            "removed": ",".join(sorted(before - after)),
        },
    )
    await db.commit()
    return {
        "name": role, "scope": payload.scope, "revision": payload.revision + 1,
        "permissions": sorted(after), "editable": True,
    }
