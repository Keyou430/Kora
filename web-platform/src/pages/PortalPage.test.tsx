import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import "@testing-library/jest-dom/vitest";
import { describe, expect, it, vi } from "vitest";
import type { EnterpriseService } from "../api/services/enterpriseService";
import { PortalPage } from "./PortalPage";
import type { OfficeService } from "../api/services/officeService";

it("drops responses from the previous company and never merges legacy todos", async ()=>{
  let finish!: (value:unknown)=>void;
  const inbox=vi.fn().mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve})).mockResolvedValue({items:[],total:0});
  const office={inbox,requests:vi.fn().mockResolvedValue({items:[]})} as unknown as OfficeService;
  const props={service:createService(),office};
  const {rerender}=render(<PortalPage {...props} organizationId={7}/>);
  await waitFor(()=>expect(inbox).toHaveBeenCalledTimes(1));
  rerender(<PortalPage {...props} organizationId={8}/>);
  await screen.findByText("暂无待办");
  finish({items:[{title:"旧公司审批",source_type:"approval",source_id:1,allowed_actions:[]}],total:1});
  await new Promise(resolve=>setTimeout(resolve,20));
  expect(screen.queryByText("旧公司审批")).toBeNull();
  expect(screen.queryByText(/^完成 /)).toBeNull();
});

function officeService() {
  return {inbox: vi.fn().mockResolvedValue({items: [], total: 0})} as unknown as OfficeService;
}

function createService(
  overrides: Partial<EnterpriseService> = {},
): EnterpriseService {
  return {
    createAnnouncement: vi.fn(),
    getPortal: vi.fn(async () => ({
      activities: [{ id: "a1", title: "完成客户回访" }],
      announcements: [{ id: 2, title: "组织周会安排", status: "published" }],
      collaborators: [{ id: "u1", name: "Keyou430" }],
      company: { name: "衡序设计", slogan: "企业智能协同平台" },
      currentUser: { name: "演示用户" },
      departments: [{ id: "d1", name: "产品部" }],
      people: [{ id: "p1", name: "张三" }, { id: "p2", name: "李四" }],
      positions: [{ id: "pos1", name: "产品经理" }],
      quickLinks: [{ id: "q1", title: "知识库", url: "/knowledge" }],
      todos: [{ id: 8, title: "审批合同", completed: false }],
    })),
    listAnnouncements: vi.fn(),
    markAnnouncementRead: vi.fn(),
    pinAnnouncement: vi.fn(),
    publishAnnouncement: vi.fn(),
    updateAnnouncement: vi.fn(),
    updatePortalTodo: vi.fn(async () => ({ id: 8, title: "审批合同", completed: true })),
    withdrawAnnouncement: vi.fn(),
    ...overrides,
  } as EnterpriseService;
}

describe("PortalPage", () => {
  it("优先显示个人事项，公告失败不阻塞申请和管理入口", async () => {
    const office = officeService();
    const service = createService({ getPortal: vi.fn().mockRejectedValue(new Error("offline")) });
    render(<PortalPage organizationId={7} service={service} office={office} showSystemsLink />);
    expect(await screen.findByRole("alert")).toHaveTextContent("重试");
    expect(screen.getByRole("button", { name: "待我处理" })).toHaveAttribute("aria-pressed", "true");
    expect(office.inbox).toHaveBeenCalledWith("", undefined, 5);
    expect(screen.getByRole("complementary", { name: "服务与公告" })).toContainElement(screen.getByText("常用服务"));
    expect(screen.getByRole("link", { name: "子系统入口" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "授权管理" })).toBeNull();
    expect(screen.getByRole("button", { name: "发起申请" })).toHaveAttribute("aria-haspopup", "dialog");
  });

  it("keeps same-title announcements distinct when IDs are malformed", async () => {
    const data = await createService().getPortal();
    const announcements = [2, "notice-3", {}, null, ""].map(id => ({ id, title: "会议" }));
    const service = createService({ getPortal: async () => ({ ...data, announcements }) });

    render(<PortalPage office={officeService()} organizationId={7} service={service} />);

    expect(await screen.findAllByText("会议")).toHaveLength(5);
  });

  it("组织上下文缺失时不加载门户或待办", () => {
    const service = createService();
    const office = officeService();
    render(<PortalPage office={office} organizationId={null} service={service}/>);
    expect(screen.getByRole("alert")).toHaveTextContent("没有企业门户访问权限");
    expect(service.getPortal).not.toHaveBeenCalled();
    expect(office.inbox).not.toHaveBeenCalled();
  });
});

it("keeps the active queue separate from submitted and handled requests", async () => {
  const user = userEvent.setup();
  const requests = vi.fn().mockResolvedValue({ items: [] });
  const office = {
    inbox: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    requests,
  } as unknown as OfficeService;
  render(<PortalPage organizationId={7} service={createService()} office={office}/>);
  await screen.findByText("暂无待办");
  expect(requests).not.toHaveBeenCalled();
  expect(screen.getByRole("link", { name: "快速请假" })).toHaveAttribute("href", "/office?new=leave");
  expect(screen.queryByLabelText("组织管理快捷入口")).toBeNull();
  await user.click(screen.getByRole("button", { name: "我发起的" }));
  await screen.findByText("暂无个人申请");
  expect(requests).toHaveBeenLastCalledWith("mine", 0);
  await user.click(screen.getByRole("button", { name: "已办理" }));
  await screen.findByText("暂无已办理记录");
  expect(requests).toHaveBeenLastCalledWith("handled", 0);
  expect(screen.getByRole("link", { name: "查看全部记录" })).toHaveAttribute("href", "/office?scope=handled");
});
