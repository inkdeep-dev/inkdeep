import { defineConfig } from "@playwright/test";

import { NO_MODEL_API_URL } from "./e2e/targets";

const isCI = Boolean(process.env.CI);
const noModelPort = new URL(NO_MODEL_API_URL).port;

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
        // Pin the run length to the code defaults so a developer's `api/.env`
        // cannot change the adventure these specs walk through.
        MAX_FLOORS: "15",
        MAX_REROLLS: "3",
        // A fixed seed makes the dice, loot, and encounter ids identical on
        // every run, so a full adventure cannot die to an unlucky roll.
        INK_DEEP_RNG_SEED: "160",
      },
    },
    {
      // Deliberately credential free: every model-backed route answers 503 so
      // the missing-configuration flow can be exercised end to end. The empty
      // values stop `api/.env` from being picked up.
      command: `uv run uvicorn api.main:app --host 127.0.0.1 --port ${noModelPort}`,
      cwd: "../api",
      url: `${NO_MODEL_API_URL}/health`,
      timeout: 120_000,
      env: {
        INK_DEEP_MODEL: "auto",
        INK_DEEP_STORAGE: "memory",
        RATE_LIMIT_ENABLED: "false",
        OPENAI_API_KEY: "",
        GOOGLE_API_KEY: "",
      },
    },
    {
      command: "pnpm dev --host 127.0.0.1 --port 8080 --strictPort",
      url: "http://127.0.0.1:8080",
      timeout: 120_000,
    },
  ],
});
