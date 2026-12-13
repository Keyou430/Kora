from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.database import SessionLocal
from app.models import Organization, OrganizationMembership, Role, User
from app.routers.portal import is_hr_demo
from app.seed import DEFAULT_ROLE_PERMISSIONS


@pytest.mark.asyncio
async def test_multiorg_context(client):
    assert (await client.get("/api/auth/me")).status_code == 401
    async with SessionLocal() as db:
        # 使用临时事务验证同一用户在不同公司对应不同成员与角色。
        from app.auth.dependencies import get_current_organization_context

        admin = await db.scalar(select(User).where(User.username == "admin"))
        contexts = []
        for role in ("user", "manager"):
            org = Organization(name=role, slug="identity-" + role)
            db.add(org)
            await db.flush()
            db.add(
                OrganizationMembership(
                    user_id=admin.id,
                    organization_id=org.id,
                    role_id=await db.scalar(select(Role.id).where(Role.name == role)),
                )
            )
            await db.flush()
            contexts.append(
                await get_current_organization_context({"organization_id": org.id}, admin, db)
            )
        assert contexts[0].membership.id != contexts[1].membership.id
        assert [ctx.role.name for ctx in contexts] == ["user", "manager"]
    for name in ("user", "manager", "admin"):
        assert {"office:apply", "office:review"} <= set(DEFAULT_ROLE_PERMISSIONS[name])
        assert ("office:reassign" in DEFAULT_ROLE_PERMISSIONS[name]) == (name == "admin")
    assert not any(p.startswith("office:") for p in DEFAULT_ROLE_PERMISSIONS["guest"])


def test_production_has_no_mock_portal(monkeypatch):
    monkeypatch.setattr(get_settings(), "app_env", "container")
    assert not is_hr_demo(SimpleNamespace(user=SimpleNamespace(username="phase_c_demo")))


def test_compose_requires_multiuser():
    compose = (Path(__file__).resolve().parents[2] / "deploy/compose.yaml").read_text(
        encoding="utf8"
    )
    assert 'SINGLE_USER_MODE: "false"' in compose.split("  api:", 1)[1].split("  rag-worker:", 1)[0]
