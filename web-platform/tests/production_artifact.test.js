import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";
import test from "node:test";

test("衡序只有一个启动入口，发布文件不包含旧工作台", async () => {
  const html = await readFile(new URL("../index.html", import.meta.url), "utf8");
  assert.match(html, /src="\/src\/main\.tsx"/);
  assert.match(html, /衡序 · 企业智能协同平台/);
  assert.doesNotMatch(html, /appShell|legacy-entry|node_modules|cdn\.jsdelivr/);
  const src = new URL("../src/", import.meta.url);
  for (const path of await readdir(src, { recursive: true })) {
    if (!/\.(?:tsx?|js|html|css)$/.test(path) || path.includes(".test.")) continue;
    const code = await readFile(new URL(path.replaceAll("\\", "/"), src), "utf8");
    assert.doesNotMatch(code, /星纪[云年]|legacy-shell\.html|LegacyPortal|LegacyBootstrap|LegacyMapper|legacyCockpit|gridstack|Notifications API contract missing/, path);
  }
});
