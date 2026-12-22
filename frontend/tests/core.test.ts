import { it, expect } from "vitest";
import { readEvents } from "@/lib/sse";
import { allowed, safeOrigin } from "@/lib/security";
import { validPreview } from "@/lib/cart";
import type { Cart, Profile } from "@/lib/types";
function event(type: string, id: string, data: object = {}, key = "c") {
  return (
    "id: " +
    id +
    "\r\nevent: " +
    type +
    "\r\ndata: " +
    JSON.stringify({
      type,
      data,
      timestamp: 2,
      correlation_id: "r",
      conversation_id: key,
    }).replace(',"timestamp"', ',\r\ndata: "timestamp"') +
    "\r\n\r\n"
  );
}
const first = event("message_start", "1", { message_id: "m" }),
  delta = event("text_delta", "2", { text: "भाई ₹300 • kuch teekha" }),
  last = event("done", "3");
async function parse(s: string, n = 10000) {
  const bytes = new TextEncoder().encode(s),
    out: unknown[] = [];
  await readEvents(
    new ReadableStream({
      start(c) {
        for (let i = 0; i < bytes.length; i += n)
          c.enqueue(bytes.slice(i, i + n));
        c.close();
      },
    }),
    "c",
    "m",
    (e) => out.push(e.data),
  );
  return out;
}
it.each([1, 3, 5000])(
  "handles split UTF-8, multiline, duplicates and batches %i",
  async (n) =>
    expect(await parse(first + delta + delta + last, n)).toEqual([
      { message_id: "m" },
      { text: "भाई ₹300 • kuch teekha" },
      {},
    ]),
);
it("rejects crossed conversations", async () => {
  await expect(parse(first + event("done", "9", {}, "b"))).rejects.toThrow(
    "BAD_STREAM",
  );
});
it("requires done", async () => {
  await expect(parse(first)).rejects.toThrow("INTERRUPTED");
});
it("rejects malformed data", async () => {
  await expect(parse(first + "data:{\n\n")).rejects.toThrow("BAD_STREAM");
});
it("protects cookies and checkout paths", () => {
  expect(allowed("orders", "POST")).toBe(false);
  expect(allowed("orders/approve", "POST")).toBe(false);
  expect(allowed("eval/token", "POST")).toBe(false);
  expect(allowed("me/preferences", "GET")).toBe(true);
  expect(safeOrigin("https://evil", "https://app", "web")).toBe(false);
  expect(safeOrigin(null, "https://app", "web")).toBe(false);
});
it("checks cart version address amount and expiry", () => {
  const c = {
    total: 343,
    constraints: { budget: 500, diets: ["veg"], allergens: ["dairy"] },
    version: 1,
    address: { city: "Pune", line: "Home" },
  } as Cart;
  const p = { summary: c, expires: 20, additional_required: false },
    me = { address: c.address, diet: "veg", allergens: ["dairy"] } as Profile;
  expect(validPreview(p, c, { ...me, allergens: ["peanut"] }, 100)).toBe(false);
  expect(
    validPreview(p, c, { ...me, address: { ...me.address, lat: 5 } }, 100),
  ).toBe(false);
  expect(validPreview(p, c, me, 100)).toBe(true);
  expect(validPreview(p, c, me, 20000)).toBe(false);
  expect(validPreview(p, { ...c, version: 2 }, me, 100)).toBe(false);
  expect(validPreview(p, { ...c, total: 500 }, me, 100)).toBe(false);
});
