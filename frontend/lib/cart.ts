import { useContext, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { Cart, Preview, Profile } from "./types";
import { Account, api, explain } from "./api";
import { useUi } from "./store";
export function validPreview(
  p: Preview,
  c?: Cart,
  me?: Profile,
  now = Date.now(),
) {
  return (
    !!c &&
    !!me &&
    p.expires * 1000 > now &&
    c.version === p.summary.version &&
    c.total === p.summary.total &&
    me.address.city === p.summary.address.city &&
    me.address.line === p.summary.address.line &&
    me.address.lat === p.summary.address.lat &&
    me.address.lng === p.summary.address.lng &&
    c.constraints.budget === p.summary.constraints.budget &&
    p.summary.constraints.diets.includes(me.diet) &&
    me.allergens.every((a) => p.summary.constraints.allergens.includes(a)) &&
    (["diets", "allergens"] as const).every(
      (k) =>
        c.constraints[k].length === p.summary.constraints[k].length &&
        c.constraints[k].every((v) => p.summary.constraints[k].includes(v)),
    )
  );
}
export function useEdit() {
  const owner = useContext(Account),
    qc = useQueryClient(),
    [error, set] = useState(""),
    { busy, lock } = useUi();
  async function edit(path: string, method: string, data?: unknown) {
    if (useUi.getState().busy) return;
    lock(true);
    set("");
    try {
      const c = await api<Cart>("cart" + path, owner, method, data);
      qc.setQueryData([owner, "cart"], c);
      const channel = new BroadcastChannel("twiggy-cart");
      channel.postMessage("updated");
      channel.close();
    } catch (e) {
      set(explain(e));
    } finally {
      await qc.invalidateQueries({ queryKey: [owner, "cart"] });
      lock(false);
    }
  }
  return { edit, busy, error };
}
