import { defineConfig } from "@playwright/test";
const perf = process.env.CHAT_BENCH;
const voice = process.env.VOICE_LIVE === "1";
const live = !perf && (voice || process.env.LIVE_SMOKE === "1"),
  port = live ? 3125 : 3126,
  baseURL = "http://127.0.0.1:" + port;
const windows = process.platform === "win32";
export default defineConfig({
  testDir: "e2e",
  testMatch: voice
    ? "voice.spec.ts"
    : perf
      ? "performance.spec.ts"
      : live
        ? "live.spec.ts"
        : ["app.spec.ts", "voice-fallback.spec.ts"],
  workers: 1,
  globalSetup: "./e2e/global-setup.ts",
  timeout: 120000,
  expect: { timeout: 25000 },
  use: {
    baseURL,
    channel: windows ? "chrome" : undefined,
    viewport: { width: 1440, height: 960 },
  },
});
