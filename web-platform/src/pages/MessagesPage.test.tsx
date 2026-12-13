import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { it, expect, vi } from "vitest";
import type { OfficeService } from "../api/services/officeService";
import { MessagesPage } from "./MessagesPage";

it("marks messages read without making any decision", async () => {
  const service = {
    messages: vi
      .fn()
      .mockResolvedValue({
        items: [{ id: 1, summary: "收到申请", request_id: 2 }],
        unread: 1,
        total: 1,
      }),
    read: vi.fn(),
    decide: vi.fn(),
  } as unknown as OfficeService;
  render(<MessagesPage service={service} />);
  fireEvent.click(await screen.findByText("标为已读"));
  await waitFor(() => expect(service.read).toHaveBeenCalledTimes(1));
  expect(service.decide).not.toHaveBeenCalled();
});
