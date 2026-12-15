"""组织权限快照。角色基线来自数据库，覆盖项只影响所属组织。"""

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.auth.data_scope import DEFAULT_SCOPES, EDITABLE, FIXED, Scope, linked_codes
from app.models import Role, RolePermission
from app.models.access import AccessGrant, AccessPolicy


async def role_matrix(db, context):
    org = context.organization_id
    policies = {
        policy.role_id: policy
        for policy in await db.scalars(select(AccessPolicy).filter_by(organization_id=org))
    }
    grants = {}
    for row in await db.scalars(select(AccessGrant).filter_by(organization_id=org)):
        grants.setdefault(row.role_id, set()).add(row.code)
    roles = await db.scalars(select(Role).options(
        selectinload(Role.permission_links).joinedload(RolePermission.permission)
    ).order_by(Role.name))
    result = []
    for role in roles:
        policy = policies.get(role.id)
        permissions = linked_codes(role)
        if policy:
            permissions = (permissions & FIXED) | (grants.get(role.id, set()) - FIXED)
        result.append({
            "name": role.name,
            "permissions": sorted(permissions),
            "scope": policy.scope if policy else DEFAULT_SCOPES.get(role.name, Scope.DENY),
            "revision": policy.revision if policy else 0,
            "editable": context.role.name == "admin" and role.name in EDITABLE,
        })
    return result
