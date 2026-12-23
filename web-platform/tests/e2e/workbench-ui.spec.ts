import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type Page } from "@playwright/test";

const dist = fileURLToPath(new URL("../../dist/", import.meta.url));
const origin = "https://workbench.test";
const at = "2026-12-22T10:20:00+08:00";

// 由浏览器拦截测试域名，直接读取正式构建。合成数据不经过真实服务。
async function prepare(page: Page) {
  const errors: string[] = [];
  const decisions: string[] = [];
  let approved = false;
  const entries = ["李欣的年假申请", "华东分公司跨部门采购物资的集中核对及年度经营计划会议专项经费申请"].map((title, i) => ({
    title, at, source_id: i + 1, source_type: "approval", allowed_actions: ["view"],
    href: "/office?requestId=" + (i + 1),
  }));
  page.on("pageerror", err => errors.push(err.message));
  await page.addInitScript(() => {
    sessionStorage.setItem("agent-platform.auth", JSON.stringify({
      token: { organization_id: 7 },
      user: { username: "陈静", membership_id: 11, organization_id: 7, member_type: "internal",
        role: "member", permissions: ["portal:read", "office:apply", "projects:read"] },
    }));
  });
  await page.route("**/*", async route => {
    const request = route.request();
    const url = new URL(request.url());
    const p = url.pathname;
    if (url.origin !== origin) return route.abort();
    if (request.resourceType() === "document") return route.fulfill({ path: path.join(dist, "index.html") });
    if (/^\/assets\/[\w.-]+$/.test(p)) return route.fulfill({ path: path.join(dist, p) });
    const api = p.replace(/^\/api/, "");
    const send = (json: unknown) => route.fulfill({ json });
    switch (api) {
      case "/auth/organizations":
        return send({ items: [{ organization_id: 7, organization_name: "衡序科技有限公司" }] });
      case "/enterprise/portal":
        return send({ announcements: [{ title: "年末财务结账安排" }] });
      case "/office/messages":
        return send({ items: [], total: 0, unread: 0 });
      case "/office/inbox": {
        const items = approved ? entries.slice(1) : entries;
        return send({ items: items.slice(0, Number(url.searchParams.get("limit") || 30)),
          total: items.length, next_cursor: null, counts: {} });
      }
      case "/office/requests/1":
        return send({ id: 1, version: 1, kind: "leave", leave_type: "annual", number: "HX-01",
          start_date: "2026-12-25", end_date: "2026-12-28", reason: "年末出行，已完成交接",
          applicant_name: "李欣", submitted_at: at, allowed_actions: ["approve", "back"],
          status: "processing", steps: [], current_step_id: 2 });
      case "/office/requests/1/decisions":
        decisions.push(request.postDataJSON().action);
        if (decisions.length === 1) return route.fulfill({ status: 500, json: { detail: "临时故障" } });
        approved = true;
        return send({ id: 1, status: "approved" });
      case "/office/center":
        return send({ total: 2, items: [
          { id: 3, number: "HX-001", kind: "purchase", stage: "executing", submitted_at: at, can_view: true },
          { id: 4, number: "HX-002", kind: "expense", stage: "completed", submitted_at: at, can_view: false },
        ] });
      default:
        if (request.resourceType() === "fetch") errors.push(request.method() + " " + p);
        return route.fulfill({ status: 404, body: "" });
    }
  });
  return { errors, decisions };
}

async function checkLayout(page: Page) {
  await expect(page.getByRole("main")).toHaveCount(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
  if (page.viewportSize()!.width > 800) return;
  const small = await page.locator("a, button, select, textarea, input:not([type=hidden])").evaluateAll(nodes =>
    nodes.filter(el => {
      const rect = el.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0 && (rect.width < 44 || rect.height < 44);
    }).map(el => el.getAttribute("aria-label") || el.textContent?.trim()));
  expect(small).toEqual([]);
}

for (const [width, height] of [[1440, 900], [1280, 800], [390, 844], [360, 800]]) {
  test.describe(`工作台 ${width}×${height}`, () => {
    test.use({ viewport: { width, height }, isMobile: width <= 800, hasTouch: width <= 800 });
    test("首页、抽屉、失败重试和下一条焦点", async ({ page }) => {
      const state = await prepare(page);
      await page.goto(origin + "/portal");
      const first = page.getByText("李欣的年假申请");
      await expect(first).toBeInViewport();
      await expect(page.getByText("去审批").first()).toBeInViewport();
      await checkLayout(page);
      const create = page.getByRole("button", { name: "发起申请" });
      await create.click();
      await expect(page.getByLabel("搜索申请类型")).toBeFocused();
      await page.keyboard.press("Escape");
      await expect(create).toBeFocused();
      await first.click();
      const note = page.getByLabel("审批意见");
      await expect(note).toBeVisible();
      await checkLayout(page);
      await page.keyboard.press("Escape");
      await expect(first).toBeFocused();
      await first.click();
      await note.fill("已核对");
      const submit = page.getByRole("button", { name: "通过", exact: true });
      await submit.click();
      await expect(page.getByRole("alert")).toContainText("重试");
      await expect(note).toHaveValue("已核对");
      await submit.click();
      await expect(page.getByText("已提交通过意见")).toBeVisible();
      await expect(first).toHaveCount(0);
      await expect(page.getByText(/^华东分公司/)).toBeFocused();
      expect(state.decisions).toEqual(["approve", "approve"]);
      expect(state.errors).toEqual([]);
    });

    test("表单日期错误与受限单据", async ({ page }) => {
      const state = await prepare(page);
      await page.goto(origin + "/office?new=leave");
      await page.getByLabel("开始日期").fill("2026-12-26");
      await page.getByLabel("申请事由").fill("已安排交接");
      await page.getByLabel("结束日期").fill("2026-12-24");
      await expect(page.getByRole("alert")).toContainText("不能早于");
      await expect(page.getByRole("button", { name: "提交申请" })).toBeDisabled();
      await checkLayout(page);
      await page.getByLabel("结束日期").fill("2026-12-27");
      await expect(page.getByRole("button", { name: "提交申请" })).toBeEnabled();
      await expect(page.getByRole("alert")).toHaveCount(0);
      await page.goto(origin + "/services?tab=center");
      await expect(page.getByRole("table", { name: "业务单据" })).toContainText("HX-001");
      await expect(page.getByText("仅摘要")).toBeVisible();
      await expect(page.getByText("查看详情")).toHaveCount(1);
      await checkLayout(page);
      expect(state.errors).toEqual([]);
    });
  });
}
