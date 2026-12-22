import asyncio
import logging
import re

from sqlalchemy import select

from app.models import AuditEvent
from app.request_logging import request_id


async def test_private_concurrent_requests(client, caplog):
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        replies = await asyncio.gather(*[
            client.get(path, headers={"X-Request-ID": "do-not-trust"})
            for path in ("/health?query=private-search", "/unmatched-private-value")
        ])
    assert [r.status_code for r in replies] == [200, 404]
    ids = {r.headers["X-Request-ID"] for r in replies}
    assert len(ids) == 2 and all(re.fullmatch("[0-9a-f]{32}", i) for i in ids)
    logs = [r.getMessage() for r in caplog.records if r.name == "uvicorn.error"]
    assert all(any(i in line for line in logs) for i in ids)
    assert not any("private" in line or "do-not-trust" in line for line in logs)
    assert request_id.get() is None


async def test_audit_uses_response_id(client, team):
    response = await client.post("/api/systems/oa/open", headers=team.headers[0])
    assert response.status_code == 200
    async with team.db() as db:
        event = await db.scalar(select(AuditEvent).where(
            AuditEvent.request_id == response.headers["X-Request-ID"]
        ))
        assert event is not None and event.action == "system.open"


async def test_client_error_is_authenticated_and_restricted(client, admin_headers):
    endpoint = "/api/client-errors"
    assert (await client.post(endpoint, json={"kind": "script"})).status_code == 401
    for event in ({"kind": "unknown"}, {"kind": "network", "text": "no"},
                  {"kind": "api", "related_id": "not-an-id"}):
        response = await client.post(endpoint, json=event, headers=admin_headers)
        assert response.status_code == 422 and response.headers["X-Request-ID"]
    response = await client.post(endpoint, json={"kind": "promise"}, headers=admin_headers)
    assert response.status_code == 204
