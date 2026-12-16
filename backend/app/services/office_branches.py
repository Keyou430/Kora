"""审批分支在提交时固化为实例快照，员工不能传入运行时节点。"""

from itertools import groupby

from fastapi import HTTPException


def conditions(n):
    return bool(n.unit_id or n.min_quantity or n.min_cents is not None or n.max_cents is not None)


def matches(node, unit, amount, quantity):
    # 金额上下限共同构成一个区间，任一匹配也不能把区间拆成两个独立条件。
    tests = []
    if node.unit_id:
        tests.append(node.unit_id == unit)
    if node.min_quantity:
        tests.append(quantity >= node.min_quantity)
    if node.min_cents is not None or node.max_cents is not None:
        tests.append((node.min_cents or 0) <= amount and (node.max_cents is None or amount <= node.max_cents))
    return any(tests) if node.match == "any" and tests else all(tests)


def validate_group(kind, group):
    if len(group) < 2 or kind in ("candidate", "project", "report"):
        raise HTTPException(422, "并行组至少需要两个相邻的办公审批分支")
    members = set()
    for n in group:
        if n.action != "approve" or n.mode != "all" or n.source != "members" or n.deputy_id or n.return_to:
            raise HTTPException(422, "并行分支须为固定成员会签，不可委托或配置退回")
        if members.intersection(n.members):
            raise HTTPException(422, "并行分支的审批人不得重叠")
        members.update(n.members)
    if len(members) > 100:
        raise HTTPException(422, "同一并行组最多允许 100 人")


def validate_returns(kind, group, parallel, earlier):
    for index, node in enumerate(group):
        if node.action != "approve":
            continue
        if node.return_to and (kind in ("project", "report") or node.return_to not in earlier):
            raise HTTPException(422, "审批仅能退回此前无条件审批节点或并行组起点")
        if not conditions(node) and (not parallel or index == 0):
            earlier.add(node.key)


def validate(kind, nodes):
    earlier = set()
    seen = set()
    for key, parts in groupby(nodes, lambda n: n.parallel_group):
        group = list(parts)
        if key:
            if key in seen:
                raise HTTPException(422, "同一并行组的分支必须相邻")
            seen.add(key)
            validate_group(kind, group)
        validate_returns(kind, group, bool(key), earlier)


def join(nodes):
    result = []
    for key, parts in groupby(nodes, lambda n: n.get("parallel_group")):
        group = list(parts)
        if not key:
            result.extend(group)
            continue
        # 仍使用公共会签的原子投票和汇合逻辑。每个分支保留名称、期限与超时升级人。
        actors = [mid for branch in group for mid in branch["actors"]]
        branches = {str(mid): {k: n[k] for k in ("name", "hours", "escalation_id")}
                    for n in group for mid in n["actors"]}
        result.append({**group[0], "name": "并行审批 · " + key, "members": actors,
                       "actors": actors, "branches": branches})
    return result


def branch(node, member):
    return node.get("branches", {}).get(str(member), node)


def can_return(run, actions):
    return bool(run and "approve" in actions and run.nodes[run.cursor].get("return_to"))


async def reopen(db, run, steps, now):
    # FlowTask 按轮次永久保留旧意见，兼容审批步骤只表示本轮，先释放唯一活动位。
    approvals = [(i, n) for i, n in enumerate(run.nodes) if n["action"] == "approve"]
    target = next(i for i, (position, _) in enumerate(approvals) if position == run.cursor)
    for step, (_, n) in zip(steps[target:], approvals[target:], strict=True):
        step.status = "waiting"
        step.reviewer_id = n["actors"][0]
        step.comment = step.decided_at = step.activated_at = None
    await db.flush()
    steps[target].status = "active"
    steps[target].activated_at = now
