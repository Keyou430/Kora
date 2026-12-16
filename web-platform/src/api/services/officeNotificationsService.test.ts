import { describe, expect, it, vi } from "vitest";
import type { ApiClient } from "../client";
import { createOfficeNotificationsService } from "./officeNotificationsService";

describe("office notification client", () => {
  it("keeps template updates idempotent and limits all endpoints to the office API", async () => {
    const request = vi.fn().mockResolvedValue({ id: 3, name: "值班" });
    const service = createOfficeNotificationsService({ request } as unknown as ApiClient);
    await service.updateTemplate(3, { name: "值班", title: "提醒", body: "查看" });
    expect(request).toHaveBeenCalledWith("/office/notifications/templates/3", expect.objectContaining({
      method: "PATCH",
      body: { name: "值班", title: "提醒", body: "查看" },
      headers: { "Idempotency-Key": expect.any(String) },
    }));
  });

  it("reads sent receipts and only queues retries through API calls", async () => {
    const request = vi.fn().mockResolvedValue({ items: [] });
    const service = createOfficeNotificationsService({ request } as unknown as ApiClient);
    await service.sent();
    await service.receipts(12);
    await service.retry([7, 8]);
    expect(request.mock.calls.map(([path]) => path)).toEqual([
      "/office/notifications/sent",
      "/office/notifications/messages/12/receipts",
      "/office/notifications/retry",
    ]);
    expect(request.mock.calls[2][1]).toMatchObject({
      method: "POST",
      body: { job_ids: [7, 8] },
    });
  });
});
