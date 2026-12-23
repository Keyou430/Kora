import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi } from "vitest";
import type { AppRuntime } from "../app/appRuntime";
import { WorkspaceTools } from "./WorkspaceTools";

function setup(
  overrides: Record<string, unknown> = {},
  section: "projects" | "calendar" | "library" | "assistant" = "projects",
) {
  const request = vi.fn(async (path: string, options?: { method?: string }) => {
    if (path === "/api/projects/handovers")
      return overrides.handovers ?? { items: [], fixed: false };
    if (path === "/api/office/capabilities") return { model: Boolean(overrides.chat) };
    if (path === "/api/projects" || path === "/api/projects?include_progress=true")
      return {
        items: [
          {
            id: 3,
            name: "新品发布",
            description: "",
            roster_revision: 1,
            owner_user_id: 2,
            progress: { total_tasks: 1, completed_tasks: 0 },
          },
        ],
      };
    if (path === "/api/projects/3/progress")
      return { project_id: 3, total_tasks: 1, completed_tasks: 0 };
    if (path === "/api/work-items?limit=30")
      return { items: [{ id: 4, title: "方案评审", status: "pending", assigneeMembershipId: 8 }] };
    if (path === "/api/reminders?limit=30") return { items: [] };
    if (options?.method === "POST") return { id: 9, title: "已创建" };
    return {};
  });
  const services = {
    workItems: {
      listWorkItems: vi.fn(async () => ({
        items: [{ id: 4, title: "方案评审", status: "pending", assigneeMembershipId: 8 }],
      })),
      createWorkItem: vi.fn(async () => ({ id: 9, title: "新任务" })),
      deleteWorkItem: vi.fn(async () => undefined),
      updateWorkItemStatus: vi.fn(async () => ({})),
    },
    reminders: {
      listReminders: vi.fn(async () => ({ items: [] })),
      createReminder: vi.fn(async () => ({ id: 5, title: "复盘提醒" })),
      completeReminder: vi.fn(async () => ({})),
    },
    knowledge: {
      search: vi.fn(async () => ({
        items: [{ title: "请假制度", content: "年假需提前申请", citation: "员工手册 §2" }],
      })),
      retrieve: vi.fn(async () => ({
        citations: [
          {
            entry_id: 1,
            title: "请假制度",
            text: "年假需提前申请",
            content_sha256: "abc",
            score: 0.8,
          },
        ],
      })),
    },
    pipeline: {
      createDraft: vi.fn(async () => {
        throw new Error("模型未配置");
      }),
      listTasks: vi.fn(async () => ({ items: [] })),
      listDecisions: vi.fn(async () => ({ items: [] })),
    },
    organization: {
      getStructure: vi.fn(async () => ({
        people: [
          {
            id: 2,
            membership_id: 8,
            member_type: "internal",
            username: "staff",
            display_name: "员工甲",
          },
          {
            id: 5,
            membership_id: 13,
            member_type: "internal",
            username: "coworker",
            display_name: "员工乙",
          },
        ],
      })),
    },
    ...overrides,
  };
  const runtime = {
    auth: {
      client: { request },
      store: {
        getState: () => ({
          organizationId: overrides.activeOrg ?? 7,
          user: { membership_id: 8, id: 2, permissions: ["org:admin","work_items:write","reminders:write"] },
        }),
      },
    },
    services,
  } as unknown as AppRuntime;
  render(
    <WorkspaceTools
      runtime={runtime}
      section={section}
      user={{ organization_id: 7, id: 2, membership_id: 8, permissions: ["org:admin","work_items:write","reminders:write"] }}
    />,
  );
  return { request, services };
}

describe("WorkspaceTools", () => {
  it("固定项目模板隐藏指定负责人和直接完成入口", async () => {
    const { request } = setup({
      handovers: {
        fixed: true,
        items: [
          {
            id: 4,
            project_id: 3,
            title: "交接文档",
            workflow: {
              revision: 1,
              cursor: 0,
              status: "active",
              nodes: [{ action: "handover", name: "设计交付", mode: "all" }],
              tasks: [{ id: 8, mine: true, position: 0, state: "pending" }],
            },
          },
        ],
      },
    });
    await screen.findByText("交付任务");
    expect(screen.queryByText("完成 方案评审")).toBeNull();
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "交接" } });
    fireEvent.change(screen.getByLabelText("项目"), { target: { value: "3" } });
    expect(screen.queryByLabelText("负责人")).toBeNull();
    fireEvent.click(screen.getByText("发起项目交接"));
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        "/api/projects/3/tasks",
        expect.objectContaining({
          body: expect.not.objectContaining({ assignee_membership_id: expect.anything() }),
        }),
      ),
    );
  });

  it("loads organization-visible projects and creates a project", async () => {
    const { request } = setup();
    expect((await screen.findAllByText("新品发布")).length).toBeGreaterThan(0);
    fireEvent.change(screen.getByLabelText("项目名称"), { target: { value: "季度复盘" } });
    fireEvent.click(screen.getByRole("button", { name: "创建项目" }));
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        "/api/projects",
        expect.objectContaining({ method: "POST" }),
      ),
    );
  });

  it("completes a task and shows project progress", async () => {
    const { services, request } = setup();
    expect(await screen.findByText("方案评审")).toBeInTheDocument();
    expect(request).toHaveBeenCalledWith("/api/projects?include_progress=true");
    expect(request).not.toHaveBeenCalledWith("/api/projects/3/progress");
    fireEvent.click(screen.getByRole("button", { name: "完成 方案评审" }));
    await waitFor(() =>
      expect(services.workItems.updateWorkItemStatus).toHaveBeenCalledWith(4, {
        status: "completed",
      }),
    );
  });

  it("persists the project resource link for a newly assigned task", async () => {
    const { request } = setup();
    await screen.findByText("方案评审");
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "发布检查" } });
    fireEvent.change(screen.getByLabelText("项目"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "创建并指派" }));
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        "/api/projects/3/tasks",
        expect.objectContaining({
          method: "POST",
          body: expect.objectContaining({ title: "发布检查", assignee_membership_id: 8 }),
        }),
      ),
    );
  });

  it("adds a selected same-organization assignee to the private project roster", async () => {
    const { request } = setup();
    await screen.findByText("方案评审");
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "协作任务" } });
    fireEvent.change(screen.getByLabelText("项目"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("负责人"), { target: { value: "13" } });
    fireEvent.click(screen.getByRole("button", { name: "创建并指派" }));
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        "/api/projects/3/tasks",
        expect.objectContaining({
          method: "POST",
          body: expect.objectContaining({ title: "协作任务", assignee_membership_id: 13 }),
        }),
      ),
    );
  });

  it("uses a scoped knowledge session and shows the returned citations", async () => {
    const chat = {
      createSession: vi.fn(async () => ({ id: "t1" })),
      setKnowledgeScope: vi.fn(),
      deleteSession: vi.fn(),
    };
    const chatStream = {
      sendMessageStream: vi.fn(
        async () =>
          new Response(
            'event: knowledge.context\ndata: {"citations":[{"entry_id":1,"content_sha256":"abc"}]}\n\nevent: response.output_text.delta\ndata: {"delta":"请核对制度 #1"}\n\nevent: response.completed\ndata: {}\n\n',
          ),
      ),
    };
    setup({ chat, chatStream }, "assistant");
    fireEvent.change(screen.getByLabelText("问题"), { target: { value: "年假怎么申请" } });
    fireEvent.click(screen.getByText("AI 回答并显示制度来源"));
    expect(await screen.findByText("请核对制度 #1")).toBeInTheDocument();
    expect(chat.createSession).toHaveBeenCalledWith(
      expect.objectContaining({ surface: "knowledge" }),
    );
    expect(chat.setKnowledgeScope).toHaveBeenCalledWith("t1", {
      mode: "selected",
      source_ids: [1],
    });
    expect(chat.deleteSession).toHaveBeenCalledWith("t1");
    expect(screen.getByText("年假需提前申请")).toBeInTheDocument();
  });

  it("does not ask the model when knowledge retrieval returns no authorized evidence", async () => {
    const chat = { createSession: vi.fn(), setKnowledgeScope: vi.fn(), deleteSession: vi.fn() };
    const knowledge = { retrieve: vi.fn(async () => ({ citations: [] })) };
    setup({ chat, knowledge }, "assistant");
    fireEvent.change(screen.getByLabelText("问题"), { target: { value: "无依据的问题" } });
    fireEvent.click(screen.getByText("AI 回答并显示制度来源"));
    expect(await screen.findByRole("alert")).toHaveTextContent("未检索到可引用的制度");
    expect(chat.createSession).not.toHaveBeenCalled();
  });

  it("hides an answer that cites an entry absent from the authorized retrieval", async () => {
    const chat = {
      createSession: vi.fn(async () => ({ id: "t2" })),
      setKnowledgeScope: vi.fn(),
      deleteSession: vi.fn(),
    };
    const chatStream = {
      sendMessageStream: vi.fn(
        async () =>
          new Response(
            'event: response.output_text.delta\ndata: {"delta":"答案见制度 #999"}\n\nevent: response.completed\ndata: {}\n\n',
          ),
      ),
    };
    setup({ chat, chatStream }, "assistant");
    fireEvent.change(screen.getByLabelText("问题"), { target: { value: "年假规定" } });
    fireEvent.click(screen.getByText("AI 回答并显示制度来源"));
    expect(await screen.findByRole("alert")).toHaveTextContent("未经授权或未检索到");
    expect(screen.queryByText("答案见制度 #999")).not.toBeInTheDocument();
  });

  it("keeps a model answer hidden when the response stream is interrupted", async () => {
    const chat = {
      createSession: vi.fn(async () => ({ id: "t3" })),
      setKnowledgeScope: vi.fn(),
      deleteSession: vi.fn(),
    };
    const chatStream = {
      sendMessageStream: vi.fn(
        async () =>
          new Response(
            'event: response.output_text.delta\ndata: {"delta":"部分回答"}\n\nevent: upstream.disconnected\ndata: {}\n\n',
          ),
      ),
    };
    setup({ chat, chatStream }, "assistant");
    fireEvent.change(screen.getByLabelText("问题"), { target: { value: "年假规定" } });
    fireEvent.click(screen.getByText("AI 回答并显示制度来源"));
    expect(await screen.findByRole("alert")).toHaveTextContent("未返回回答");
    expect(screen.queryByText("部分回答")).not.toBeInTheDocument();
  });

  it("切换组织时丢弃已返回的资料", async () => {
    const chat = { createSession: vi.fn() };
    setup({ chat, activeOrg: 8 }, "assistant");
    fireEvent.change(screen.getByLabelText("问题"), { target: { value: "年假规定" } });
    fireEvent.click(screen.getByText("AI 回答并显示制度来源"));
    expect(await screen.findByRole("alert")).toHaveTextContent("组织已切换");
    expect(chat.createSession).not.toHaveBeenCalled();
    expect(screen.queryByText("年假需提前申请")).toBeNull();
  });

  it("清理失败时提示用户并保留润色前原文", async () => {
    const chat = {
      createSession: vi.fn(async () => ({ id: 5 })),
      deleteSession: vi.fn(async () => {
        throw new Error("offline");
      }),
    };
    const chatStream = {
      sendMessageStream: vi.fn(
        async () =>
          new Response(
            'event: response.output_text.delta\ndata: {"delta":"申请请假"}\n\nevent: response.completed\ndata: {}\n\n',
          ),
      ),
    };
    setup({ chat, chatStream }, "assistant");
    fireEvent.change(screen.getByLabelText("请假事由"), { target: { value: "原文" } });
    fireEvent.click(screen.getByText("AI 润色事由"));
    fireEvent.click(await screen.findByText("恢复润色前原文"));
    expect(screen.getByLabelText("请假事由")).toHaveValue("原文");
    expect(screen.getByRole("status")).toHaveTextContent("未能清理");
  });

  it("saves only plain text reason and offers the manual form when no leave model is connected", async () => {
    setup({}, "assistant");
    fireEvent.change(screen.getByLabelText("请假事由"), { target: { value: "家中有事" } });
    fireEvent.click(screen.getByText("AI 润色事由"));
    expect(await screen.findByRole("alert")).toHaveTextContent("未启用模型");
    fireEvent.click(screen.getByRole("button", { name: "保存事由草稿" }));
    expect(await screen.findByRole("status")).toHaveTextContent("纯文本草稿");
    expect(sessionStorage.getItem("kora:draft:7:8")).toBe("家中有事");
    expect(screen.getByRole("link", { name: "手工填写申请" })).toHaveAttribute(
      "href",
      "/office?new=leave&draft=ai",
    );
  });
});

it("提醒必须同时填写标题和时间，提交时使用标准时间", async () => {
  const { services } = setup({}, "calendar");
  const submit = await screen.findByRole("button", { name: "创建提醒" });
  expect(submit).toBeDisabled();
  fireEvent.change(screen.getByLabelText("提醒事项"), { target: { value: " 复盘提醒 " } });
  expect(submit).toBeDisabled();
  const time = "2027-01-01T12:00";
  fireEvent.change(screen.getByLabelText("提醒时间"), { target: { value: time } });
  await waitFor(() => expect(submit).toBeEnabled());
  fireEvent.click(submit);
  await waitFor(() => expect(services.reminders.createReminder).toHaveBeenCalledWith(
    expect.objectContaining({ title: "复盘提醒", due_date: new Date(time).toISOString() }),
  ));
  await waitFor(() => expect(submit).toBeDisabled());
});

it("展示本地提醒时间和已完成状态，容忍无效日期", async () => {
  setup({ reminders: { listReminders: async () => ({ items: [
    { id: 1, title: "评审", due_date: "2027-02-12T02:30:00Z", status: "completed" },
    { id: 2, title: "待安排", due_date: "invalid", status: "pending" },
  ] }) } }, "calendar");
  expect(await screen.findByText(/本地时间/)).toHaveTextContent(
    new Date("2027-02-12T02:30:00Z").toLocaleTimeString("zh-CN", {hour:"2-digit", minute:"2-digit", hour12:false}),
  );
  expect(screen.getByRole("button", { name: "已完成" })).toBeDisabled();
  expect(screen.getByText("时间未注明")).toBeVisible();
});

it("检索零命中与尚未检索可区分，输入新问题清除旧反馈", async () => {
  setup({ knowledge: { listEntries: async () => [], retrieve: async () => ({citations: []}) } }, "library");
  const input = screen.getByLabelText("检索制度或文档");
  fireEvent.change(input, {target: {value: "未命中"}});
  fireEvent.click(screen.getByText("检索并获取引用"));
  expect(await screen.findByText(/未找到匹配的文档/)).toBeVisible();
  fireEvent.change(input, {target: {value: "另一条"}});
  expect(screen.queryByText(/未找到匹配的文档/)).toBeNull();
});

it("项目不依赖提醒列表，督办沿用真实截止时间", async () => {
  const dueAt = "2032-01-01T00:00:00.000Z";
  const {services} = setup({workItems:{listWorkItems:async () => ({items:[
    {id:3,assigneeMembershipId:8,title:"不用办理",status:"cancelled"},
    {id:4,assigneeMembershipId:8,title:"按期办理",status:"pending",dueAt},
  ]})}});
  expect(await screen.findByText("完成 不用办理")).toBeDisabled();
  expect(services.reminders.listReminders).not.toHaveBeenCalled();
  fireEvent.click(screen.getAllByText("创建站内督办提醒")[1]);
  await waitFor(() => expect(services.reminders.createReminder).toHaveBeenCalledWith(expect.objectContaining({due_date:dueAt})));
});
