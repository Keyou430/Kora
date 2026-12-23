import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi } from "vitest";
import type { PipelineService } from "../api/services/pipelineService";
import { PipelinePage, ReportReviewPage } from "./PipelinePage";

function createCache() {
  return {
    get: vi.fn(),
    invalidateOrganization: vi.fn(),
    set: vi.fn(),
  };
}

function createService(
  overrides: Partial<PipelineService> = {},
): PipelineService {
  return {
    approveDecision: vi.fn(async (id) => ({
      id,
      status: "approved",
      title: "预算审批",
    })),
    createDraft: vi.fn(async () => ({
      id: "draft",
      title: "行业趋势日报",
      prompt: "每天17:30搜索行业趋势，整理成Markdown日报",
      task_type: "web_research",
      schedule: "30 17 * * *",
      timezone: "Asia/Shanghai",
      input_sources: ["web"],
      output_format: "markdown",
    })),
    createTask: vi.fn(async (request) => ({
      ...request,
      id: "task-created",
      status: "ready",
    })),
    downloadOutput: vi.fn(async () => new Blob(["# 周报"], { type: "text/markdown" })),
    getOutput: vi.fn(async () => ({
      id: "output-1",
      markdown: "# 周报\n[项目链接](https://example.com)",
      title: "周报草稿",
    })),
    getRun: vi.fn(async () => ({
      id: "run-1",
      status: "completed",
      output_id: "output-1",
    })),
    getTask: vi.fn(async (id) => ({
      id,
      title: "周报生成",
      status: "ready",
      description: "生成固定模板周报",
      output_id: "output-1",
    })),
    listDecisions: vi.fn(async () => ({
      items: [
        {
          id: "decision-1",
          status: "pending",
          title: "预算审批",
          summary: "需要主管确认预算",
        },
      ],
    })),
    executeReportWorkflow: vi.fn(async (decisionId) => ({
      id: decisionId,
      status: "approved",
      title: "报告复核",
    })),
    listTasks: vi.fn(async () => ({
      items: [
        {
          id: "task-1",
          title: "周报生成",
          status: "ready",
          description: "生成固定模板周报",
          output_id: "output-1",
        },
      ],
    })),
    releaseRunIntent: vi.fn(),
    requestChanges: vi.fn(async (id) => ({
      id,
      status: "changes_requested",
      title: "预算审批",
    })),
    runTask: vi.fn(async () => ({
      id: "run-1",
      status: "queued",
      output_id: "output-1",
    })),
    ...overrides,
  } as PipelineService;
}

describe("PipelinePage", () => {
  it("creates a confirmed task from an AI-generated draft and refreshes the list", async () => {
    const service = createService();
    const user = userEvent.setup();

    render(<PipelinePage cache={createCache()} organizationId={7} service={service} />);

    await user.type(
      await screen.findByLabelText("任务描述"),
      "每天17:30搜索行业趋势，整理成Markdown日报",
    );
    await user.click(screen.getByRole("button", { name: "生成任务草稿" }));

    expect(await screen.findByText("行业趋势日报")).toBeInTheDocument();
    expect(screen.getByText("17:30")).toBeInTheDocument();
    expect(screen.getByText("Asia/Shanghai")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "确认创建任务" }));

    expect(service.createDraft).toHaveBeenCalledWith({
      prompt: "每天17:30搜索行业趋势，整理成Markdown日报",
    });
    expect(service.createTask).toHaveBeenCalledWith(
      expect.objectContaining({ confirmed: true, title: "行业趋势日报" }),
    );
    await waitFor(() => expect(service.listTasks).toHaveBeenCalledTimes(2));
  });

  it("loads tasks, detail, decisions and markdown output for the current organization", async () => {
    const cache = createCache();
    const service = createService();

    render(<PipelinePage cache={cache} organizationId={7} service={service} />);

    expect(screen.getByText("正在加载 Pipeline")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Pipeline" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "周报生成" })).toBeInTheDocument();
    expect(screen.getByText("生成固定模板周报")).toBeInTheDocument();
    expect(screen.getByText("预算审批")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "周报草稿" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "项目链接" })).toHaveAttribute(
      "href",
      "https://example.com",
    );
    expect(service.listTasks).toHaveBeenCalledWith({ limit: 20 });
    expect(service.getTask).toHaveBeenCalledWith("task-1");
    expect(service.listDecisions).toHaveBeenCalledWith();
    expect(service.getOutput).toHaveBeenCalledWith("output-1");
    expect(cache.get).toHaveBeenCalledWith(7, ["pipeline", "tasks"]);
    expect(cache.set).toHaveBeenCalledWith(7, ["pipeline", "tasks"], expect.objectContaining({items:expect.any(Array)}));
  });

  it("runs the selected task and refreshes the output", async () => {
    const service = createService({
      getRun: vi.fn(async () => ({
        id: "run-1",
        status: "completed",
        output_id: "output-2",
      })),
      getOutput: vi.fn(async (id) => ({
        id,
        markdown: "## 更新后的周报",
        title: "更新后的周报",
      })),
    });
    const user = userEvent.setup();

    render(<PipelinePage cache={createCache()} organizationId={7} service={service} />);

    await screen.findByRole("button", { name: "运行任务" });
    await user.click(screen.getByRole("button", { name: "运行任务" }));

    await waitFor(() => expect(service.runTask).toHaveBeenCalledWith("task-1"));
    expect(service.getRun).toHaveBeenCalledWith("run-1");
    expect(await screen.findByRole("heading", { name: "更新后的周报" })).toBeInTheDocument();
  });

  it("shows an in-progress notice instead of faking completion when polling times out", async () => {
    const service = createService({
      getRun: vi.fn(async () => ({
        id: "run-1",
        status: "running",
        output_id: null,
      })),
    });

    render(<PipelinePage cache={createCache()} organizationId={7} service={service} />);
    const runButton = await screen.findByRole("button", { name: "运行任务" });

    // 等待异步加载选中任务后再切换虚拟时钟，否则会点击禁用的按钮。
    await waitFor(() => expect(runButton).toBeEnabled());
    vi.useFakeTimers();
    try {
      await act(async () => {
        fireEvent.click(runButton);
        await vi.advanceTimersByTimeAsync(21_000);
      });
    } finally {
      vi.useRealTimers();
    }

    const notice = screen.getByTestId("pipeline-run-notice");
    expect(notice.textContent).toContain("执行中");
    expect(notice.textContent).toContain("running");
    expect(service.runTask).toHaveBeenCalledWith("task-1");
  });

  it("handles approval and request-changes from the approval drawer", async () => {
    const service = createService();
    const user = userEvent.setup();

    render(<PipelinePage cache={createCache()} organizationId={7} service={service} />);

    await user.click(await screen.findByRole("button", { name: "查看审批" }));
    expect(screen.getByRole("dialog", { name: "审批抽屉" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "批准 预算审批" }));
    await user.type(screen.getByLabelText("修改说明"), "请补充数据来源");
    await user.click(screen.getByRole("button", { name: "要求修改 预算审批" }));

    expect(service.approveDecision).toHaveBeenCalledWith("decision-1");
    expect(service.requestChanges).toHaveBeenCalledWith("decision-1", {
      reason: "请补充数据来源",
    });
  });

  it("uses the report workflow task controls when a fixed template is returned", async () => {
    const service = createService({
      listDecisions: vi.fn(async () => ({
        items: [
          {
            id: "report-1",
            status: "pending",
            title: "AI 周报",
            summary: "待复核",
            workflow: {
              review_text:"报告正文仅限当前版本",
              id: 9,
              version: 1,
              revision: 1,
              status: "active",
              cursor: 0,
              node_task_id: 42,
              resource_id: 5,
              resource_version: 8,
              nodes: [{ name: "部门复核", action: "approve", mode: "all", return_to: null }],
              tasks: [
                {
                  id: 42,
                  position: 0,
                  name: "部门复核",
                  state: "pending",
                  member_id: 11,
                  cycle: 1,
                  action: "approve",
                  comment: "",
                  mine: true,
                },
              ],
            },
          },
        ],
      })),
    });
    const user = userEvent.setup();

    render(<PipelinePage cache={createCache()} organizationId={7} service={service} />);
    await user.click(await screen.findByRole("button", { name: "查看审批" }));
    expect(screen.getByRole("region", { name: "流程进度" })).toBeInTheDocument();
    expect(screen.getByText("报告正文仅限当前版本")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "通过" }));

    expect(service.executeReportWorkflow).toHaveBeenCalledWith("report-1", {
      node_task_id: 42,
      action: "approve",
      comment: "",
    });
    expect(service.approveDecision).not.toHaveBeenCalled();
  });

  it("opens only the assigned report without fetching unrelated tasks", async () => {
    const service = createService({
      listDecisions: vi.fn(async () => ({ items: [] })),
    });
    render(<ReportReviewPage reviewId="19" service={service} />);
    expect(await screen.findByText("报告已失效或当前身份无权查看。")).toBeInTheDocument();
    expect(service.listDecisions).toHaveBeenCalledWith("19");
    expect(service.listTasks).not.toHaveBeenCalled();
    expect(service.getOutput).not.toHaveBeenCalled();
    expect(screen.getByRole("link", { name: "返回待办" })).toHaveAttribute("href", "/inbox");
    expect(screen.queryByRole("button", { name: "通过" })).toBeNull();
  });

  it("downloads the selected markdown output", async () => {
    const service = createService();
    const user = userEvent.setup();

    render(<PipelinePage cache={createCache()} organizationId={7} service={service} />);

    await user.click(await screen.findByRole("button", { name: "下载 Markdown" }));

    expect(service.downloadOutput).toHaveBeenCalledWith("output-1");
  });

  it("fails closed when organization context is missing", async () => {
    const service = createService();

    render(<PipelinePage cache={createCache()} organizationId={null} service={service} />);

    expect(await screen.findByText("没有 Pipeline 访问权限")).toBeInTheDocument();
    expect(service.listTasks).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "刷新 Pipeline" })).toBeDisabled();
  });
});

it("使用服务端游标继续加载任务", async () => {
  const service = createService({listTasks: vi.fn()
    .mockResolvedValueOnce({items:[{id:2,title:"最新任务"}],next_cursor:2})
    .mockResolvedValueOnce({items:[{id:1,title:"上月报告"}],next_cursor:null})});
  render(<PipelinePage cache={createCache()} organizationId={7} service={service}/>);
  fireEvent.click(await screen.findByText("加载更多任务"));
  expect(await screen.findByText("上月报告")).toBeInTheDocument();
  expect(service.listTasks).toHaveBeenLastCalledWith({limit:20,cursor:2});
  expect(screen.queryByText("加载更多任务")).toBeNull();
});
