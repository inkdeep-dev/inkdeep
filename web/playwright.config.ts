import { defineConfig } from "@playwright/test";

const isCI = Boolean(process.env.CI);

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: isCI,
  retries: isCI ? 2 : 0,
  reporter: isCI ? [["github"], ["list"]] : "list",
  use: {
    baseURL: "http://127.0.0.1:8080",
    channel: "chromium",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command: "uv run uvicorn api.main:app --host 127.0.0.1 --port 8000",
      cwd: "../api",
      url: "http://127.0.0.1:8000/health",
      timeout: 120_000,
      env: {
        INK_DEEP_MODEL: "fake",
        INK_DEEP_STORAGE: "memory",
        INK_DEEP_FAKE_DELAY_MS: "0",
        RATE_LIMIT_ENABLED: "false",
      },
    },
    {
      command: "pnpm dev --host 127.0.0.1 --port 8080 --strictPort",
      url: "http://127.0.0.1:8080",
      timeout: 120_000,
    },
  ],
});
