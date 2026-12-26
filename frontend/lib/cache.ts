import { z } from "zod";
import type { QueryClient } from "@tanstack/react-query";
import type { Cart, Summary, Thread, Turn } from "./types";

export const conversations = "chat/conversations";
// SSR queries must not keep the Node server alive with garbage-collection timers.
export const gcTime = (duration: number) =>
  typeof window === "undefined" ? Infinity : duration;
export function cachePolicy(path: string) {
  if (path === "catalogue")
    return {
      staleTime: 30 * 60_000,
      gcTime: gcTime(60 * 60_000),
      refetchOnWindowFocus: false,
    };
  return { staleTime: path === "me" ? 60_000 : 20_000 };
}

export function refreshPaths(
  client: QueryClient,
  owner: string,
  paths: string[],
) {
  return Promise.all(
    [...new Set(paths)].map((path) =>
      client.invalidateQueries({ queryKey: [owner, path] }),
    ),
  );
}

// A second channel in the sending tab also receives its own broadcast.
let tab: string;
export function notifyTabs(owner: string, paths: string[]) {
  const channel = new BroadcastChannel("twiggy-cart");
  channel.postMessage({ owner, paths, sender: (tab ??= crypto.randomUUID()) });
  channel.close();
}

export function listenForChanges(client: QueryClient, owner: string) {
  const channel = new BroadcastChannel("twiggy-cart");
  channel.onmessage = ({ data }) => {
    if (
      data?.owner === owner &&
      data.sender !== tab &&
      Array.isArray(data.paths)
    )
      void refreshPaths(client, owner, data.paths);
  };
  return () => channel.close();
}

// MCP intentionally omits the address on a basic cart. Only a full
// server preview can supply the address used for checkout validation.
const cartBase = z.object({
  version: z.number().int().nonnegative(),
  restaurant_id: z.string().nullable(),
  items: z.array(
    z.object({
      dish_id: z.string(),
      name: z.string(),
      price: z.number(),
      quantity: z.number().int().positive(),
    }),
  ),
  total: z.number(),
  eta: z.number().nullable(),
  constraints: z.object({
    budget: z.number(),
    diets: z.array(z.string()),
    allergens: z.array(z.string()),
  }),
});
const cartEvent = cartBase.extend({
  saved_bags: z.array(z.object({ name: z.string(), items: cartBase.shape.items })).optional(),
});
const previewEvent = z.object({
  expires: z.number(),
  additional_required: z.boolean(),
  summary: cartEvent.extend({
    address: z.object({
      line: z.string(),
      city: z.string(),
      lat: z.number(),
      lng: z.number(),
    }),
  }),
});

export function streamCart(client: QueryClient, owner: string, data: unknown) {
  const parsed = cartEvent.safeParse(data);
  if (!parsed.success) throw Error("BAD_STREAM");
  const old = client.getQueryData<Cart>([owner, "cart"]);
  if (!old?.address) return false;
  cacheCart(client, owner, { ...parsed.data, address: old.address });
  return true;
}

export function streamPreview(data: unknown) {
  const parsed = previewEvent.safeParse(data);
  if (!parsed.success) throw Error("BAD_STREAM");
  return parsed.data;
}

export function cacheCart(client: QueryClient, owner: string, cart: Cart) {
  const queryKey = [owner, "cart"];
  void client.cancelQueries({ queryKey });
  client.setQueryData<Cart>(queryKey, (old) =>
    old && old.version > cart.version ? old : cart,
  );
}

export function checkpoint(
  client: QueryClient,
  owner: string,
  id: string,
  turn: Turn,
  data: Record<string, unknown>,
  expected: string,
) {
  if (
    typeof data.updated !== "number" ||
    typeof data.title !== "string" ||
    typeof data.stage !== "string" ||
    data.stage === "INTERRUPTED"
  )
    return false;
  const approval =
    data.stage === "AWAITING_APPROVAL" ||
    data.stage === "AWAITING_HIGH_VALUE_APPROVAL";
  const pending = data.pending == null ? null : streamPreview(data.pending);
  if (approval !== Boolean(pending)) return false;
  const queryKey = [owner, conversations + "/" + id];
  const old = client.getQueryData<Thread>(queryKey);
  if ((old?.messages.at(-1)?.id ?? "") !== expected) return false;
  const list = [owner, conversations];
  void client.cancelQueries({ queryKey });
  client.setQueryData<Thread>(queryKey, {
    conversation_id: id,
    stage: data.stage,
    reset_since: old?.reset_since,
    active: {
      diet: typeof data.active_diet === "string" ? data.active_diet : null,
    },
    group: data.group_order,
    pending,
    messages: [
      ...(old?.messages ?? []),
      {
        ...turn,
        order_id: typeof data.order_id === "string" ? data.order_id : undefined,
      },
    ],
  });
  const item = {
    conversation_id: id,
    updated: data.updated,
    title: data.title,
  };
  if (client.getQueryData(list)) {
    void client.cancelQueries({ queryKey: list });
    client.setQueryData<Summary[]>(list, (rows) =>
      [item, ...(rows ?? []).filter((x) => x.conversation_id !== id)].sort(
        (a, b) => b.updated - a.updated,
      ),
    );
  } else void client.invalidateQueries({ queryKey: list });
  return true;
}
