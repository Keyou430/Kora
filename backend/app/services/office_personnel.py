"""员工本人发起，组织管理员登记。业务数据与流程状态在同一事务内更新。"""

from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import or_, select

from app.auth.dependencies import has_permission
from app.models import (
    ApprovalStep, OfficeRequest, Organization, OrganizationMembership as Member,
    OrganizationPlacement as Placement, OrganizationPosition as Position,
    OrganizationStructureState, OrganizationUnit as Unit, Role, User,
)
from app.models.office_business import AssetAssignment, BusinessDetail
from app.models.office_flow import FlowRun, FlowTask
from app.schemas.office_flow import PERSONNEL
from app.services.audit import record_audit


def positions(org):
    return select(Position.id, Position.unit_id, Position.title, Unit.name).join(
        Unit, Unit.id == Position.unit_id
    ).where(Position.organization_id == org, Unit.organization_id == org,
            Position.is_active, Unit.is_active).order_by(Unit.name, Position.title, Position.id)


async def active_employee(db, row):
    member = await db.scalar(
        select(Member).join(User, User.id == Member.user_id).where(
            Member.organization_id == row.organization_id, Member.id == row.applicant_id,
            Member.member_type == "internal", Member.is_active, User.is_active,
            or_(Member.expires_at.is_(None), Member.expires_at > datetime.now(UTC)),
        ).with_for_update()
    )
    if not member:
        raise HTTPException(409, "当前员工身份已失效")
    return member


async def target_position(db, org, position_id):
    target = (await db.execute(positions(org).where(Position.id == position_id))).one_or_none()
    if not target:
        raise HTTPException(422, "目标岗位或部门无效")
    return target


def staff_runs(row):
    # 流程完成才算登记生效。审批通过而尚未登记的申请仍在办理中。
    return select(FlowRun).where(
        FlowRun.organization_id == row.organization_id, FlowRun.applicant_id == row.applicant_id,
        FlowRun.kind.in_(PERSONNEL),
    )


async def prepare_personnel(db, row, detail):
    await active_employee(db, row)
    if await db.scalar(staff_runs(row).filter_by(status="active").limit(1)):
        raise HTTPException(409, "已有未办结的人事变动")
    previous = await db.scalar(
        staff_runs(row).filter_by(status="completed").order_by(FlowRun.id.desc()).limit(1)
    )
    employment = "active"
    if previous:
        history = await db.scalar(select(BusinessDetail).filter_by(
            organization_id=row.organization_id, request_id=previous.resource_id,
        ))
        employment = history.fields["employment"]
    if row.kind == "onboard" and previous and employment != "departed":
        raise HTTPException(409, "已有在职登记，请勿重复入职")
    if row.kind == "regularize" and employment != "probation":
        raise HTTPException(409, "仅试用期员工可申请转正")
    if row.kind != "onboard" and employment == "departed":
        raise HTTPException(409, "请先办理入职登记")
    placement = await db.get(Placement, row.applicant_id)
    before = placement.position_id if placement else None
    fields = {**detail.fields, "previous_position_id": before, "employment": employment}
    if row.kind in {"onboard", "transfer"}:
        target = await target_position(db, row.organization_id, fields["position_id"])
        if row.kind == "transfer" and (before is None or target.id == before):
            raise HTTPException(422, "调岗需有当前岗位且目标岗位必须不同")
        fields["target_position"] = f"{target.name} · {target.title}"
        fields["target_unit_id"] = target.unit_id
    detail.fields = fields


async def verify_departure(db, member):
    org, mid = member.organization_id, member.id
    role = await db.get(Role, member.role_id)
    if role.name in {"admin", "org_admin"}:
        raise HTTPException(409, "请先移交管理权限")
    # 不能因停用成员让下属或在办事务失去责任人。
    blockers = (
        select(Placement.membership_id).filter_by(organization_id=org, manager_membership_id=mid),
        select(AssetAssignment.id).filter_by(organization_id=org, membership_id=mid, returned_at=None),
        select(FlowTask.id).where(FlowTask.organization_id == org, FlowTask.member_id == mid,
                                  FlowTask.state.in_(("pending", "claimed"))),
        select(ApprovalStep.id).where(ApprovalStep.organization_id == org, ApprovalStep.reviewer_id == mid,
                                      ApprovalStep.status.in_(("waiting", "active"))),
        select(OfficeRequest.id).filter_by(organization_id=org, applicant_id=mid, status="processing"),
        select(FlowRun.id).where(FlowRun.organization_id == org, FlowRun.applicant_id == mid,
                                 FlowRun.status == "active", FlowRun.kind != "offboard"),
    )
    for query in blockers:
        if await db.scalar(query.limit(1)):
            raise HTTPException(409, "存在下属、未归还资产或在办事项，请先移交")


async def assign_position(db, row, fields, placement):
    org = row.organization_id
    target = await target_position(db, org, fields["position_id"])
    if target.unit_id != fields["target_unit_id"] or fields["target_position"] != f"{target.name} · {target.title}":
        raise HTTPException(409, "目标岗位已调整，请重新核对")
    if placement is None:
        placement = Placement(organization_id=org, membership_id=row.applicant_id)
        db.add(placement)
    placement.unit_id, placement.position_id = target.unit_id, target.id
    if row.kind == "onboard":
        fields["employment"] = "probation"


async def register_personnel(db, ctx, row, fields):
    if not has_permission(ctx.membership, "org:admin") or row.applicant_id == ctx.membership.id:
        raise HTTPException(403, "需由其他组织管理员登记")
    org = row.organization_id
    await db.scalar(select(Organization.id).where(Organization.id == org).with_for_update())
    state = await db.get(OrganizationStructureState, org, with_for_update=True)
    if not state:
        state = OrganizationStructureState(organization_id=org, revision=1)
        db.add(state)
    member = await active_employee(db, row)
    placement = await db.get(Placement, member.id, with_for_update=True)
    if (placement.position_id if placement else None) != fields["previous_position_id"]:
        raise HTTPException(409, "原岗位已变化，请核对组织任职")
    if row.kind in {"onboard", "transfer"}:
        await assign_position(db, row, fields, placement)
    elif row.kind == "regularize":
        fields["employment"] = "active"
    elif row.kind == "offboard":
        await verify_departure(db, member)
        member.is_active = False
        if placement:
            await db.delete(placement)
        fields["employment"] = "departed"
    state.revision += 1
    fields["registered_at"] = datetime.now(UTC).isoformat()
    await record_audit(
        db, ctx.membership, action="office.personnel.register", resource_type="office_request",
        resource_id=str(row.id), details={"kind": row.kind, "membership_id": member.id,
                                         "position_id": fields.get("position_id")},
    )
