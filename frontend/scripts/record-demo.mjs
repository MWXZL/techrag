import { copyFile, mkdir, readdir, rm, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const frontendDir = path.resolve(here, "..");
const projectDir = path.resolve(frontendDir, "..");
process.env.PLAYWRIGHT_BROWSERS_PATH ??= path.join(projectDir, ".playwright");
const { chromium } = await import("playwright");
const outputDir = path.join(projectDir, "docs", "demo");
const temporaryVideoDir = path.join(projectDir, ".playwright", "videos");
const outputPath = path.join(outputDir, "techrag-demo.webm");
const baseURL = process.env.TECHRAG_DEMO_URL ?? "http://127.0.0.1:5173";
const knowledgeBaseId =
  process.env.TECHRAG_DEMO_KB_ID ?? "e6b1a90b-dd8a-4d95-a0a2-869cc3d6d782";
const pauseScale = Number(process.env.TECHRAG_DEMO_PAUSE_SCALE ?? "0.8");
const pause = (milliseconds) => page.waitForTimeout(milliseconds * pauseScale);

await mkdir(outputDir, { recursive: true });
await mkdir(temporaryVideoDir, { recursive: true });
await rm(outputPath, { force: true });
const existingVideos = new Set(await readdir(temporaryVideoDir));

const browser = await chromium.launch({ channel: "chrome", headless: true });
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  recordVideo: { dir: temporaryVideoDir, size: { width: 1440, height: 900 } },
});
const page = await context.newPage();

try {
  await page.goto(baseURL, { waitUntil: "networkidle" });
  await page.getByLabel("当前知识库").selectOption(knowledgeBaseId);
  await page.getByRole("heading", { name: "Orion Platform Technical Documentation" }).waitFor();
  await pause(10_000);

  await page.getByRole("button", { name: "上传文档" }).first().click();
  const dialog = page.getByRole("dialog", { name: "上传并索引" });
  await dialog.locator('input[type="file"]').setInputFiles(
    path.join(projectDir, "data", "corpus", "worker-guide.md"),
  );
  await dialog.getByLabel("项目").fill("orion");
  await dialog.getByLabel("模块").fill("worker");
  await dialog.getByLabel("版本").fill("2.1");
  await pause(15_000);
  await dialog.getByRole("button", { name: "取消" }).click();

  await page.getByRole("button", { name: "问答", exact: true }).click();
  await page.getByLabel("检索过滤").click();
  await page.getByLabel("项目").fill("orion");
  await page.getByLabel("版本").fill("2.1");
  await page.getByLabel("模块").fill("gateway");
  await page.getByPlaceholder("输入技术问题").fill(
    "What does E-GW-104 mean and how should it be handled?",
  );
  await pause(5_000);
  await page.getByLabel("发送").click();
  const citation = page.locator(".citation-chips button").last();
  await citation.waitFor({ timeout: 30_000 });
  await citation.click();
  await page.getByText("upstream connection reset", { exact: false }).last().waitFor();
  await pause(15_000);
  await page.getByLabel("关闭引用").click();

  await page.getByRole("button", { name: "排障 Agent", exact: true }).click();
  await page.getByLabel("故障现象").fill(
    "API Gateway reports E-GW-104 after 15 seconds. What should be checked?",
  );
  await page.getByLabel("模块").fill("gateway");
  await page.getByLabel("当前版本").fill("2.1");
  await pause(5_000);
  await page.getByRole("button", { name: "执行排障" }).click();
  await page.getByText("执行完成").waitFor({ timeout: 180_000 });
  await pause(20_000);

  await page.getByRole("button", { name: "观测与评测", exact: true }).click();
  const traceRow = page.getByRole("row", { name: /E-GW-104/ }).first();
  await traceRow.waitFor({ timeout: 30_000 });
  await traceRow.click();
  await page.getByRole("heading", { name: "Final prompt" }).waitFor();
  await pause(20_000);

  await page.getByRole("button", { name: "Eval", exact: true }).click();
  await page.getByText("132 cases · 13 docs · 78 chunks").waitFor();
  await pause(25_000);
} finally {
  await context.close();
  const recordedPath = await findRecordedVideo(temporaryVideoDir, existingVideos);
  await copyFile(recordedPath, outputPath);
  await browser.close();
}
process.stdout.write(`${outputPath}\n`);

async function findRecordedVideo(directory, existing) {
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    const candidates = (await readdir(directory))
      .filter((name) => name.endsWith(".webm") && !existing.has(name));
    if (candidates.length > 0) {
      const details = await Promise.all(
        candidates.map(async (name) => ({
          path: path.join(directory, name),
          modified: (await stat(path.join(directory, name))).mtimeMs,
        })),
      );
      details.sort((left, right) => right.modified - left.modified);
      return details[0].path;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error("Playwright did not produce a video file");
}
