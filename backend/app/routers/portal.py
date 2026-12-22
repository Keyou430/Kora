from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import (
    CurrentOrganizationContext,
    OrganizationContext,
    has_permission,
    require_permission,
)
from app.database import get_db
from app.models import (
    AuditEvent,
    DashboardLayout as DashboardLayoutModel,
    OrganizationMembership,
    PortalAnnouncement,
    PortalAnnouncementRead,
    Reminder,
    Role,
    User,
    WorkItem,
)
from app.schemas.portal import (
    ActivityResponse,
    AnnouncementCreate,
    AnnouncementListResponse,
    AnnouncementPinUpdate,
    AnnouncementResponse,
    AnnouncementUpdate,
    CompanyResponse,
    CurrentUserResponse,
    DashboardDataResponse,
    DashboardGridItem,
    DashboardLayoutResponse,
    DashboardLayouts,
    DashboardLayoutUpdate,
    DashboardWidgetResponse,
    DepartmentResponse,
    EnterpriseInfoResponse,
    EnterprisePortalResponse,
    PersonResponse,
    PositionResponse,
    PortalTodoResponse,
    PortalTodoUpdate,
    QuickLinkResponse,
)
from app.services.audit import record_audit


enterprise_router = APIRouter(prefix="/api/enterprise", tags=["Enterprise"])
dashboard_router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])
DbSession = Annotated[AsyncSession, Depends(get_db)]


async def require_internal_member(
    context: CurrentOrganizationContext,
) -> OrganizationContext:
    if context.member_type == "guest":
        raise HTTPException(status_code=403, detail="Guest access is knowledge-only")
    return context


InternalContext = Annotated[OrganizationContext, Depends(require_internal_member)]
PortalReadContext = Annotated[
    OrganizationContext, Depends(require_permission("portal:read"))
]
PortalManageContext = Annotated[
    OrganizationContext, Depends(require_permission("portal:manage"))
]
WorkItemWriteContext = Annotated[
    OrganizationContext, Depends(require_permission("work_items:write"))
]

PORTAL_QUICK_LINKS = (
    QuickLinkResponse(
        id="knowledge-ai",
        name="知识问答",
        url="/assistant",
        icon="IconBook",
        order=1,
    ),
    QuickLinkResponse(
        id="workspace",
        name="个人工作台",
        url="/portal",
        icon="IconDashboard",
        order=2,
    ),
    QuickLinkResponse(
        id="organization",
        name="组织架构",
        url="/organization",
        icon="IconUserGroup",
        order=3,
    ),
    QuickLinkResponse(
        id="calendar",
        name="日历",
        url="/calendar",
        icon="IconCalendar",
        order=4,
    ),
)

ACTIVITY_LABELS = {
    "organization.unit.create": ("组织架构已更新", "新增了组织单元"),
    "organization.unit.update": ("组织架构已更新", "调整了组织单元"),
    "organization.unit.delete": ("组织架构已更新", "移除了组织单元"),
    "organization.position.create": ("组织架构已更新", "新增了组织职位"),
    "organization.position.update": ("组织架构已更新", "调整了组织职位"),
    "organization.position.delete": ("组织架构已更新", "移除了组织职位"),
    "organization.placement.update": ("组织架构已更新", "调整了成员归属"),
    "organization.placement.batch": ("组织架构已更新", "批量调整了成员归属"),
    "portal.announcement.publish": ("企业公告已发布", "发布了一则企业公告"),
    "portal.announcement.withdraw": ("企业公告已撤下", "撤下了一则企业公告"),
}


def portal_role(role_name: str) -> str:
    return role_name if role_name in {"admin", "manager", "user"} else "user"


async def enterprise_info(
    db: AsyncSession, context: OrganizationContext
) -> EnterpriseInfoResponse:
    now = datetime.now(UTC)
    rows = (
        await db.execute(
            select(User, OrganizationMembership, Role)
            .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
            .join(Role, Role.id == OrganizationMembership.role_id)
            .where(
                OrganizationMembership.organization_id == context.organization_id,
                OrganizationMembership.is_active.is_(True),
                OrganizationMembership.member_type == "internal",
                User.is_active.is_(True),
                or_(
                    OrganizationMembership.expires_at.is_(None),
                    OrganizationMembership.expires_at > now,
                ),
            )
            .order_by(User.id)
        )
    ).all()
    organization = context.membership.organization
    company_name = organization.name
    department_id = f"organization-{context.organization_id}"
    roles = sorted({role.name for _, _, role in rows} | {context.role.name})
    positions = [
        PositionResponse(
            id=f"role-{role_name}",
            title=role_name,
            department_id=department_id,
            level=role_name,
        )
        for role_name in roles
    ]
    people = [
        PersonResponse(
            id=str(user.id),
            name=user.username,
            email=user.email,
            department_id=department_id,
            department=organization.name,
            position_id=f"role-{role.name}",
            position=role.name,
            joined_at=user.created_at,
        )
        for user, _, role in rows
    ]
    current_user = CurrentUserResponse(
        id=str(context.user_id),
        name=context.user.username,
        email=context.user.email,
        department_id=department_id,
        department=organization.name,
        position_id=f"role-{context.role.name}",
        position=context.role.name,
        avatar=None,
        joined_at=context.user.created_at,
        role=portal_role(context.role.name),
    )
    return EnterpriseInfoResponse(
        company=CompanyResponse(
            id=str(organization.id),
            name=company_name,
            short_name=organization.name[:24],
            industry="Enterprise services",
            description=f"{organization.name} 企业工作台",
        ),
        current_user=current_user,
        announcements=[],
        departments=[
            DepartmentResponse(
                id=department_id,
                name=organization.name,
                member_count=len(people),
            )
        ],
        positions=positions,
        people=people,
    )


async def scoped_announcement(
    db: AsyncSession,
    organization_id: int,
    announcement_id: int,
) -> PortalAnnouncement:
    announcement = await db.scalar(
        select(PortalAnnouncement).where(
            PortalAnnouncement.id == announcement_id,
            PortalAnnouncement.organization_id == organization_id,
        )
    )
    if announcement is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    return announcement


async def announcement_responses(
    db: AsyncSession,
    context: OrganizationContext,
    announcements: list[PortalAnnouncement],
) -> list[AnnouncementResponse]:
    if not announcements:
        return []
    author_ids = {announcement.author_user_id for announcement in announcements}
    authors = {
        user.id: user.username
        for user in (await db.scalars(select(User).where(User.id.in_(author_ids)))).all()
    }
    announcement_ids = {announcement.id for announcement in announcements}
    read_ids = set(
        await db.scalars(
            select(PortalAnnouncementRead.announcement_id).where(
                PortalAnnouncementRead.organization_id == context.organization_id,
                PortalAnnouncementRead.user_id == context.user_id,
                PortalAnnouncementRead.announcement_id.in_(announcement_ids),
            )
        )
    )
    return [
        AnnouncementResponse(
            id=str(announcement.id),
            title=announcement.title,
            summary=announcement.summary,
            content=announcement.content,
            author=authors.get(announcement.author_user_id, "企业管理员"),
            priority=announcement.priority,
            status=announcement.status,
            published_at=announcement.published_at,
            is_pinned=announcement.is_pinned,
            is_read=announcement.id in read_ids,
        )
        for announcement in announcements
    ]


def announcement_order():
    return (
        PortalAnnouncement.is_pinned.desc(),
        PortalAnnouncement.published_at.desc(),
        PortalAnnouncement.id.desc(),
    )


async def published_announcements(
    db: AsyncSession,
    context: OrganizationContext,
    *,
    limit: int = 20,
) -> list[AnnouncementResponse]:
    announcements = list(
        (
            await db.scalars(
                select(PortalAnnouncement)
                .where(
                    PortalAnnouncement.organization_id == context.organization_id,
                    PortalAnnouncement.status == "published",
                )
                .order_by(*announcement_order())
                .limit(limit)
            )
        ).all()
    )
    return await announcement_responses(db, context, announcements)


async def portal_todos(
    db: AsyncSession,
    context: OrganizationContext,
) -> list[PortalTodoResponse]:
    reminders = list(
        (
            await db.scalars(
                select(Reminder)
                .where(
                    Reminder.organization_id == context.organization_id,
                    Reminder.user_id == context.user_id,
                    Reminder.status.in_(("active", "completed")),
                )
                .order_by(Reminder.due_date, Reminder.id)
                .limit(20)
            )
        ).all()
    )
    return [
        PortalTodoResponse(
            id=str(reminder.id),
            title=reminder.title,
            due_at=reminder.due_date,
            priority="medium",
            completed=reminder.status == "completed",
            href="/calendar",
        )
        for reminder in reminders
    ]


async def portal_activities(
    db: AsyncSession,
    context: OrganizationContext,
) -> list[ActivityResponse]:
    events = list(
        (
            await db.scalars(
                select(AuditEvent)
                .where(
                    AuditEvent.organization_id == context.organization_id,
                    AuditEvent.action.in_(tuple(ACTIVITY_LABELS)),
                    AuditEvent.outcome == "success",
                )
                .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
                .limit(20)
            )
        ).all()
    )
    return [
        ActivityResponse(
            id=f"audit-{event.id}",
            type="notice",
            title=ACTIVITY_LABELS[event.action][0],
            summary=ACTIVITY_LABELS[event.action][1],
            occurred_at=event.created_at,
        )
        for event in events
    ]


@enterprise_router.get("", response_model=EnterpriseInfoResponse)
async def get_enterprise(
    db: DbSession, context: PortalReadContext
) -> EnterpriseInfoResponse:
    info = await enterprise_info(db, context)
    announcements = await published_announcements(db, context)
    return info.model_copy(update={"announcements": announcements})


@enterprise_router.get("/portal", response_model=EnterprisePortalResponse)
async def get_portal(
    db: DbSession, context: PortalReadContext
) -> EnterprisePortalResponse:
    info = await enterprise_info(db, context)
    return EnterprisePortalResponse(
        **info.model_dump(exclude={"announcements"}),
        announcements=await published_announcements(db, context),
        activities=await portal_activities(db, context),
        todos=await portal_todos(db, context),
        quick_links=list(PORTAL_QUICK_LINKS),
        collaborators=[person for person in info.people if person.id != str(context.user_id)][:8],
    )


@enterprise_router.get(
    "/announcements",
    response_model=AnnouncementListResponse,
)
async def list_announcements(
    db: DbSession,
    context: PortalReadContext,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    include_drafts: bool = False,
) -> AnnouncementListResponse:
    if include_drafts and not has_permission(context.membership, "portal:manage"):
        raise HTTPException(status_code=403, detail="Insufficient permission")
    filters = [PortalAnnouncement.organization_id == context.organization_id]
    if not include_drafts:
        filters.append(PortalAnnouncement.status == "published")
    total = await db.scalar(
        select(func.count(PortalAnnouncement.id)).where(*filters)
    )
    announcements = list(
        (
            await db.scalars(
                select(PortalAnnouncement)
                .where(*filters)
                .order_by(*announcement_order())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
    )
    return AnnouncementListResponse(
        items=await announcement_responses(db, context, announcements),
        total=total or 0,
        page=page,
        page_size=page_size,
    )


@enterprise_router.post(
    "/announcements",
    response_model=AnnouncementResponse,
    status_code=201,
)
async def create_announcement(
    payload: AnnouncementCreate,
    db: DbSession,
    context: PortalManageContext,
) -> AnnouncementResponse:
    announcement = PortalAnnouncement(
        organization_id=context.organization_id,
        author_user_id=context.user_id,
        status="draft",
        is_pinned=False,
        **payload.model_dump(),
    )
    db.add(announcement)
    await db.flush()
    await record_audit(
        db,
        context.membership,
        action="portal.announcement.create",
        resource_type="portal_announcement",
        resource_id=str(announcement.id),
        details={"priority": announcement.priority, "status": announcement.status},
    )
    await db.commit()
    return (await announcement_responses(db, context, [announcement]))[0]


@enterprise_router.patch(
    "/announcements/{announcement_id}",
    response_model=AnnouncementResponse,
)
async def update_announcement(
    announcement_id: int,
    payload: AnnouncementUpdate,
    db: DbSession,
    context: PortalManageContext,
) -> AnnouncementResponse:
    announcement = await scoped_announcement(db, context.organization_id, announcement_id)
    if announcement.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft announcements can be edited")
    changes = payload.model_dump(exclude_unset=True)
    before = {
        field: getattr(announcement, field)
        for field in changes
        if field != "content"
    }
    for field, value in changes.items():
        setattr(announcement, field, value)
    await record_audit(
        db,
        context.membership,
        action="portal.announcement.update",
        resource_type="portal_announcement",
        resource_id=str(announcement.id),
        details={
            "before": before,
            "after": {field: value for field, value in changes.items() if field != "content"},
        },
    )
    await db.commit()
    return (await announcement_responses(db, context, [announcement]))[0]


@enterprise_router.post(
    "/announcements/{announcement_id}/publish",
    response_model=AnnouncementResponse,
)
async def publish_announcement(
    announcement_id: int,
    db: DbSession,
    context: PortalManageContext,
) -> AnnouncementResponse:
    announcement = await scoped_announcement(db, context.organization_id, announcement_id)
    if announcement.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft announcements can be published")
    announcement.status = "published"
    announcement.published_at = datetime.now(UTC)
    await record_audit(
        db,
        context.membership,
        action="portal.announcement.publish",
        resource_type="portal_announcement",
        resource_id=str(announcement.id),
        details={"status": "published"},
    )
    await db.commit()
    return (await announcement_responses(db, context, [announcement]))[0]


@enterprise_router.post(
    "/announcements/{announcement_id}/pin",
    response_model=AnnouncementResponse,
)
async def pin_announcement(
    announcement_id: int,
    payload: AnnouncementPinUpdate,
    db: DbSession,
    context: PortalManageContext,
) -> AnnouncementResponse:
    announcement = await scoped_announcement(db, context.organization_id, announcement_id)
    if announcement.status != "published":
        raise HTTPException(status_code=409, detail="Only published announcements can be pinned")
    announcement.is_pinned = payload.is_pinned
    await record_audit(
        db,
        context.membership,
        action="portal.announcement.pin",
        resource_type="portal_announcement",
        resource_id=str(announcement.id),
        details={"is_pinned": payload.is_pinned},
    )
    await db.commit()
    return (await announcement_responses(db, context, [announcement]))[0]


@enterprise_router.post(
    "/announcements/{announcement_id}/withdraw",
    response_model=AnnouncementResponse,
)
async def withdraw_announcement(
    announcement_id: int,
    db: DbSession,
    context: PortalManageContext,
) -> AnnouncementResponse:
    announcement = await scoped_announcement(db, context.organization_id, announcement_id)
    if announcement.status != "published":
        raise HTTPException(status_code=409, detail="Only published announcements can be withdrawn")
    announcement.status = "withdrawn"
    announcement.is_pinned = False
    await record_audit(
        db,
        context.membership,
        action="portal.announcement.withdraw",
        resource_type="portal_announcement",
        resource_id=str(announcement.id),
        details={"status": "withdrawn"},
    )
    await db.commit()
    return (await announcement_responses(db, context, [announcement]))[0]


@enterprise_router.post(
    "/announcements/{announcement_id}/read",
    status_code=204,
    response_model=None,
)
async def mark_announcement_read(
    announcement_id: int,
    db: DbSession,
    context: PortalReadContext,
) -> None:
    announcement = await scoped_announcement(db, context.organization_id, announcement_id)
    if announcement.status != "published":
        raise HTTPException(status_code=404, detail="Announcement not found")
    existing = await db.get(
        PortalAnnouncementRead,
        (announcement.id, context.user_id),
    )
    if existing is None:
        db.add(PortalAnnouncementRead(
            organization_id=context.organization_id,
            announcement_id=announcement.id,
            user_id=context.user_id,
        ))
        await db.commit()


@enterprise_router.put(
    "/portal/todos/{reminder_id}",
    response_model=PortalTodoResponse,
)
async def update_portal_todo(
    reminder_id: int,
    payload: PortalTodoUpdate,
    db: DbSession,
    context: WorkItemWriteContext,
) -> PortalTodoResponse:
    reminder = await db.scalar(
        select(Reminder).where(
            Reminder.id == reminder_id,
            Reminder.organization_id == context.organization_id,
            Reminder.user_id == context.user_id,
        )
    )
    if reminder is None:
        raise HTTPException(status_code=404, detail="Portal todo not found")
    reminder.status = "completed" if payload.completed else "active"
    await record_audit(
        db,
        context.membership,
        action="portal.todo.update",
        resource_type="reminder",
        resource_id=str(reminder.id),
        details={"completed": payload.completed},
    )
    await db.commit()
    return PortalTodoResponse(
        id=str(reminder.id),
        title=reminder.title,
        due_at=reminder.due_date,
        priority="medium",
        completed=payload.completed,
        href="/calendar",
    )


def dashboard_widgets() -> list[DashboardWidgetResponse]:
    return [
        DashboardWidgetResponse(id="todo", type="todo", title="我的任务", settings={"pageSize": 6}),
        DashboardWidgetResponse(id="pipeline", type="pipeline", title="智能任务", settings={"pageSize": 5}),
        DashboardWidgetResponse(id="calendar", type="calendar", title="日历摘要", settings={"days": 7}),
        DashboardWidgetResponse(id="notification", type="notification", title="企业通知", settings={"pageSize": 5}),
        DashboardWidgetResponse(id="recent-visits", type="recent-visits", title="最近访问", settings={"pageSize": 5}),
        DashboardWidgetResponse(id="quick-actions", type="quick-actions", title="常用功能", settings={"columns": 3}),
    ]


def grid_item(i: str, x: int, y: int, w: int, h: int, *, min_size: bool = False) -> DashboardGridItem:
    return DashboardGridItem(
        i=i,
        x=x,
        y=y,
        w=w,
        h=h,
        min_w=3 if min_size else None,
        min_h=3 if min_size else None,
    )


def default_layouts() -> DashboardLayouts:
    return DashboardLayouts(
        lg=[
            grid_item("todo", 0, 0, 4, 4, min_size=True),
            grid_item("pipeline", 4, 0, 4, 4, min_size=True),
            grid_item("calendar", 8, 0, 4, 4, min_size=True),
            grid_item("notification", 0, 4, 4, 3),
            grid_item("recent-visits", 4, 4, 4, 3),
            grid_item("quick-actions", 8, 4, 4, 3),
        ],
        md=[
            grid_item("todo", 0, 0, 4, 4),
            grid_item("pipeline", 4, 0, 4, 4),
            grid_item("calendar", 0, 4, 4, 4),
            grid_item("notification", 4, 4, 4, 3),
            grid_item("recent-visits", 0, 8, 4, 3),
            grid_item("quick-actions", 4, 8, 4, 3),
        ],
        sm=[
            grid_item("todo", 0, 0, 4, 4),
            grid_item("pipeline", 0, 4, 4, 4),
            grid_item("calendar", 0, 8, 4, 4),
            grid_item("notification", 0, 12, 4, 3),
            grid_item("recent-visits", 0, 15, 4, 3),
            grid_item("quick-actions", 0, 18, 4, 3),
        ],
    )


def layout_response(
    context: OrganizationContext, layout: DashboardLayoutModel
) -> DashboardLayoutResponse:
    return DashboardLayoutResponse(
        id=f"layout-{context.organization_id}-{context.user_id}",
        user_id=str(context.user_id),
        layouts=DashboardLayouts.model_validate(layout.layouts),
        updated_at=layout.updated_at,
        revision=layout.revision,
        widgets=dashboard_widgets(),
    )


async def ensure_dashboard_layout(
    db: AsyncSession, context: OrganizationContext
) -> DashboardLayoutModel:
    layout = await db.scalar(
        select(DashboardLayoutModel).where(
            DashboardLayoutModel.organization_id == context.organization_id,
            DashboardLayoutModel.user_id == context.user_id,
        )
    )
    if layout is None:
        layout = DashboardLayoutModel(
            organization_id=context.organization_id,
            user_id=context.user_id,
            layouts=default_layouts().model_dump(),
            revision=1,
        )
        db.add(layout)
        await db.commit()
        await db.refresh(layout)
    return layout


@dashboard_router.get("", response_model=DashboardDataResponse)
async def get_dashboard(
    db: DbSession, context: InternalContext
) -> DashboardDataResponse:
    work_items = list(
        (
            await db.scalars(
                select(WorkItem)
                .where(
                    WorkItem.organization_id == context.organization_id,
                    WorkItem.assignee_membership_id == context.membership.id,
                )
                .order_by(WorkItem.status, WorkItem.due_at, WorkItem.id)
                .limit(20)
            )
        ).all()
    )
    reminders = list(
        (
            await db.scalars(
                select(Reminder)
                .where(
                    Reminder.organization_id == context.organization_id,
                    Reminder.user_id == context.user_id,
                    Reminder.status == "active",
                )
                .order_by(Reminder.due_date, Reminder.id)
                .limit(10)
            )
        ).all()
    )

    pipeline_reminders = [
        reminder
        for reminder in reminders
        if reminder.type == "recurring" or reminder.recurrence in {"weekly", "monthly"}
    ]

    todos = [
            {
                "id": str(item.id),
                "title": item.title,
                "dueAt": item.due_at,
                "priority": item.priority,
                "completed": item.status == "completed",
            }
            for item in work_items
        ]

    return DashboardDataResponse(
        todos=todos,
        pipelines=[
            {
                "id": f"pipeline-reminder-{reminder.id}",
                "title": reminder.title,
                "summary": reminder.description or "按固定周期执行的智能流水线任务",
                "result": "",
                "source": "每周流水线" if reminder.recurrence == "weekly" else "每月流水线",
                "status": "processing",
                "progress": 0,
                "createdAt": reminder.created_at,
                "executedAt": None,
            }
            for reminder in pipeline_reminders
        ],
        calendar_events=[
            {
                "id": f"reminder-{reminder.id}",
                "title": reminder.title,
                "start": reminder.due_date,
                "end": reminder.due_date,
                "type": "reminder",
                "description": reminder.description or "",
                "color": "#165dff",
                "allDay": False,
            }
            for reminder in reminders
        ],
        recent_visits=[
            {"id": "knowledge", "label": "企业知识库", "path": "/knowledge"},
            {"id": "portal", "label": "企业门户", "path": "/portal"},
        ],
        quick_actions=[
            {"id": "knowledge-ai", "label": "AI 问答", "path": "/assistant"},
            {"id": "knowledge", "label": "企业知识库", "path": "/knowledge"},
            {"id": "calendar", "label": "查看日历", "path": "/calendar"},
        ],
        metrics=[
            {"id": "knowledge", "label": "知识空间", "value": "可用", "progress": 100, "trend": "当前组织"},
        ],
    )


@dashboard_router.get(
    "/layout",
    response_model=DashboardLayoutResponse,
    response_model_exclude_none=True,
)
async def get_dashboard_layout(
    db: DbSession, context: InternalContext
) -> DashboardLayoutResponse:
    return layout_response(context, await ensure_dashboard_layout(db, context))


@dashboard_router.put(
    "/layout",
    response_model=DashboardLayoutResponse,
    response_model_exclude_none=True,
)
async def save_dashboard_layout(
    payload: DashboardLayoutUpdate,
    db: DbSession,
    context: InternalContext,
) -> DashboardLayoutResponse:
    await ensure_dashboard_layout(db, context)
    layout = await db.scalar(
        select(DashboardLayoutModel)
        .where(
            DashboardLayoutModel.organization_id == context.organization_id,
            DashboardLayoutModel.user_id == context.user_id,
        )
        .with_for_update()
    )
    if layout is None:
        raise RuntimeError("Dashboard layout is missing")
    if layout.revision != payload.expected_revision:
        raise HTTPException(status_code=409, detail="Dashboard layout revision conflict")
    layout.layouts = payload.layouts.model_dump()
    layout.revision += 1
    await record_audit(
        db,
        context.membership,
        action="dashboard.layout.update",
        resource_type="dashboard_layout",
        resource_id=str(layout.id),
        details={"revision": layout.revision},
    )
    await db.commit()
    await db.refresh(layout)
    return layout_response(context, layout)


@dashboard_router.post(
    "/layout/reset",
    response_model=DashboardLayoutResponse,
    response_model_exclude_none=True,
)
async def reset_dashboard_layout(
    db: DbSession, context: InternalContext
) -> DashboardLayoutResponse:
    layout = await ensure_dashboard_layout(db, context)
    layout.layouts = default_layouts().model_dump()
    layout.revision += 1
    await record_audit(
        db,
        context.membership,
        action="dashboard.layout.reset",
        resource_type="dashboard_layout",
        resource_id=str(layout.id),
        details={"revision": layout.revision},
    )
    await db.commit()
    await db.refresh(layout)
    return layout_response(context, layout)
