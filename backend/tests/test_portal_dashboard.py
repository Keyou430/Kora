from sqlalchemy import delete, select

from app.auth.security import hash_password
from app.database import SessionLocal
from app.models import Organization, OrganizationMembership, Role, User


async def test_portal_and_dashboard_use_current_organization_context(
    client, admin_headers: dict[str, str]
) -> None:
    async with SessionLocal() as db:
        admin = await db.scalar(select(User).where(User.username == "admin"))
        admin_role = await db.scalar(select(Role).where(Role.name == "admin"))
        assert admin is not None and admin_role is not None
        default_organization_id = admin.default_organization_id

        second = Organization(name="Portal Contract Organization", slug="portal-contract-org")
        db.add(second)
        await db.flush()
        db.add(
            OrganizationMembership(
                organization_id=second.id,
                user_id=admin.id,
                role_id=admin_role.id,
            )
        )
        await db.commit()
        second_id = second.id

    try:
        switched = await client.post(
            "/api/auth/switch-organization",
            headers=admin_headers,
            json={"organization_id": second_id},
        )
        assert switched.status_code == 200, switched.text
        headers = {"Authorization": f"Bearer {switched.json()['access_token']}"}

        portal = await client.get("/api/enterprise/portal", headers=headers)
        assert portal.status_code == 200, portal.text
        assert portal.json()["company"]["id"] == str(second_id)
        assert portal.json()["company"]["name"] == "Portal Contract Organization"
        assert portal.json()["currentUser"]["id"] == str(admin.id)
        assert portal.json()["currentUser"]["role"] == "admin"
        assert portal.json()["company"]["id"] != str(default_organization_id)

        enterprise = await client.get("/api/enterprise", headers=headers)
        assert enterprise.status_code == 200, enterprise.text
        assert enterprise.json()["company"]["id"] == str(second_id)

        dashboard = await client.get("/api/dashboard", headers=headers)
        assert dashboard.status_code == 200, dashboard.text
        assert set(dashboard.json()) == {
            "todos",
            "pipelines",
            "calendarEvents",
            "notifications",
            "recentVisits",
            "quickActions",
            "metrics",
        }

        layout = await client.get("/api/dashboard/layout", headers=headers)
        assert layout.status_code == 200, layout.text
        assert layout.json()["userId"] == str(admin.id)
        assert layout.json()["id"] == f"layout-{second_id}-{admin.id}"
        assert layout.json()["layouts"]["lg"]
        assert layout.json()["widgets"]
        assert "business-overview" not in {
            widget["type"] for widget in layout.json()["widgets"]
        }
        assert "xs" not in layout.json()["layouts"]
        notification_layout = next(
            item for item in layout.json()["layouts"]["lg"] if item["i"] == "notification"
        )
        assert "minW" not in notification_layout
    finally:
        async with SessionLocal() as db:
            second = await db.get(Organization, second_id)
            if second is not None:
                await db.delete(second)
                await db.commit()


async def test_portal_and_dashboard_reject_guest_surface(client) -> None:
    async with SessionLocal() as db:
        organization = await db.scalar(select(Organization).order_by(Organization.id))
        guest_role = await db.scalar(select(Role).where(Role.name == "guest"))
        assert organization is not None and guest_role is not None
        guest = User(
            username="portal-contract-guest",
            email="portal-contract-guest@example.com",
            password_hash=hash_password("portal-contract-password"),
            role_id=guest_role.id,
            default_organization_id=organization.id,
        )
        db.add(guest)
        await db.flush()
        db.add(
            OrganizationMembership(
                organization_id=organization.id,
                user_id=guest.id,
                role_id=guest_role.id,
                member_type="guest",
            )
        )
        await db.commit()

    try:
        login = await client.post(
            "/api/auth/login",
            json={"username": "portal-contract-guest", "password": "portal-contract-password"},
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        assert (await client.get("/api/enterprise/portal", headers=headers)).status_code == 403
        assert (await client.get("/api/dashboard", headers=headers)).status_code == 403
    finally:
        async with SessionLocal() as db:
            guest_id = await db.scalar(
                select(User.id).where(User.username == "portal-contract-guest")
            )
            if guest_id is not None:
                await db.execute(
                    delete(OrganizationMembership).where(
                        OrganizationMembership.user_id == guest_id
                    )
                )
                await db.execute(
                    delete(User).where(User.id == guest_id)
                )
                await db.commit()


async def test_portal_never_substitutes_sample_company_for_username(
    client, admin_headers: dict[str, str]
) -> None:
    initial = (await client.get("/api/enterprise/portal", headers=admin_headers)).json()
    async with SessionLocal() as db:
        admin = await db.scalar(select(User).where(User.username == "admin"))
        assert admin is not None
        admin.username = "phase_c_demo"
        await db.commit()

    try:
        portal = await client.get("/api/enterprise/portal", headers=admin_headers)
        assert portal.status_code == 200
        body = portal.json()
        assert body["company"] == initial["company"]
        assert body["currentUser"]["name"] == "phase_c_demo"
        assert body["quickLinks"] == initial["quickLinks"]
        assert {link["url"] for link in body["quickLinks"]} == {
            "/assistant", "/portal", "/organization", "/calendar",
        }
        dashboard = await client.get("/api/dashboard", headers=admin_headers)
        assert dashboard.status_code == 200
        assert not any(str(row.get("id", "")).startswith("demo-") for row in dashboard.json()["todos"])
    finally:
        async with SessionLocal() as db:
            user = await db.scalar(select(User).where(User.username == "phase_c_demo"))
            if user:
                user.username = "admin"
                await db.commit()
