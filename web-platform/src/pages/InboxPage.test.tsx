import { render, screen } from "@testing-library/react";
import { it, expect, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import type { OfficeService } from "../api/services/officeService";
import { InboxPage } from "./InboxPage";

it("links approvals to decisions without generic completion", async () => {
  const service = {
    inbox: vi
      .fn()
      .mockResolvedValue({
        total: 1,
        items: [
          {
            source_type: "approval",
            source_id: 7,
            title: "李明的申请",
            href: "/office?requestId=37",
            allowed_actions: ["view"],
          },
        ],
      }),
  } as unknown as OfficeService;
  render(<InboxPage service={service} />);
  expect(await screen.findByText("李明的申请")).toHaveAttribute("href", "/office?requestId=37");
  expect(screen.queryByRole("checkbox")).toBeNull();
  expect(screen.queryByText("完成")).toBeNull();
});
