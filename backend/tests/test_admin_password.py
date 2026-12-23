import secrets

from sqlalchemy import select

from app.models import AuditEvent, OrganizationMembership, Role


async def test_superadmin_reset_revokes_old_sessions_and_logs_no_password(team, client):
    account = {"username": "substitute", "password": team.password}
    old = (await client.post("/api/auth/login", json=account)).json()
    url = f"/api/users/{team.users[3]}/reset-password"
    new = secrets.token_urlsafe(22)
    payload = {"admin_password": team.password, "new_password": new}
    assert (await client.post(url, json=payload)).status_code == 401
    for idx in (0, 1):
        assert (await client.post(url, headers=team.headers[idx], json=payload)).status_code == 403
    admin = team.headers[4]
    for key, value, code in [("admin_password", secrets.token_urlsafe(21), 403),
                             ("new_password", "short", 422), ("new_password", "字" * 25, 422),
                             ("new_password", team.password, 422)]:
        response = await client.post(url, headers=admin, json={**payload, key: value})
        assert response.status_code == code
        assert team.password not in response.text and new not in response.text
    result = await client.post(url, headers=admin, json=payload)
    assert result.status_code == 204
    assert (await client.get("/api/auth/me", headers=team.headers[3])).status_code == 401
    assert (await client.post("/api/auth/refresh", json={"refresh_token": old["refresh_token"]})).status_code == 401
    assert (await client.post("/api/auth/login", json=account)).status_code == 401
    login = await client.post("/api/auth/login", json={**account, "password": new})
    assert login.status_code == 200
    refreshed = await client.post("/api/auth/refresh", json={"refresh_token": login.json()["refresh_token"]})
    assert refreshed.status_code == 200
    assert (await client.get("/api/auth/me", headers={
        "Authorization": "Bearer " + refreshed.json()["access_token"]
    })).status_code == 200
    async with team.db() as db:
        event = await db.scalar(select(AuditEvent).filter_by(request_id=result.headers["X-Request-ID"]))
        assert event.action == "user.password.reset" and event.resource_id == str(team.users[3])
        assert not event.details


async def test_password_reset_respects_account_boundaries(team, client):
    async def reset(index):
        return await client.post(
            f"/api/users/{team.users[index]}/reset-password", headers=team.headers[4],
            json={"admin_password": team.password, "new_password": secrets.token_urlsafe(20)},
        )
    assert (await reset(0)).status_code == 409
    assert (await reset(5)).status_code == 403
    async with team.db() as db:
        member = await db.get(OrganizationMembership, team.ids[2])
        member.role_id = await db.scalar(select(Role.id).filter_by(name="admin"))
        await db.commit()
    assert (await reset(2)).status_code == 403
    assert (await reset(4)).status_code == 204
    assert (await client.get("/api/auth/me", headers=team.headers[4])).status_code == 401
