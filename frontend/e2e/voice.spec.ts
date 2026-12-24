import { test, expect, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { button, join, send } from "./helpers";

const clips = process.env.VOICE_CLIPS || "../.bootstrap/speech";
async function record(page: Page, name: string) {
  const data = readFileSync(clips + "/" + name + ".wav").toString("base64");
  await page.evaluate(async (b) => {
    const context = new AudioContext();
    const source = context.createBufferSource();
    source.buffer = await context.decodeAudioData(
      Uint8Array.from(atob(b), (c) => c.charCodeAt(0)).buffer,
    );
    const mic = context.createMediaStreamDestination();
    source.connect(mic);
    Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
      configurable: true,
      value: async () => {
        await context.resume();
        source.start(context.currentTime + 0.25);
        return mic.stream;
      },
    });
    source.onended = () => {
      setTimeout(() => {
        void context.close();
      }, 500);
    };
  }, data);
  await button(page, "Record voice").click();
  await expect(button(page, "Stop recording")).toBeVisible();
  await page.waitForTimeout(500 + Buffer.from(data, "base64").length / 32);
  const start = Date.now();
  await button(page, "Stop recording").click();
  const box = page.getByLabel("Message Genie");
  await expect(box).not.toHaveValue("", { timeout: 30000 });
  console.log(
    name,
    "stop-to-review",
    Date.now() - start,
    (await box.inputValue()).length,
  );
  return box;
}
async function submit(p: Page) {
  const res = p.waitForResponse((r) => r.url().endsWith("/messages"));
  const start = Date.now();
  await button(p, "Send message").click();
  const r = await res;
  const events = (await r.text())
    .split("\n")
    .filter((s) => s.startsWith("data:"))
    .map((s) => JSON.parse(s.slice(5)));
  const done = events.at(-1);
  console.log(
    "agent",
    Date.now() - start,
    done.data.stage,
    done.data.metrics?.sarvam,
    done.data.metrics?.sarvam_ms,
    done.data.metrics?.total_tokens,
  );
  expect(done.type).toBe("done");
  await expect(p.getByText("Working on your request…")).toHaveCount(0);
  await expect(p).toHaveURL(/chat\//);
  await expect(
    p.locator(".turn").last().locator(".genie p[dir]"),
  ).not.toBeEmpty();
  return events;
}
async function orders(p: Page) {
  const token = await p.evaluate(async () => {
    const res = await fetch("/api/orders", {
      headers: {
        "x-account": Reflect.get(window, "subject"),
        "x-twiggy": "web",
      },
    });
    if (!res.ok) throw Error("orders unavailable");
    return (await res.json()).length;
  });
  return token;
}
async function setup(p: Page) {
  const account = p.waitForRequest((r) => r.url().endsWith("/api/me"));
  await join(p, 3000);
  await p.evaluate(
    (s) => Reflect.set(window, "subject", s),
    (await account).headers()["x-account"],
  );

  await p.evaluate(() => {
    const fetchOrig = window.fetch;
    const metrics: Record<string, number>[] = [];
    Object.assign(window, { metrics });
    window.fetch = async (...args) => {
      const path = String(args[0]),
        t = performance.now(),
        ms = () => Math.round(performance.now() - t);
      if (path.endsWith("/transcribe")) {
        // XMLHttpRequest exposes upload completion independently of response time.
        return new Promise<Response>((resolve, reject) => {
          const xhr = new XMLHttpRequest();
          xhr.open("POST", path);
          new Headers(args[1]?.headers).forEach((v, k) =>
            xhr.setRequestHeader(k, v),
          );
          const entry: Record<string, number> = {
            conversion: performance.getEntriesByName("voice-conversion").at(-1)!
              .duration,
          };
          metrics.push(entry);
          xhr.upload.onload = () => {
            entry.upload = ms();
          };
          xhr.onload = () => {
            entry.sttRoundtrip = ms();
            entry.stt = Number(
              xhr.getResponseHeader("Server-Timing")?.split("=")[1],
            );
            resolve(new Response(xhr.responseText, { status: xhr.status }));
          };
          xhr.onerror = () => reject(Error("upload"));
          xhr.send(args[1]?.body as FormData);
        });
      }
      if (!path.endsWith("/messages")) {
        const r = await fetchOrig(...args);
        if (path.includes("/voice/")) {
          const time = Number(r.headers.get("Server-Timing")?.split("=")[1]);
          metrics.push(
            path.endsWith("transcribe")
              ? { stt: time, sttRoundtrip: ms() }
              : { tts: time, ttsRoundtrip: ms() },
          );
        }
        return r;
      }
      const s: Record<string, number> = {};
      metrics.push(s);
      const n = metrics.filter((s) => "done" in s).length + 1;
      function frame() {
        const rows = document.querySelectorAll(".turn");
        const el = rows[rows.length - 1]?.querySelector(".genie p[dir]");
        if (rows.length >= n && el?.textContent && el.getClientRects().length)
          s.visible = ms();
        else if (ms() < 60000) requestAnimationFrame(frame);
      }
      const r = await fetchOrig(...args);
      requestAnimationFrame(frame);
      let buf = "";
      const decoder = new TextDecoder();
      return new Response(
        r.body!.pipeThrough(
          new TransformStream({
            transform(chunk, c) {
              buf += decoder.decode(chunk, { stream: true });
              if (buf.includes("\n\n")) s.first ??= ms();
              if (buf.includes('"type":"done"')) s.done ??= ms();
              c.enqueue(chunk);
            },
          }),
        ),
        { headers: r.headers, status: r.status },
      );
    };
  });
}
test("live voice discovery through persisted checkout", async ({ page: p }) => {
  test.setTimeout(240000);
  await setup(p);
  let syntheses = 0;
  p.on("request", (r) => {
    if (r.url().endsWith("/voice/synthesize")) syntheses++;
  });
  await button(p, "Enable spoken replies").click();
  const begin = Date.now();
  const box = await record(p, "dosa");
  await expect(box).toHaveValue(/डोसा|dosa/i);
  await expect(p.locator(".turn")).toHaveCount(0);
  await p.screenshot({ path: "../screenshots/voice-draft.png" });
  const ev = await submit(p);
  expect(ev.at(-1).data.metrics.llm_requests).toBeGreaterThan(0);
  expect(ev.at(-1).data.metrics.sarvam).toBe("translated");
  await expect(p.locator(".food").first()).toBeVisible();
  const play = Date.now();

  await expect(button(p, "Pause response")).toBeVisible();
  console.log("playable", Date.now() - play, "total", Date.now() - begin);
  await p.screenshot({ path: "../.bootstrap/playing-62.png" });
  await button(p, "Pause response").click();
  await button(p, "Resume response").click();
  await button(p, "Disable spoken replies").click();
  await expect(button(p, "Pause response")).toHaveCount(0);
  await button(p, "Play response").first().click();
  await expect(button(p, "Pause response")).toBeVisible();
  await button(p, "Stop response").click();
  expect(syntheses).toBe(1);
  await p.screenshot({ path: "../screenshots/voice-response.png" });
  await record(p, "first");
  await submit(p);
  await expect(button(p, "Confirm order")).toBeEnabled();
  await record(p, "qty");
  const changed = await submit(p);
  expect(
    changed.find((e: { type: string }) => e.type === "order_preview").data
      .summary.items[0].quantity,
  ).toBe(2);
  await record(p, "review");
  await submit(p);
  await expect(button(p, "Confirm order")).toBeEnabled();
  expect(await orders(p)).toBe(0);
  await record(p, "yes");
  expect(await orders(p)).toBe(0);
  await submit(p);
  await expect(p.getByText("Track simulated delivery")).toBeVisible();
  expect(await orders(p)).toBe(1);
  console.log(
    "metrics",
    JSON.stringify(await p.evaluate(() => Reflect.get(window, "metrics"))),
  );
  await p.getByText("Track simulated delivery").click();
  await expect(p).toHaveURL(/orders\//);
});
test("live high value and rejection", async ({ page: p }) => {
  test.setTimeout(180000);
  await setup(p);
  await record(p, "six");
  await submit(p);
  await expect(button(p, "Continue to second approval")).toBeEnabled();
  await record(p, "no");
  await submit(p);
  expect(await orders(p)).toBe(0);
  await send(p, "Review my cart");
  await button(p, "Play response").last().click();
  await expect(button(p, "Pause response")).toBeVisible();
  expect(await orders(p)).toBe(0);
  await button(p, "Continue to second approval").click();
  await expect(button(p, "Confirm again")).toBeEnabled();
  expect(await orders(p)).toBe(0);
  await button(p, "Confirm again").click();
  await expect(p.getByText("Track simulated delivery")).toBeVisible();
  expect(await orders(p)).toBe(1);
});
