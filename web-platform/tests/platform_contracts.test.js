import assert from "node:assert/strict";
import { readdir, readFile } from "node:fs/promises";
import test from "node:test";

async function readSourceFiles(dir) {
  const entries = await readdir(dir, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const url = new URL(entry.name, dir);
    if (entry.isDirectory()) {
      files.push(...(await readSourceFiles(new URL(`${entry.name}/`, dir))));
    } else if (/\.(js|jsx|ts|tsx)$/.test(entry.name)) {
      files.push(url);
    }
  }
  return files;
}

test("exports portal bootstrap contracts", async () => {
  const source = await readFile(new URL("../src/types/index.ts", import.meta.url), "utf8");

  for (const name of [
    "EmbedUrls",
    "PortalCatalogItem",
    "PortalCatalog",
    "PortalBootstrapResponse",
  ]) {
    assert.equal(source.includes(`export interface ${name}`), true, `${name} is missing`);
  }
});

test("frontend runtime sources do not call legacy api v1 endpoints", async () => {
  const sourceFiles = await readSourceFiles(new URL("../src/", import.meta.url));
  const offenders = [];

  for (const file of sourceFiles) {
    const source = await readFile(file, "utf8");
    if (source.includes("/api/v1")) {
      offenders.push(file.pathname);
    }
  }

  assert.deepEqual(offenders, []);
});

test("frontend auth runtime does not call missing auth contract endpoints", async () => {
  const sourceFiles = await readSourceFiles(new URL("../src/", import.meta.url));
  const offenders = [];

  for (const file of sourceFiles) {
    const source = await readFile(file, "utf8");
    if (/authBaseUrl\s*\+\s*["']\/(?:register|change-password)["']/.test(source)) {
      offenders.push(file.pathname);
    }
    if (/\$\{API_BASE\}\/(?:register|change-password)/.test(source)) {
      offenders.push(file.pathname);
    }
  }

  assert.deepEqual(offenders, []);
});
