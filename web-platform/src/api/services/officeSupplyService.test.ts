import { expect, it, vi } from "vitest";
import type { ApiClient } from "../client";
import { createOfficeSupplyService } from "./officeSupplyService";

it("uses the stock batch endpoints and preserves the request key across a lost response", async () => {
  const request = vi.fn().mockResolvedValue({ items: [] });
  const service = createOfficeSupplyService({ request } as unknown as ApiClient);
  await service.suppliers();
  await service.locations();
  await service.batchLocations(13);
  await service.transfers();
  expect(request.mock.calls.map(([path]) => path)).toEqual([
    "/office/supply/suppliers", "/office/supply/locations",
    "/office/supply/batches/13/locations", "/office/supply/transfers",
  ]);
  const body = { request_id: 13, source_location_id: 4, target_location_id: 7, quantity: 3, reason: "领用" };
  request.mockClear().mockRejectedValueOnce(new Error("连接中断"));
  await expect(service.transfer(body)).rejects.toThrow("连接中断");
  await service.transfer(body);
  await service.transfer(body);
  const keys = request.mock.calls.map(([, opts]) => opts.headers["Idempotency-Key"]);
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
  expect(keys[2]).not.toBe(keys[0]);
  await service.addSupplier({ name: "测试供应商" });
  await service.addLocation({ code: "A", name: "中心仓" });
  await service.linkPurchaseSupplier(13, 19);
  expect(request).toHaveBeenLastCalledWith("/office/supply/purchases/supplier",
    expect.objectContaining({ method: "POST", body: { request_id: 13, supplier_id: 19 } }));
});
