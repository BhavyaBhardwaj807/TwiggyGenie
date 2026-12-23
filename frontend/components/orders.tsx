"use client";
import { useQuery } from "@tanstack/react-query";
import { useContext, useState } from "react";
import {
  api,
  Account,
  explain,
  useCatalogue,
  label,
  useRefresh,
} from "@/lib/api";
import type { Order } from "@/lib/types";
import Link from "next/link";
import { ArrowLeft, ChevronRight, CheckCircle2, Circle } from "lucide-react";
import { Button } from "./ui/button";
const date = (ts: number) =>
  new Date(ts * 1000).toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
export default function Orders({ id }: { id?: string }) {
  const owner = useContext(Account),
    c = useCatalogue().data,
    refresh = useRefresh(),
    [err, set] = useState(""),
    [busy, lock] = useState(false);
  const path = id ? "orders/" + id : "orders",
    orders = useQuery({
      queryKey: [owner, path, "list"],
      queryFn: async () =>
        id ? [await api<Order>(path, owner)] : api<Order[]>(path, owner),
      refetchInterval: (q) =>
        q.state.data?.some(
          (o) => !["DELIVERED", "CANCELLED"].includes(o.status),
        )
          ? 5000
          : false,
    });
  return (
    <main className="page">
      <div className="content">
        {id && (
          <Link href="/orders">
            <ArrowLeft /> All orders
          </Link>
        )}
        <small className="kicker">Simulated delivery</small>
        <h1>{id ? "Track your order" : "Order history"}</h1>
        {orders.isPending ? (
          "Loading…"
        ) : orders.error ? (
          <p role="alert">Unable to retrieve orders.</p>
        ) : !orders.data.length ? (
          <p>
            No orders yet. <Link href="/chat">Ask Genie</Link>
          </p>
        ) : (
          orders.data.map((o) => (
            <article className="panel order" key={o.id}>
              <div className="spread">
                <h2>
                  {c?.restaurants.find((v) => v.id === o.restaurant_id)?.name}
                </h2>
                <strong className="green">
                  {label(o.status.toLowerCase())}
                </strong>
              </div>
              <small>
                {date(o.created)} · Order {o.id}
              </small>
              {o.items.map((x) => (
                <div className="spread" key={x.dish_id}>
                  <span>
                    {x.quantity} × {x.name}
                  </span>
                  <b>₹{x.price * x.quantity}</b>
                </div>
              ))}
              <div className="spread payable">
                <b>Total</b>
                <b>₹{o.total}</b>
              </div>
              {!id ? (
                <Link href={"/orders/" + o.id}>
                  View order <ChevronRight />
                </Link>
              ) : (
                <>
                  {o.estimated_delivery && o.status !== "DELIVERED" && (
                    <p>Expected by {date(o.estimated_delivery)}</p>
                  )}
                  <ol>
                    {(o.status === "CANCELLED"
                      ? o.timeline.map((x) => x.status)
                      : [
                          "PLACED",
                          "ACCEPTED",
                          "PREPARING",
                          "OUT_FOR_DELIVERY",
                          "DELIVERED",
                        ]
                    ).map((k) => {
                      const at = o.timeline.find((x) => x.status === k)?.at;
                      return (
                        <li key={k} className={at ? "green" : ""}>
                          {at ? <CheckCircle2 /> : <Circle />}
                          {label(k.toLowerCase())}{" "}
                          <small>{at && date(at)}</small>
                        </li>
                      );
                    })}
                  </ol>
                  {o.can_cancel && (
                    <Button
                      variant="outline"
                      disabled={busy}
                      onClick={async () => {
                        if (!confirm("Cancel this order?")) return;
                        lock(true);
                        try {
                          await api(path + "/cancel", owner, "POST");
                        } catch (e) {
                          set(explain(e));
                        } finally {
                          await refresh("orders", path);
                          lock(false);
                        }
                      }}
                    >
                      Cancel order
                    </Button>
                  )}
                  {err && <p role="alert">{err}</p>}
                </>
              )}
            </article>
          ))
        )}
      </div>
    </main>
  );
}
