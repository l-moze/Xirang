import { mkdir } from "node:fs/promises";
import path from "node:path";
import { expect, test } from "@playwright/test";

const requiredScenarios = [
  ["first-run", "把一件事交给云端 Agent"],
  ["short-run", "在空工作区实现 FizzBuzz"],
  ["long-run", "把 services/ 下所有模块里残留的 print 调试输出迁移到标准 logging"],
  ["degraded", "定位并修复导致 CI 失败的依赖冲突"],
  ["success-terminal", "统计工作区中各类源码文件的数量与行数"],
  ["failure-terminal", "抓取内部接口文档并生成 OpenAPI 规范文件"],
] as const;

for (const [id, visibleText] of requiredScenarios) {
  test(`${id} 可渲染且没有水平溢出`, async ({ page }, testInfo) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (message.type() === "error") errors.push(message.text());
    });

    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(`/__states/${id}`);
    const main = page.locator("#xr-main");
    await expect(main).toBeVisible();
    await expect(main.getByText(visibleText, { exact: false }).last()).toBeVisible();

    const overflow = await page.evaluate(() => ({
      document: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      body: document.body.scrollWidth - document.body.clientWidth,
    }));
    expect(overflow.document).toBeLessThanOrEqual(1);
    expect(overflow.body).toBeLessThanOrEqual(1);
    expect(errors).toEqual([]);

    const screenshotDir = path.resolve("tests", "e2e", "screenshots", "state-pack");
    await mkdir(screenshotDir, { recursive: true });
    await page.screenshot({
      path: path.join(screenshotDir, `${id}-${testInfo.project.name}.png`),
      fullPage: true,
      animations: "disabled",
    });
  });
}

test("长轨迹包含 168 个因果组并提供关键帧导航", async ({ page }) => {
  await page.goto("/__states/long-run");
  await expect(page.getByText("168 个行动", { exact: false }).first()).toBeVisible();
  await expect(page.getByRole("navigation", { name: "轨迹关键位置" })).toBeVisible();
});

test("工作上下文关闭后焦点返回触发按钮", async ({ page }) => {
  await page.goto("/__states/success-terminal");
  const trigger = page.getByRole("button", { name: "工作上下文" });
  await trigger.click();
  await expect(page.getByTestId("context-panel")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("context-panel")).toBeHidden();
  await expect(trigger).toBeFocused();
});
