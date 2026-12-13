import { render, screen, fireEvent } from "@testing-library/react";
import { it, expect, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import type { OfficeService } from "../api/services/officeService";
import { OfficePage } from "./OfficePage";

it("prevents double decisions and preserves notes after a conflict", async () => {
  const detail = {
    id: 5,
    number: "HX5",
    status: "processing",
    version: 2,
    current_step_id: 4,
    steps: [],
    allowed_actions: ["approve", "reject"],
  };
  const decide = vi.fn().mockRejectedValue({ status: 409 });
  const service = { detail: vi.fn().mockResolvedValue(detail), decide } as unknown as OfficeService;
  render(<OfficePage service={service} requestId={5} />);
  const note = await screen.findByLabelText("审批意见");
  fireEvent.change(note, { target: { value: "保留这条意见" } });
  const button = screen.getByRole("button", { name: "通过" });
  fireEvent.click(button);
  fireEvent.click(button);
  expect(await screen.findByRole("alert")).toHaveTextContent("状态已变更");
  expect(decide).toHaveBeenCalledTimes(1);
  expect(screen.getByLabelText("审批意见")).toHaveValue("保留这条意见");
});
