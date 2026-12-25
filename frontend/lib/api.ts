"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext } from "react";
import type { Profile, Catalogue, Cart, Pref } from "./types";
import { cachePolicy, refreshPaths, notifyTabs } from "./cache";
export const Account = createContext("");
const errors: Record<string, string> = {
  INVALID_CREDENTIALS: "Email or password is incorrect.",
  EMAIL_CONFLICT: "That email already has an account.",
  BUDGET_INCREASE: "This exceeds the active budget. Review your bag first.",
  UNSAFE_METADATA:
    "Diet or allergy details are incomplete. Please choose another dish.",
  AGENT_TIMEOUT:
    "Genie timed out. Check your bag and orders before trying again.",
  BUDGET_EXCEEDED: "This would exceed your budget. Try a smaller quantity.",
  ALLERGEN_CONFLICT:
    "This conflicts with a listed allergy. Choose a different dish.",
  DIET_VIOLATION:
    "This dish conflicts with your diet. Choose a compatible dish.",
  RESTAURANT_CLOSED: "This restaurant is closed. Choose an open restaurant.",
  INVALID_QUANTITY: "Choose a valid quantity.",
  RESTAURANT_CONFLICT:
    "Your bag contains food from another restaurant. Clear it first to switch.",
  STALE_RECOMMENDATION:
    "This recommendation changed or expired. Ask for fresh options.",
  DISH_NOT_FOUND:
    "This dish is unavailable for your delivery address. Choose another dish.",
  STALE_TURN: "This conversation changed. Review the latest message.",
  BAG_LIMIT: "You have 10 bags. Remove a saved bag or check out first.",
  CART_CHANGED: "Your bag changed. Review it again.",
  PROFILE_CHANGED: "Your profile changed. Review the order again.",
  CONFIRMATION_EXPIRED: "Review expired. Request a new preview.",
  RATE_LIMITED: "Too many requests. Try again in a minute.",
  LLM_RATE_LIMIT: "Genie is busy. Please try again shortly.",
  UNAVAILABLE: "Connection lost. Check the latest state before trying again.",
  CONVERSATION_BUSY: "Genie is still working on your previous message.",
  ALLERGY_CONFIRMATION_REQUIRED:
    "Your saved allergies changed. Cancel and reopen the editor to review them.",
  INVALID_REQUEST: "Please check the information you entered.",
  INTERRUPTED: "Reply interrupted. Check your bag and orders before retrying.",
  BAD_STREAM: "Could not read the reply. Refresh before trying again.",
  WRITE_OUTCOME_UNKNOWN:
    "Check your bag and orders before repeating this action.",
  CANNOT_CANCEL: "Preparation has started. Cancellation is unavailable.",
  DUPLICATE_MESSAGE: "This message was already received.",
  LANGUAGE_CONFLICT: "Please clarify your restrictions before continuing.",
  ORIGIN_DENIED: "Please use the configured application address.",
};
export function explain(e: unknown) {
  const k = e instanceof Error ? e.message : String(e);
  return (
    errors[k] ??
    (k.startsWith("LLM_")
      ? "The reasoning provider is unavailable. Please try again later."
      : k.startsWith("MCP_")
        ? "Cannot reach the ordering service."
        : "Unable to complete this request. Check the latest state before trying again.")
  );
}
export async function request(
  path: string,
  account = "",
  method = "GET",
  data?: unknown,
  signal?: AbortSignal,
) {
  const r = await fetch("/api/" + path, {
    method,
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "x-twiggy": "web",
      "x-account": account,
    },
    body: data === undefined ? undefined : JSON.stringify(data),
    signal,
    cache: "no-store",
  });
  if (!r.ok) {
    if (r.status === 401 && account) {
      location.replace("/login?expired=1");
    }
    throw Error(
      (await r.json().catch(() => null))?.error?.code ?? "UNAVAILABLE",
    );
  }
  return r;
}
export async function api<T>(
  path: string,
  account = "",
  method = "GET",
  data?: unknown,
): Promise<T> {
  const r = await request(path, account, method, data);
  return r.status === 204 ? (undefined as T) : await r.json();
}
export function useData<T>(path: string, interval?: number) {
  const owner = useContext(Account);
  return useQuery<T>({
    queryKey: [owner, path],
    queryFn: () => api<T>(path, owner),
    ...cachePolicy(path),
    enabled: !!owner && !!path,
    refetchInterval: interval,
  });
}
export function useRefresh() {
  const query = useQueryClient();
  const owner = useContext(Account);
  return (...paths: string[]) => {
    notifyTabs(owner, paths);
    return refreshPaths(query, owner, paths);
  };
}
export const useCart = () => useData<Cart>("cart");
export const useMe = () => useData<Profile>("me");
export const usePrefs = () => useData<Pref[]>("me/preferences");
export const useCatalogue = () => useData<Catalogue>("catalogue");
export const diets: Record<string, string> = {
  veg: "Vegetarian",
  jain: "Jain",
  nonveg: "Non-vegetarian",
  eggetarian: "Eggetarian",
  egg: "Egg",
};
export const label = (s: string) =>
  s.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
