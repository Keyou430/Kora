from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.auth.data_scope import effective_codes, resolve_policy
from app.models.access import AccessPolicy
from app.auth.security import decode_token
from app.config import get_settings
from app.database import get_db
from app.models import Organization, OrganizationMembership, Role, RolePermission, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)


async def get_token_claims(
    token: Annotated[str | None, Depends(oauth2_scheme)],
) -> dict | None:
    if token is None:
        if get_settings().single_user_mode:
            return None
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return decode_token(token, "access")
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None


TokenClaims = Annotated[dict | None, Depends(get_token_claims)]


def check_admin_origin(request: Request, user: User) -> None:
    # 仅使用 ASGI 对端。生产入口由 Caddy 覆盖转发地址，Uvicorn 仅信任回环代理。
    settings = get_settings()
    if settings.admin_login_ip is None:
        return
    if user.role.name == "admin" or user.username == settings.admin_username:
        if request.client is None or request.client.host != settings.admin_login_ip:
            raise HTTPException(403, "仅允许从指定网络访问超级管理员账号")


async def get_current_user(
    request: Request,
    claims: TokenClaims,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if claims is None:
        user = await db.scalar(
            select(User).where(User.username == get_settings().admin_username)
        )
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Single-user account is not initialized",
            )
        check_admin_origin(request, user)
        return user

    user = await db.scalar(select(User).where(User.id == int(claims["sub"])))
    # 上线前的令牌按版本 0 处理，只让已重置密码的账号重新登录。
    if user is None or not user.is_active or claims.get("pwd_ver", 0) != user.password_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    check_admin_origin(request, user)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@dataclass(frozen=True)
class OrganizationContext:
    user: User
    membership: OrganizationMembership

    @property
    def organization_id(self) -> int:
        return self.membership.organization_id

    @property
    def user_id(self) -> int:
        return self.user.id

    @property
    def role(self) -> Role:
        return self.membership.role

    @property
    def member_type(self) -> str:
        return self.membership.member_type


async def get_current_organization_context(
    claims: TokenClaims,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    request: Request = None,
) -> OrganizationContext:
    organization_id = (
        user.default_organization_id
        if claims is None
        else int(claims["organization_id"])
    )
    if organization_id is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No active organization")
    now = datetime.now(UTC)
    # 组织策略与成员同查，无覆盖时不增加访问数据库的次数。
    rows = await db.execute(
        select(OrganizationMembership, AccessPolicy)
        .outerjoin(AccessPolicy, (
            (AccessPolicy.organization_id == OrganizationMembership.organization_id)
            & (AccessPolicy.role_id == OrganizationMembership.role_id)
        ))
        .join(Organization, Organization.id == OrganizationMembership.organization_id)
        .options(
            joinedload(OrganizationMembership.organization),
            joinedload(OrganizationMembership.user),
            joinedload(OrganizationMembership.role)
            .selectinload(Role.permission_links)
            .joinedload(RolePermission.permission),
        )
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active.is_(True),
            Organization.is_active.is_(True),
            or_(
                OrganizationMembership.expires_at.is_(None),
                OrganizationMembership.expires_at > now,
            ),
        )
    )
    record = rows.one_or_none()
    if record is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No active organization")
    membership, policy = record
    await resolve_policy(db, membership, policy, identity_only=bool(request and getattr(request.state, "identity_only", False)))
    return OrganizationContext(user=user, membership=membership)


CurrentOrganizationContext = Annotated[
    OrganizationContext, Depends(get_current_organization_context)
]


async def get_current_membership(
    context: CurrentOrganizationContext,
) -> OrganizationMembership:
    return context.membership


CurrentMembership = Annotated[OrganizationMembership, Depends(get_current_membership)]


def has_permission(membership: OrganizationMembership, permission: str) -> bool:
    available = effective_codes(membership)
    return "*" in available or permission in available


def organization_id_for(user: User) -> int:
    """Compatibility helper; request authorization must use CurrentOrganizationContext."""
    if user.default_organization_id is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No active organization")
    return user.default_organization_id


def require_permission(*required_permissions: str) -> Callable:
    if not required_permissions:
        raise ValueError("必须配置权限码")

    async def dependency(context: CurrentOrganizationContext) -> OrganizationContext:
        if not all(
            has_permission(context.membership, permission)
            for permission in required_permissions
        ):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permission")
        return context

    return dependency


def require_role(*allowed_roles: str) -> Callable:
    async def dependency(context: CurrentOrganizationContext) -> OrganizationContext:
        if context.role.name not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return context

    return dependency
