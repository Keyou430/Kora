import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import "@testing-library/jest-dom/vitest";
import { expect, it, vi } from "vitest";
import type { SystemsAccessService } from "../api/services/systemsAccessService";
import { ConnectorPanel } from "./ConnectorPanel";

async function setup() {
  const getConnector = vi.fn(async () => ({ version: 1, count: 4 }));
  const syncConnector = vi.fn(async () => ({ version: 2, count: 1, replayed: false }));
  const onSynced = vi.fn();
  const service = { getConnector, syncConnector } as unknown as SystemsAccessService;
  render(<ConnectorPanel code="crm" name="客户" service={service} onSynced={onSynced} />);
  await userEvent.click(screen.getByText("管理同步"));
  const input = await screen.findByRole("textbox");
  const change = (value: string) => fireEvent.change(input, { target: { value } });
  const preview = () => userEvent.click(screen.getByText("预览快照"));
  return { getConnector, syncConnector, change, preview, onSynced };
}

it("requires preview and explicit confirmation before replacing records", async () => {
  const { change, preview, syncConnector, onSynced } = await setup();
  const body = { version: 2, records: [{ external_id: "A" }], identities: [] };
  change(JSON.stringify(body));
  await preview();
  expect(screen.getByText(/替换本组织客户/)).toBeInTheDocument();
  expect(syncConnector).not.toHaveBeenCalled();
  change("invalid");
  expect(screen.queryByText("确认替换")).toBeNull();
  await preview();
  expect(screen.getByRole("alert")).toHaveTextContent("请检查 JSON");
  change(JSON.stringify(body));
  await preview();
  await userEvent.click(screen.getByText("确认替换"));
  expect(syncConnector).toHaveBeenCalledWith("crm", body);
  expect(onSynced).toHaveBeenCalledOnce();
});

it("does not silently clear data and reloads version on conflict", async () => {
  const { change, preview, syncConnector, getConnector, onSynced } = await setup();
  const body = { version: 2, records: [], identities: [] };
  change(JSON.stringify(body));
  await preview();
  expect(screen.getByRole("alert")).toHaveTextContent("清空记录");
  change(JSON.stringify({ ...body, clear: true }));
  await preview();
  syncConnector.mockRejectedValueOnce({ status: 409 });
  getConnector.mockResolvedValueOnce({ version: 3, count: 5 });
  await userEvent.click(screen.getByText("确认替换"));
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("版本冲突"));
  expect(screen.getByText(/当前版本 3/)).toBeInTheDocument();
  expect(onSynced).not.toHaveBeenCalled();
});
