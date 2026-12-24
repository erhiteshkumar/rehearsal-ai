import { defineConfig } from "@playwright/test";

const baseURL = process.env.TEST_BASE_URL || "http://127.0.0.1:3000";
export default defineConfig({
  testDir: "./tests/e2e",
  use: { baseURL, channel: process.env.PLAYWRIGHT_CHANNEL },
  webServer: process.env.TEST_BASE_URL ? undefined : {
    command: process.env.TEST_DEV ? "npm run dev" : "npm start",
    url: baseURL + "/api/health",
    timeout: 60000,
  },
});
