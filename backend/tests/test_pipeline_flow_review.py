from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models import DashboardDecision, PipelineTask
from app.services.pipeline_executor import PipelineExecutionResult, run_pipeline_cycle
from app.services.web_evidence import WebEvidence

pytestmark = pytest.mark.asyncio


def _report_template(team):
    return {
        "kind": "report",
        "unit_id": 0,
        "expected_revision": 0,
        "reason": "验证报告复核流程",
        "nodes": [
            {
                "key": "review",
                "name": "报告复核",
                "action": "approve",
                "source": "members",
                "members": [team.ids[2]],
                "target_id": None,
                "role": None,
                "mode": "all",
                "quorum": None,
                "min_cents": None,
                "max_cents": None,
                "unit_id": None,
                "hours": 24,
                "return_to": None,
            }
        ],
    }


async def _publish_report_flow(team):
    response = await team.api(4, "/settings/flows/publish", _report_template(team))
    return response


async def _generated_decision(
    team,
    client,
    monkeypatch,
    *,
    key="report-flow-run",
    approval_required=True,
    publish_template_after_task=False,
    with_executor=False,
):
    task_response = await client.post(
        "/api/pipeline/tasks",
        headers={**team.headers[1], "Idempotency-Key": f"create-{key}"},
        json={
            "confirmed": True,
            "title": "报告复核测试",
            "prompt": "Summarize the test report",
            "task_type": "general",
            "schedule": None,
            "timezone": "Asia/Shanghai",
            "input_sources": [],
            "output_format": "markdown",
            "approval_required": approval_required,
        },
    )
    assert task_response.status_code == 201, task_response.text
    task_id = task_response.json()["id"]
    if publish_template_after_task:
        await _publish_report_flow(team)
    run_response = await client.post(
        f"/api/pipeline/tasks/{task_id}/run",
        headers={**team.headers[1], "Idempotency-Key": key},
    )
    assert run_response.status_code == 202, run_response.text

    class FakeExecutor:
        async def execute(self, task: PipelineTask) -> PipelineExecutionResult:
            correlation_id = f"pipeline-flow-{key}"
            return PipelineExecutionResult(
                title=task.title,
                markdown="# Report output\n\nReviewable content.",
                sources=[],
                summary="Reviewable summary",
                correlation_id=correlation_id,
                evidence=[
                    WebEvidence(
                        provider="test",
                        url="https://example.com/report",
                        title="Report evidence",
                        published_at=datetime(2026, 12, 14, tzinfo=UTC),
                        searched_at=datetime(2026, 12, 14, tzinfo=UTC),
                        correlation_id=correlation_id,
                    )
                ],
            )

    async def keep_report_in_test_database(self, key, content):
        return None

    monkeypatch.setattr(
        "app.services.pipeline_executor.LocalPrivateObjectStorage.put_bytes",
        keep_report_in_test_database,
    )

    await run_pipeline_cycle(team.db, executor=FakeExecutor(), worker_id=f"test-{key}", limit=1)
    async with team.db() as db:
        decision = await db.scalar(
            select(DashboardDecision).where(DashboardDecision.task_id == task_id)
        )
        return (decision, FakeExecutor()) if with_executor else decision


async def _decision_json(client, headers):
    response = await client.get("/api/dashboard/decisions", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["items"]


async def test_report_flow_binds_decision_to_immutable_output_and_hides_other_users_task(
    team, client, monkeypatch
):
    await _publish_report_flow(team)
    decision = await _generated_decision(team, client, monkeypatch)

    reviewer_items = await _decision_json(client, team.headers[2])
    body = next(item for item in reviewer_items if item["id"] == decision.id)
    assert body["workflow"]["resource_version"] == decision.output_id
    assert body["workflow"]["node_task_id"] is not None
    assert "review_text" not in body["workflow"]
    path = f"/api/dashboard/decisions?decision_id={decision.id}"
    scoped = await client.get(path, headers=team.headers[2])
    assert "Reviewable content." in scoped.json()["items"][0]["workflow"]["review_text"]
    unrelated = await client.get(path, headers=team.headers[4])
    assert unrelated.json()["items"] == []
    assert [task["member_id"] for task in body["workflow"]["tasks"]] == [team.ids[2]]

    owner_items = await _decision_json(client, team.headers[1])
    owner_body = next(item for item in owner_items if item["id"] == decision.id)
    assert owner_body["workflow"]["node_task_id"] is None

    other_member_items = await _decision_json(client, team.headers[4])
    assert all(item["id"] != decision.id for item in other_member_items)


async def test_report_return_is_bound_to_old_output_and_resets_votes(team, client, monkeypatch):
    template = _report_template(team)
    node = template["nodes"][0]
    template["nodes"].append({**node, "key": "final", "name": "最终批准", "members": [team.ids[3]]})
    await team.api(4, "/settings/flows/publish", template)
    decision, executor = await _generated_decision(team, client, monkeypatch, with_executor=True)
    url = f"/api/dashboard/decisions/{decision.id}/workflow"
    for who, action in [(2, "approve"), (3, "reject")]:
        data = (await _decision_json(client, team.headers[who]))[0]
        flow = data["workflow"]
        body = {"node_task_id": flow["node_task_id"], "action": action, "comment": "修订"}
        headers = {**team.headers[who], "Idempotency-Key": f"review-{who}"}
        for _ in range(2):
            res = await client.post(url, json=body, headers=headers)
            assert res.status_code == 200, res.text
    assert res.json()["status"] == "changes_requested"
    await run_pipeline_cycle(team.db, executor=executor, worker_id="regenerate", limit=1)
    current, previous = await _decision_json(client, team.headers[2])
    assert current["output_id"] != previous["output_id"] == decision.output_id
    assert current["workflow"]["cursor"] == 0
    assert previous["workflow"]["status"] == "rejected"
    bad = await client.post(url, json=body, headers={**team.headers[3], "Idempotency-Key": "stale"})
    assert bad.status_code == 409


async def test_report_flow_rejects_client_assignee_and_blocks_legacy_approval(
    team, client, monkeypatch
):
    await _publish_report_flow(team)
    response = await client.post(
        "/api/pipeline/tasks",
        headers={**team.headers[1], "Idempotency-Key": "client-assignee"},
        json={
            "confirmed": True,
            "title": "指定审批人测试",
            "prompt": "Summarize a report",
            "task_type": "general",
            "schedule": None,
            "timezone": "Asia/Shanghai",
            "input_sources": [],
            "output_format": "markdown",
            "approval_required": True,
            "approval_assignee_type": "member",
            "approval_assignee_id": team.users[3],
        },
    )
    assert response.status_code == 422

    decision = await _generated_decision(team, client, monkeypatch, key="legacy-block-run")
    legacy = await client.post(
        f"/api/dashboard/decisions/{decision.id}/approve",
        headers={**team.headers[1], "Idempotency-Key": "legacy-approve"},
    )
    assert legacy.status_code == 409
    assert legacy.json()["error"]["code"] == "http_409"
    legacy_changes = await client.post(
        f"/api/dashboard/decisions/{decision.id}/request-changes",
        headers={**team.headers[1], "Idempotency-Key": "legacy-changes"},
        json={"reason": "绕过固定流程"},
    )
    assert legacy_changes.status_code == 409
    assert legacy_changes.json()["error"]["code"] == "http_409"


async def test_report_flow_approval_keeps_original_decision_side_effects(team, client, monkeypatch):
    await _publish_report_flow(team)
    decision = await _generated_decision(team, client, monkeypatch, key="workflow-approve-run")
    reviewer = team.headers[2]
    listed = next(
        item for item in await _decision_json(client, reviewer) if item["id"] == decision.id
    )
    workflow = listed["workflow"]
    response = await client.post(
        f"/api/dashboard/decisions/{decision.id}/workflow",
        headers={**reviewer, "Idempotency-Key": "workflow-approve"},
        json={"node_task_id": workflow["node_task_id"], "action": "approve", "comment": "核验通过"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    assert response.json()["approval_comment"] == "核验通过"


async def test_report_template_cannot_be_bypassed_by_existing_task_approval_toggle(
    team, client, monkeypatch
):
    decision = await _generated_decision(
        team,
        client,
        monkeypatch,
        key="disabled-task-approval",
        approval_required=False,
        publish_template_after_task=True,
    )
    assert decision is not None
    reviewer_items = await _decision_json(client, team.headers[2])
    body = next(item for item in reviewer_items if item["id"] == decision.id)
    assert body["workflow"]["resource_version"] == decision.output_id
