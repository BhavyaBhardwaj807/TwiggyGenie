// Invoked only by the explicitly approved live verification runner.
import { chromium } from "playwright";
import { randomUUID } from "node:crypto";
import fs from "node:fs";
const replay = process.env.LIVE_REPLAY_FILE
  ? JSON.parse(fs.readFileSync(process.env.LIVE_REPLAY_FILE, "utf8")).turns
  : null;

const cases = process.env.LIVE_CATEGORY_TARGETED === "1" ? [
  ["kuch thanda peena hai"],
  ["something sweet to drink"],
  ["kuch thanda khana hai"],
  ["something refreshing please"],
] : [
  ["mujhe kuch meetha khana h"],
  ["कुछ मीठा खाना है"],
  ["I am craving something sweet"],
  ["kuch teekha khana hai"],
  ["kuch thanda peena hai"],
  ["gulab jamun under 200"],
  ["something sweet but I have a dairy allergy"],
  ["I want something sweet", "actually kuch spicy batao"],
  ["Find zorbiflan mooncake under 500"],
  ["Show something sweet under 1"],
];

function events(body) {
  return body.split("\n\n").flatMap((block) => {
    const type = block.match(/^event: (.+)$/m)?.[1];
    const data = block.match(/^data: (.+)$/m)?.[1];
    return type && data ? [{ type, data: JSON.parse(data).data }] : [];
  });
}

async function main() {
  const browser = await chromium.launch({ channel: process.platform === "win32" ? "chrome" : undefined });
  const results = [];
  try {
    for (const [index, turns] of cases.entries()) {
      const context = await browser.newContext();
      try {
        const page = await context.newPage();
        if (replay) {
          await page.route("**/api/chat/conversations/*/messages", async route => {
            const req = route.request();
            const body = req.postDataJSON();
            const row = replay.find(r => r.input === body.text);
            if (!row) throw Error("Missing replay turn");
            const key = new URL(req.url()).pathname.split("/").at(-2);
            const entries = [["message_start", { message_id: body.message_id }]];
            if (row.recommendations.length)
              entries.push(["recommendations", { items: row.recommendations }]);
            entries.push(["text_delta", { text: row.reply }], ["done", {
              updated: Date.now() / 1000, title: body.text, stage: "BROWSING",
              intent: row.grounded_plan.intent, active_diet: null, pending: null,
            }]);
            const data = entries.map(([type, data], i) =>
              "id: " + i + "\nevent: " + type + "\ndata: " + JSON.stringify({
                type, data, conversation_id: key, correlation_id: body.message_id,
                timestamp: Date.now() / 1000,
              }) + "\n\n").join("");
            await route.fulfill({ status: 200, contentType: "text/event-stream", body: data });
          });
        }
        await page.goto(process.env.LIVE_WEB_URL + "/register");
        await page.getByLabel("Name", { exact: true }).fill("Synthetic verifier");
        await page.getByLabel("Email").fill(randomUUID() + "@example.com");
        await page.getByLabel("Password").fill(randomUUID());
        await page.getByLabel("Diet").selectOption("nonveg");
        await page.getByLabel(/Budget/).fill("1000");
        await page.getByRole("button", { name: "Create account" }).click();
        await page.getByLabel("Delivery address").fill("Synthetic address, Bengaluru");
        await page.getByRole("button", { name: "Start chatting" }).click();
        const box = page.getByLabel("Message Genie");
        await box.waitFor();
        for (const [turnIndex, text] of turns.entries()) {
          await box.fill(text);
          const response = page.waitForResponse(r => r.url().endsWith("/messages"), { timeout: 90000 });
          const start = Date.now();
          await box.press("Enter");
          const res = await response;
          const stream = events(await res.text());
          await page.waitForFunction(() => {
            const el = document.querySelector('[aria-label="Message Genie"]');
            return el && !el.disabled;
          }, null, { timeout: 90000 });
          const expected = stream.filter(e => e.type === "recommendations")
            .flatMap(e => e.data.items || []);
          const turn = page.locator(".turn").filter({
            has: page.getByText(text, { exact: true }),
          }).last();
          await turn.waitFor({ state: "visible", timeout: 15000 });
          if (expected.length)
            await turn.locator(".food").nth(expected.length - 1).waitFor({ state: "visible", timeout: 15000 });
          const cards = await turn.locator(".food").evaluateAll(els => els.map(el => ({
            name: el.querySelector("h3")?.textContent,
            price: el.querySelector(".foodFooter strong")?.textContent,
          })));
          const last = cards;
          results.push({
            case: index + 1, turn: turnIndex + 1, status: res.status(),
            elapsed_ms: Date.now() - start,
            expected_cards: expected.map(x => ({ name: x.dish.name, price: x.dish.price })),
            rendered_cards: last,
            card_match: expected.length === last.length && expected.every((x, i) =>
              x.dish.name === last[i].name && "₹" + x.dish.price === last[i].price),
            rendered_text: await turn.locator(".genie > div > p").first().innerText().catch(() => ""),
            events: stream.map(e => e.type),
          });
        }
      } catch (e) {
        results.push({ case: index + 1, error: e.name });
      } finally {
        await context.close();
      }
    }
  } finally {
    await browser.close();
  }
  process.stdout.write(JSON.stringify(results));
}
main().catch(e => { process.stderr.write(e.name); process.exitCode = 1; });
