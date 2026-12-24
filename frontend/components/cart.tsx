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
  Account,
  api,
  label,
  useRefresh,
  useCart,
  useMe,
  useCatalogue,
  useData,
  diets,
  explain,
} from "@/lib/api";
import { useEdit } from "@/lib/cart";
import { useUi } from "@/lib/store";
import type { Dish, Profile, Thread } from "@/lib/types";
import { useContext, useState } from "react";
import { useParams } from "next/navigation";
import { Button } from "./ui/button";
function Restrictions({
  profile,
  version,
  conversation,
  expected,
  close,
}: {
  profile: Profile;
  version: number;
  conversation?: string;
  expected: string;
  close: () => void;
}) {
  const owner = useContext(Account),
    refresh = useRefresh();
  const { busy, lock, show } = useUi();
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const [allergies, setAllergies] = useState<string[]>([]);
  const [none, setNone] = useState(false);
  const removed = profile.allergens.filter((a) => !allergies.includes(a));
  const [snapshot] = useState({ version, expected });
  return (
    <form
      className="restrictionForm"
      onChange={() => {
        setError("");
        setConflict(false);
      }}
      onSubmit={async (e) => {
        e.preventDefault();
        if (useUi.getState().busy) return;
        const data = new FormData(e.currentTarget);
        if (!none && !allergies.length) {
          setError("Select your allergies or choose No allergies.");
          return;
        }
        const clear =
          conflict &&
          (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") ===
            "clear";
        const paths = [
          "me",
          "cart",
          ...(conversation ? ["chat/conversations/" + conversation] : []),
        ];
        lock(true);
        setError("");
        try {
          await api("me/restrictions", owner, "PUT", {
            settings: {
              diet: data.get("diet"),
              allergens: allergies,
              budget: Number(data.get("budget")),
            },
            remove_allergens: removed,
            version: snapshot.version,
            conversation_id: conversation,
            expected_turn: snapshot.expected,
            clear_bag: clear,
          });
          await refresh(...paths);
          close();
          show(null);
        } catch (err) {
          const code = err instanceof Error ? err.message : "";
          const incompatible = [
            "ALLERGEN_CONFLICT",
            "DIET_VIOLATION",
            "BUDGET_EXCEEDED",
            "RESTAURANT_CLOSED",
            "UNSAFE_METADATA",
          ].includes(code);
          setConflict(incompatible);
          setError(
            incompatible
              ? "Your bag is unchanged. " +
                  explain(err) +
                  " Remove conflicting items or clear the bag to save."
              : code === "INVALID_REQUEST"
                ? "Choose a diet, confirm allergies and enter a whole budget in rupees."
                : explain(err),
          );
          if (
            [
              "CART_CHANGED",
              "STALE_TURN",
              "ALLERGY_CONFIRMATION_REQUIRED",
            ].includes(code)
          )
            await refresh(...paths);
        } finally {
          lock(false);
        }
      }}
    >
      <div className="spread">
        <h2>Set restrictions</h2>
        <button type="button" disabled={busy} onClick={close}>
          Cancel
        </button>
      </div>
      <p>
        Saving replaces your profile restrictions and resets this chat’s
        filters, group plan and checkout preview. Compatible bag items stay.
      </p>
      <label>
        Dietary preference
        <select name="diet" required defaultValue="">
          <option disabled value="">
            Choose a diet
          </option>
          {Object.entries(diets)
            .filter(([key]) => key !== "egg")
            .map(([key, name]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
        </select>
      </label>
      <fieldset>
        <legend>Medical allergies</legend>
        <div className="choices">
          {[
            "peanut",
            "tree_nut",
            "dairy",
            "egg",
            "soy",
            "gluten",
            "shellfish",
          ].map((key) => (
            <label key={key}>
              <input
                type="checkbox"
                checked={allergies.includes(key)}
                onChange={(e) => {
                  setNone(false);
                  setAllergies(
                    e.target.checked
                      ? [...allergies, key]
                      : allergies.filter((a) => a !== key),
                  );
                }}
              />
              {label(key)}
            </label>
          ))}
          <label>
            <input
              type="checkbox"
              checked={none}
              onChange={(e) => {
                setNone(e.target.checked);
                setAllergies([]);
              }}
            />
            No allergies
          </label>
        </div>
        {(none || allergies.length > 0) && removed.length > 0 && (
          <label key={removed.join(",")} className="removeAllergies">
            <input type="checkbox" required />
            Remove saved allergies for {removed.map(label).join(", ")}
          </label>
        )}
      </fieldset>
      <label>
        Default budget (₹)
        <input
          name="budget"
          type="number"
          min="1"
          max="100000000"
          step="1"
          required
          placeholder="Enter amount"
        />
      </label>
      {error && <p role="alert">{error}</p>}
      <Button type="submit" disabled={busy}>
        Save restrictions
      </Button>
      {conflict && (
        <Button variant="outline" type="submit" value="clear" disabled={busy}>
          Clear bag and save
        </Button>
      )}
    </form>
  );
}

export default function CartPanel() {
  const conversation = useParams<{ id?: string[] }>().id?.[0];
  const thread = useData<Thread>(
    conversation ? "chat/conversations/" + conversation : "",
  ).data;
  const cart = useCart(),
    c = cart.data,
    profile = useMe().data,
    cat = useCatalogue().data,
    show = useUi((s) => s.show),
    { edit, error, busy } = useEdit(),
    [editing, setEditing] = useState(false),
    [swap, choose] = useState("");
  const menu = useData<Dish[]>(
    swap && c?.restaurant_id
      ? "restaurants/" + c.restaurant_id + "/menu?is_open=true&limit=100"
      : "",
  );
  const venue = cat?.restaurants.find((v) => v.id === c?.restaurant_id),
    limit = c?.constraints.budget ?? profile?.budget ?? 0,
    total = c?.total ?? 0;
  const extraDiets = [
    ...new Set([...(c?.constraints.diets ?? []), thread?.active?.diet]),
  ].filter((d): d is string => !!d && d !== profile?.diet);
  const canReplace = !!c && !cart.isError && !c.items.length && !thread?.group;
  if (editing && profile && c)
    return (
      <div className="cartPanel">
        <Restrictions
          key={conversation ?? "new"}
          profile={profile}
          version={c.version}
          conversation={conversation}
          expected={thread?.messages.at(-1)?.id ?? ""}
          close={() => setEditing(false)}
        />
      </div>
    );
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
        {!!c?.saved_bags?.length && (
          <section aria-label="Other bags" className="otherBags">
            <h3>Other bags</h3>
            <small>Each bag checks out separately. Switching saves your current items.</small>
            {c.saved_bags.map((bag, index) => (
              <div key={index}>
                <strong>{bag.name}</strong>
                <p>{bag.items.map(x => x.quantity + " × " + x.name).join(", ")}</p>
                <div className="spread">
                  <Button variant="outline" disabled={busy}
                    onClick={() => edit("/bags", "POST", { index, version: c.version })}>
                    Switch bag
                  </Button>
                  <button disabled={busy} onClick={() => {
                    if (window.confirm("Remove the saved bag from " + bag.name + "?"))
                      edit("/bags", "POST", { index, version: c.version, discard: true });
                  }}>Remove bag</button>
                </div>
              </div>
            ))}
          </section>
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
          <div className="spread">
            <strong>
              <ShieldCheck /> Your restrictions
            </strong>
            <button
              aria-label="Edit restrictions"
              disabled={!profile || !c || busy || (!!conversation && !thread)}
              onClick={() => setEditing(true)}
            >
              Edit
            </button>
          </div>
          <p>
            {diets[profile?.diet ?? ""]}
            {(c?.constraints.allergens ?? profile?.allergens ?? []).map(
              (a) => " · No " + a.replace("_", " "),
            )}
          </p>
          {profile && extraDiets.length > 0 && (
            <p>
              {thread?.group ? "Group" : "Order"} filter ·{" "}
              {extraDiets.map((d) => diets[d]).join(" · ")}
              {canReplace && (
                <button disabled={busy} onClick={() => setEditing(true)}>
                  Reset restrictions
                </button>
              )}
            </p>
          )}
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
