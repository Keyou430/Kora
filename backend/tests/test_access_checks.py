from fastapi import FastAPI

from app.auth.access_checks import check_route_scopes, check_tool_authorization
from app.auth.dependencies import get_current_organization_context
from app.seed import DEFAULT_PERMISSIONS
from app.services.agent_tools import RULES


def test_live_application_access_declarations():
    from app.main import app
    from app.auth import route_scope

    scopes = {
        name: getattr(route_scope, name)
        for name in ("PUBLIC", "IDENTITY", "PERSONAL", "MEMBER", "WORKFLOW", "SHARED")
    }
    assert check_route_scopes(app, scopes, get_current_organization_context) == []


def test_route_check_detects_missing_protection_conflict_and_orphan():
    app = FastAPI()

    @app.get("/safe")
    async def safe():
        return {}

    @app.get("/new")
    async def new():
        return {}

    errors = check_route_scopes(
        app,
        {"PUBLIC": {"GET /safe", "GET /new"}, "PERSONAL": {"GET /safe", "GET /missing"}},
        get_current_organization_context,
    )
    assert any(error.startswith("冲突声明 GET /safe") for error in errors)
    assert "孤儿声明 GET /missing" in errors
    assert "保护依赖缺失 GET /safe" in errors


def test_tool_rules_and_call_sites_are_authorized():
    assert check_tool_authorization(
        RULES, DEFAULT_PERMISSIONS,
        ["app/services/agent_tools.py", "app/routers/chat.py", "app/services/office_assistant.py"],
    ) == []


def test_tool_check_rejects_empty_unseeded_and_orphan_rules(tmp_path):
    source = tmp_path / "calls.py"
    source.write_text("import tools\ntools.permitted(ctx, tools.KNOWLEDGE)\n", encoding="utf-8")
    errors = check_tool_authorization(
        {"unreferenced": (), "odd.tool": ("missing:permission",)},
        set(), [source],
    )
    assert "工具规则表为空" not in errors
    assert "工具无权限要求 unreferenced" in errors
    assert any(error.startswith("工具权限未 seed odd.tool") for error in errors)
    assert "工具无调用点 unreferenced" in errors
    assert "工具无调用点 odd.tool" in errors


def test_tool_call_without_authorizer_is_flagged(tmp_path):
    source = tmp_path / "calls.py"
    source.write_text(
        'KNOWLEDGE = "knowledge.retrieve"\nimport tools\nrun(tools.KNOWLEDGE)\n',
        encoding="utf-8",
    )
    errors = check_tool_authorization(
        {"knowledge.retrieve": ("knowledge:read",)},
        {"knowledge:read"}, [source],
    )
    assert any(error.startswith("工具调用绕过授权 KNOWLEDGE") for error in errors)


def test_tool_checks_are_per_reference_and_reject_unknown_names(tmp_path):
    source = tmp_path / "calls.py"
    source.write_text(
        'from app.services import agent_tools as api\nKNOWLEDGE = "knowledge.retrieve"\n'
        'api.permitted(ctx, api.KNOWLEDGE)\nrun(api.KNOWLEDGE)\n'
        'api.permitted(ctx, api.UNKNOWN)\napi.permitted(ctx, "unknown")\n',
        encoding="utf-8",
    )
    errors = check_tool_authorization(
        {"knowledge.retrieve": ("knowledge:read",)}, {"knowledge:read"}, [source],
    )
    assert any(error.startswith("工具调用绕过授权 KNOWLEDGE") for error in errors)
    assert sum("动态名称无法核验" in error for error in errors) == 2
