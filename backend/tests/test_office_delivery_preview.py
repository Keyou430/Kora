import json

from sqlalchemy import select

from app.models import NotificationOutbox


async def test_preview_is_read_only_and_redacts_recipient_and_secret(team, monkeypatch):
    from app.config import get_settings
    from app.services.office_delivery import preview_due

    monkeypatch.setattr(get_settings(), "office_channels", {team.org: {team.ids[1]: ["email"]}})
    await team.submit()
    async with team.db() as db:
        before = await db.scalar(select(NotificationOutbox))
        state = (before.status, before.attempts, before.next_attempt_at, dict(before.payload))
        preview = await preview_due(db)
        after = await db.scalar(select(NotificationOutbox))
        assert (after.status, after.attempts, after.next_attempt_at, dict(after.payload)) == state
        assert preview == {
            "organizations": [
                {
                    "organization_id": team.org,
                    "channels": [{"channel": "email", "eligible": 1, "skipped": {}}],
                }
            ]
        }
        assert "@example.com" not in json.dumps(preview)
        assert "office_webhooks" not in json.dumps(preview)


async def test_worker_dry_run_only_previews_without_reminding_or_sending(monkeypatch, capsys):
    from app.workers import office_notifications as worker

    preview = {"organizations": []}

    class SessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *_args):
            return None

    async def should_not_run(*_args, **_kwargs):
        raise AssertionError("dry-run must not mutate or send")

    monkeypatch.setattr(worker, "SessionLocal", SessionContext)
    monkeypatch.setattr(worker, "remind_due", should_not_run)
    monkeypatch.setattr(worker, "deliver_due", should_not_run)

    async def dispose(_self):
        return None

    monkeypatch.setattr(worker, "engine", type("Engine", (), {"dispose": dispose})())

    async def fake_preview(_db):
        return preview

    monkeypatch.setattr(worker, "preview_due", fake_preview)
    await worker.main(["--dry-run"])
    assert json.loads(capsys.readouterr().out) == preview
