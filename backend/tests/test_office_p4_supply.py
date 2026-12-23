"""P4-5 供应商目录与组织内库存调拨。"""


async def test_supplier_contact_is_admin_only_and_idempotent(team):
    supplier = await team.api(4, "/supply/suppliers", {
        "name": "华东文具", "contact_name": "张经理", "phone": "13800000000",
        "email": "sales@example.com", "address": "上海市"
    }, key="supplier-1", expect=201)
    assert supplier["name"] == "华东文具"
    again = await team.api(4, "/supply/suppliers", {
        "name": "华东文具", "contact_name": "张经理", "phone": "13800000000",
        "email": "sales@example.com", "address": "上海市"
    }, key="supplier-1", expect=201)
    assert again == supplier
    public = (await team.api(0, "/supply/suppliers"))["items"][0]
    assert set(public) == {"id", "name"}
    await team.api(0, "/supply/suppliers", {"name": "越权"}, expect=403)


async def test_transfer_is_internal_scoped_conserves_stock_and_replays_once(team):
    from app.models.office_operations import OfficeStockLocation
    from test_office_p2 import test_purchase_stock_only_after_receipt

    await test_purchase_stock_only_after_receipt(team)
    batch = (await team.api(4, "/stock"))["items"][0]
    supplier = await team.api(4, "/supply/suppliers", {"name": "本地供应商"}, key="batch-supplier", expect=201)
    await team.api(4, "/supply/purchases/supplier", {"request_id": batch["request_id"],
                   "supplier_id": supplier["id"]}, key="link-supplier", expect=200)
    linked = (await team.api(4, "/stock"))["items"][0]
    assert linked["supplier_id"] == supplier["id"]
    assert linked["supplier"] == supplier["name"]
    await team.api(4, "/supply/locations", {"code": "MAIN", "name": "总仓"}, key="loc-main", expect=201)
    await team.api(4, "/supply/locations", {"code": "DEPT", "name": "部门仓"}, key="loc-dept", expect=201)
    locations = (await team.api(4, "/supply/locations"))["items"]
    assert len(locations) == 2
    before = await team.api(4, f"/supply/batches/{batch['request_id']}/locations")
    assert not before["initialized"]
    assert before["unassigned_available"] == batch["available"]
    assert all(item["available"] == 0 for item in before["items"])
    await team.api(1, "/supply/transfers", {"request_id": batch["request_id"],
                   "source_location_id": locations[0]["id"], "target_location_id": locations[1]["id"],
                   "quantity": 1, "reason": "仅改派权限"}, expect=403)
    await team.api(1, f"/supply/batches/{batch['request_id']}/locations", expect=403)
    payload = {"request_id": batch["request_id"], "source_location_id": locations[0]["id"],
               "target_location_id": locations[1]["id"], "quantity": 2, "reason": "部门调拨"}
    moved = await team.api(4, "/supply/transfers", payload, key="transfer-1", expect=201)
    replay = await team.api(4, "/supply/transfers", payload, key="transfer-1", expect=201)
    assert replay == moved
    assert moved["source_balance"] + moved["target_balance"] == batch["available"]
    after = await team.api(4, f"/supply/batches/{batch['request_id']}/locations")
    assert after["initialized"]
    assert not after["needs_return"]
    assert sum(item["available"] for item in after["items"]) == batch["available"]
    await team.api(4, "/stock", {"request_id": batch["request_id"], "action": "issue",
                   "quantity": 7, "reason": "批次领用"}, key="issue-after-transfer", expect=409)
    returned = await team.api(4, "/supply/transfers", dict(payload,
        source_location_id=locations[1]["id"], target_location_id=locations[0]["id"], quantity=2),
        key="transfer-back-1", expect=201)
    assert returned["source_balance"] == 0
    assert returned["target_balance"] == batch["available"]
    restored = await team.api(4, f"/supply/batches/{batch['request_id']}/locations")
    assert not restored["needs_return"]
    assert sum(item["available"] for item in restored["items"]) == batch["available"]
    await team.api(4, "/stock", {"request_id": batch["request_id"], "action": "issue",
                   "quantity": 7, "reason": "批次领用"}, key="issue-after-return")
    assert (await team.api(4, "/stock"))["items"][0]["available"] == 1
    await team.api(4, "/supply/transfers", dict(payload, quantity=999), expect=409)
    await team.api(4, "/supply/transfers", dict(payload, target_location_id=999999), expect=404)
    await team.api(0, "/supply/transfers", payload, expect=403)
    await team.api(4, "/supply/transfers", dict(payload, target_location_id=locations[0]["id"]), expect=422)
    async with team.db() as db:
        foreign = OfficeStockLocation(organization_id=team.other, code="FOREIGN", name="外组织库位")
        db.add(foreign)
        await db.flush()
        foreign_id = foreign.id
        await db.commit()
    await team.api(4, "/supply/transfers", dict(payload, target_location_id=foreign_id), expect=404)
