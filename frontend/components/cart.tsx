"use client";
import {
  ShoppingBag,
  Plus,
  Minus,
  Trash2,
  Clock3,
  ShieldCheck,
  ArrowRight,
  RefreshCw,
} from "lucide-react";
import {
  useCart,
  useMe,
  useCatalogue,
  useData,
  diets,
  explain,
} from "@/lib/api";
import { useEdit } from "@/lib/cart";
import { useUi } from "@/lib/store";
import type { Dish } from "@/lib/types";
import { useState } from "react";
import { Button } from "./ui/button";
export default function CartPanel() {
  const cart = useCart(),
    c = cart.data,
    profile = useMe().data,
    cat = useCatalogue().data,
    show = useUi((s) => s.show),
    { edit, error, busy } = useEdit(),
    [swap, choose] = useState("");
  const menu = useData<Dish[]>(
    swap && c?.restaurant_id
      ? "restaurants/" + c.restaurant_id + "/menu?is_open=true&limit=100"
      : "",
  );
  const venue = cat?.restaurants.find((v) => v.id === c?.restaurant_id),
    limit = c?.constraints.budget ?? profile?.budget ?? 0,
    total = c?.total ?? 0;
  return (
    <div className="cartPanel">
      <header>
        <ShoppingBag />
        <h2>Your bag</h2>
        {!!c?.items.length && (
          <span className="count">
            {c.items.reduce((n, x) => n + x.quantity, 0)}
          </span>
        )}
      </header>
      <div className="cartBody">
        {cart.isError ? (
          <p role="alert">{explain(cart.error)}</p>
        ) : cart.isPending ? (
          <p>Checking your bag…</p>
        ) : !c?.items.length ? (
          <div className="emptyBag">
            <ShoppingBag size={42} strokeWidth={1.3} />
            <h3>Your bag is empty</h3>
            <p>Ask Genie for ideas, then add something you like.</p>
          </div>
        ) : (
          <>
            <div className="spread">
              <h3>{venue?.name}</h3>
              <button disabled={busy} onClick={() => edit("", "DELETE")}>
                Clear
              </button>
            </div>
            {c.items.map((x) => (
              <div className="line" key={x.dish_id}>
                <div className="spread">
                  <strong>{x.name}</strong>
                  <b>₹{x.price * x.quantity}</b>
                </div>
                <small>₹{x.price} each</small>
                <div className="row">
                  <div className="stepper">
                    <button
                      aria-label={"Decrease " + x.name}
                      disabled={busy || x.quantity === 1}
                      onClick={() =>
                        edit("/items/" + x.dish_id, "PUT", {
                          quantity: x.quantity - 1,
                        })
                      }
                    >
                      <Minus />
                    </button>
                    {x.quantity}
                    <button
                      disabled={busy}
                      aria-label={"Increase " + x.name}
                      onClick={() =>
                        edit("/items/" + x.dish_id, "PUT", {
                          quantity: x.quantity + 1,
                        })
                      }
                    >
                      <Plus />
                    </button>
                  </div>
                  <button
                    disabled={busy}
                    aria-label={"Replace " + x.name}
                    onClick={() => choose(swap === x.dish_id ? "" : x.dish_id)}
                  >
                    <RefreshCw />
                  </button>
                  <button
                    disabled={busy}
                    aria-label={"Remove " + x.name}
                    onClick={() => edit("/items/" + x.dish_id, "DELETE")}
                  >
                    <Trash2 />
                  </button>
                </div>
                {swap === x.dish_id && (
                  <select
                    aria-label="Replace with"
                    value=""
                    disabled={busy}
                    onChange={(e) => {
                      if (e.target.value) {
                        edit("/items/" + x.dish_id + "/replace", "POST", {
                          dish_id: e.target.value,
                          quantity: x.quantity,
                        });
                        choose("");
                      }
                    }}
                  >
                    <option value="">
                      {menu.isError
                        ? "Menu unavailable"
                        : menu.isPending
                          ? "Loading…"
                          : "Replace with…"}
                    </option>
                    {menu.data
                      ?.filter((d) => d.id !== x.dish_id)
                      .map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.name} · ₹{d.price}
                        </option>
                      ))}
                  </select>
                )}
              </div>
            ))}
            <div className="eta">
              <Clock3 /> Estimated delivery · {c.eta} min
            </div>
          </>
        )}
        {cart.isError && (
          <Button
            variant="outline"
            disabled={busy}
            onClick={() => edit("", "DELETE")}
          >
            Clear bag
          </Button>
        )}
        {error && <p role="alert">{error}</p>}
      </div>
      <div className="bagFoot">
        <div className="safe">
          <strong>
            <ShieldCheck /> Your restrictions
          </strong>
          <p>
            {(c?.constraints.diets ?? [profile?.diet ?? ""])
              .map((x) => diets[x])
              .join(" · ")}
            {(c?.constraints.allergens ?? profile?.allergens ?? []).map(
              (a) => " · No " + a.replace("_", " "),
            )}
          </p>
        </div>
        <div className="spread">
          <span>Budget</span>
          <span>
            ₹{total} / ₹{limit}
          </span>
        </div>
        <progress max={limit || 1} value={total} />
        <div className="spread payable">
          <strong>Total</strong>
          <strong>₹{total}</strong>
        </div>
        <Button
          disabled={!total || busy || cart.isError}
          onClick={() => {
            show(null);
            window.dispatchEvent(new Event("review-cart"));
          }}
        >
          Review order <ArrowRight />
        </Button>
        <small>Simulated delivery · No charges</small>
      </div>
    </div>
  );
}
