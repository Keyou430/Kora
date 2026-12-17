import pytest
from app.models import OrganizationPlacement
from app.config import get_settings
from office_support import FORM


async def test_leave_dates_and_scope(team):
    api = team.api
    await api(0, "/requests", {**FORM, "end_date": "2026-12-13"}, expect=422)
    await api(5, "/requests", FORM, expect=403)
    row = await api(0, "/requests", FORM, expect=201, key="create")
    assert row == await api(0, "/requests", FORM, expect=201, key="create")
    await api(0, "/requests", {**FORM, "reason": "另一个请求"}, expect=409, key="create")
    path = f"/requests/{row['id']}"
    await api(1, path, expect=404)
    assert (await api(0, path, {"version": 1, "reason": "更新"}, "PATCH"))["version"] == 2
    result = await api(0, path + "/submit", {"version": 2}, key="submit")
    assert result["status"] == "processing" and result["current_step_id"]
    assert result == await api(0, path + "/submit", {"version": 2}, key="submit")
    assert (await api(1, path))["reason"] == "更新"
    assert len((await api(0, "/requests"))["items"]) == 1
    await api(0, path + "/submit", {"version": 2}, expect=409)


async def test_mixed_drafts_and_submissions_keep_their_own_details(team):
    leave = await team.api(0, "/requests", FORM, expect=201)
    general = await team.api(
        0,
        "/requests",
        dict(kind="general", reason="会务支持", fields={"category": "会议"}),
        expect=201,
    )
    await team.api(0, f"/requests/{general['id']}/submit", {"version": 1})
    items = (await team.api(0, "/requests"))["items"]
    by_id = {item["id"]: item for item in items}
    assert by_id[leave["id"]]["reason"] == FORM["reason"]
    assert by_id[leave["id"]]["steps"] == []
    assert by_id[general["id"]]["reason"] == "会务支持"
    assert by_id[general["id"]]["current_step_id"] is not None


@pytest.mark.parametrize("bad", ["missing", "self", "cycle", "foreign", "second"])
async def test_approval_chain_invalid(team, monkeypatch, bad):
    monkeypatch.setitem(get_settings().__dict__, "office_approval_levels", {team.org: 2})
    async with team.db() as db:
        first = await db.get(OrganizationPlacement, team.ids[0])
        second = await db.get(OrganizationPlacement, team.ids[1])
        if bad in ("missing", "self", "foreign"):
            first.manager_membership_id = {
                "missing": None,
                "self": team.ids[0],
                "foreign": team.ids[-1] + 1,
            }[bad]
        else:
            second.manager_membership_id = team.ids[0] if bad == "cycle" else None
        await db.commit()
    row = await team.api(0, "/requests", FORM, expect=201)
    path = f"/requests/{row['id']}"
    await team.api(0, path + "/submit", {"version": 1}, expect=409)
    assert (await team.api(0, path)) == row and row["steps"] == []
