import { test, expect } from "@playwright/test";
import { join, send } from "./helpers";
test("live Sarvam and AI Credits", async ({ page }) => {
  await join(page);
  const stream = await send(page, "Bhai, mujhe dosa dikhao");
  const events = stream
    .split("\n")
    .filter((l) => l.startsWith("data:"))
    .map((l) => JSON.parse(l.slice(5)));
  const stats = events.find((e) => e.type === "done")?.data.metrics;
  console.log(
    stats?.sarvam,
    stats?.llm_requests,
    stats?.total_tokens,
    events.map((e) => e.type),
  );
  expect(stats?.sarvam).toBe("translated");
  expect(stats.llm_requests).toBeGreaterThan(0);
  expect(stats.total_tokens).toBeGreaterThan(0);
  const card = page.locator(".food").first();
  await expect(card).toBeVisible();
  await card.getByRole("button", { name: "Add" }).click();
  await page.getByRole("button", { name: "Confirm order" }).click();
  await page.getByText("Track simulated delivery").click();
  await expect(
    page.getByRole("button", { name: "Cancel order" }),
  ).toBeVisible();
});
