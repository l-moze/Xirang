import { defineConfig, devices } from "@playwright/test";

// UI-0 标杆状态包与 UI-1 真实 API 共用 Vite；UI-1 后端由仓库真实
// FastAPI composition root 启动，仅在 LLM/Sandbox 外部端口注入可编程 Fake。
export default defineConfig({
  testDir: "tests/e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  outputDir: "../tmp/playwright-artifacts",
  use: {
    baseURL: "http://127.0.0.1:15173",
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
    {
      name: "narrow",
      use: { ...devices["Desktop Chrome"], viewport: { width: 390, height: 844 } },
    },
  ],
  webServer: [
    {
      command: "set XIRANG_API_TARGET=http://127.0.0.1:18787&& pnpm exec vite --port 15173 --strictPort",
      url: "http://127.0.0.1:15173",
      reuseExistingServer: process.env.PLAYWRIGHT_REUSE_SERVER === "1",
      timeout: 60_000,
    },
    {
      command: "set PYTHONDONTWRITEBYTECODE=1&& set XIRANG_E2E_API_PORT=18787&& \"F:/code/Xirang/.venv/Scripts/python.exe\" \"F:/code/Xirang/frontend/tests/e2e/server.py\"",
      url: "http://127.0.0.1:18787/health",
      reuseExistingServer: process.env.PLAYWRIGHT_REUSE_SERVER === "1",
      timeout: 60_000,
    },
  ],
});
