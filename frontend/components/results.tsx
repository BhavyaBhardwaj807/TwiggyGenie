import {
  Check,
  LoaderCircle,
  Plus,
  Star,
  AlertCircle,
  Clock3,
  ShieldCheck,
  Utensils,
  Flame,
} from "lucide-react";
import { useState, useEffect } from "react";
import type { Tool, Recommendation, Preview } from "@/lib/types";
import { useCart, useCatalogue, useMe, diets } from "@/lib/api";
import { validPreview } from "@/lib/cart";
import { Button } from "./ui/button";
const steps: Record<string, string> = {
  view_cart: "Checking your bag",
  search_restaurants: "Searching restaurants",
  get_menu: "Reading the menu",
  add_to_cart: "Adding your dish",
  update_cart_item: "Updating quantity",
  remove_from_cart: "Removing a dish",
  replace_cart_item: "Swapping dishes",
  clear_cart: "Clearing your bag",
  preview_order: "Preparing your preview",
  approve_order: "Checking your second approval",
  place_order: "Placing your approved order",
  track_order: "Tracking your order",
  cancel_order: "Cancelling your order",
};
export function Trace({ tools }: { tools: Tool[] }) {
  if (!tools.length) return null;
  const last = tools.at(-1)!;
  return (
    <details className="trace">
      <summary>
        {last.success === undefined
          ? steps[last.name] + "…"
          : tools.some((x) => !x.success)
            ? "Action needs attention"
            : tools.length +
              " tool " +
              (tools.length === 1 ? "call" : "calls") +
              " completed"}
      </summary>
      {tools.map((x, i) => (
        <div key={i}>
          {x.success === undefined ? (
            <LoaderCircle />
          ) : x.success ? (
            <Check />
          ) : (
            <AlertCircle />
          )}
          <span>
            {steps[x.name] || "Tool"} <code>{x.name}</code>
          </span>
          {x.duration !== undefined && <small>{x.duration} ms</small>}
        </div>
      ))}
    </details>
  );
}
export function Food({
  item,
  onAdd,
}: {
  item: Recommendation;
  onAdd?: () => void;
}) {
  const { dish: d, restaurant: r } = item;
  return (
    <article className="food">
      <div className="spread">
        <span className="venue">
          <Utensils />
          {r.name}
        </span>
        <strong>
          <Star />
          {d.rating}
        </strong>
      </div>
      <h3>{d.name}</h3>
      <div className="row meta">
        <span className={d.veg_type === "veg" ? "green" : ""}>
          {diets[d.veg_type]}
          {d.jain_friendly ? " · Jain" : ""}
        </span>
        <span>
          <Flame /> {d.spice_level}/5
        </span>
        <span>
          <Clock3 /> {d.eta} min
        </span>
      </div>
      <p>
        Listed allergens ·{" "}
        {d.allergens.map((a) => a.replace("_", " ")).join(", ") ||
          "None listed"}
      </p>
      {item.reasons.map((reason) => (
        <small key={reason} className="green">
          {reason}
        </small>
      ))}
      <div className="foodFooter">
        <strong>₹{d.price}</strong>
        <small>{r.is_open ? "Open when checked" : "Closed"}</small>
        <Button
          size="sm"
          variant="outline"
          disabled={!r.is_open || !onAdd}
          onClick={onAdd}
        >
          <Plus /> Add
        </Button>
      </div>
    </article>
  );
}
export function Review({
  p,
  high,
  busy,
  send,
}: {
  p: Preview;
  high: boolean;
  busy: boolean;
  send: (s: string) => void;
}) {
  const c = useCart(),
    cat = useCatalogue().data,
    user = useMe().data,
    [now, tick] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => tick(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const valid = !c.isError && validPreview(p, c.data, user, now),
    s = p.summary;
  return (
    <section className="review">
      <strong className="kicker">
        {high ? "Second approval required" : "Review your order"}
      </strong>
      <h2>{cat?.restaurants.find((r) => r.id === s.restaurant_id)?.name}</h2>
      {s.items.map((x) => (
        <div className="spread" key={x.dish_id}>
          <span>
            {x.quantity} × {x.name}
          </span>
          <b>₹{x.quantity * x.price}</b>
        </div>
      ))}
      <div className="spread payable">
        <b>Payable total</b>
        <b>₹{s.total}</b>
      </div>
      <p>
        {s.address.line}, {s.address.city} · {s.eta} min
      </p>
      <p className="green">
        <ShieldCheck /> {s.constraints.diets.map((d) => diets[d]).join(" · ")}
        {s.constraints.allergens.map((a) => " · No " + a.replace("_", " "))}
      </p>
      <small>
        Simulation only. Check listed allergens. Cross-contact information is
        unavailable.
      </small>
      {p.additional_required && (
        <p className="warning">
          Above ₹2,000.{" "}
          {high
            ? "Approve once more to place this order."
            : "Two separate approvals are needed."}
        </p>
      )}
      {valid ? (
        <p>Review expires in {Math.ceil(p.expires - now / 1000)}s</p>
      ) : (
        <p role="alert">Expired or changed. Review your bag again.</p>
      )}
      <div className="row">
        <Button disabled={busy || !valid} onClick={() => send("Confirm order")}>
          {high
            ? "Confirm again"
            : p.additional_required
              ? "Continue to second approval"
              : "Confirm order"}
        </Button>
        <Button disabled={busy} variant="ghost" onClick={() => send("Not yet")}>
          Not now
        </Button>
      </div>
    </section>
  );
}
