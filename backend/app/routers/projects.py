"""Project scope API（D7）：visibility + roster CAS + placement-only resource links。"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Header
from app.services import flow_actions, office_flow, project_handover
from app.schemas.office_flow import TaskAction
from sqlalchemy import String, cast, delete, func, select
from app.routers.work_items import stage_work_item, visible_work_item
from app.schemas.work_items import WorkItemCreate, WorkItemResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    CurrentUser,
    OrganizationContext,
    has_permission,
    require_permission,
)
from app.database import get_db
from app.models import OrganizationMembership, Project, ProjectMember, ProjectResourceLink, WorkItem
from app.schemas.projects import (
    ProjectCreate,
    ProjectListResponse,
    ProjectResponse,
    ProjectProgressResponse,
    ProjectUpdate,
    ResourceLinkCreate,
    ResourceLinkListResponse,
    ResourceLinkResponse,
    RosterResponse,
    RosterUpdate,
)
from app.services.project_authorization import (
    project_visible_to,
    roster_managed_by,
    visible_projects_filter_expression,
)

router = APIRouter(prefix="/api/projects", tags=["Projects"])
DbSession = Annotated[AsyncSession, Depends(get_db)]
ProjectReadContext = Annotated[OrganizationContext, Depends(require_permission("projects:read"))]
ProjectWriteContext = Annotated[OrganizationContext, Depends(require_permission("projects:write"))]


async def visible_project(
    db: AsyncSession,
    project_id: int,
    *,
    organization_id: int,
    user_id: int,
    for_update: bool = False,
) -> Project:
    statement = select(Project).where(
        Project.id == project_id,
        Project.organization_id == organization_id,
    )
    if for_update:
        statement = statement.with_for_update()
    project = await db.scalar(statement)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if not await project_visible_to(db, project, organization_id=organization_id, user_id=user_id):
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.get(
    "",
    response_model=ProjectListResponse,
    response_model_exclude_unset=True,
    summary="List visible projects",
)
async def list_projects(
    db: DbSession,
    user: CurrentUser,
    context: ProjectReadContext,
    include_progress: bool = Query(default=False),
) -> ProjectListResponse:
    projects = list(
        (
            await db.scalars(
                select(Project)
                .where(
                    Project.organization_id == context.organization_id,
                    visible_projects_filter_expression(
                        organization_id=context.organization_id, user_id=user.id
                    ),
                )
                .order_by(Project.id)
            )
        ).all()
    )
    progress_by_project: dict[int, dict[str, int]] = {}
    if include_progress and projects:
        project_ids = [project.id for project in projects]
        rows = (
            await db.execute(
                select(
                    ProjectResourceLink.project_id,
                    func.count(WorkItem.id),
                    func.count(WorkItem.id).filter(WorkItem.status == "completed"),
                )
                .join(
                    WorkItem,
                    cast(WorkItem.id, String) == ProjectResourceLink.ref_id,
                )
                .where(
                    ProjectResourceLink.organization_id == context.organization_id,
                    ProjectResourceLink.project_id.in_(project_ids),
                    ProjectResourceLink.resource_type == "work_item",
                    WorkItem.organization_id == context.organization_id,
                )
                .group_by(ProjectResourceLink.project_id)
            )
        ).all()
        progress_by_project = {
            project_id: {"total_tasks": total, "completed_tasks": completed}
            for project_id, total, completed in rows
        }
    items = []
    for project in projects:
        item = ProjectResponse.model_validate(project).model_dump()
        if include_progress:
            item["progress"] = progress_by_project.get(
                project.id, {"total_tasks": 0, "completed_tasks": 0}
            )
        items.append(item)
    return ProjectListResponse(items=items)


@router.post("", response_model=ProjectResponse, status_code=201, summary="Create a project")
async def create_project(
    payload: ProjectCreate,
    db: DbSession,
    user: CurrentUser,
    context: ProjectWriteContext,
) -> Project:
    project = Project(
        organization_id=context.organization_id,
        owner_user_id=user.id,
        name=payload.name,
        description=payload.description,
        visibility=payload.visibility,
        roster_revision=1,
    )
    db.add(project)
    await db.flush()
    db.add(
        ProjectMember(
            organization_id=context.organization_id,
            project_id=project.id,
            user_id=user.id,
            role="admin",
        )
    )
    await db.commit()
    await db.refresh(project)
    return project


@router.get("/handovers", dependencies=[Depends(require_permission("work_items:write"))])
async def handovers(db: DbSession, context: ProjectReadContext):
    return await project_handover.list_handovers(db, context)


@router.post(
    "/{project_id}/tasks/{item_id}/actions",
    dependencies=[Depends(require_permission("work_items:write"))],
)
async def handover_action(
    project_id: int,
    item_id: int,
    data: TaskAction,
    db: DbSession,
    context: ProjectReadContext,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")
    ],
):
    return await project_handover.act(db, context, project_id, item_id, data, key)


@router.get("/{project_id}", response_model=ProjectResponse, summary="Get project detail")
async def get_project(
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    context: ProjectReadContext,
) -> Project:
    return await visible_project(
        db,
        project_id,
        organization_id=context.organization_id,
        user_id=user.id,
    )


@router.put("/{project_id}", response_model=ProjectResponse, summary="Update a project (owner)")
async def update_project(
    payload: ProjectUpdate,
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    context: ProjectWriteContext,
) -> Project:
    project = await visible_project(
        db,
        project_id,
        organization_id=context.organization_id,
        user_id=user.id,
        for_update=True,
    )
    if project.owner_user_id != user.id:
        raise HTTPException(status_code=404, detail="Project not found")
    if payload.name is not None:
        project.name = payload.name
    if payload.description is not None:
        project.description = payload.description
    if payload.visibility is not None:
        project.visibility = payload.visibility
    await db.commit()
    await db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=204, summary="Delete a project (owner)")
async def delete_project(
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    context: ProjectWriteContext,
) -> None:
    project = await visible_project(
        db,
        project_id,
        organization_id=context.organization_id,
        user_id=user.id,
        for_update=True,
    )
    if project.owner_user_id != user.id:
        raise HTTPException(status_code=404, detail="Project not found")
    if await db.scalar(
        project_handover.linked(context.organization_id)
        .where(ProjectResourceLink.project_id == project_id)
        .limit(1)
    ):
        raise HTTPException(409, "项目已有关联交接记录，不能删除")
    await db.execute(delete(ProjectMember).where(ProjectMember.project_id == project_id))
    await db.execute(
        delete(ProjectResourceLink).where(ProjectResourceLink.project_id == project_id)
    )
    await db.delete(project)
    await db.commit()


@router.put(
    "/{project_id}/roster",
    response_model=RosterResponse,
    summary="Update roster with CAS (owner or projects:manage)",
)
async def update_roster(
    payload: RosterUpdate,
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    context: ProjectWriteContext,
) -> RosterResponse:
    project = await visible_project(
        db,
        project_id,
        organization_id=context.organization_id,
        user_id=user.id,
        for_update=True,
    )
    if not roster_managed_by(
        project,
        user.id,
        has_manage=has_permission(context.membership, "projects:manage"),
    ):
        raise HTTPException(status_code=404, detail="Project not found")
    if project.roster_revision != payload.expected_revision:
        raise HTTPException(status_code=409, detail="Project revision conflict")
    for member_id in payload.add:
        membership = await db.scalar(
            select(OrganizationMembership.id).where(
                OrganizationMembership.organization_id == context.organization_id,
                OrganizationMembership.user_id == member_id,
                OrganizationMembership.is_active.is_(True),
            )
        )
        if membership is None:
            raise HTTPException(status_code=404, detail="Roster member not found in organization")
    if payload.remove:
        await db.execute(
            delete(ProjectMember).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id.in_(payload.remove),
            )
        )
    existing_ids = set(
        (
            await db.scalars(
                select(ProjectMember.user_id).where(ProjectMember.project_id == project_id)
            )
        ).all()
    )
    for member_id in payload.add:
        if member_id not in existing_ids:
            db.add(
                ProjectMember(
                    organization_id=context.organization_id,
                    project_id=project_id,
                    user_id=member_id,
                    role="member",
                )
            )
    project.roster_revision += 1
    member_ids = sorted(
        (
            await db.scalars(
                select(ProjectMember.user_id).where(ProjectMember.project_id == project_id)
            )
        ).all()
    )
    await db.commit()
    return RosterResponse(roster_revision=project.roster_revision, member_ids=member_ids)


@router.post(
    "/{project_id}/tasks",
    response_model=WorkItemResponse,
    status_code=201,
    dependencies=[Depends(require_permission("work_items:write"))],
)
async def assign_project_task(
    project_id: int,
    payload: WorkItemCreate,
    db: DbSession,
    user: CurrentUser,
    context: ProjectWriteContext,
) -> WorkItem:
    # 串行化同一项目的成员变更，防止分派失败后留下无主任务或额外可见权限。
    project = await visible_project(
        db, project_id, organization_id=context.organization_id, user_id=user.id, for_update=True
    )
    if not roster_managed_by(
        project, user.id, has_manage=has_permission(context.membership, "projects:manage")
    ):
        raise HTTPException(status_code=404, detail="Project not found")
    route = await office_flow.chosen(db, context.organization_id, "project", context.membership.id)
    if route and payload.assignee_membership_id is not None:
        raise HTTPException(422, "负责人由已发布流程确定")
    actor = (
        next(n["actors"][0] for n in route["nodes"] if n["action"] == "handover") if route else None
    )
    item, member = await stage_work_item(payload, db, context, template_actor=actor)
    if route:
        await flow_actions.start(
            db, context.organization_id, "project", item.id, context.membership.id, route
        )
    elif member.user_id != project.owner_user_id and not await db.scalar(
        select(ProjectMember.user_id).where(
            ProjectMember.project_id == project_id, ProjectMember.user_id == member.user_id
        )
    ):
        db.add(
            ProjectMember(
                organization_id=context.organization_id,
                project_id=project_id,
                user_id=member.user_id,
                role="member",
            )
        )
        project.roster_revision += 1
    db.add(
        ProjectResourceLink(
            organization_id=context.organization_id,
            project_id=project_id,
            resource_type="work_item",
            ref_id=str(item.id),
            ord=0,
        )
    )
    await db.commit()
    await db.refresh(item)
    return item


@router.post(
    "/{project_id}/resources",
    response_model=ResourceLinkResponse,
    status_code=201,
    summary="Link a resource to a project (placement only, owner/manage)",
)
async def link_resource(
    payload: ResourceLinkCreate,
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    context: ProjectWriteContext,
) -> ResourceLinkResponse:
    project = await visible_project(
        db,
        project_id,
        organization_id=context.organization_id,
        user_id=user.id,
        for_update=True,
    )
    if not roster_managed_by(
        project,
        user.id,
        has_manage=has_permission(context.membership, "projects:manage"),
    ):
        raise HTTPException(status_code=404, detail="Project not found")
    if payload.resource_type == "work_item":
        ref = payload.ref_id
        if (
            not has_permission(context.membership, "work_items:read")
            or not ref.isascii()
            or not ref.isdecimal()
            or ref.startswith("0")
            or len(ref) > 10
            or int(ref) > 2147483647
        ):
            raise HTTPException(status_code=404, detail="Work item not found")
        await visible_work_item(db, context, int(ref))
    existing = await db.scalar(
        select(ProjectResourceLink).where(
            ProjectResourceLink.project_id == project_id,
            ProjectResourceLink.resource_type == payload.resource_type,
            ProjectResourceLink.ref_id == payload.ref_id,
        )
    )
    if existing is not None:
        existing.ord = payload.ord
        await db.commit()
        await db.refresh(existing)
        return existing
    if payload.resource_type == "work_item" and (
        await flow_actions.get_run(db, context.organization_id, "project", int(payload.ref_id))
        or (
            await office_flow.selected_template(
                db, context.organization_id, "project", context.membership.id
            )
        )[0]
    ):
        raise HTTPException(409, "启用交接流程后请从项目新建任务")
    link = ProjectResourceLink(
        organization_id=context.organization_id,
        project_id=project_id,
        resource_type=payload.resource_type,
        ref_id=payload.ref_id,
        ord=payload.ord,
    )
    db.add(link)
    await db.commit()
    await db.refresh(link)
    return link


@router.get(
    "/{project_id}/resources",
    response_model=ResourceLinkListResponse,
    summary="List project resource placements",
)
async def list_resources(
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    context: ProjectReadContext,
) -> ResourceLinkListResponse:
    await visible_project(
        db,
        project_id,
        organization_id=context.organization_id,
        user_id=user.id,
    )
    items = list(
        (
            await db.scalars(
                select(ProjectResourceLink)
                .where(
                    ProjectResourceLink.project_id == project_id,
                    ProjectResourceLink.organization_id == context.organization_id,
                )
                .order_by(ProjectResourceLink.ord, ProjectResourceLink.id)
            )
        ).all()
    )
    return ResourceLinkListResponse(items=items)


@router.get(
    "/{project_id}/progress",
    response_model=ProjectProgressResponse,
    summary="Get aggregate progress for linked project work items",
)
async def get_project_progress(
    project_id: int,
    db: DbSession,
    user: CurrentUser,
    context: ProjectReadContext,
) -> ProjectProgressResponse:
    await visible_project(
        db,
        project_id,
        organization_id=context.organization_id,
        user_id=user.id,
    )
    # 以文本形式关联，历史异常引用不会被强制转换成整数。
    work_items = (
        await db.scalars(
            select(WorkItem)
            .join(ProjectResourceLink, ProjectResourceLink.ref_id == cast(WorkItem.id, String))
            .where(
                WorkItem.organization_id == context.organization_id,
                ProjectResourceLink.project_id == project_id,
                ProjectResourceLink.organization_id == context.organization_id,
                ProjectResourceLink.resource_type == "work_item",
            )
        )
    ).all()
    return ProjectProgressResponse(
        project_id=project_id,
        total_tasks=len(work_items),
        completed_tasks=sum(item.status == "completed" for item in work_items),
    )
