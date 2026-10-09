const { defineConfig } = require("@playwright/test");

const port = 8765;

module.exports = defineConfig({
  testDir: "./tests/e2e",
  testMatch: ["critical-workflows.spec.js", "chat-report-separation.spec.js"],
  fullyParallel: false,
  workers: 1,
  timeout: 45_000,
  expect: {
    timeout: 8_000,
  },
  reporter: [["line"]],
  globalSetup: require.resolve("./tests/e2e/global-setup"),
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    browserName: "chromium",
    channel: "chrome",
    headless: true,
    trace: "off",
    screenshot: "only-on-failure",
    video: "off",
  },
  outputDir: "test-results",
});
