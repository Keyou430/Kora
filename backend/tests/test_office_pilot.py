async def test_pilot_end_to_end(team, client):
    login = await client.post(
        "/api/auth/login", json={"username": "employee", "password": team.password}
    )
    assert login.status_code == 200
    team.headers[0] = {"Authorization": "Bearer " + login.json()["access_token"]}
    request = await team.submit()
    path = f"/requests/{request['id']}"
    inbox = await team.api(1, "/inbox")
    assert inbox["total"] == inbox["counts"]["approval"] == 1
    assert inbox["items"][0]["href"] == f"/office?requestId={request['id']}"
    await team.api(
        1,
        path + "/decisions",
        dict(action="approve", step_id=request["current_step_id"], version=2, comment="同意"),
    )
    assert (await team.api(1, "/inbox"))["total"] == 0
    assert (await team.api(0, path))["status"] == "approved"
    assert (await team.api(0, "/messages"))["unread"] == 1

    switch = await client.post(
        "/api/auth/switch-organization",
        headers=team.headers[0],
        json={"organization_id": team.other},
    )
    assert switch.status_code == 200
    team.headers[0] = {"Authorization": "Bearer " + switch.json()["access_token"]}
    await team.api(0, path, expect=404)
    assert (await team.api(0, "/messages"))["unread"] == 0
    assert (await team.api(0, "/inbox"))["total"] == 0
    await team.api(4, path, expect=404)
    assert (await team.api(4, "/requests?scope=exceptions"))["items"] == []
