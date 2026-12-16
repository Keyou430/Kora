"""固定流程定义与人员解析。试算、提交、异常改派共享同一资格查询。"""

import hashlib
import json
from fastapi import HTTPException
from sqlalchemy import select, func, or_
from app.models import (
    Organization,
    OrganizationMembership as M,
    OrganizationUnit as Unit,
    OrganizationPosition as Position,
    OrganizationPlacement as Place,
    User,
    Role,
)
from app.models.office_flow import FlowTemplate as T
from app.schemas.office_flow import INDEPENDENT, FlowNode, PERSONNEL, TAIL
from app.auth.data_scope import membership_permission
from app.services.audit import record_audit


OFFICE_APPLY = "office:apply"


def invalid(reason):
    raise HTTPException(422, reason)


def eligible(org, permission=OFFICE_APPLY):
    return (
        select(M.id)
        .join(User, User.id == M.user_id)
        .where(
            M.organization_id == org,
            M.is_active,
            User.is_active,
            M.member_type == "internal",
            or_(M.expires_at.is_(None), M.expires_at > func.now()),
            membership_permission(permission),
        )
        .distinct()
    )


async def unit_of(db, org, member):
    return (
        await db.scalar(select(Place.unit_id).filter_by(organization_id=org, membership_id=member))
        or 0
    )


def eligible_for(org, node, kind):
    hr_register = kind in PERSONNEL and node.action == "register"
    permission = "office:review" if node.action == "approve" else OFFICE_APPLY
    if hr_register:
        permission = "org:admin"
    if kind == "project":
        permission = "work_items:write"
    if kind == "report":
        permission = "pipeline:read"
    q = eligible(org, permission)
    if kind == "report":
        for code in ("decisions:read", "decisions:decide"):
            q = q.where(M.id.in_(eligible(org, code).correlate(None)))
    if kind == "project":
        q = q.where(M.id.in_(eligible(org, "projects:read").correlate(None)))
    if hr_register:
        q = q.where(M.id.in_(eligible(org, OFFICE_APPLY).correlate(None)))
    return q


async def department_heads(db, org, applicants):
    """按部门批量解析，试算和运行中的资格复查使用同一棵有效汇报树。"""
    units = select(Place.unit_id).where(
        Place.organization_id == org, Place.membership_id.in_(applicants)
    ).correlate(None)
    rows = await db.execute(
        select(Place.unit_id, Place.membership_id, Place.manager_membership_id)
        .join(Unit, Unit.id == Place.unit_id)
        .join(Position, Position.id == Place.position_id)
        .join(M, M.id == Place.membership_id)
        .join(User, User.id == M.user_id)
        .where(
            Place.organization_id == org, Place.unit_id.in_(units),
            Unit.organization_id == org, Unit.is_active,
            Position.organization_id == org, Position.unit_id == Place.unit_id, Position.is_active,
            M.organization_id == org, M.is_active, M.member_type == "internal", User.is_active,
            or_(M.expires_at.is_(None), M.expires_at > func.now()),
        )
    )
    trees = {}
    for unit, member, manager in rows:
        trees.setdefault(unit, {})[member] = manager
    result = {}
    for tree in trees.values():
        # 根必须有部门内直报。多个根、孤立成员或环路均不能据此获得办理权。
        roots = {mid for mid, parent in tree.items() if parent not in tree}
        if len(roots) != 1 or len(tree) < 2:
            continue
        head = roots.pop()
        connected = {head}
        for member in tree:
            path = set()
            while member not in connected and member not in path:
                path.add(member)
                member = tree[member]
            if member in path:
                break
            connected.update(path)
        else:
            result.update(dict.fromkeys(applicants & tree.keys(), head))
    return result


async def candidates(db, org, node, applicant, kind, *, strict=True):
    q = eligible_for(org, node, kind)
    requested = None
    if node.source == "members":
        requested = list(dict.fromkeys(node.members))
    elif node.source == "applicant":
        requested = [applicant]
    elif node.source in ("manager", "director"):
        chain = [applicant]
        for _ in range(2 if node.source == "director" else 1):
            mid = await db.scalar(
                select(Place.manager_membership_id).filter_by(
                    organization_id=org, membership_id=chain[-1]
                )
            )
            if not mid or mid in chain:
                return []
            chain.append(mid)
        requested = chain[1:]
    elif node.source == "department_head":
        heads = await department_heads(db, org, {applicant})
        if applicant not in heads:
            return []
        requested = [heads[applicant]]
    elif node.source == "role":
        q = q.join(Role, Role.id == M.role_id).where(Role.name == node.role)
    else:
        q = (
            q.join(Place, Place.membership_id == M.id)
            .join(Unit, Unit.id == Place.unit_id)
            .join(Position, Position.id == Place.position_id)
            .where(
                Place.organization_id == org,
                Unit.organization_id == org,
                Unit.is_active,
                Position.organization_id == org,
                Position.is_active,
                (Place.position_id if node.source == "position" else Place.unit_id)
                == node.target_id,
            )
        )
    if requested is not None:
        q = q.where(M.id.in_(requested))
    ids = set(await db.scalars(q))
    if requested is not None:
        if strict and ids != set(requested):
            return []
        result = [i for i in requested if i in ids]
        if node.source in ("manager", "director"):
            result = result[-1:] if requested[-1] in ids else []
    else:
        result = sorted(ids)
    if node.action in INDEPENDENT:
        if requested and applicant in result:
            return []
        result = [i for i in result if i != applicant]
    return result


def validate_shape(kind, nodes):
    if len({n.key for n in nodes}) != len(nodes):
        invalid("节点编号重复")
    path = [n.action for n in nodes if n.action != "cc"]
    tail = TAIL.get(kind, [])
    approvals = len(path) - len(tail)
    if kind == "project" and approvals != 0 or kind != "project" and approvals < 1:
        invalid("缺少必经节点")
    if kind == "candidate" and (approvals < 2 or any(n.unit_id for n in nodes if n.action == "approve")):
        invalid("应聘须保留独立的面试评价和录用审批")
    if path != ["approve"] * approvals + tail:
        invalid("节点顺序与业务必经动作不符")
    if approvals and not any(
        n.action == "approve" and n.min_cents is None and n.max_cents is None and not n.unit_id and not n.min_quantity
        for n in nodes
    ):
        invalid("需保留无条件审批路径")
    for n in nodes:
        if (n.min_cents is not None or n.max_cents is not None) and kind != "expense":
            invalid("金额条件仅适用于报销")
        if n.action not in ("cc", "approve") and (
            n.unit_id or n.min_cents is not None or n.max_cents is not None
        ):
            invalid("禁止跳过必经办理节点")
        if n.return_to and (
            n.action != "accept"
            or not any(x.key == n.return_to and x.action in ("repair", "handover") for x in nodes)
        ):
            invalid("验收仅能退回已配置的执行节点")
        if n.action in ("rate", "sign", "return", "checkin", "feedback") and n.source != "applicant":
            invalid("该节点必须由发起人本人办理")
        if n.mode == "quorum" and n.source == "members" and n.quorum > len(set(n.members)):
            invalid("有效人数不足")


async def validate_extensions(db, org, kind, node):
    if node.min_quantity and (kind != "purchase" or node.action != "approve"):
        invalid("数量条件仅适用于采购审批")
    if node.escalation_id and not await db.scalar(eligible(org, "org:admin").where(M.id == node.escalation_id)):
        invalid("超时升级接收人必须是本组织有效管理员")
    if not node.deputy_id:
        return
    if kind in ("project", "report") or node.action != "approve" or node.source == "applicant":
        invalid("仅办公审批节点允许固定代理人")
    if node.deputy_id in node.members or not await db.scalar(
        eligible_for(org, node, kind).where(M.id == node.deputy_id)
    ):
        invalid("代理人须与原审批人分开且具备审批资格")


async def validate_definition(db, org, data):
    nodes = data.nodes
    validate_shape(data.kind, nodes)
    units = {n.unit_id for n in nodes if n.unit_id} | ({data.unit_id} if data.unit_id else set())
    if (
        units
        and set(
            await db.scalars(
                select(Unit.id).where(
                    Unit.id.in_(units), Unit.organization_id == org, Unit.is_active
                )
            )
        )
        != units
    ):
        invalid("部门不可用")
    for n in nodes:
        await validate_extensions(db, org, data.kind, n)
        if n.source in ("manager", "director", "applicant", "department_head"):
            continue
        ids = await candidates(db, org, n, 0, data.kind)
        if len(ids) < (n.quorum or 1):
            invalid(n.name + " 无合格人员或人数不足")


def matches(node, unit, amount, quantity):
    return not (
        (node.unit_id and node.unit_id != unit)
        or (node.min_cents is not None and amount < node.min_cents)
        or (node.max_cents is not None and amount > node.max_cents)
        or (node.min_quantity and quantity < node.min_quantity)
    )


async def resolve(db, org, kind, applicant, unit, amount, nodes, quantity=0):
    if not await db.scalar(eligible(org).where(M.id == applicant)):
        invalid("发起人无效")
    result = []
    for n in nodes:
        if not matches(n, unit, amount, quantity):
            continue
        ids = await candidates(db, org, n, applicant, kind)
        if len(ids) < (n.quorum or 1):
            invalid(n.name + " 未找到足够的合格人员，请联系管理员")
        # 询价、验收、考核等只存一份结果，必须在顺序模式拆成多个节点前检查人数。
        if n.action in ("quote", "order", "receive", "assess") and len(ids) > 1 and n.mode != "any":
            invalid("该节点有多名候选人时须设置任一人领取")
        if n.mode == "sequence":
            for mid in ids:
                result.append(dict(**n.model_dump(), actors=[mid]))
        else:
            result.append(dict(**n.model_dump(), actors=ids))
    validate_deputies(applicant, result)
    validate_participants(kind, applicant, result)
    return result


def validate_deputies(applicant, nodes):
    reviewers = {mid for n in nodes if n["action"] == "approve" for mid in n["actors"]}
    deputies = [n["deputy_id"] for n in nodes if n["deputy_id"]]
    if len(deputies) != len(set(deputies)) or set(deputies) & (reviewers | {applicant}):
        invalid("代理人不能兼任本人或其他审批节点")
    if any(n["deputy_id"] and len(n["actors"]) != 1 for n in nodes):
        invalid("仅单人审批节点允许委托")


def validate_participants(kind, applicant, result):
    if kind == "candidate":
        reviewers = [set(n["actors"]) for n in result if n["action"] == "approve"]
        if reviewers[0] & reviewers[-1]:
            invalid("面试评价与最终录用审批需分人办理")
    if kind == "purchase":
        buyers = {mid for n in result if n["action"] in ("quote", "order") for mid in n["actors"]}
        receivers = {mid for n in result if n["action"] == "receive" for mid in n["actors"]}
        if buyers & receivers:
            invalid("采购经办人与验收人必须分开")
    if kind == "supervision":
        implementers = {mid for n in result if n["action"] == "handover" for mid in n["actors"]}
        reviewers = {mid for n in result if n["action"] == "accept" for mid in n["actors"]}
        if implementers & reviewers or applicant in implementers:
            invalid("督办执行人员不能兼任发起人或验收人")


async def selected_template(db, org, kind, applicant):
    unit = await unit_of(db, org, applicant)
    # 部门配置优先。停用后不能无声降级至原有弱审批。
    t = await db.scalar(
        select(T)
        .where(T.organization_id == org, T.kind == kind, T.unit_id.in_([0, unit]), T.revision > 0)
        .order_by(T.unit_id.desc(), T.revision.desc())
        .limit(1)
    )
    return t, unit


async def chosen(db, org, kind, applicant, amount=0, quantity=0):
    t, unit = await selected_template(db, org, kind, applicant)
    if not t:
        return None
    if t.state != "published":
        raise HTTPException(
            409, "模板已停用，请联系管理员", headers={"X-Office-Conflict": "configuration"}
        )
    nodes = await resolve(
        db, org, kind, applicant, unit, amount, [FlowNode.model_validate(n) for n in t.nodes], quantity
    )
    token = hashlib.sha256(
        json.dumps([t.id, org, applicant, unit, amount, nodes], sort_keys=True).encode()
    ).hexdigest()
    return dict(template_id=t.id, revision=t.revision, nodes=nodes, route_token=token)


async def versions(db, org, kind, unit):
    return list(
        await db.scalars(
            select(T)
            .filter_by(organization_id=org, kind=kind, unit_id=unit)
            .order_by(T.revision.desc())
        )
    )


def draft_token(t):
    if not t or t.revision:
        return None
    return hashlib.sha256(
        json.dumps([t.id, t.author_id, t.nodes, t.reason], sort_keys=True).encode()
    ).hexdigest()


def public(t):
    return dict(
        id=t.id,
        kind=t.kind,
        revision=t.revision,
        unit_id=t.unit_id,
        nodes=t.nodes,
        state=t.state,
        reason=t.reason,
        author_id=t.author_id,
        created_at=t.created_at,
        draft_token=draft_token(t),
    )


async def save(db, ctx, data, state):
    org = ctx.organization_id
    # 组织行在首次发布时也存在，锁住它可防止两个管理员同时创建第一个版本。
    await db.scalar(select(Organization.id).where(Organization.id == org).with_for_update())
    records = await versions(db, org, data.kind, data.unit_id)
    rev = max([r.revision for r in records] + [0])
    if rev != data.expected_revision:
        raise HTTPException(409, "模板已变更，请重新核对版本")
    if state == "disabled" and not rev:
        invalid("没有可停用的模板")
    if state == "published":
        await validate_definition(db, org, data)
    nodes = [n.model_dump() for n in data.nodes] if hasattr(data, "nodes") else []
    draft = next((t for t in records if t.revision == 0), None)
    # 发布版本和草稿分别校验。两位管理员并发编辑未发布草稿时不会互相覆盖。
    if state != "disabled" and data.draft_token != draft_token(draft):
        raise HTTPException(409, "草稿已变更，请先核对管理员的最新修改")
    if draft and state == "draft":
        t = draft
    else:
        if draft and state == "published":
            await db.delete(draft)
        t = T(
            organization_id=org,
            kind=data.kind,
            unit_id=data.unit_id,
            state=state,
            revision=0 if state == "draft" else rev + 1,
        )
        db.add(t)
    t.nodes = nodes
    t.author_id = ctx.membership.id
    t.reason = data.reason
    await db.flush()
    await record_audit(
        db,
        ctx.membership,
        action="flow." + state,
        resource_type="flow_template",
        resource_id=str(t.id),
        details={"revision": t.revision, "kind": t.kind, "unit_id": t.unit_id, "reason": t.reason},
    )
    output = public(t)
    await db.commit()
    return output
