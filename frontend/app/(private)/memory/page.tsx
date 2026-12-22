"use client";
import { useState, useContext } from "react";
import { Pencil, Trash2, Plus } from "lucide-react";
import {
  Account,
  api,
  usePrefs,
  useCatalogue,
  explain,
  label,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import type { Catalogue, Pref } from "@/lib/types";
const categories: Record<string, string> = {
  cuisine: "Favourite cuisine",
  dish: "Preferred dish",
  restaurant: "Preferred restaurant",
  spice: "Spice level",
  dislike: "Disliked ingredient",
  spend: "Usual spending range",
  meal: "Frequently ordered meal",
};
function title(p: Pref, c: Catalogue) {
  const name = (id: string) =>
    c.dishes.find((d) => d.id === id)?.name ?? "Unavailable dish";
  if (p.kind === "restaurant")
    return (
      c.restaurants.find((r) => r.id === p.value)?.name ??
      "Unavailable restaurant"
    );
  if (p.kind === "dish") return name(String(p.value));
  if (p.kind === "meal") return (p.value as string[]).map(name).join(" + ");
  if (p.kind === "spend") return "₹" + (p.value as number[]).join(" – ₹");
  return label(String(p.value)) + (p.kind === "spice" ? " / 5" : "");
}
export default function Memory() {
  const owner = useContext(Account),
    prefs = usePrefs(),
    cat = useCatalogue(),
    c = cat.data,
    [current, edit] = useState<Pref | null>(),
    [kind, select] = useState("cuisine"),
    [venue, choose] = useState(""),
    [error, set] = useState(""),
    [saving, lock] = useState(false);
  async function write(method: string, id?: string, value?: Pref["value"]) {
    if (saving) return;
    lock(true);
    set("");
    try {
      await api(
        "me/preferences" + (id ? "/" + id : ""),
        owner,
        method,
        value !== undefined ? { kind, value } : undefined,
      );
      edit(undefined);
    } catch (e) {
      set(explain(e));
    } finally {
      await prefs.refetch();
      lock(false);
    }
  }
  function open(p: Pref | null) {
    set("");
    edit(p);
    select(p?.kind ?? "cuisine");
    choose(
      c?.dishes.find(
        (d) =>
          d.id === (p?.kind === "meal" ? (p.value as string[])[0] : p?.value),
      )?.restaurant_id ?? "",
    );
  }
  return (
    <main className="page">
      <div className="content">
        <small className="kicker">Your taste</small>
        <h1>Personalization &amp; memory</h1>
        <p>
          Genie learns from patterns in at least three delivered orders. Saved
          tastes come first. Your medical restrictions always apply.
        </p>
        <Button onClick={() => open(null)} disabled={!c}>
          <Plus />
          Add preference
        </Button>
        {error && <p role="alert">{error}</p>}
        {current !== undefined && c && (
          <form
            key={current?.id ?? "new"}
            className="panel"
            onSubmit={(e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget),
                values = fd.getAll("value").map(String);
              const value =
                kind === "meal"
                  ? values
                  : kind === "spend"
                    ? values.map(Number)
                    : kind === "spice"
                      ? Number(values[0])
                      : values[0];
              void write(current ? "PUT" : "POST", current?.id, value);
            }}
          >
            <label>
              Category
              <select
                value={kind}
                disabled={!!current}
                onChange={(e) => {
                  select(e.target.value);
                  choose("");
                }}
              >
                {Object.entries(categories).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            {["dish", "meal"].includes(kind) && (
              <label>
                Restaurant
                <select
                  value={venue}
                  required
                  onChange={(e) => choose(e.target.value)}
                >
                  <option value="">Select restaurant</option>
                  {c.restaurants.map((r) => (
                    <option value={r.id} key={r.id}>
                      {r.name} · {r.city}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {kind === "spend" ? (
              <div className="formrow">
                {["Minimum", "Maximum"].map((x, i) => (
                  <label key={x}>
                    {x} ₹
                    <input
                      type="number"
                      min="0"
                      name="value"
                      defaultValue={(current?.value as number[])?.[i]}
                      required
                    />
                  </label>
                ))}
              </div>
            ) : (
              <label>
                {categories[kind]}
                <select
                  key={kind + venue}
                  name="value"
                  required
                  multiple={kind === "meal"}
                  defaultValue={
                    (current?.value as string | string[]) ??
                    (kind === "meal" ? [] : "")
                  }
                >
                  {kind !== "meal" && <option value="">Choose one</option>}
                  {kind === "dish" || kind === "meal"
                    ? c.dishes
                        .filter((d) => d.restaurant_id === venue)
                        .map((d) => (
                          <option value={d.id} key={d.id}>
                            {d.name}
                          </option>
                        ))
                    : kind === "restaurant"
                      ? c.restaurants.map((r) => (
                          <option value={r.id} key={r.id}>
                            {r.name} · {r.city}
                          </option>
                        ))
                      : (kind === "cuisine"
                          ? [...new Set(c.restaurants.map((r) => r.cuisine))]
                          : kind === "dislike"
                            ? c.ingredients
                            : ["0", "1", "2", "3", "4", "5"]
                        ).map((k) => (
                          <option value={k} key={k}>
                            {label(k)}
                          </option>
                        ))}
                </select>
                {kind === "meal" && (
                  <small>Select up to eight dishes from one restaurant.</small>
                )}
              </label>
            )}
            <div className="row">
              <Button disabled={saving}>Save preference</Button>
              <Button
                type="button"
                variant="ghost"
                onClick={() => edit(undefined)}
              >
                Cancel
              </Button>
            </div>
          </form>
        )}
        {prefs.error || cat.error ? (
          <p role="alert">Unable to load memory.</p>
        ) : !c || !prefs.data ? (
          <p>Loading…</p>
        ) : prefs.data.length ? (
          prefs.data.map((p) => (
            <article key={p.id} className="memoryItem">
              <div>
                <small>
                  {categories[p.kind]} ·{" "}
                  {p.source === "explicit"
                    ? "Saved by you"
                    : "Learned from your orders"}
                </small>
                <h3>{title(p, c)}</h3>
              </div>
              <button
                aria-label={"Edit " + title(p, c)}
                onClick={() => {
                  open(p);
                  document.querySelector(".page")?.scrollTo(0, 0);
                }}
              >
                <Pencil />
              </button>
              <button
                disabled={saving}
                aria-label={"Forget " + title(p, c)}
                onClick={() => {
                  if (
                    confirm(
                      "Forget this preference? Genie will stop learning it from past orders.",
                    )
                  )
                    void write("DELETE", p.id);
                }}
              >
                <Trash2 />
              </button>
            </article>
          ))
        ) : (
          <p>No saved preferences yet.</p>
        )}
        <p>
          Deleting a preference stops the same order history from recreating it.
          This won’t delete previous orders.
        </p>
      </div>
    </main>
  );
}
