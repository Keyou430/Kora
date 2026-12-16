"""CI 检查用的访问范围与 Agent 工具授权一致性校验。"""

import ast
from collections import defaultdict
from pathlib import Path

from fastapi.routing import APIRoute


def _route_keys(application):
    return {
        f"{method} {route.path}"
        for route in application.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }


def _has_context(node, dependency):
    return node.call is dependency or any(
        _has_context(child, dependency) for child in node.dependencies
    )


def check_route_scopes(application, scopes, dependency):
    """Return diagnostics for conflicts, orphan declarations, and unprotected routes."""
    errors = []
    owners = defaultdict(list)
    for name, declared in scopes.items():
        for key in declared:
            owners[key].append(name)
    errors.extend(
        f"冲突声明 {key}: {', '.join(names)}"
        for key, names in owners.items() if len(names) > 1
    )

    actual = _route_keys(application)
    for key in sorted(set(owners) - actual):
        errors.append(f"孤儿声明 {key}")

    public = scopes.get("PUBLIC", set())
    protected = set().union(*(scopes.get(name, set()) for name in scopes if name != "PUBLIC"))
    for route in application.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods:
            key = f"{method} {route.path}"
            if key not in public and key not in protected:
                errors.append(f"路由未声明 {key}")
            elif key in protected and not _has_context(route.dependant, dependency):
                errors.append(f"保护依赖缺失 {key}")
    return errors


def check_tool_authorization(rules, seed_permissions, source_paths):
    """Check registered tool rules, seeded permissions, and static call-site authorization."""
    errors = []
    if not rules:
        errors.append("工具规则表为空")
    for tool, permissions in rules.items():
        if not permissions:
            errors.append(f"工具无权限要求 {tool}")
        for permission in permissions:
            if permission not in seed_permissions:
                errors.append(f"工具权限未 seed {tool}: {permission}")

    trees = {}
    constants = {}
    for path in source_paths:
        source = Path(path).read_text(encoding="utf-8")
        if "agent_tools" not in source and "tools." not in source and Path(path).name != "agent_tools.py":
            continue
        tree = ast.parse(source, filename=str(path))
        trees[path] = tree
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id.isupper() and node.value.value in rules:
                        constants[target.id] = node.value.value

    used = set()
    for path, tree in trees.items():
        aliases = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "app.services.agent_tools":
                errors.append(f"工具须通过模块调用 {path}:{node.lineno}")
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    if alias.name in {"agent_tools", "app.services.agent_tools", "tools"}:
                        aliases.add(alias.asname or alias.name)
        if not aliases:
            continue
        for scope in [tree, *(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))]:
            _check_calls(scope, aliases, constants, path, used, errors)
    errors.extend(f"工具无调用点 {tool}" for tool in rules if tool not in used)
    return errors


def _scope_nodes(scope):
    # 只在当前函数内解析变量，避免另一个函数中的授权掩盖本处的违规引用。
    stack = list(scope.body)
    while stack:
        node = stack.pop()
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield node
            stack.extend(ast.iter_child_nodes(node))


def _check_calls(scope, aliases, constants, path, used, errors):
    nodes = list(_scope_nodes(scope))
    assignments = defaultdict(list)
    for node in nodes:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assignments[target.id].append(node.value)

    def is_tool(node):
        return isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in aliases

    def choices(arg):
        if isinstance(arg, ast.IfExp):
            return choices(arg.body) + choices(arg.orelse)
        return [arg]

    authorized = set()
    for call in nodes:
        if not isinstance(call, ast.Call) or not is_tool(call.func):
            continue
        method = call.func.attr
        if method == "workspace_summary" and "WORKSPACE" in constants:
            used.add(constants["WORKSPACE"])
        if method not in {"permitted", "require_tool"}:
            continue
        index = 1 if method == "permitted" else 2
        arg = call.args[index] if len(call.args) > index else next(
            (kw.value for kw in call.keywords if kw.arg == "tool"), None
        )
        if isinstance(arg, ast.Name) and len(assignments[arg.id]) == 1:
            arg = assignments[arg.id][0]
        for value in choices(arg):
            if not is_tool(value) or value.attr not in constants:
                errors.append(f"工具未登记或动态名称无法核验 {path}:{call.lineno}")
            else:
                authorized.add(value)
                used.add(constants[value.attr])
    for node in nodes:
        if is_tool(node) and node.attr.isupper() and node not in authorized:
            errors.append(f"工具调用绕过授权 {node.attr}: {path}:{node.lineno}")
