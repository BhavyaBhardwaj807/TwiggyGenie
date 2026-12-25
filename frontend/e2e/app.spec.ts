import { test, expect } from "@playwright/test";
import { button, join, send, shot } from "./helpers";
test("A · catalogue through tracking", async ({ page: p }) => {
  await p.goto("/");
  await p
    .locator("img")
    .first()
    .evaluate((x: HTMLImageElement) => x.decode());
  await shot(p, "landing-desktop");
  await join(p);
  await shot(p, "workspace");
  await send(p, "Find dosa");
  const card = p.locator(".food").first();
  await expect(card).toBeVisible();
  await shot(p, "recommendations");
  await p.locator("summary").first().click();
  await expect(
    p.getByText("search_restaurants", { exact: false }).first(),
  ).toBeVisible();
  await card.getByRole("button", { name: "Add" }).click();
  const confirm = button(p, "Confirm order");
  await expect(confirm).toBeEnabled();
  await button(p, /Increase /).click();
  await expect(confirm).toBeDisabled();
  await button(p, "Review order").click();
  await confirm.last().click();
  await p.getByText("Track simulated delivery").click();
  await expect(p).toHaveURL(/orders\//);
  await expect(button(p, "Cancel order")).toBeVisible();
  await shot(p, "tracking");
  p.once("dialog", (d) => d.accept());
  await button(p, "Cancel order").click();
  await expect(p.getByText("Cancelled", { exact: true }).first()).toBeVisible();
});

test("B · Hinglish reference and quantity", async ({ page: p }) => {
  await join(p);
  await send(p, "Bhai, dosa dikhao, no peanuts under ₹1400");
  await expect(p.locator(".food").nth(1)).toBeVisible();
  await send(p, "Order second");
  await expect(button(p, "Confirm order")).toBeEnabled();
  const data = await send(p, "Haan lekin quantity do kar do");
  expect(data).toContain("peanut");
  expect(data).toContain("1400");
  await expect(button(p, "Confirm order")).toBeEnabled();
  await send(p, "Haan, order kar do");
  await expect(p.getByText("Track simulated delivery")).toBeVisible();
});
test("C · account memory across conversations", async ({ page: p }) => {
  await join(p);
  await p.goto("/memory");
  await button(p, "Add preference").click();
  const choice = p.locator("select[name=value]");
  await choice.selectOption("Chinese");
  await button(p, "Save preference").click();
  await expect(button(p, "Edit Chinese")).toBeVisible();
  await button(p, "New chat").click();
  await button(p, "Find Chinese food near me").click();
  await expect(p.getByLabel("Message Genie")).toHaveValue(
    "Find Chinese food near me",
  );
  await send(p, "Find Chinese food near me");
  await p.goto("/memory");
  await button(p, "Edit Chinese").click();
  await choice.selectOption("Healthy");
  await button(p, "Save preference").click();
  p.once("dialog", (d) => d.accept());
  await button(p, "Forget Healthy").click();
  await expect(button(p, "Edit Healthy")).toHaveCount(0);
  await p.reload();
  await expect(button(p, "Add preference")).toBeVisible();
  await expect(button(p, /Edit Chinese|Edit Healthy/)).toHaveCount(0);
});
test("D · unauthenticated, dietary, budget and ownership boundaries", async ({
  page: p,
}) => {
  await p.goto("/chat");
  await expect(p).toHaveURL(/login/);
  let account = "";
  p.on("request", (r) => {
    if (r.headers()["x-account"]) account = r.headers()["x-account"];
  });
  const user = await join(p, 350);
  const headers = () => ({
    "x-account": account,
    "x-twiggy": "web",
    origin: new URL(p.url()).origin,
  });
  for (const [dish_id, quantity, error] of [
    ["D0010", 1, "ALLERGEN_CONFLICT"],
    ["D0301", 1, "RESTAURANT_CLOSED"],
    ["D0001", 2, "BUDGET_EXCEEDED"],
    ["D0002", 1, "DIET_VIOLATION"],
  ] as const) {
    const r = await p.request.post("/api/cart/items", {
      headers: headers(),
      data: { dish_id, quantity },
    });
    expect(await r.text()).toContain(error);
  }
  await send(p, "Find dosa");
  const path = "/api/chat/conversations/" + p.url().split("/").at(-1);
  await button(p, "Log out").click();
  await expect(p).toHaveURL(/login/);
  await join(p);
  await expect(p.getByText("Find dosa")).toHaveCount(0);
  expect((await p.request.get(path, { headers: headers() })).status()).toBe(
    404,
  );
  await button(p, "Log out").click();
  await p.getByLabel("Email").fill(user.email);
  await p.getByLabel("Password").fill(user.password);
  await button(p, "Log in").click();
  await expect(p.getByText("Find dosa")).toBeVisible();
});
test("D · distinct high-value approval and stale tab", async ({ page: p }) => {
  await join(p, 3000);
  await send(p, "Order six dosas");
  const other = await p.context().newPage();
  await other.goto(p.url());
  const first = "Continue to second approval";
  await expect(button(other, first)).toBeEnabled();
  const capture = p.waitForRequest((r) => r.url().endsWith("/messages"));
  await button(p, first).click();
  const approval = await capture;
  await expect(button(p, "Confirm again")).toBeEnabled();
  await expect(button(other, first)).toHaveCount(0);
  const stale = await other.request.post(approval.url(), {
    headers: {
      origin: new URL(other.url()).origin,
      "x-twiggy": "web",
      "x-account": approval.headers()["x-account"],
    },
    data: { ...approval.postDataJSON(), message_id: "parallel-tab" },
  });
  expect(stale.status()).toBe(409);
  expect(await stale.text()).toContain("STALE_TURN");
  await expect(p.getByText("Track simulated delivery")).toHaveCount(0);
  await button(p, "Confirm again").click();
  await expect(p.getByText("Track simulated delivery")).toBeVisible();
});
test("D · expired preview", async ({ page: p }) => {
  await p.clock.install();
  await join(p, 3000);
  await send(p, "Order six dosas");
  const b = button(p, "Continue to second approval");
  await expect(b).toBeEnabled();
  await p.clock.fastForward(60000);
  await expect(b).toBeDisabled();
});
test("E · tablet and mobile, Unicode history", async ({ page: p }) => {
  await join(p);
  for (const width of [960, 390]) {
    await p.setViewportSize({ width, height: 844 });
    await expect(p.getByLabel("Message Genie")).toBeVisible();
    expect(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await shot(p, width === 960 ? "tablet" : "mobile");
  }
  await button(p, "Navigation").click();
  await expect(button(p, "New chat")).toBeVisible();
  await button(p, "Close").click();
  await button(p, "Bag").click();
  await expect(p.getByRole("dialog")).toBeVisible();
  await button(p, "Close").click();
  const text = "कुछ अच्छा nice dikhao ₹500";
  expect(await send(p, text)).toContain("clarification_required");
  await p.reload();
  await expect(p.getByText(text, { exact: true }).last()).toBeVisible();
  await send(p, "Find dosa");
  await expect(p.locator(".food").first()).toBeVisible();
  await expect(button(p, "Add").first()).toBeEnabled();
  await shot(p, "mobile-chat");
});
test("Browser session expires on next authenticated request", async ({
  page,
}) => {
  await join(page);
  await page.context().clearCookies();
  await page.getByLabel("Message Genie").fill("Find dosa");
  await button(page, "Send message").click();
  await expect(page).toHaveURL(/login/);
});
test("Interrupted response reconciles from the saved conversation", async ({
  page,
}) => {
  await join(page);
  await send(page, "Find dosa");
  let count = 0;
  await page.route("**/messages", async (route) => {
    count++;
    const result = await route.fetch();
    await route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      body: (await result.text()).split("event: done")[0],
    });
  });
  await page
    .locator(".food")
    .first()
    .getByRole("button", { name: "Add" })
    .click();
  await expect(page.getByText(/Reply interrupted/)).toBeVisible();
  await page.reload();
  await expect(button(page, "Confirm order")).toBeEnabled();
  expect(count).toBe(1);
  await expect(page.getByText("Track simulated delivery")).toHaveCount(0);
});

test("rebuild restrictions in the same conversation on desktop and mobile", async ({
  page: p,
}) => {
  await join(p);
  await send(p, "Find dosa");
  const url = p.url();
  const editor = p.locator(".restrictionForm:visible");
  const restrictions = p.locator(".safe:visible");
  async function open() {
    await button(p, "Edit restrictions").click();
    await expect(editor.getByLabel("Dietary preference")).toHaveValue("");
    await expect(editor.getByLabel(/Default budget/)).toHaveValue("");
    await expect(editor.locator("input:checked")).toHaveCount(0);
  }
  await open();
  await button(p, "Cancel").click();
  await expect(restrictions).toContainText("No peanut");
  await open();
  await editor.getByLabel("Dietary preference").selectOption("jain");
  await editor.getByLabel("Soy").check();
  await editor.getByLabel("Remove saved allergies for Peanut").check();
  await editor.getByLabel(/Default budget/).fill("1000");
  await button(p, "Save restrictions").click();
  await expect(restrictions).toContainText("Jain");
  await expect(restrictions).toContainText("No soy");
  await expect(button(p, "Add").first()).toBeDisabled();
  await p.reload();
  await expect(restrictions).toContainText("Jain");
  await p.setViewportSize({ width: 390, height: 844 });
  await button(p, "Bag").click();
  await open();
  await editor.getByLabel("Dietary preference").selectOption("nonveg");
  await editor.getByLabel("No allergies").check();
  await editor.getByLabel("Remove saved allergies for Soy").check();
  await editor.getByLabel(/Default budget/).fill("850");
  await button(p, "Save restrictions").click();
  await expect(editor).toHaveCount(0);
  await expect(p).toHaveURL(url);
  await expect(p.locator(".turn")).toHaveCount(1);
  await send(p, "Show non veg options");
  await expect(
    p.locator(".turn").last().locator(".food").first(),
  ).toContainText("Non-vegetarian");
  await p
    .locator(".turn")
    .last()
    .getByRole("button", { name: "Add", exact: true })
    .first()
    .click();
  await expect(button(p, "Confirm order")).toBeEnabled();

  await p.locator(".mobileTop").getByRole("button", { name: /₹/ }).click();
  await open();
  await editor.getByLabel("Dietary preference").selectOption("veg");
  await editor.getByLabel("No allergies").check();
  await editor.getByLabel(/Default budget/).fill("850");
  await button(p, "Save restrictions").click();
  await expect(editor.getByRole("alert")).toContainText(
    "Your bag is unchanged",
  );
  await button(p, "Clear bag and save").click();
  await expect(editor).toHaveCount(0);
  await expect(button(p, "Confirm order")).toHaveCount(0);
  await button(p, "Bag").click();
  await expect(restrictions).toContainText("Vegetarian");
});

test("separate restaurant bags survive switching and checkout", async ({ page }) => {
  await join(page);
  await send(page, "Find food");
  const cards = page.locator(".turn").first().locator(".food");
  await expect(cards.nth(2)).toBeVisible();
  const first = await cards.first().locator(".venue").innerText();
  const last = await cards.last().locator(".venue").innerText();
  await cards.first().getByRole("button", { name: "Add" }).click();
  await expect(button(page, "Confirm order")).toBeEnabled();
  await cards.last().getByRole("button", { name: "Add" }).click();
  await button(page, "Add to separate bag").click();
  const saved = page.getByRole("region", { name: "Other bags" });
  await expect(saved).toContainText(first);
  await expect(button(page, "Confirm order")).toBeEnabled();
  await page.reload();
  await button(page, "Switch bag").click();
  await expect(saved).toContainText(last);
  await expect(button(page, "Confirm order")).toBeDisabled();
  await button(page, "Review order").click();
  await button(page, "Confirm order").click();
  await expect(page.getByText("Track simulated delivery")).toBeVisible();
  await expect(saved).toContainText(last);
  await button(page, "Switch bag").click();
  await expect(saved).toHaveCount(0);
  await expect(page.locator(".cartBody:visible")).toContainText(last);
});
