"""跨业务固定流程。调用方先锁定业务记录，所有状态、待办和结算同事务提交。"""

import json
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from fastapi import HTTPException
from sqlalchemy import String, cast, select, update, func, or_
from app.models import (
    OfficeMessage,
    OrganizationMembership,
    OrganizationPlacement,
)
from app.models.office_flow import FlowRun, FlowTask
from app.schemas.office_flow import EXTENDED, INDEPENDENT, FlowNode, PERSONNEL
from app.services.office_flow import candidates, department_heads, eligible_for
from app.services.office_delivery import enqueue
from app.services.office_branches import branch

OFFICE = (
    "leave", "certificate", "attendance", "general", "expense", "asset", "repair", "seal",
    "supervision", *PERSONNEL, *EXTENDED,
)
ACTIVE = ("pending", "claimed")


class _RunScope(NamedTuple):
    template_id: int
    kind: str
    applicant_id: int
    nodes: list[dict]


async def disqualified(db, org, mid):
    """岗位或主管变更后，在管理员处理异常前就收回旧人对待办的读取权。"""
    # 只合并同一申请人、同一模板和完全相同的选路快照。条件分支下位置相同的
    # 节点可能来自不同角色，不能仅凭位置合并。每次查询仍实时校验人员资格。
    t, r = FlowTask, FlowRun
    snapshot = cast(r.nodes, String)
    rows = (
        await db.execute(
            select(
                r.template_id,
                r.kind,
                r.applicant_id,
                t.position,
                t.member_id,
                snapshot.label("snapshot"),
                func.min(t.id).label("id"),
                func.aggregate_strings(cast(t.id, String), ",").label("ids"),
            )
            .join(r, r.id == t.run_id)
            .where(
                t.organization_id == org,
                r.organization_id == org,
                t.member_id == mid,
                t.state.in_(ACTIVE),
            )
            .group_by(r.template_id, r.kind, r.applicant_id, t.position, t.member_id, snapshot)
        )
    ).all()
    # 资格判断只读这些字段。相同快照只在当前请求内解析一次，不缓存人员关系。
    snapshots = {}
    pairs = []
    for row in rows:
        if row.snapshot not in snapshots:
            snapshots[row.snapshot] = json.loads(row.snapshot)
        scope = _RunScope(row.template_id, row.kind, row.applicant_id, snapshots[row.snapshot])
        pairs.append((row, scope))
    invalid = set(await invalid_tasks(db, org, pairs))
    return [int(task_id) for row in rows if row.id in invalid for task_id in row.ids.split(",")]


async def invalid_tasks(db, org, pairs):
    # 待办列表和管理端异常队列共用批量资格检查，同类节点不逐单查询主管或角色。
    denied = []
    groups = {}
    for task, run in pairs:
        spec = run.nodes[task.position]
        groups.setdefault(
            (run.template_id, task.position, spec["key"], tuple(spec.get("members", ()))), []
        ).append((task, run))
    for group in groups.values():
        first, sample = group[0]
        n = node_of(sample, first.position)
        if n.source == "department_head":
            heads = await department_heads(db, org, {r.applicant_id for _, r in group})
            possible = set(heads.values())
            qualified = set(await db.scalars(
                eligible_for(org, n, sample.kind).where(
                    OrganizationMembership.id.in_(possible)
                )
            )) if possible else set()
            for task, run in group:
                target = heads.get(run.applicant_id)
                if target not in qualified or task.member_id != target or (
                    n.action in INDEPENDENT and target == run.applicant_id
                ):
                    denied.append(task.id)
            continue
        if n.source not in ("manager", "director", "applicant"):
            eligible = set(await candidates(db, org, n, 0, sample.kind, strict=False))
            for t, r in group:
                if t.member_id not in eligible or (
                    n.action in INDEPENDENT and t.member_id == r.applicant_id
                ):
                    denied.append(t.id)
            continue
        links = {}
        current = {r.applicant_id for _, r in group}
        depth = {"applicant": 0, "manager": 1, "director": 2}[n.source]
        p = OrganizationPlacement
        for _ in range(depth):
            part = dict(
                (
                    await db.execute(
                        select(p.membership_id, p.manager_membership_id).where(
                            p.organization_id == org, p.membership_id.in_(current)
                        )
                    )
                ).all()
            )
            links.update(part)
            current = {v for v in part.values() if v}
        query = eligible_for(org, n, sample.kind)
        eligible = set(await db.scalars(query.where(query.selected_columns.id.in_(current))))
        for t, r in group:
            target = r.applicant_id
            visited = set()
            for _ in range(depth):
                visited.add(target)
                target = links.get(target)
                if target in visited:
                    target = None
                    break
            if t.member_id != target or target not in eligible:
                denied.append(t.id)
    return denied


def office_ids(org, member=None, handled=False, denied=()):
    stmt = select(FlowRun.resource_id).where(
        FlowRun.organization_id == org, FlowRun.kind.in_(OFFICE)
    )
    if member is not None:
        stmt = stmt.join(FlowTask, FlowTask.run_id == FlowRun.id).where(
            FlowTask.organization_id == org,
            FlowTask.member_id == member,
            FlowTask.id.not_in(denied),
            FlowTask.action != "cc",
            FlowTask.state.in_(
                ("approved", "rejected", "returned")
                if handled
                else (*ACTIVE, "approved", "rejected", "returned")
            ),
        )
    return stmt


async def get_run(db, org, kind, resource_id, resource_version=1, *, lock=False):
    q = select(FlowRun).filter_by(
        organization_id=org, kind=kind, resource_id=resource_id, resource_version=resource_version
    )
    return await db.scalar(
        q.with_for_update().execution_options(populate_existing=True) if lock else q
    )


async def tasks(db, run):
    return list(
        await db.scalars(
            select(FlowTask)
            .filter_by(organization_id=run.organization_id, run_id=run.id)
            .order_by(FlowTask.id)
        )
    )


def node_of(run, position):
    return FlowNode.model_validate({k: v for k, v in run.nodes[position].items() if k not in ("actors", "branches")})


def current_task(items, mid):
    return next((t for t in items if t.member_id == mid and t.state in ACTIVE), None)


def view(run, items, mid, names=None):
    own = current_task(items, mid)
    return {
        "id": run.id,
        "version": run.version,
        "revision": run.revision,
        "status": run.status,
        "cursor": run.cursor,
        "node_task_id": own.id if own else None,
        "nodes": [{k: n[k] for k in ("name", "action", "mode", "return_to")} for n in run.nodes],
        "tasks": [
            {
                "id": t.id,
                "position": t.position,
                "name": t.name,
                "state": t.state,
                "member_id": t.member_id,
                "member_name": names.get(t.member_id) if names else None,
                "cycle": t.cycle,
                "action": t.action,
                "comment": t.comment,
                "mine": t.member_id == mid,
            }
            for t in items
            if t.action != "cc"
        ],
    }


def message_target(run):
    return {"request_id": run.resource_id} if run.kind in OFFICE else {"flow_run_id": run.id}


async def signal(db, run, t):
    key = f"flow/{run.id}/{t.id}/{t.member_id}"
    cc = t.action == "cc"
    db.add(
        OfficeMessage(
            organization_id=run.organization_id,
            recipient_id=t.member_id,
            **message_target(run),
            event_key=("cc/" if cc else "") + key,
            summary=("抄送通知 · " if cc else "待办理 · ") + t.name,
        )
    )
    if not cc:
        enqueue(db, run.organization_id, t.member_id, run.resource_id, key)


async def activate(db, run):
    # 抄送不阻塞下一阶段，也不授予申请详情权限。
    while run.cursor < len(run.nodes):
        n = run.nodes[run.cursor]
        for member in n["actors"]:
            spec = branch(n, member)
            t = FlowTask(
                organization_id=run.organization_id,
                run_id=run.id,
                position=run.cursor,
                cycle=run.cycle,
                action=n["action"],
                member_id=member,
                name=spec["name"],
                due_at=datetime.now(UTC) + timedelta(hours=spec["hours"]),
                state="notified" if n["action"] == "cc" else "pending",
            )
            db.add(t)
            await db.flush()
            await signal(db, run, t)
        if n["action"] != "cc":
            return
        run.cursor += 1
    run.status = "completed"


async def start(db, org, kind, resource_id, applicant, route, resource_version=1):
    run = FlowRun(
        organization_id=org,
        kind=kind,
        resource_id=resource_id,
        resource_version=resource_version,
        applicant_id=applicant,
        template_id=route["template_id"],
        revision=route["revision"],
        nodes=route["nodes"],
    )
    db.add(run)
    await db.flush()
    await activate(db, run)
    return run


async def retire(db, run, t):
    key = f"flow/{run.id}/{t.id}/{t.member_id}"
    await db.execute(
        update(OfficeMessage)
        .where(
            OfficeMessage.organization_id == run.organization_id,
            or_(
                (OfficeMessage.recipient_id == t.member_id)
                & ((OfficeMessage.event_key == key) | OfficeMessage.event_key.like(f"due/{t.id}/%")),
                OfficeMessage.event_key.like(f"escalate/{t.id}/%"),
            ),
        )
        .values(read_at=func.coalesce(OfficeMessage.read_at, func.now()), superseded_at=func.now())
    )


async def apply(db, ctx, run, task_id, verb, comment=""):
    if run.organization_id != ctx.organization_id or run.status != "active":
        raise HTTPException(409, "流程已结束")
    items = await tasks(db, run)
    task = current_task(items, ctx.membership.id)
    if task is None:
        raise HTTPException(403, "当前没有您的待办")
    if task.id != task_id:
        raise HTTPException(409, "节点已变化，请重新核对")
    n = node_of(run, run.cursor)
    valid = await candidates(db, run.organization_id, n, run.applicant_id, run.kind, strict=False)
    if task.member_id not in valid:
        raise HTTPException(403, "当前身份已不具备办理资格")
    peers = [
        t
        for t in items
        if t.cycle == run.cycle and t.position == run.cursor and t.state != "reassigned"
    ]
    others = [t for t in peers if t.state in ACTIVE and t.id != task.id]
    if verb == "claim":
        if n.mode != "any" or n.action == "approve" or task.state != "pending":
            raise HTTPException(409, "节点不可领取")
        for t in others:
            t.state = "skipped"
            await retire(db, run, t)
        task.state = "claimed"
        run.version += 1
        await db.flush()
        return "claimed"
    if n.action == "approve":
        if verb not in ("approve", "reject") and not (verb == "back" and n.return_to and comment.strip()):
            raise HTTPException(422, "审批动作无效")
    else:
        if verb != "complete" and not (
            verb == "back" and n.action == "accept" and n.return_to and comment.strip()
        ):
            raise HTTPException(422, "不允许当前动作")
        if n.mode == "any" and task.state != "claimed":
            raise HTTPException(409, "请先领取任务")
    if verb == "reject" and not comment.strip():
        raise HTTPException(422, "请填写驳回原因")
    run.version += 1
    task.state = {"back": "returned", "reject": "rejected"}.get(verb, "approved")
    task.comment = comment
    task.decided_at = datetime.now(UTC)
    await retire(db, run, task)
    passed = sum(t.state == "approved" for t in peers)
    needed = n.quorum if n.mode == "quorum" else 1 if n.mode == "any" else len(peers)
    # 或签以第一个有效决定为准。指定票数已不可能达到时即时结束。
    if verb != "back" and n.mode != "any" and passed < needed <= passed + len(others):
        await db.flush()
        return "pending"
    for t in others:
        t.state = "skipped"
        await retire(db, run, t)
    if verb == "back":
        run.cursor = next(i for i, node in enumerate(run.nodes) if node["key"] == n.return_to)
        run.cycle += 1
        await activate(db, run)
        return "returned"
    if passed < needed:
        run.status = "rejected"
        return "rejected"
    run.cursor += 1
    await activate(db, run)
    return "approved"
