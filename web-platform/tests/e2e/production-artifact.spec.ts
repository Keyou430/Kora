import { readFile } from "node:fs/promises";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const distDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../dist",
);
let artifactServer: Server;
let artifactOrigin = "";

function contentType(filePath: string) {
  if (filePath.endsWith(".html")) return "text/html; charset=utf-8";
  if (filePath.endsWith(".js")) return "text/javascript; charset=utf-8";
  if (filePath.endsWith(".css")) return "text/css; charset=utf-8";
  if (filePath.endsWith(".svg")) return "image/svg+xml";
  return "application/octet-stream";
}

test.beforeAll(async () => {
  artifactServer = createServer(async (request, response) => {
    const url = new URL(request.url || "/", "http://127.0.0.1");
    const pathname = decodeURIComponent(url.pathname);
    const relativePath = pathname === "/" ? "index.html" : pathname.slice(1);
    const filePath = path.resolve(distDir, relativePath);

    if (!filePath.startsWith(distDir)) {
      response.writeHead(403);
      response.end("Forbidden");
      return;
    }

    try {
      const body = await readFile(filePath);
      response.writeHead(200, { "content-type": contentType(filePath) });
      response.end(body);
    } catch {
      const body = await readFile(path.join(distDir, "index.html"));
      response.writeHead(200, { "content-type": contentType("index.html") });
      response.end(body);
    }
  });

  await new Promise<void>((resolve) => {
    artifactServer.listen(0, "127.0.0.1", resolve);
  });
  const address = artifactServer.address() as AddressInfo;
  artifactOrigin = `http://127.0.0.1:${address.port}`;
});

test.afterAll(async () => {
  await new Promise<void>((resolve, reject) => {
    artifactServer.close((error) => (error ? reject(error) : resolve()));
  });
});

for (const path of ["/", "/index.html", "/knowledge", "/pipeline", "/users", "/invitations", "/hermes"]) {
  test("统一登录入口 " + path, async ({ page }) => {
    await page.goto(artifactOrigin + path);
    await expect(page.locator(".hx-login")).toBeVisible();
    await expect(page).toHaveTitle("衡序 · 企业智能协同平台");
    await expect(page.locator("#appShell")).toHaveCount(0);
    await expect(page.locator("body")).not.toContainText(/星纪[云年]/);
  });
}

test("office entry never displays the legacy cockpit, even before scripts load", async ({ page }) => {
  // 暂停入口脚本，直接验收浏览器拿到的首屏，避免仅检查 React 挂载后的结果。
  let resume!: () => void;
  const gate = new Promise<void>((resolve) => { resume = resolve; });
  await page.route("**/assets/index-*.js", async (route) => {
    await gate;
    await route.continue();
  });
  try {
    await page.goto(artifactOrigin + "/portal/?from=test#home", { waitUntil: "commit" });
    await expect(page.locator("body")).toBeAttached();
    await expect(page.locator("#appShell, #workspace")).toHaveCount(0);
    await expect(page).toHaveTitle("衡序 · 企业智能协同平台");
  } finally {
    resume();
  }
  await expect(page.locator(".hx-login")).toBeVisible();
  await expect(page.locator("#appShell")).toHaveCount(0);
  await page.reload();
  await expect(page.locator(".hx-login")).toBeVisible();
  await expect(page.locator("#appShell")).toHaveCount(0);
  await page.goto(artifactOrigin + "/unknown-page");
  await expect(page.getByRole("link", { name: "返回工作台" })).toHaveAttribute("href", "/portal");
  await expect(page.locator("#appShell")).toHaveCount(0);
});

test("office entry explains failed downloads without falling back to the cockpit", async ({ page }) => {
  await page.route("**/assets/index-*.js", (route) => route.abort());
  await page.goto(artifactOrigin + "/portal");
  await expect(page.getByRole("status")).toHaveText("工作台加载失败，请刷新页面重试。");
  await expect(page.locator("#appShell")).toHaveCount(0);
});
