import { defineConfig } from "@playwright/test";

// Full-stack e2e: Playwright boots BOTH servers, then drives the real UI against
// the real API. The uvicorn server serves the aegis SSE API (mock LLM, offline);
// `vite preview` serves the production build of the TypeScript/React client on
// :5173 (an origin the API's CORS allow-list already permits).
export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "on-first-retry",
  },
  webServer: [
    {
      command: "uvicorn aegis.api:app --port 8000",
      url: "http://127.0.0.1:8000/healthz",
      cwd: "..",
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
    {
      command: "npm run build && npm run preview -- --host 127.0.0.1 --port 5173 --strictPort",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
});
