"""统一的数据边界。角色只决定可见上限，不能覆盖业务自身的所有权或办理资格。"""

from enum import StrEnum

from fastapi import HTTPException
from sqlalchemy import and_, exists, false, or_, select
from sqlalchemy.orm import aliased

from app.models import OrganizationMembership as Member
from app.models import OrganizationPlacement as Placement
from app.models import OrganizationUnit as Unit
from app.models import Permission, RolePermission
from app.models.access import AccessGrant, AccessPolicy


class Scope(StrEnum):
    ORGANIZATION = "ORGANIZATION"
    DEPARTMENT = "DEPARTMENT"
    SELF = "SELF"
    DENY = "DENY"


DEFAULT_SCOPES = {
    "admin": Scope.ORGANIZATION,
    "org_admin": Scope.ORGANIZATION,
    "manager": Scope.DEPARTMENT,
    "user": Scope.SELF,
    "guest": Scope.SELF,
}

# 组织管理员只能维护本组织成员；平台控制面、跨成员治理与审批规则不得转授。
FIXED = frozenset({
    "roles:read", "roles:manage", "permissions:read", "permissions:assign",
    "data_scope:read", "data_scope:manage", "org:admin", "agent:admin",
    "systems:manage", "workflow:manage", "workflow:publish", "office:reassign",
    "members:invite", "portal:manage", "skills:publish", "skills:review",
})
EDITABLE = frozenset({"manager", "user"})


def linked_codes(role):
    return frozenset(link.permission.code for link in role.permission_links if link.permission)


def effective_codes(member):
    # 授权快照绑定本次请求的成员，避免污染跨公司复用的 Role 对象。
    current = getattr(member, "_access_codes", None)
    return linked_codes(member.role) if current is None else current


def role_scope(member):
    return getattr(member, "_access_scope", DEFAULT_SCOPES.get(member.role.name, Scope.DENY))


async def resolve_policy(db, member, policy, *, identity_only=False):
    scope = DEFAULT_SCOPES.get(member.role.name, Scope.DENY)
    codes = linked_codes(member.role)
    if policy is not None:
        if member.role.name not in EDITABLE:
            raise HTTPException(403, "Invalid role policy")
        scope = Scope(policy.scope)
        assigned = await db.scalars(select(AccessGrant.code).where(
            AccessGrant.organization_id == member.organization_id,
            AccessGrant.role_id == member.role_id,
        ))
        codes = (codes & FIXED) | (frozenset(assigned) - FIXED)
    if scope == Scope.DENY:
        if not identity_only:
            raise HTTPException(403, "Data access denied")
        codes = frozenset()
    member._access_codes = codes
    member._access_scope = scope


def membership_permission(code):
    """对候选办理人使用与在线请求相同的权限覆盖，避免撤权后依旧派单。"""
    configured = exists().where(
        AccessPolicy.organization_id == Member.organization_id,
        AccessPolicy.role_id == Member.role_id,
    )
    granted = exists().where(
        AccessGrant.organization_id == Member.organization_id,
        AccessGrant.role_id == Member.role_id,
        AccessGrant.code == code,
    )
    blocked = exists().where(
        AccessPolicy.organization_id == Member.organization_id,
        AccessPolicy.role_id == Member.role_id,
        AccessPolicy.scope == Scope.DENY,
    )
    standard = exists(select(RolePermission.role_id).join(Permission).where(
        RolePermission.role_id == Member.role_id, Permission.code.in_([code, "*"])
    ))
    return and_(~blocked, or_(granted, and_(~configured, standard)))


def department_members(member):
    # 只取同组织内当前有效部门。不在岗、部门停用都得到空集合。
    mine, peer = aliased(Placement), aliased(Placement)
    return (
        select(peer.membership_id)
        .join(Unit, Unit.id == peer.unit_id)
        .join(mine, mine.unit_id == Unit.id)
        .where(
            peer.organization_id == member.organization_id,
            Unit.organization_id == member.organization_id,
            Unit.is_active,
            mine.organization_id == member.organization_id,
            mine.membership_id == member.id,
        )
    )


def member_filter(ctx, org_column, member_column):
    """可复用于详情、列表、计数、更新条件，调用方必须明确组织列和归属成员列。"""
    member = ctx.membership
    org = org_column == member.organization_id
    match role_scope(member):
        case Scope.ORGANIZATION:
            return org
        case Scope.DEPARTMENT:
            return and_(org, member_column.in_(department_members(member)))
        case Scope.SELF:
            return and_(org, member_column == member.id)
        case _:
            return false()


def actor_filter(ctx, org_column, user_column):
    if role_scope(ctx.membership) == Scope.ORGANIZATION:
        return org_column == ctx.organization_id
    people = select(Member.user_id).where(member_filter(ctx, Member.organization_id, Member.id))
    return and_(org_column == ctx.organization_id, user_column.in_(people))
