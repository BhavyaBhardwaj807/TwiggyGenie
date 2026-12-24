import { test, expect } from "@playwright/test";
import { join, button, send } from "./helpers";

test("denied or missing microphone and failed speech leave text usable", async ({
  page,
}) => {
  await join(page);
  await page.evaluate(() =>
    Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
      configurable: true,
      value: () =>
        Promise.reject(new DOMException("Denied", "NotAllowedError")),
    }),
  );
  await button(page, "Record voice").click();
  await expect(page.getByText(/Microphone unavailable/)).toBeVisible();
  await button(page, "Cancel").click();
  await page.evaluate(() =>
    Object.defineProperty(window, "MediaRecorder", { value: undefined }),
  );
  await button(page, "Record voice").click();
  await expect(page.getByText(/Microphone unavailable/)).toBeVisible();
  await button(page, "Cancel").click();
  await send(page, "Find dosa");
  await page.route("**/voice/synthesize", (r) => r.abort());
  await button(page, "Play response").first().click();
  await expect(page.getByText(/Audio unavailable/)).toBeVisible();
  await send(page, "Order second");
  await expect(button(page, "Confirm order")).toBeEnabled();
});

test("cancel stops tracks and reviewed text is never sent automatically", async ({
  page,
}) => {
  await join(page);
  await page.evaluate(() => {
    const ctx = new AudioContext(),
      oscillator = ctx.createOscillator(),
      dest = ctx.createMediaStreamDestination();
    oscillator.connect(dest);
    oscillator.start();
    Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
      value: async () => {
        const stream = dest.stream.clone();
        Reflect.set(window, "micTrack", stream.getTracks()[0]);
        return stream;
      },
    });
  });
  await button(page, "Record voice").click();
  await button(page, "Cancel").click();
  await expect
    .poll(() => page.evaluate(() => Reflect.get(window, "micTrack").readyState))
    .toBe("ended");
  await page.route("**/voice/transcribe", (r) =>
    r.fulfill({ json: { text: "yes", language: "en-IN", warnings: [] } }),
  );
  await button(page, "Record voice").click();
  await expect(button(page, "Stop recording")).toBeVisible();
  await page.waitForTimeout(600);
  await button(page, "Stop recording").click();
  await expect(page.getByLabel("Review transcript")).toHaveValue("yes");
  await expect(page.locator(".turn")).toHaveCount(0);
  await page.getByLabel("Review transcript").fill("Find dosa");
  await button(page, "Send reviewed transcript").click();
  await expect(page.locator(".food").first()).toBeVisible();
});

test("automatic playback needs opt-in and never places orders", async ({
  page,
}) => {
  await join(page);
  let requests = 0;
  await page.route("**/voice/synthesize", (route) => {
    requests++;
    return route.abort();
  });
  await send(page, "Find dosa");
  await expect(page.getByLabel("Read new replies aloud")).not.toBeChecked();
  expect(requests).toBe(0);
  await page.getByLabel("Read new replies aloud").check();
  await send(page, "Order second");
  await expect(page.getByText(/Audio unavailable/)).toBeVisible();
  expect(requests).toBe(1);
  await expect(button(page, "Confirm order")).toBeEnabled();
});
