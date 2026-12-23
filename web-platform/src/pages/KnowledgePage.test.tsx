import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi } from "vitest";
import type { KnowledgeService } from "../api/services/knowledgeService";
import { KnowledgePage } from "./KnowledgePage";

function cache() { return { get: vi.fn(), invalidateOrganization: vi.fn(), set: vi.fn() }; }
function knowledge(overrides: Partial<KnowledgeService> = {}) { return { archiveEntry: vi.fn(async () => undefined), createEntry: vi.fn(async () => ({ id: 2, title: "新条目", type: "workflow_result", access_source: "owner" })), listCollections: vi.fn(async () => ({ items: [{ id: 11, name: "企业资料" }] })), listEntries: vi.fn(async () => ({ items: [{ id: 1, title: "员工手册", type: "workflow_result", access_source: "owner" }] })), uploadEntry: vi.fn(async () => ({ id: 3, title: "附件.pdf", type: "file" })), ...overrides } as unknown as KnowledgeService; }

describe("KnowledgePage", () => {
  it("loads entries and supports create and archive actions", async () => {
    const service = knowledge(); const user = userEvent.setup();
    render(<KnowledgePage canWrite cache={cache()} organizationId={7} service={service} />);
    expect(await screen.findByRole("heading", { name: "员工手册" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("条目名称"), "新条目");
    await user.type(screen.getByLabelText("条目正文"), "流程说明");
    await user.click(screen.getByRole("button", { name: "创建条目" }));
    expect(service.createEntry).toHaveBeenCalledWith({ title: "新条目", type: "workflow_result", content: "流程说明" });
    expect(await screen.findByRole("heading", { name: "新条目" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "归档 员工手册" }));
    await waitFor(() => expect(service.archiveEntry).toHaveBeenCalledWith(1));
    expect(screen.queryByRole("heading", { name: "员工手册" })).not.toBeInTheDocument();
  });

  it("shows upload progress and actionable errors", async () => {
    const service = knowledge({ uploadEntry: vi.fn(async (_form, onProgress) => { onProgress?.(50, 100); throw new Error("文件类型不支持"); }) });
    render(<KnowledgePage canWrite cache={cache()} organizationId={7} service={service} />);
    await screen.findByRole("heading", { name: "员工手册" });
    const file = new File(["data"], "附件.pdf", { type: "application/pdf" });
    fireEvent.change(screen.getByLabelText("上传文件"), { target: { files: [file] } });
    await waitFor(() => expect(service.uploadEntry).toHaveBeenCalled());
    expect(await screen.findByRole("alert")).toHaveTextContent("文件类型不支持");
  });

  it("requires and submits the selected knowledge collection", async () => {
    const service = knowledge();
    render(<KnowledgePage canWrite cache={cache()} organizationId={7} service={service} />);
    await screen.findByRole("heading", { name: "员工手册" });
    expect(screen.getByLabelText("上传文件")).toBeEnabled();
    const file = new File(["data"], "附件.pdf", { type: "application/pdf" });
    fireEvent.change(screen.getByLabelText("上传文件"), { target: { files: [file] } });
    await waitFor(() => expect(service.uploadEntry).toHaveBeenCalled());
    const [form] = (service.uploadEntry as ReturnType<typeof vi.fn>).mock.calls[0] as [FormData];
    expect(form.get("collection_id")).toBe("11");
  });
});

it("没有当前组织时拒绝发起请求", async () => {
  const service = knowledge();
  render(<KnowledgePage canWrite cache={cache()} organizationId={null} service={service} />);
  expect(await screen.findByRole("alert")).toHaveTextContent("没有知识库访问权限");
  expect(service.listEntries).not.toHaveBeenCalled();
});

it("缓存命中时仅刷新目录，空缓存结果仍是有效数据", async () => {
  const store = cache();
  store.get.mockReturnValue({entries:[],total:0});
  const service = knowledge({ listCollections: vi.fn().mockResolvedValue({ items: [] }) });
  render(<KnowledgePage canWrite cache={store} organizationId={7} service={service} />);
  expect(await screen.findByText("暂无知识条目")).toBeInTheDocument();
  expect(service.listEntries).not.toHaveBeenCalled();
  expect(store.set).not.toHaveBeenCalled();
});

it.each([
  [403, "没有知识库访问权限"],
  [500, "知识库加载失败"],
])("知识库接口返回 %i 时不展示旧数据", async (status, message) => {
  const service = knowledge({ listEntries: vi.fn().mockRejectedValue({ status }) });
  render(<KnowledgePage canWrite cache={cache()} organizationId={7} service={service} />);
  expect(await screen.findByRole("alert")).toHaveTextContent(message);
  expect(screen.queryByText("员工手册")).toBeNull();
});

it("手动刷新绕过缓存并支持下一页", async () => {
  const store = cache();
  store.get.mockReturnValueOnce({entries:[],total:0});
  const service = knowledge({listEntries: vi.fn(async () => ({items:[{id:1,title:"最新条目"}],total:21}))});
  render(<KnowledgePage canWrite cache={store} organizationId={7} service={service} />);
  await screen.findByText("暂无知识条目");
  await userEvent.click(screen.getByText("刷新知识库"));
  await screen.findByText("最新条目");
  await userEvent.click(screen.getByText("下一页"));
  await waitFor(() => expect(service.listEntries).toHaveBeenCalledWith({page:2,page_size:20}));
});

it.each([true, false])("共享文件可以下载，不能归档，写入权限为 %s", async (canWrite) => {
  const service = knowledge({
    listEntries: vi.fn().mockResolvedValue({items:[{id:9, title:"培训手册.pdf", type:"file", access_source:"grant"}]}),
    downloadEntry: vi.fn().mockRejectedValue(new Error("文件不可用")),
  });
  render(<KnowledgePage canWrite={canWrite} cache={cache()} organizationId={7} service={service} />);
  await userEvent.click(await screen.findByRole("button", {name:"下载 培训手册.pdf"}));
  expect(service.downloadEntry).toHaveBeenCalledWith(9);
  expect(await screen.findByRole("alert")).toHaveTextContent("文件不可用");
  expect(screen.queryByRole("button", {name:/归档/})).toBeNull();
  if (!canWrite) {
    expect(screen.queryByLabelText("上传文件")).toBeNull();
    expect(screen.queryByRole("button", {name:"创建条目"})).toBeNull();
    expect(service.listCollections).not.toHaveBeenCalled();
  }
});
