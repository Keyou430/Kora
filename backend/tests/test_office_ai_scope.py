from secrets import token_urlsafe
from pydantic import SecretStr

from app.config import get_settings


async def test_office_assistance_disables_commands_and_unscoped_policy(
    client, admin_headers, monkeypatch
):
    from app.routers import chat

    def forbidden(*args, **kwargs):
        raise AssertionError("办公辅助不得执行指令或主动展开链接")

    class Offline:
        async def create_response(self, *args, **kwargs):
            return "assist"

        async def stream_events(self, *args, **kwargs):
            yield 'event: response.completed\ndata: {"run_id":"assist"}\n\n'

    monkeypatch.setattr(chat, "parse_scheduled_pipeline_command", forbidden)
    monkeypatch.setattr(chat, "resolve_chat_link_context", forbidden)
    monkeypatch.setattr(chat, "hermes_client", Offline())
    r = await client.post(
        "/api/chat/sessions",
        headers=admin_headers,
        json={"surface": "knowledge", "title": "事由草稿"},
    )
    path = f"/api/chat/sessions/{r.json()['id']}/messages"
    for payload in ({"office_assist": "policy"}, {"office_assist": "reason", "source_ids": [100]}):
        failed = await client.post(
            path, headers=admin_headers, json=dict(content="申请事由", **payload)
        )
        assert failed.status_code == 422
    response = await client.post(
        path, headers=admin_headers, json=dict(content="每天自动写报告", office_assist="reason")
    )
    assert response.status_code == 200 and "response.completed" in response.text


async def test_capabilities_report_independent_model_retrieval_and_report_configuration(
    client, admin_headers, monkeypatch
):
    settings = get_settings()
    monkeypatch.setattr(settings, "hermes_use_http", True)
    monkeypatch.setattr(settings, "hermes_api_key", SecretStr(token_urlsafe()))
    monkeypatch.setattr(settings, "rag_embedding_enabled", True)
    monkeypatch.setattr(settings, "rag_query_embedding_url", "http://embedding.test")
    monkeypatch.setattr(settings, "rag_query_embedding_token", SecretStr(token_urlsafe()))
    response = await client.get("/api/office/capabilities", headers=admin_headers)
    assert response.status_code == 200
    assert response.json() == {"model": True, "retrieval": True, "report": True}


async def test_capabilities_distinguish_disabled_model_from_retrieval_and_report(
    client, admin_headers, monkeypatch
):
    settings = get_settings()
    monkeypatch.setattr(settings, "hermes_use_http", False)
    monkeypatch.setattr(settings, "rag_embedding_enabled", False)
    response = await client.get("/api/office/capabilities", headers=admin_headers)
    assert response.status_code == 200
    assert response.json() == {"model": False, "retrieval": False, "report": False}
