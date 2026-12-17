import secrets
from uuid import uuid4
from types import SimpleNamespace

import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.auth.security import hash_password
from app.database import Base, get_db
from app.main import app
from app.models import (
    Organization,
    OrganizationMembership,
    OrganizationUnit,
    OrganizationPosition,
    OrganizationPlacement,
    Role,
    User,
)
from app.seed import seed_database

FORM = dict(
    kind="leave",
    leave_type="annual",
    start_date="2026-12-14",
    end_date="2026-12-14",
    reason="仅本人和审批人可见",
)


def office_client(client, headers):
    async def api(i, path, body=None, method=None, key=None, expect=200):
        response = await client.request(
            method or ("GET" if body is None else "POST"),
            "/api/office" + path,
            json=body,
            headers={**headers[i], "Idempotency-Key": key or uuid4().hex},
        )
        if expect is None:
            return response
        assert response.status_code == expect, response.text
        return response.json()

    return api


async def build_team(factory, client):
    password = secrets.token_urlsafe(20)
    names = ["employee", "manager", "director", "substitute", "operator", "visitor"]
    async with factory() as db:
        await seed_database(db)
        orgs = [Organization(name=name, slug=name) for name in ("north", "south")]
        db.add_all(orgs)
        await db.flush()
        org, other = [o.id for o in orgs]
        roles = {r.name: r.id for r in (await db.scalars(select(Role))).all()}
        members = []
        hashed = hash_password(password)
        for name, role in zip(
            names, ["user", "manager", "manager", "manager", "admin", "guest"], strict=True
        ):
            email = name + "@example.com"
            u = User(
                username=name,
                email=email,
                normalized_email=email,
                password_hash=hashed,
                role_id=roles[role],
                default_organization_id=org,
            )
            db.add(u)
            await db.flush()
            m = OrganizationMembership(
                user_id=u.id,
                organization_id=org,
                role_id=roles[role],
                member_type="guest" if role == "guest" else "internal",
            )
            db.add(m)
            await db.flush()
            members.append(m)
        db.add(
            OrganizationMembership(
                user_id=members[0].user_id, organization_id=other, role_id=roles["manager"]
            )
        )
        for i in range(2):
            unit = OrganizationUnit(organization_id=org, name="部门" + str(i), code="unit" + str(i))
            db.add(unit)
            await db.flush()
            pos = OrganizationPosition(organization_id=org, unit_id=unit.id, title="岗位")
            db.add(pos)
            await db.flush()
            for j in [0, 1] if i == 0 else [2, 3, 4]:
                db.add(
                    OrganizationPlacement(
                        organization_id=org,
                        membership_id=members[j].id,
                        unit_id=unit.id,
                        position_id=pos.id,
                        manager_membership_id=members[j + 1].id if j < 2 else None,
                    )
                )
        await db.commit()

    async def override():
        async with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override
    headers = []
    from app.routers.auth import issue_token_pair

    async with factory() as db:
        for member in members:
            token = await issue_token_pair(db, member.user_id, org)
            headers.append({"Authorization": "Bearer " + token.access_token})

    api = office_client(client, headers)

    async def submit():
        draft = await api(0, "/requests", FORM, expect=201)
        return await api(0, f"/requests/{draft['id']}/submit", {"version": 1})

    return SimpleNamespace(
        api=api,
        headers=headers,
        submit=submit,
        db=factory,
        org=org,
        other=other,
        ids=[m.id for m in members],
        users=[m.user_id for m in members],
        password=password,
    )


@pytest_asyncio.fixture
async def team(tmp_path, client):
    engine = create_async_engine("sqlite+aiosqlite:///" + (tmp_path / "office.sqlite").as_posix())
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        yield await build_team(async_sessionmaker(engine, expire_on_commit=False), client)
    finally:
        app.dependency_overrides.pop(get_db, None)
        await engine.dispose()
