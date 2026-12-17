"""Run CI access declarations and tool authorization checks against the live app."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.auth import route_scope
from app.auth.access_checks import check_route_scopes, check_tool_authorization
from app.auth.dependencies import get_current_organization_context
from app.main import app
from app.seed import DEFAULT_PERMISSIONS
from app.services import agent_tools


def main() -> int:
    scopes = {
        name: getattr(route_scope, name)
        for name in ("PUBLIC", "IDENTITY", "PERSONAL", "MEMBER", "WORKFLOW", "SHARED")
    }
    errors = check_route_scopes(app, scopes, get_current_organization_context)
    errors.extend(
        check_tool_authorization(
            agent_tools.RULES,
            DEFAULT_PERMISSIONS,
            (Path(__file__).resolve().parents[1] / "app").rglob("*.py"),
        )
    )
    if errors:
        print("访问授权检查失败：")
        for error in errors:
            print(f"- {error}")
        return 1
    print("访问授权检查通过：FastAPI 路由声明、组织保护依赖及 Agent 工具授权一致。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
