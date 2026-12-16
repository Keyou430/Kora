import { describe, expect, it, vi } from "vitest";
import type { ApiClient } from "../client";
import { createSystemsAccessService } from "./systemsAccessService";

describe("systems access service", () => {
  it("uses the systems, workspace, and access endpoint contracts", async () => {
    const request = vi.fn(async () => ({}));
    const service = createSystemsAccessService({ request } as unknown as ApiClient);

    await service.listSystems();
    await service.manageSystems();
    await service.openSystem("sales/team");
    await service.getSystemWorkspace("sales/team");
    await service.updateSystem("sales/team", false);
    await service.getConnector("sales/team");
    await service.syncConnector("sales/team", { version: 2 });
    await service.getAccessMatrix();
    await service.updateRole("organization admin", {
      permissions: ["projects:read"],
      scope: "DEPARTMENT",
      revision: 12,
    });

    expect(request.mock.calls).toEqual([
      ["/systems"],
      ["/systems/manage"],
      ["/systems/sales%2Fteam/open", { method: "POST" }],
      ["/systems/sales%2Fteam/workspace"],
      ["/systems/sales%2Fteam", { method: "PUT", body: { enabled: false } }],
      ["/systems/sales%2Fteam/connector"],
      ["/systems/sales%2Fteam/connector", { method: "PUT", body: { version: 2 } }],
      ["/access/matrix"],
      [
        "/access/matrix/organization%20admin",
        {
          method: "PUT",
          body: {
            permissions: ["projects:read"],
            scope: "DEPARTMENT",
            revision: 12,
          },
        },
      ],
    ]);
  });
});
