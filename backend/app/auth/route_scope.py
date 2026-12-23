"""受保护路由的显式声明表。只接受精确的方法与路由模板，新增路径不会继承前缀权限。"""

import logging

from fastapi import HTTPException, Request
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool

from app.auth.dependencies import get_current_organization_context

logger = logging.getLogger(__name__)

# PUBLIC 仅限健康检查与独立身份凭证；IDENTITY 用于当前账号与组织切换。
# PERSONAL 保留严格的本人过滤；MEMBER 叠加角色上限；WORKFLOW 需办理关系；
# SHARED 仅允许组织内已有的资源授权，例如公开公告、共享知识、授权系统。

PUBLIC = frozenset("""\
GET /health
GET /ready
POST /api/auth/login
POST /api/auth/token
POST /api/auth/refresh
POST /api/auth/logout
GET /api/auth/oauth/{provider}
POST /api/invitations/accept
""".splitlines())

IDENTITY = frozenset("""\
GET /api/auth/me
GET /api/auth/organizations
POST /api/auth/switch-organization
""".splitlines())

PERSONAL = frozenset("""\
POST /api/client-errors
GET /api/dashboard/layout
PUT /api/dashboard/layout
POST /api/dashboard/layout/reset
POST /api/chat/link-preview
POST /api/chat/attachments
POST /api/chat/sessions
GET /api/chat/sessions
PUT /api/chat/sessions/{session_id}/knowledge-scope
PUT /api/chat/sessions/{session_id}/memory-mode
DELETE /api/chat/sessions/{session_id}
PATCH /api/chat/sessions/{session_id}
POST /api/chat/sessions/{session_id}/messages
POST /api/chat/sessions/{session_id}/runs/{run_id}/stop
POST /api/chat/sessions/{session_id}/runs/{run_id}/approval
GET /api/chat/sessions/{session_id}/messages
GET /api/memory/candidates
GET /api/memory
POST /api/memory
GET /api/memory/{memory_id}
POST /api/memory/{memory_id}/confirm
POST /api/memory/{memory_id}/reject
PUT /api/memory/{memory_id}
DELETE /api/memory/{memory_id}
GET /api/office/messages
GET /api/office/inbox
POST /api/office/business/attendance/clock
GET /api/office/business/attendance/mine
POST /api/reminders
GET /api/reminders
GET /api/reminders/upcoming
PUT /api/reminders/{reminder_id}
POST /api/reminders/{reminder_id}/complete
DELETE /api/reminders/{reminder_id}
POST /api/pipeline/tasks/draft
POST /api/pipeline/tasks
GET /api/pipeline/tasks
GET /api/pipeline/tasks/{task_id}
POST /api/pipeline/tasks/{task_id}/run
GET /api/pipeline/runs/{run_id}
GET /api/pipeline/outputs/{output_id}
GET /api/pipeline/outputs/{output_id}/download
GET /api/dashboard/decisions
POST /api/dashboard/decisions/{decision_id}/workflow
POST /api/dashboard/decisions/{decision_id}/approve
POST /api/dashboard/decisions/{decision_id}/request-changes
POST /api/dashboard/decisions/{decision_id}/reject
""".splitlines())

MEMBER = frozenset("""\
GET /api/organization/structure
GET /api/users
POST /api/users
GET /api/users/{user_id}
PUT /api/users/{user_id}
DELETE /api/users/{user_id}
PUT /api/users/{user_id}/roles
POST /api/users/{user_id}/reset-password
GET /api/knowledge/members
GET /api/audit-events
POST /api/knowledge/operations/jobs/{job_id}/cancel
POST /api/knowledge/operations/jobs/{job_id}/retry
GET /api/knowledge/operations/jobs
GET /api/knowledge/operations/overview
POST /api/work-items
GET /api/work-items
GET /api/work-items/events/{event_id}
GET /api/work-items/{work_item_id}
PATCH /api/work-items/{work_item_id}
PATCH /api/work-items/{work_item_id}/status
DELETE /api/work-items/{work_item_id}
GET /api/work-items/{work_item_id}/events
""".splitlines())

WORKFLOW = frozenset("""\
POST /api/office/requests
PATCH /api/office/requests/{request_id}
GET /api/office/requests/{request_id}
GET /api/office/requests/{request_id}/route
POST /api/office/requests/{request_id}/submit
GET /api/office/requests
POST /api/office/flows/{run_id}/reassign
POST /api/office/requests/{request_id}/reassign
POST /api/office/requests/{request_id}/actions
POST /api/office/requests/{request_id}/decisions
POST /api/office/messages/{message_id}/read
POST /api/office/business/assets
GET /api/office/business/assets
POST /api/office/business/assets/return
GET /api/office/business/repair/assignees
GET /api/office/business/repair/requests
POST /api/office/business/repair/{request_id}/dispatch
POST /api/office/business/repair/{request_id}/complete
POST /api/office/business/repair/{request_id}/rating
POST /api/office/business/budgets
GET /api/office/business/ledger
GET /api/office/business/finance-ledger
POST /api/office/assistant/preview
POST /api/office/assistant/confirm
GET /api/office/vacancies
GET /api/office/courses
POST /api/office/courses
POST /api/office/training-plans
GET /api/office/records/{kind}
POST /api/office/requests/{request_id}/interview
GET /api/office/inventory
GET /api/office/notifications/sent
GET /api/office/notifications/retry
GET /api/office/notifications/templates
POST /api/office/notifications/templates
PATCH /api/office/notifications/templates/{template_id}
POST /api/office/notifications/templates/{template_id}/send
GET /api/office/notifications/messages/{message_id}/receipts
POST /api/office/notifications/messages/{message_id}/escalate
POST /api/office/notifications/retry
POST /api/office/supply/purchases/supplier
GET /api/office/supply/suppliers
POST /api/office/supply/suppliers
GET /api/office/supply/batches/{request_id}/locations
GET /api/office/supply/locations
POST /api/office/supply/locations
GET /api/office/supply/transfers
POST /api/office/supply/transfers
POST /api/office/exports
POST /api/office/exports/{request_id}/download
GET /api/office/stock
GET /api/office/stock/{request_id}/history
POST /api/office/stock
GET /api/office/metrics
GET /api/office/monitor
POST /api/office/requests/{request_id}/delegate
GET /api/office/center
GET /api/office/center/export
GET /api/office/reports
GET /api/office/reports/export
GET /api/office/register
GET /api/office/personnel/positions
POST /api/office/requests/{request_id}/urge
GET /api/office/capabilities
POST /api/office/messages/read-all
GET /api/office/search
GET /api/office/insights
GET /api/projects
POST /api/projects
GET /api/projects/handovers
POST /api/projects/{project_id}/tasks/{item_id}/actions
GET /api/projects/{project_id}
PUT /api/projects/{project_id}
DELETE /api/projects/{project_id}
PUT /api/projects/{project_id}/roster
POST /api/projects/{project_id}/tasks
POST /api/projects/{project_id}/resources
GET /api/projects/{project_id}/resources
GET /api/projects/{project_id}/progress
""".splitlines())

SHARED = frozenset("""\
GET /api/enterprise
GET /api/enterprise/portal
GET /api/enterprise/announcements
POST /api/enterprise/announcements
PATCH /api/enterprise/announcements/{announcement_id}
POST /api/enterprise/announcements/{announcement_id}/publish
POST /api/enterprise/announcements/{announcement_id}/pin
POST /api/enterprise/announcements/{announcement_id}/withdraw
POST /api/enterprise/announcements/{announcement_id}/read
PUT /api/enterprise/portal/todos/{reminder_id}
GET /api/dashboard
GET /api/organization/roles
POST /api/organization/units
PATCH /api/organization/units/{unit_id}
DELETE /api/organization/units/{unit_id}
POST /api/organization/positions
PATCH /api/organization/positions/{position_id}
DELETE /api/organization/positions/{position_id}
PUT /api/organization/placements/{membership_id}
POST /api/organization/placements/batch
PATCH /api/organization/members/{membership_id}
GET /api/invitations
POST /api/invitations
POST /api/invitations/{invitation_id}/revoke
POST /api/invitations/{invitation_id}/regenerate
POST /api/invitations/guest-memberships/{membership_id}/revoke
POST /api/hermes/profiles
GET /api/hermes/profiles/{user_id}
DELETE /api/hermes/profiles/{user_id}
GET /api/hermes/profiles/{user_id}/health
POST /api/knowledge
POST /api/knowledge/upload
GET /api/knowledge
POST /api/knowledge/retrieve
GET /api/knowledge/collections
POST /api/knowledge/collections
PATCH /api/knowledge/collections/{collection_id}
DELETE /api/knowledge/collections/{collection_id}
PUT /api/knowledge/{entry_id}/collection
POST /api/knowledge/search
GET /api/knowledge/fixed-contexts
GET /api/knowledge/fixed-contexts/{context_id}
GET /api/knowledge/{entry_id}
POST /api/knowledge/{entry_id}/ingest
GET /api/knowledge/{entry_id}/content
GET /api/knowledge/{entry_id}/download
GET /api/knowledge/{entry_id}/ingestion
PUT /api/knowledge/{entry_id}
PUT /api/knowledge/{entry_id}/access
GET /api/knowledge/{entry_id}/grants
POST /api/knowledge/{entry_id}/grants
DELETE /api/knowledge/{entry_id}/grants/{grant_id}
DELETE /api/knowledge/{entry_id}
POST /api/knowledge/{entry_id}/restore
DELETE /api/knowledge/{entry_id}/purge
GET /api/knowledge/citations/{turn_id}/{ordinal}
GET /api/experience/domains
POST /api/experience/domains
PATCH /api/experience/domains/{domain_id}
DELETE /api/experience/domains/{domain_id}
GET /api/experience/domains/{domain_id}/methods
POST /api/experience/domains/{domain_id}/methods
PATCH /api/experience/methods/{method_id}
DELETE /api/experience/methods/{method_id}
GET /api/skills
GET /api/skills/shared-with-me
GET /api/skills/discoverable
GET /api/skills/hub
POST /api/skills/generate
POST /api/skills
GET /api/skills/{skill_id}
PUT /api/skills/{skill_id}
GET /api/skills/{skill_id}/versions
POST /api/skills/{skill_id}/review
POST /api/skills/{skill_id}/publish
POST /api/skills/{skill_id}/archive
POST /api/skills/{skill_id}/grants
GET /api/skills/{skill_id}/grants
DELETE /api/skills/{skill_id}/grants/{grant_id}
POST /api/skills/{skill_id}/promote
DELETE /api/skills/{skill_id}
GET /api/office/settings/flows
POST /api/office/settings/flows/draft
POST /api/office/settings/flows/publish
POST /api/office/settings/flows/disable
POST /api/office/settings/flows/preview
GET /api/office/settings/approvals
PUT /api/office/settings/approvals
GET /api/delivery/status
GET /api/access/matrix
PUT /api/access/matrix/{role}
GET /api/systems
GET /api/systems/manage
PUT /api/systems/{code}
POST /api/systems/{code}/open
GET /api/systems/{code}/workspace
PUT /api/systems/{code}/connector
GET /api/systems/{code}/connector
""".splitlines())

PROTECTED = IDENTITY | PERSONAL | MEMBER | WORKFLOW | SHARED


def has_context(node):
    return node.call is get_current_organization_context or any(
        has_context(child) for child in node.dependencies
    )


def declared(route, method):
    key = f"{method} {route.path}"
    return key in PUBLIC or (key in PROTECTED and has_context(route.dependant))


def missing_declarations(application):
    return [
        f"{method} {route.path}"
        for route in application.routes if isinstance(route, APIRoute)
        for method in route.methods if not declared(route, method)
    ]


async def enforce_declaration(request: Request):
    # 在业务函数之前拒绝；仅记录模板与方法，不记录用户数据或凭证。
    route = request.scope.get("route")
    if not isinstance(route, APIRoute) or not declared(route, request.method):
        await run_in_threadpool(
            logger.warning, "access.scope.denied %s %s", request.method, getattr(route, "path", "unknown")
        )
        raise HTTPException(403, "未声明数据范围或缺少组织授权")
    request.state.identity_only = f"{request.method} {route.path}" in IDENTITY
