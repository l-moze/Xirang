import { mkdir } from "node:fs/promises";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

async function createEmptyTask(page: Page, task: string): Promise<void> {
  await page.goto("/");
  await page.getByLabel("任务指令").fill(task);
  await page.getByRole("button", { name: "创建任务" }).click();
  await expect(page).toHaveURL(/\/tasks\/[0-9a-f-]+$/);
}

async function assertNoOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(() => ({
    document: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    body: document.body.scrollWidth - document.body.clientWidth,
  }));
  expect(overflow.document).toBeLessThanOrEqual(1);
  expect(overflow.body).toBeLessThanOrEqual(1);
}

test("真实 REST/SSE 成功生命周期、产物 ZIP 与只读 Files/Editor", async ({ page }, testInfo) => {
  const browserErrors: string[] = [];
  page.on("pageerror", (error) => browserErrors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") browserErrors.push(message.text());
  });
  await page.emulateMedia({ reducedMotion: "reduce" });

  await createEmptyTask(page, "E2E 成功：执行一次检查并导出工作区");
  await expect(page.getByRole("heading", { name: "已成功" })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("Agent 调用了 finish，声明任务已完成")).toBeVisible();
  await expect(page.getByText("未配置验证", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: "下载 workspace.zip" })).toBeVisible();

  await page.getByRole("button", { name: "浏览产物文件" }).click();
  await expect(page.getByTestId("context-panel")).toBeVisible();
  await expect(page.getByLabel("产物文件树")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("4 个文件")).toBeVisible();
  await page.getByRole("button", { name: /result\.py/ }).click();
  await expect(page.getByText("src/result.py", { exact: true })).toBeVisible();
  await expect(page.getByText("只读", { exact: false })).toBeVisible();

  await page.getByRole("tab", { name: "Browser" }).click();
  await expect(page.getByText("Browser 未启用")).toBeVisible();
  await expect(page.getByText("未通过安全 gate", { exact: false })).toBeVisible();
  await page.getByRole("tab", { name: "Diff" }).click();
  await expect(page.getByText("后端没有权威 diff 契约", { exact: false })).toBeVisible();

  await assertNoOverflow(page);
  expect(browserErrors).toEqual([]);
  const screenshotDir = path.resolve("tests", "e2e", "screenshots", "real-api");
  await mkdir(screenshotDir, { recursive: true });
  await page.screenshot({
    path: path.join(screenshotDir, `success-files-${testInfo.project.name}.png`),
    fullPage: true,
    animations: "disabled",
  });
});

test("公开 Git 创建真实返回 503 能力边界", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("任务指令").fill("检查公开 Git 仓库");
  await page.getByRole("button", { name: /公开 Git/ }).click();
  await page.getByLabel("仓库地址").fill("https://github.com/octo/repo.git");
  await page.getByRole("button", { name: "创建任务" }).click();

  await expect(page.getByRole("alert")).toContainText("未配置通过 M9-0 验收的 Git 受控出口");
  await expect(page.getByText("重试将复用同一 Idempotency-Key", { exact: false })).toBeVisible();
  await expect(page).toHaveURL(/\/$/);
});

test("真实运行中任务可取消，Files 不可用且不会请求 artifact", async ({ page }) => {
  const artifactRequests: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/artifacts/workspace.zip")) artifactRequests.push(request.url());
  });

  await createEmptyTask(page, "E2E 取消：保持运行直到用户取消");
  await expect(page.getByText("运行中", { exact: true }).first()).toBeVisible({ timeout: 10_000 });
  await page.getByRole("button", { name: "工作上下文" }).click();
  await page.getByRole("tab", { name: "Files" }).click();
  await expect(page.getByText("Files 未启用")).toBeVisible();
  await expect(page.getByText("后端没有运行中工作区读取 API", { exact: false })).toBeVisible();
  expect(artifactRequests).toEqual([]);
  await page.keyboard.press("Escape");

  await page.getByRole("button", { name: /取消任务/ }).click();
  await expect(page.getByRole("heading", { name: "已取消" })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("Agent 未声明完成", { exact: false })).toBeVisible();
  expect(artifactRequests).toEqual([]);
});

test("真实失败终态提供可执行恢复动作，artifact 端点返回 409", async ({ page }) => {
  await createEmptyTask(page, "E2E 失败：模拟 provider 故障");
  await expect(page.getByRole("heading", { name: "已失败" })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("Agent 未声明完成", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: "以相同指令新建任务" })).toBeVisible();
  await expect(page.getByRole("button", { name: "返回首页" })).toBeVisible();

  const taskId = new URL(page.url()).pathname.split("/").pop();
  const artifact = await page.request.get(`/tasks/${taskId}/artifacts/workspace.zip`);
  expect(artifact.status()).toBe(409);
  expect(await artifact.json()).toMatchObject({ error: { code: "invalid_state" } });
});

test("真实后端按 Idempotency-Key 去重创建请求", async ({ request }) => {
  const key = `playwright-${Date.now()}`;
  const submit = () => request.post("/tasks", {
    headers: { "Idempotency-Key": key },
    multipart: { task: "E2E 成功：验证幂等创建" },
  });
  const first = await submit();
  const second = await submit();
  expect(first.status()).toBe(202);
  expect(second.status()).toBe(202);
  expect((await first.json()).task_id).toBe((await second.json()).task_id);
});

test("ZIP 来源通过真实 multipart 注入并完成", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("任务指令").fill("E2E 成功：使用上传 ZIP");
  await page.getByRole("button", { name: /上传 ZIP/ }).click();
  await page.locator("#xr-zip-input").setInputFiles({
    name: "workspace.zip",
    mimeType: "application/zip",
    buffer: Buffer.from("UEsDBBQAAAAIAFOf/VzYAMplEQAAAA8AAAAKAAAAc3JjL2FwcC5weSsoyswr0VDPSM3JyVfX5AIAUEsBAhQAFAAAAAgAU5/9XNgAymURAAAADwAAAAoAAAAAAAAAAAAAAIABAAAAAHNyYy9hcHAucHlQSwUGAAAAAAEAAQA4AAAAOQAAAAAA", "base64"),
  });
  await page.getByRole("button", { name: "创建任务" }).click();
  await expect(page.getByRole("heading", { name: "已成功" })).toBeVisible({ timeout: 20_000 });
});
