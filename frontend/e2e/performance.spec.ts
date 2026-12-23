import { test, expect } from "@playwright/test";
import { join } from "./helpers";

test("browser chat measurements", async ({ page }) => {
  test.setTimeout(240000);
  await page.addInitScript(() => {
    const perform = window.fetch;
    const samples: Record<string, number>[] = [];
    Object.assign(window, { samples });
    window.fetch = async (...args) => {
      if (!String(args[0]).endsWith("/messages")) return perform(...args);
      const start = performance.now(),
        mark = () => Math.round(performance.now() - start);
      const sample: Record<string, number> = {};
      samples.push(sample);
      const observe = () => {
        const rows = document.querySelectorAll(".turn");
        const p = rows[rows.length - 1]?.querySelector(".genie p[dir]");
        if (
          rows.length >= samples.length &&
          p?.textContent?.trim() &&
          p.getClientRects().length
        ) {
          sample.visible = mark();
        } else if (mark() < 30000) requestAnimationFrame(observe);
      };
      requestAnimationFrame(observe);
      const r = await perform(...args);
      const decoder = new TextDecoder();
      let buffer = "";
      const stream = r.body!.pipeThrough(
        new TransformStream({
          transform(chunk, controller) {
            buffer += decoder.decode(chunk, { stream: true });
            if (/\r?\n\r?\n/.test(buffer)) sample.event ??= mark();
            if (/"type"\s*:\s*"done"/.test(buffer)) sample.done ??= mark();
            controller.enqueue(chunk);
          },
        }),
      );
      return new Response(stream, { headers: r.headers, status: r.status });
    };
  });
  const counts: Record<string, number> = {};
  page.on("request", (r) => {
    const path = new URL(r.url()).pathname;
    if (path.startsWith("/api/") && r.method() === "GET") {
      const key = path.replace(/conversations\/[^/]+/, "conversations/detail");
      counts[key] = (counts[key] || 0) + 1;
    }
  });
  await join(page);
  await page.waitForLoadState("networkidle");
  console.log("onboarding", JSON.stringify(counts));
  for (const key in counts) delete counts[key];
  for (let i = 0; i < 5; i++) {
    await page.getByLabel("Message Genie").fill("Find dosa");
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page).toHaveURL(/chat\//, { timeout: 30000 });
    await expect(page.locator(".turn")).toHaveCount(i + 1, { timeout: 15000 });
    await expect(
      page.locator(".turn").last().locator(".food").first(),
    ).toBeVisible();
    await expect(page.getByText("Working on your request…")).toHaveCount(0);
    await page.waitForTimeout(600);
  }
  const samples = await page.evaluate(() => Reflect.get(window, "samples"));
  console.log("chat", JSON.stringify({ counts, samples }));
  expect(samples).toHaveLength(5);
  for (const sample of samples)
    for (const key of ["event", "visible", "done"])
      expect(sample[key]).toBeGreaterThan(0);
});
