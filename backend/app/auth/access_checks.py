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

    trees, constants = _tool_sources(source_paths, rules)
    used = set()
    for path, tree in trees.items():
        aliases = _tool_imports(tree, path, errors)
        if aliases:
            _check_module(tree, aliases, constants, path, used, errors)
    errors.extend(f"工具无调用点 {tool}" for tool in rules if tool not in used)
    return errors


def _tool_sources(paths, rules):
    trees = {}
    constants = {}
    for path in paths:
        source = Path(path).read_text(encoding="utf-8")
        if "agent_tools" not in source and "tools." not in source and Path(path).name != "agent_tools.py":
            continue
        tree = ast.parse(source, filename=str(path))
        trees[path] = tree
        constants.update(_tool_constants(tree, rules))
    return trees, constants


def _tool_constants(tree, rules):
    for node in tree.body:
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Constant):
            continue
        if node.value.value in rules:
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.isupper():
                    yield target.id, node.value.value


def _tool_imports(tree, path, errors):
    aliases = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "app.services.agent_tools":
            errors.append(f"工具须通过模块调用 {path}:{node.lineno}")
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            aliases.update(
                alias.asname or alias.name for alias in node.names
                if alias.name in {"agent_tools", "app.services.agent_tools", "tools"}
            )
    return aliases


def _check_module(tree, aliases, constants, path, used, errors):
    scopes = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    for scope in [tree, *(n for n in ast.walk(tree) if isinstance(n, scopes))]:
        nodes = list(_scope_nodes(scope))
        authorized = _authorized_nodes(nodes, aliases, constants, path, used, errors)
        for node in nodes:
            if _is_tool(node, aliases) and node.attr.isupper() and node not in authorized:
                errors.append(f"工具调用绕过授权 {node.attr}: {path}:{node.lineno}")


def _authorized_nodes(nodes, aliases, constants, path, used, errors):
    assignments = _assignments(nodes)
    authorized = set()
    for call in _tool_calls(nodes, aliases):
        for value in _arguments(call, assignments, constants, used):
            if _is_tool(value, aliases) and value.attr in constants:
                authorized.add(value)
                used.add(constants[value.attr])
            else:
                errors.append(f"工具未登记或动态名称无法核验 {path}:{call.lineno}")
    return authorized


def _scope_nodes(scope):
    # 只在当前函数内解析变量，避免另一个函数中的授权掩盖本处的违规引用。
    stack = list(scope.body)
    while stack:
        node = stack.pop()
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield node
            stack.extend(ast.iter_child_nodes(node))


def _assignments(nodes):
    assignments = defaultdict(list)
    for node in nodes:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assignments[target.id].append(node.value)
    return assignments


def _is_tool(node, aliases):
    return isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in aliases


def _tool_calls(nodes, aliases):
    return (n for n in nodes if isinstance(n, ast.Call) and _is_tool(n.func, aliases))


def _choices(arg):
    if isinstance(arg, ast.IfExp):
        return _choices(arg.body) + _choices(arg.orelse)
    return [arg]


def _arguments(call, assignments, constants, used):
    method = call.func.attr
    if method == "workspace_summary" and "WORKSPACE" in constants:
        used.add(constants["WORKSPACE"])
    if method not in {"permitted", "require_tool"}:
        return []
    index = 1 if method == "permitted" else 2
    arg = call.args[index] if len(call.args) > index else next(
        (kw.value for kw in call.keywords if kw.arg == "tool"), None
    )
    # 仅接受能唯一回溯到服务端常量的变量，包括按条件选择的两个工具。
    if isinstance(arg, ast.Name) and len(assignments[arg.id]) == 1:
        arg = assignments[arg.id][0]
    return _choices(arg)
