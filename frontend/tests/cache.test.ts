import { QueryClient } from "@tanstack/react-query";
import { expect, it } from "vitest";
import {
  cacheCart,
  cachePolicy,
  checkpoint,
  conversations,
  refreshPaths,
  streamCart,
} from "@/lib/cache";
import type { Cart, Thread, Turn } from "@/lib/types";

const turn: Turn = {
  id: "m",
  original: "Find dosa",
  reply: "Options",
  recommendations: [],
  metrics: { tools: [] },
};
const done = {
  updated: 5,
  title: turn.original,
  stage: "BROWSING",
  pending: null,
};

it("does not schedule query garbage collection timers during SSR", () => {
  expect(cachePolicy("catalogue").gcTime).toBe(Infinity);
});

it("applies a committed turn once and isolates account histories", () => {
  const qc = new QueryClient();
  for (const owner of ["a", "b"]) qc.setQueryData([owner, conversations], []);
  const path = conversations + "/c";
  expect(checkpoint(qc, "a", "c", turn, done, "")).toBe(true);
  expect(checkpoint(qc, "a", "c", turn, done, "")).toBe(false);
  expect(checkpoint(qc, "a", "c", turn, { stage: "INTERRUPTED" }, "m")).toBe(
    false,
  );
  expect(qc.getQueryData<Thread>(["a", path])?.messages).toHaveLength(1);
  expect(qc.getQueryData(["b", path])).toBeUndefined();
  expect(qc.getQueryData(["b", conversations])).toEqual([]);
  expect(qc.getQueryData(["a", conversations])).toEqual([
    { conversation_id: "c", updated: 5, title: turn.original },
  ]);
});

it("preserves the latest bag version and scopes stale flags to the owner and resource", async () => {
  const qc = new QueryClient();
  for (const owner of ["a", "b"]) {
    cacheCart(qc, owner, { version: 3 } as Cart);
    qc.setQueryData([owner, "catalogue"], {});
  }
  cacheCart(qc, "a", { version: 2 } as Cart);
  expect(qc.getQueryData(["a", "cart"])).toEqual({ version: 3 });
  await refreshPaths(qc, "a", ["cart"]);
  expect(qc.getQueryState(["a", "cart"])?.isInvalidated).toBe(true);
  expect(qc.getQueryState(["b", "cart"])?.isInvalidated).toBe(false);
  expect(qc.getQueryState(["a", "catalogue"])?.isInvalidated).toBe(false);
  expect(cachePolicy("catalogue").staleTime).toBeGreaterThan(
    cachePolicy("cart").staleTime,
  );
});

it("rejects malformed cart snapshots and incomplete approval checkpoints", () => {
  const qc = new QueryClient();
  expect(() => streamCart(qc, "a", { version: 4 })).toThrow("BAD_STREAM");
  expect(
    checkpoint(qc, "a", "c", turn, { ...done, stage: "AWAITING_APPROVAL" }, ""),
  ).toBe(false);
  expect(qc.getQueryData(["a", conversations + "/c"])).toBeUndefined();
});
