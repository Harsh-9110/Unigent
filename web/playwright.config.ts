import { defineConfig } from "@playwright/test";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
const store = (process.env.UNIGENT_E2E_STORE ??= mkdtempSync(
  join(tmpdir(), "unigent-test-"),
));
const baseURL = "http://127.0.0.1:8174";
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  timeout: 45000,
  use: {
    baseURL,
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command:
        "uv run --locked uvicorn src.api.app:local --factory --host 127.0.0.1 --port 8174",
      cwd: "..",
      env: { STORE: store, INPUT: "", SEED: "42", DEMO_MODE: "0" },
      url: baseURL + "/api/session",
    },
    {
      command:
        "uv run --locked python -m http.server 8175 --bind 127.0.0.1 --directory web/dist-demo",
      cwd: "..",
      url: "http://127.0.0.1:8175",
    },
  ],
});
