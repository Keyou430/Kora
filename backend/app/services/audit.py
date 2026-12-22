from collections.abc import Mapping

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditEvent, OrganizationMembership
from app.request_logging import request_id


async def record_audit(
    db: AsyncSession,
    membership: OrganizationMembership,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: Mapping[str, object] | None = None,
    outcome: str = "success",
) -> None:
    db.add(
        AuditEvent(
            organization_id=membership.organization_id,
            actor_user_id=membership.user_id,
            request_id=request_id.get(),
            action=action,
            outcome=outcome,
            resource_type=resource_type,
            resource_id=resource_id,
            details=dict(details or {}),
        )
    )
