from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext, has_permission
from app.models import (
    ApprovalStep,
    LeaveDetail,
    OfficeRequest,
    OrganizationPlacement,
    OrganizationMembership,
    User,
)
from app.schemas.office import RequestView, BusinessInput
from app.schemas.office_flow import EXTENDED, PERSONNEL
from app.services.office_personnel import prepare_personnel
from app.services import office_recruit, office_learning
from pydantic import ValidationError
from app.services.office_settings import approval_levels
from app.services.office_flow import chosen, eligible
from app.services import office_branches
from app.auth.office_fields import downloadable, mask_history, visible_fields
from app.services import flow_actions as flow
from app.models.office_flow import FlowRun, FlowTask
from app.services.office_commands import begin, finish, notify
from app.models.office_business import BusinessDetail, OfficeBudget, OfficeAsset, AssetAssignment


OFFICE_REVIEW = "office:review"

def reviewers(org):
    return eligible(org, OFFICE_REVIEW)


async def resolve_chain(db: AsyncSession, ctx: OrganizationContext, levels: int) -> list[int]:
    if levels not in (1, 2):
        raise HTTPException(409, "审批层级无效", headers={"X-Office-Conflict": "configuration"})
    ids = [ctx.membership.id]
    for _ in range(levels):
        manager = await db.scalar(
            select(OrganizationPlacement.manager_membership_id).filter_by(
                organization_id=ctx.organization_id, membership_id=ids[-1]
            )
        )
        if (
            not manager
            or manager in ids
            or not await db.scalar(
                reviewers(ctx.organization_id).where(OrganizationMembership.id == manager)
            )
        ):
            raise HTTPException(
                409,
                "主管缺失、无效或存在循环，请联系组织管理员",
                headers={"X-Office-Conflict": "configuration"},
            )
        ids.append(manager)
    return ids[1:]


def allowed(ctx, row, steps, tasks=None):
    actor = ctx.membership.id
    if actor == row.applicant_id:
        return {"draft": ["edit", "submit"], "rejected": ["resubmit"]}.get(row.status, ["view"])
    if tasks is not None:
        mine = flow.current_task(tasks, actor)
        if mine and mine.action == "approve" and has_permission(ctx.membership, OFFICE_REVIEW):
            return ["approve", "reject"]
        if mine or any(t.member_id == actor and t.decided_at for t in tasks):
            return ["view"]
        return []
    if has_permission(ctx.membership, OFFICE_REVIEW):
        if any(s.reviewer_id == actor and s.status == "active" for s in steps):
            return ["approve", "reject"]
        if any(s.reviewer_id == actor and s.decided_at for s in steps):
            return ["view"]
    return []


async def load_row(db, ctx, request_id, *, lock=False):
    stmt = select(OfficeRequest).filter_by(organization_id=ctx.organization_id, id=request_id)
    row = await db.scalar(stmt.with_for_update() if lock else stmt)
    if not row:
        raise HTTPException(404, "找不到申请")
    return row


async def load(db, ctx, request_id, *, lock=False):
    row = await load_row(db, ctx, request_id, lock=lock)
    steps = list(
        await db.scalars(
            select(ApprovalStep)
            .filter_by(organization_id=ctx.organization_id, request_id=row.id)
            .order_by(ApprovalStep.step_order)
        )
    )
    return row, steps


def check_version(row, version):
    if row.version != version:
        raise HTTPException(409, "申请状态已变更，请刷新后再办理")


async def _details_by_request(db, org, model, ids):
    if not ids:
        return {}
    rows = await db.scalars(
        select(model).where(model.organization_id == org, model.request_id.in_(ids))
    )
    return {row.request_id: row for row in rows}


async def views(db, ctx, rows):
    if not rows:
        return []
    org = ctx.organization_id
    # 草稿还没有流程和审批步骤。列表可混合多类申请，按实际类型分别批量取明细。
    submitted = [r.id for r in rows if r.status != "draft"]
    leaves = [r.id for r in rows if r.kind == "leave"]
    business_ids = [r.id for r in rows if r.kind != "leave"]
    grouped = {r.id: [] for r in rows}
    if submitted:
        for step in await db.scalars(
            select(ApprovalStep)
            .where(ApprovalStep.organization_id == org, ApprovalStep.request_id.in_(submitted))
            .order_by(ApprovalStep.step_order)
        ):
            grouped[step.request_id].append(step)
    details = await _details_by_request(db, org, LeaveDetail, leaves)
    business_details = await _details_by_request(db, org, BusinessDetail, business_ids)
    grants = await downloadable(db, ctx, rows)
    offers = {r.id for r in rows if r.kind == "candidate" and r.status == "approved"
              and r.applicant_id == ctx.membership.id}
    if offers:
        offers -= await office_recruit.used_offers(db, org, ctx.membership.id, offers)
    people = {r.applicant_id for r in rows} | {
        s.reviewer_id for steps in grouped.values() for s in steps
    }
    runs = (
        {
            run.resource_id: run
            for run in await db.scalars(
                select(FlowRun).where(
                    FlowRun.organization_id == org,
                    FlowRun.kind.in_(flow.OFFICE),
                    FlowRun.resource_id.in_(submitted),
                )
            )
        }
        if submitted
        else {}
    )
    by_run = {run.id: [] for run in runs.values()}
    if by_run:
        for task in await db.scalars(
            select(FlowTask)
            .where(FlowTask.organization_id == org, FlowTask.run_id.in_(by_run))
            .order_by(FlowTask.id)
        ):
            by_run[task.run_id].append(task)
            people.add(task.member_id)
    names = dict(
        (
            await db.execute(
                select(OrganizationMembership.id, func.coalesce(User.display_name, User.username))
                .join(User, User.id == OrganizationMembership.user_id)
                .where(
                    OrganizationMembership.organization_id == org,
                    OrganizationMembership.id.in_(people),
                )
            )
        ).all()
    )
    result = []
    denied = await flow.invalid_tasks(
        db,
        org,
        [
            (t, r)
            for r in runs.values()
            for t in by_run[r.id]
            if t.member_id == ctx.membership.id and t.state in flow.ACTIVE
        ],
    )
    for row in rows:
        steps = grouped[row.id]
        run = runs.get(row.id)
        tasks = by_run[run.id] if run else None
        if tasks and denied:
            tasks = [t for t in tasks if t.id not in denied]
        summary = flow.view(run, tasks, ctx.membership.id, names) if run else None
        private = row.applicant_id == ctx.membership.id or bool(tasks and flow.current_task(tasks, ctx.membership.id))
        mask_history(row.kind, summary, private)
        actions = allowed(ctx, row, steps, tasks)
        if office_branches.can_return(run, actions):
            actions.append("back")
        if (row.kind == "supervision" and row.applicant_id == ctx.membership.id
                and run and run.status == "active" and run.nodes[run.cursor]["action"] == "handover"):
            actions.append("urge")
        if row.kind == "data_export" and row.applicant_id == ctx.membership.id:
            actions = ["download"] if row.id in grants else ["view"]
        if row.id in offers:
            actions.append("onboard")
        if not actions:
            raise HTTPException(404, "找不到申请")
        detail = details.get(row.id)
        business = business_details.get(row.id)
        # 当前步骤由唯一 active 行推导，不维护第二份可能过期的处理人指针。
        result.append(
            RequestView.model_validate(
                {
                    **{c.name: getattr(row, c.name) for c in row.__table__.columns},
                    "applicant_name": names[row.applicant_id],
                    "allowed_actions": actions,
                    "workflow": summary,
                    "node_task_id": summary["node_task_id"] if summary else None,
                    "start_date": detail.start_date if detail else None,
                    "end_date": detail.end_date if detail else None,
                    "leave_type": detail.leave_type if detail else None,
                    "reason": detail.reason if detail else (business.reason if business else ""),
                    "fields": visible_fields(
                        row.kind, business.fields if business else {},
                        private,
                    ),
                    "steps": [
                        {
                            **{c.name: getattr(s, c.name) for c in s.__table__.columns},
                            "reviewer_name": names[s.reviewer_id],
                        }
                        for s in steps
                    ],
                    "current_step_id": next((s.id for s in steps if s.status == "active"), None),
                }
            ).model_dump(mode="json")
        )
    return result


async def complete(db, ctx, row, cmd):
    await db.flush()
    return await finish(db, ctx, cmd, (await views(db, ctx, [row]))[0])


async def draft(db, ctx, data, key, request_id=None):
    cmd = await begin(db, ctx, "edit" if request_id else "create", request_id, data, key)
    if cmd.result:
        return cmd.result
    org = ctx.organization_id
    if request_id is not None:
        row = await load_row(db, ctx, request_id, lock=True)
        if row.applicant_id != ctx.membership.id:
            raise HTTPException(404, "找不到申请")
        check_version(row, data.version)
        if row.status != "draft":
            raise HTTPException(409, "仅草稿可编辑")
        detail = await db.scalar(
            select(LeaveDetail).filter_by(organization_id=org, request_id=row.id)
        )
        business = await db.scalar(
            select(BusinessDetail).filter_by(organization_id=org, request_id=row.id)
        )
        if business:
            try:
                validated = BusinessInput.model_validate(
                    {
                        "kind": row.kind,
                        "reason": business.reason,
                        "fields": business.fields,
                        **data.model_dump(exclude={"version"}, exclude_none=True),
                    }
                )
            except ValidationError:
                raise HTTPException(422, "请核对申请字段与模板") from None
            business.reason, business.fields = validated.reason, validated.fields
        elif detail:
            if hasattr(data, "fields"):
                raise HTTPException(422, "请假模板不接受其他业务字段")
            for field, value in data.model_dump(exclude={"version"}, exclude_none=True).items():
                setattr(detail, field, value)
            if detail.end_date < detail.start_date:
                raise HTTPException(422, "结束日期不能早于开始日期")
        row.version += 1
    else:
        if data.previous_id is not None:
            old = await load_row(db, ctx, data.previous_id)
            if (
                old.applicant_id != ctx.membership.id
                or old.status != "rejected"
                or old.kind != data.kind
            ):
                raise HTTPException(404, "找不到可重提申请")
        row = await create_row(db, ctx, data)
    return await complete(db, ctx, row, cmd)


async def create_row(db, ctx, data):
    org = ctx.organization_id
    row = OfficeRequest(
        organization_id=org,
        applicant_id=ctx.membership.id,
        number="HX" + datetime.now(UTC).strftime("%Y%m%d") + "-" + uuid4().hex[:12],
        previous_id=data.previous_id,
    )
    db.add(row)
    await db.flush()
    if getattr(data, "kind", "leave") == "leave":
        db.add(
            LeaveDetail(
                organization_id=org,
                request_id=row.id,
                **data.model_dump(exclude={"kind", "previous_id"}),
            )
        )
    else:
        db.add(
            BusinessDetail(
                organization_id=org, request_id=row.id, reason=data.reason, fields=data.fields
            )
        )
        row.kind = data.kind
    await db.flush()
    return row


async def route_for(db, row, business=None):
    if row.kind in ("expense", "purchase") and business is None:
        business = await db.scalar(
            select(BusinessDetail).filter_by(organization_id=row.organization_id, request_id=row.id)
        )
    route = await chosen(
        db,
        row.organization_id,
        row.kind,
        row.applicant_id,
        business.fields.get("amount_cents", 0) if business else 0,
        business.fields.get("quantity", 0) if business else 0,
    )
    # 新业务依赖必经的登记或反馈节点，禁止静默回退为旧主管审批。
    if row.kind in {*PERSONNEL, *EXTENDED, "supervision"} and not route:
        raise HTTPException(409, "请管理员先发布对应的固定流程模板",
                            headers={"X-Office-Conflict": "configuration"})
    return route


async def submit(db, ctx, request_id, data, key):
    cmd = await begin(db, ctx, "submit", request_id, data, key)
    if cmd.result:
        return cmd.result
    row = await load_row(db, ctx, request_id, lock=True)
    if row.applicant_id != ctx.membership.id:
        raise HTTPException(404, "找不到申请")
    check_version(row, data.version)
    if row.status != "draft":
        raise HTTPException(409, "请勿重复提交")
    # 提交时按锁定单据的类型读一次明细，选路和资源预占使用同一份数据。
    model = LeaveDetail if row.kind == "leave" else BusinessDetail
    detail = await db.scalar(
        select(model).filter_by(organization_id=ctx.organization_id, request_id=row.id)
    )
    if not detail or not detail.reason:
        raise HTTPException(422, "请填写申请事由")
    business = detail if isinstance(detail, BusinessDetail) else None
    route = await route_for(db, row, business)
    if data.route_token != (route["route_token"] if route else None):
        raise HTTPException(
            409, "流程已变更，请重新预览后提交", headers={"X-Office-Conflict": "configuration"}
        )
    if row.kind in PERSONNEL:
        await prepare_personnel(db, row, business)
    if row.kind in ("vacancy", "candidate", "onboard"):
        await office_recruit.prepare(db, row, business)
    if row.kind == "training" and business.fields.get("plan_id"):
        await office_learning.enroll(db, row, business)
    if row.kind in ("supervision", "training", "care"):
        from datetime import timedelta
        day = business.fields.get("deadline") or business.fields["date"]
        if day < (datetime.now(UTC) + timedelta(hours=8)).date().isoformat():
            raise HTTPException(422, "活动或截止日期不能早于今天")
    chain = (
        [n["actors"][0] for n in route["nodes"] if n["action"] == "approve"]
        if route
        else await resolve_chain(db, ctx, await approval_levels(db, ctx.organization_id))
    )
    if row.kind == "expense" and business:
        fields = business.fields
        amount = fields.get("amount_cents")
        category = fields.get("category")
        if (
            not isinstance(amount, int)
            or isinstance(amount, bool)
            or amount <= 0
            or amount > 2_147_483_647
        ):
            raise HTTPException(422, "费用金额须为 1 至 2147483647 分的整数")
        budget = await db.scalar(
            select(OfficeBudget)
            .where(
                OfficeBudget.organization_id == ctx.organization_id,
                OfficeBudget.category == category,
            )
            .with_for_update()
        )
        if (
            budget is None
            or budget.budget_cents - budget.reserved_cents - budget.spent_cents < amount
        ):
            raise HTTPException(409, "预算不足")
        budget.reserved_cents += amount
    if row.kind == "asset" and business:
        asset_id = business.fields.get("asset_id")
        asset = await db.scalar(
            select(OfficeAsset)
            .where(OfficeAsset.organization_id == ctx.organization_id, OfficeAsset.id == asset_id)
            .with_for_update()
        )
        if asset is None:
            raise HTTPException(422, "资产不存在")
        occupied = await db.scalar(
            select(AssetAssignment.id).where(
                AssetAssignment.organization_id == ctx.organization_id,
                AssetAssignment.asset_id == asset_id,
                AssetAssignment.returned_at.is_(None),
            )
        )
        if occupied:
            raise HTTPException(409, "资产已被占用")
    row.unit_id = await db.scalar(
        select(OrganizationPlacement.unit_id).filter_by(
            organization_id=ctx.organization_id, membership_id=ctx.membership.id
        )
    )
    row.status = "processing"
    row.submitted_at = datetime.now(UTC)
    row.version += 1
    for i, member in enumerate(chain):
        db.add(
            ApprovalStep(
                organization_id=ctx.organization_id,
                request_id=row.id,
                step_order=i + 1,
                reviewer_id=member,
                status="waiting" if i else "active",
                activated_at=None if i else row.submitted_at,
            )
        )
    if row.kind == "asset" and business:
        db.add(
            AssetAssignment(
                organization_id=ctx.organization_id,
                asset_id=business.fields["asset_id"],
                request_id=row.id,
                membership_id=row.applicant_id,
            )
        )
    if route:
        await flow.start(db, ctx.organization_id, row.kind, row.id, row.applicant_id, route)
    else:
        notify(db, row, chain[0], "新申请待审批")
    return await complete(db, ctx, row, cmd)
