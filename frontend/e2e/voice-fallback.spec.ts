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
  await page.getByLabel("Message Genie").fill("Existing");
  await page.route("**/voice/transcribe", (r) =>
    r.fulfill({ json: { text: "yes", language: "en-IN", warnings: [] } }),
  );
  await button(page, "Record voice").click();
  await expect(button(page, "Stop recording")).toBeVisible();
  await page.waitForTimeout(600);
  await button(page, "Stop recording").click();
  await expect(page.getByLabel("Message Genie")).toHaveValue("Existing yes");
  await expect(page.locator(".turn")).toHaveCount(0);
  await page.getByLabel("Message Genie").fill("Find dosa");
  await button(page, "Send message").click();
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
  await expect(button(page, "Enable spoken replies")).toHaveAttribute(
    "aria-pressed",
    "false",
  );
  expect(requests).toBe(0);
  await button(page, "Enable spoken replies").click();
  await send(page, "Order second");
  await expect(page.getByText(/Audio unavailable/)).toBeVisible();
  expect(requests).toBe(1);
  await expect(button(page, "Confirm order")).toBeEnabled();
});

test("autoplay denial, manual replay and history isolation", async ({
  page,
}) => {
  await join(page);
  let calls = 0;
  await page.route("**/voice/synthesize", (route) => {
    calls++;
    return route.fulfill({
      contentType: "audio/wav",
      body: Buffer.from("fixture"),
    });
  });
  await page.evaluate(() => {
    let attempts = 0;
    HTMLMediaElement.prototype.play = async function () {
      if (!attempts++)
        throw new DOMException("Gesture required", "NotAllowedError");
    };
  });
  await button(page, "Enable spoken replies").click();
  await send(page, "Find dosa");
  await expect(page.getByText(/Playback blocked/)).toBeVisible();
  await button(page, "Play response").click();
  await expect(button(page, "Pause response")).toBeVisible();
  expect(calls).toBe(1);
  await page.reload();
  await expect(button(page, "Disable spoken replies")).toBeVisible();
  await expect(page.locator(".food").first()).toBeVisible();
  await send(page, "Find dosa");
  await expect(
    page.getByText(/Playback blocked|Audio unavailable/),
  ).toBeVisible();
  expect(calls).toBe(2);
});

test("compact composer at desktop and phone widths", async ({ page }) => {
  await join(page);
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: width === 1440 ? 900 : 844 });
    const box = page.getByLabel("Message Genie");
    await box.fill("Find me a masala dosa");
    await expect(page.locator("textarea")).toHaveCount(1);
    for (const label of [
      "Record voice",
      "Enable spoken replies",
      "Send message",
    ])
      await expect(button(page, label)).toBeInViewport();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    if (width !== 320)
      await page.screenshot({
        path: "../.bootstrap/composer-" + width + ".png",
      });
  }
});

test("older card double click, conflict, keep and explicit replacement", async ({
  page,
}) => {
  await join(page);
  await send(page, "Find food");
  const cards = page.locator(".turn").first().locator(".food");
  await expect(cards.nth(2)).toBeVisible();
  const first = cards.first(),
    last = cards.last();
  const dish = await first.locator("h3").innerText();
  const venue = await first.locator(".venue").innerText();
  const other = await last.locator("h3").innerText();
  await send(page, "Find dosa");
  let writes = 0;
  page.on("request", (r) => {
    if (r.url().endsWith("/messages")) writes++;
  });
  await first.getByRole("button", { name: "Add" }).evaluate((b) => {
    (b as HTMLElement).click();
    (b as HTMLElement).click();
  });
  await expect(button(page, "Confirm order")).toBeEnabled();
  expect(writes).toBe(1);
  await expect(page.locator(".mine").last()).toHaveText("Add " + dish);
  await last.getByRole("button", { name: "Add" }).click();
  await expect(button(page, "Keep my cart")).toBeEnabled();
  await expect(page.locator(".turn").last()).toContainText(venue);
  await expect(page.locator(".turn").last()).toContainText(other);
  await page.screenshot({ path: "../.bootstrap/conflict-62.png" });
  await button(page, "Keep my cart").click();
  await expect(page.getByText("Your cart is unchanged.")).toBeVisible();
  await last.getByRole("button", { name: "Add" }).click();
  await button(page, "Replace cart").click();
  await expect(button(page, "Confirm order")).toBeEnabled();
  await expect(page.locator(".turn").last()).toContainText(other);
});

test("new replies queue without overlapping or synthesizing twice", async ({
  page,
}) => {
  await join(page);
  const ids: string[] = [];
  await page.route("**/voice/synthesize", (route) => {
    ids.push(route.request().postDataJSON().message_id);
    return route.fulfill({
      contentType: "audio/wav",
      body: Buffer.from("fixture"),
    });
  });
  await page.addInitScript(() => {
    HTMLMediaElement.prototype.play = async function () {
      Reflect.set(window, "track", this);
    };
  });
  await page.reload();
  await button(page, "Enable spoken replies").click();
  await send(page, "Find dosa");
  await expect(button(page, "Pause response")).toBeVisible();
  await send(page, "Find food");
  await expect(page.locator(".turn")).toHaveCount(2);
  expect(ids.length).toBe(1);
  await page.evaluate(() =>
    Reflect.get(window, "track").dispatchEvent(new Event("ended")),
  );
  await expect(
    page.locator(".turn").last().getByLabel("Pause response"),
  ).toBeVisible();
  expect(new Set(ids).size).toBe(2);
  await button(page, "Disable spoken replies").click();
  await expect(button(page, "Pause response")).toHaveCount(0);
  await button(page, "Play response").first().click();
  await expect(button(page, "Pause response")).toBeVisible();
  expect(ids.length).toBe(2);
});
