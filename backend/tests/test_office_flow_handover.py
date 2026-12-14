from test_office_joint_review import start, vote
from test_office_flow_rules import node


async def act(team, r, i, verb="complete", **extra):
    path = f"/requests/{r['id']}"
    d = await team.api(i, path)
    return await team.api(
        i,
        path + "/actions",
        dict(version=d["version"], node_task_id=d["node_task_id"], action=verb, **extra),
    )


def own(action):
    return dict(key=action, action=action, name=action, source="applicant")


async def test_repair_claim_return_and_rate(team):
    r = await start(
        team,
        [
            node(),
            node("fix", team.ids[2:4], action="repair", mode="any"),
            dict(**own("accept"), return_to="fix"),
            own("rate"),
        ],
        dict(kind="repair", fields={"description": "设备损坏"}, reason="修复"),
    )
    await vote(team, r, 1)
    await team.api(
        4, f"/business/repair/{r['id']}/dispatch", {"assignee_id": team.ids[2]}, expect=409
    )
    await act(team, r, 2, "claim")
    await team.api(3, f"/requests/{r['id']}", expect=404)
    await act(team, r, 2, comment="修好")
    await act(team, r, 0, "back", comment="未修好")
    await act(team, r, 3, "claim")
    await act(team, r, 3, comment="更换配件")
    await act(team, r, 0)
    out = await act(team, r, 0, rating=5)
    assert out["workflow"]["status"] == "completed" and out["fields"]["rating"] == 5
    assert out["fields"]["resolution"] == "更换配件"


async def test_inspect_before_asset_release(team):
    asset = await team.api(4, "/business/assets", {"name": "测试设备"})
    r = await start(
        team,
        [
            node(),
            node("issue", [team.ids[4]], action="issue"),
            own("sign"),
            own("return"),
            node("inspect", [team.ids[4]], action="inspect"),
        ],
        dict(kind="asset", fields={"asset_id": asset["id"]}, reason="使用"),
    )
    await vote(team, r, 1)
    await team.api(0, "/business/assets/return", {"request_id": r["id"]}, expect=409)
    await act(team, r, 4)
    await act(team, r, 0)
    await act(team, r, 0)
    assert not (await team.api(0, "/business/assets"))["items"][0]["available"]
    await act(team, r, 4)
    assert (await team.api(0, "/business/assets"))["items"][0]["available"]
