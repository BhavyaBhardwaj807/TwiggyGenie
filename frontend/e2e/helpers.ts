import { expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
export const button = (page: Page, name: string | RegExp) =>
  page.getByRole("button", { name, exact: typeof name === "string" });
export async function join(page: Page, budget = 1500) {
  const email = randomUUID() + "@example.com",
    password = randomUUID();
  await page.goto("/register");
  await page.getByLabel("Name", { exact: true }).fill("Asha");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByLabel(/Budget/).fill(String(budget));
  await button(page, "Create account").click();
  await page.getByLabel("Delivery address").fill("12 Lake Road, Bengaluru");
  await page.getByLabel("Peanut", { exact: true }).check();
  await button(page, "Start chatting").click();
  await expect(page.locator(".welcome")).toBeVisible();
  return { email, password };
}
export async function send(p: Page, text: string) {
  const box = p.getByLabel("Message Genie");
  await box.fill(text);
  const response = p.waitForResponse((r) => r.url().endsWith("/messages"), {
    timeout: 90000,
  });
  await box.press("Enter");
  const res = await response;
  expect(res.status()).toBe(200);
  const data = await res.text();
  await expect(p).toHaveURL(/chat\//);
  await expect(box).toBeEnabled();
  return data;
}
export const shot = (p: Page, name: string) =>
  p.screenshot({
    path: "../screenshots/" + name + ".png",
    animations: "disabled",
  });
