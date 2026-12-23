import secrets

from app.seed import DEFAULT_PERMISSIONS, DEFAULT_ROLE_PERMISSIONS, DEFAULT_ROLES
import pytest


def test_phase1_2_permission_catalog_and_role_matrix():
    additions = {
        "systems:read", "systems:manage", "systems:access", "roles:read",
        "roles:manage", "permissions:read", "permissions:assign", "data_scope:read",
        "data_scope:manage", "workflow:manage", "workflow:publish",
    }
    assert len(DEFAULT_PERMISSIONS) == 53
    assert additions <= DEFAULT_PERMISSIONS.keys()
    assert set(DEFAULT_ROLES) == {"admin", "org_admin", "manager", "user", "guest"}
    assert DEFAULT_ROLE_PERMISSIONS["admin"] == tuple(DEFAULT_PERMISSIONS)
    assert {"systems:read", "systems:access"} <= set(DEFAULT_ROLE_PERMISSIONS["manager"])
    assert {"systems:read", "systems:access"} <= set(DEFAULT_ROLE_PERMISSIONS["user"])
    assert additions.isdisjoint(DEFAULT_ROLE_PERMISSIONS["guest"])

    org_admin = set(DEFAULT_ROLE_PERMISSIONS["org_admin"])
    assert {"org:admin", "roles:read", "permissions:read", "systems:manage", "workflow:manage", "workflow:publish"} <= org_admin
    assert not {"roles:manage", "permissions:assign", "data_scope:manage"} & org_admin


@pytest.mark.asyncio
async def test_org_admin_http_guards_and_organization_approval_settings(client, admin_headers):
    password = secrets.token_urlsafe(24)
    created = await client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "username": "phase12-org-admin",
            "password": password,
            "email": "phase12-org-admin@example.com",
            "role": "org_admin",
        },
    )
    assert created.status_code == 201, created.text
    login = await client.post(
        "/api/auth/login",
        json={"username": "phase12-org-admin", "password": password},
    )
    assert login.status_code == 200, login.text
    org_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    platform_admin = (await client.get("/api/auth/me", headers=admin_headers)).json()

    # 组织管理员仍可维护组织，但不能开通任何账号。
    for role in ("admin", "org_admin", "user", "manager", "guest"):
        response = await client.post(
            "/api/users",
            headers=org_headers,
            json={
                "username": f"phase12-denied-{role}",
                "password": secrets.token_urlsafe(24),
                "email": f"phase12-denied-{role}@example.com",
                "role": role,
            },
        )
        assert response.status_code == 403, response.text

    member = await client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "username": "phase12-ordinary",
            "password": secrets.token_urlsafe(24),
            "email": "phase12-ordinary@example.com",
            "role": "user",
        },
    )
    assert member.status_code == 201, member.text
    for role in ("admin", "org_admin"):
        response = await client.put(
            f"/api/users/{member.json()['id']}/roles",
            headers=org_headers,
            json={"role": role},
        )
        assert response.status_code == 403, response.text

    protected = await client.put(
        f"/api/users/{platform_admin['id']}",
        headers=org_headers,
        json={"email": "attacker@example.com"},
    )
    assert protected.status_code == 403, protected.text
    assigned = await client.put(
        f"/api/users/{platform_admin['id']}/roles",
        headers=org_headers,
        json={"role": "user"},
    )
    assert assigned.status_code == 403, assigned.text

    structure = await client.get("/api/organization/structure", headers=org_headers)
    assert structure.status_code == 200, structure.text
    protected_member = await client.patch(
        f"/api/organization/members/{platform_admin['membership_id']}",
        headers=org_headers,
        json={"expected_revision": structure.json()["revision"], "role": "user"},
    )
    assert protected_member.status_code == 403, protected_member.text

    settings = await client.put(
        "/api/office/settings/approvals", headers=org_headers, json={"approval_levels": 2}
    )
    assert settings.status_code == 200, settings.text
    assert settings.json()["approval_levels"] == 2

    assert (await client.get("/api/access/matrix", headers=org_headers)).status_code == 200
    assert (await client.put(
        "/api/access/matrix/user", headers=org_headers,
        json={"permissions": [], "scope": "SELF", "revision": 0},
    )).status_code == 403
    local_path = f"/api/users/{member.json()['id']}"
    blocked = await client.put(local_path, headers=org_headers, json={"display_name": "全局更名"})
    assert blocked.status_code == 403
    disabled = await client.put(local_path, headers=org_headers, json={"is_active": False})
    assert disabled.status_code == 200
    assert disabled.json()["is_active"] is False
