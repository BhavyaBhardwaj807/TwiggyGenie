"use client";
import { useState, useRef, useEffect, useContext } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowUp,
  Flame,
  Languages,
  MapPin,
  Leaf,
  Clock3,
  Heart,
  ChevronRight,
  ShoppingBag,
} from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Account,
  useMe,
  usePrefs,
  useData,
  useCart,
  request,
  api,
  explain,
} from "@/lib/api";
import { useUi } from "@/lib/store";
import type {
  Thread,
  Turn,
  Summary,
  Tool,
  Recommendation,
  Selection,
  Preview,
} from "@/lib/types";
import { readEvents } from "@/lib/sse";
import { Button } from "./ui/button";
import { VoiceInput, Speak, Speech, AutoSpeech } from "./voice";
import { Mark } from "./brand";
import { Food, Review, Trace } from "./results";
import {
  cacheCart,
  streamCart,
  streamPreview,
  checkpoint,
  conversations as root,
  notifyTabs,
  refreshPaths,
} from "@/lib/cache";
const prompts = [
  ["Order something spicy under ₹300", Flame],
  ["Find Jain food near me", Leaf],
  ["Vegetarian within 30 minutes", Clock3],
  ["Bhai, kuch teekha mangwa do", Languages],
] as const;
function Welcome({ start }: { start: (s: string) => void }) {
  const me = useMe().data,
    prefs = usePrefs().data;
  const fav = prefs?.find((p) => p.kind === "cuisine");
  return (
    <div className="welcome">
      <div className="sun">
        <Mark size={58} />
      </div>
      <p className="kicker">
        Hey{me?.name ? ", " + me.name.split(" ")[0] : ""}!
      </p>
      <h1>
        What are you <em>craving?</em>
      </h1>
      <p>Tell me in English, हिंदी or Hinglish.</p>
      <div className="suggest">
        {prompts.map(([s, Icon]) => (
          <button key={s} onClick={() => start(s)}>
            <Icon />
            <span>{s}</span>
            <ChevronRight />
          </button>
        ))}
      </div>
      {fav && (
        <button
          className="fav"
          onClick={() => start("Find " + fav.value + " food near me")}
        >
          <Heart /> Find {fav.value} food near me
        </button>
      )}
    </div>
  );
}
function Bubble({
  conversation,
  turn,
  send,
  active,
  group,
  latest,
  version,
}: {
  conversation?: string;
  turn: Turn;
  send: (s: string, selection?: Selection) => void;
  group?: boolean;
  latest?: boolean;
  version?: number;
  active: boolean;
}) {
  return (
    <article className="turn">
      <div className="mine" dir="auto">
        {turn.original}
      </div>
      <div className="genie">
        <Mark size={26} />
        <div>
          <strong>Genie</strong>
          {conversation && (
            <Speak conversation={conversation} message={turn.id} />
          )}
          <Trace tools={turn.metrics.tools} />
          {turn.error ? (
            <p role="alert">{explain(turn.error)}</p>
          ) : (
            <p dir="auto">
              {turn.reply === "Options" && turn.recommendations?.length
                ? "Here’s what I found for you."
                : turn.reply}
            </p>
          )}
          {turn.recommendations?.length > 0 && (
            <>
              <div className="foods">
                {turn.recommendations.map((item) => (
                  <Food
                    key={item.dish.id}
                    item={item}
                    onAdd={
                      active && version !== undefined
                        ? () =>
                            send("Add " + item.dish.name, {
                              action: "add",
                              source: turn.id,
                              dish_id: item.dish.id,
                              restaurant_id: item.restaurant.id,
                              version,
                            })
                        : undefined
                    }
                  />
                ))}
              </div>
              <small>
                Based on listed allergens only. Cross-contact details
                unavailable.
              </small>
            </>
          )}
          {turn.conflict && latest && (
            <div className="cartDecision">
              {!group && (
                <Button
                  disabled={!active}
                  onClick={() =>
                    send("Add to a separate bag", {
                      ...turn.conflict!,
                      action: "separate",
                    })
                  }
                >
                  Add to separate bag
                </Button>
              )}
              <Button
                disabled={!active}
                variant="outline"
                onClick={() =>
                  send("Keep my cart", { ...turn.conflict!, action: "keep" })
                }
              >
                Keep my cart
              </Button>
              <Button
                variant="outline"
                disabled={!active}
                onClick={() =>
                  send("Switch restaurant and replace cart", {
                    ...turn.conflict!,
                    action: "switch",
                  })
                }
              >
                Replace cart
              </Button>
            </div>
          )}
          {turn.order_id && (
            <Link className="trackLink" href={"/orders/" + turn.order_id}>
              Track simulated delivery <ChevronRight />
            </Link>
          )}
        </div>
      </div>
    </article>
  );
}
export default function Chat({ id }: { id?: string }) {
  const owner = useContext(Account),
    player = useContext(Speech)!,
    qc = useQueryClient(),
    router = useRouter(),
    { busy, lock, show } = useUi(),
    [draft, setDraft] = useState(""),
    [error, setError] = useState(""),
    [live, setLive] = useState<Turn>(),
    [status, setStatus] = useState(""),
    [pending, setPending] = useState<Preview>(),
    me = useMe().data,
    bag = useCart().data;
  const history = useData<Thread>(id ? root + "/" + id : ""),
    thread = history.data,
    rows = thread?.messages ?? [],
    latest = rows.at(-1),
    controller = useRef<AbortController | null>(null),
    end = useRef<HTMLDivElement>(null),
    input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [live, latest?.id, pending]);
  useEffect(() => () => controller.current?.abort(), [id]);
  async function send(text: string, selection?: Selection) {
    if (text.length > 1000) return;
    if (!text.trim() || useUi.getState().busy || (id && !thread)) return;
    const ac = new AbortController();
    controller.current = ac;
    lock(true);
    setError("");
    setStatus("Understanding your request…");
    if (!selection) setDraft("");
    setPending(undefined);
    const mid = crypto.randomUUID();
    const part: Turn = {
      id: mid,
      original: text,
      reply: "",
      metrics: { tools: [] },
      recommendations: [],
    };
    setLive(part);
    let key = id,
      committed = false;
    const refresh = new Set<string>(),
      changed = new Set<string>();
    try {
      if (!key) key = (await api<Summary>(root, owner, "POST")).conversation_id;
      if (ac.signal.aborted) return;
      const r = await request(
        root + "/" + key + "/messages",
        owner,
        "POST",
        { text, selection, message_id: mid, expected_turn: latest?.id ?? "" },
        ac.signal,
      );
      if (!r.body) throw Error("INTERRUPTED");
      let start = 0;
      await readEvents(r.body, key, mid, (e) => {
        if (ac.signal.aborted) return;
        const data = e.data,
          tools: Tool[] = part.metrics.tools;
        switch (e.type) {
          case "language_processed":
            setStatus(
              data.sarvam === "translated"
                ? "Language processed with Sarvam"
                : "Understanding your request…",
            );
            break;
          case "tool_start":
            start = e.timestamp;
            tools.push({ name: String(data.name) });
            setStatus("");
            break;
          case "tool_result":
            Object.assign(tools.at(-1) ?? {}, {
              success: data.success,
              duration: Math.round((e.timestamp - start) * 1000),
            });
            break;
          case "recommendations":
            part.recommendations = data.items as Recommendation[];
            break;
          case "clarification_required":
            setStatus(String(data.text));
            break;
          case "cart_updated":
            if (!streamCart(qc, owner, data)) refresh.add("cart");
            changed.add("cart");
            break;
          case "order_placed":
            refresh.add("cart");
            refresh.add("me/preferences");
            refresh.add("orders");
            break;
          case "order_preview": {
            const preview = streamPreview(data);
            cacheCart(qc, owner, preview.summary);
            setPending(preview);
            break;
          }
          case "approval_required":
            setStatus("Review required");
            break;
          case "order_status":
            refresh.add("orders");
            refresh.add("orders/" + data.order_id);
            setStatus(String(data.status));
            break;
          case "text_delta":
            part.reply += String(data.text);
            setStatus("");
            break;
          case "done":
            if (typeof data.original === "string")
              part.original = data.original;
            if (data.conflict) part.conflict = data.conflict as Selection;
            if (data.updated && !part.error)
              player.enqueue({ conversation: e.conversation_id, message: mid });
            committed = checkpoint(
              qc,
              owner,
              e.conversation_id,
              part,
              data,
              latest?.id ?? "",
            );
            if (data.intent === "remember") refresh.add("me/preferences");
            break;
          case "error":
            refresh.add("cart");
            part.error = String(data.code);
            break;
        }
        setLive({ ...part, metrics: { tools: [...tools] } });
      });
    } catch (e) {
      if (!ac.signal.aborted) setError(explain(e));
    } finally {
      if (!ac.signal.aborted) {
        changed.add(root);
        if (key) changed.add(root + "/" + key);
        if (!committed) {
          for (const path of [...changed, "cart", "orders", "me/preferences"])
            refresh.add(path);
        }
        notifyTabs(owner, [...changed, ...refresh]);
        await refreshPaths(qc, owner, [...refresh]);
        if (!id && key) router.replace("/chat/" + key);
        setLive(undefined);
        setPending(undefined);
        input.current?.focus();
      }
      lock(false);
    }
  }
  useEffect(() => {
    const listener = () => void send("Review my cart");
    window.addEventListener("review-cart", listener);
    return () => window.removeEventListener("review-cart", listener);
  });
  const messages = live ? rows.filter((x) => x.id !== live.id) : rows;
  return (
    <main className="chat">
      <header className="chatHead">
        <span>
          <MapPin />
          {me?.address.city ?? "Delivery location"}
        </span>
        <span className="green">Simulated delivery</span>
        <Button
          className="tabletBag"
          variant="outline"
          size="sm"
          onClick={() => show("bag")}
        >
          <ShoppingBag />
          Bag · ₹{bag?.total || 0}
        </Button>
      </header>
      <div className="scroll">
        <div className="conversation">
          {id && history.isPending ? (
            <p role="status">Opening conversation…</p>
          ) : history.isError ? (
            <p role="alert">
              Conversation unavailable. <Link href="/chat">Start fresh</Link>
            </p>
          ) : !messages.length && !live ? (
            <Welcome
              start={(s) => {
                setDraft(s);
                input.current?.focus();
              }}
            />
          ) : (
            messages.map((t, index) => (
              <Bubble
                key={t.id}
                conversation={id}
                turn={t}
                active={!busy && index >= (thread?.reset_since ?? 0)}
                group={!!thread?.group}
                latest={latest === t && index >= (thread?.reset_since ?? 0)}
                version={bag?.version}
                send={send}
              />
            ))
          )}
          {live && (
            <>
              <Bubble turn={live} send={send} active={false} />
              <small role="status">{status}</small>
            </>
          )}
          {thread?.pending && !live && (
            <Review
              p={thread.pending}
              high={thread.stage === "AWAITING_HIGH_VALUE_APPROVAL"}
              busy={busy}
              send={send}
            />
          )}
          {error && <p role="alert">{error}</p>}
          <div ref={end} />
        </div>
      </div>
      <div className="composer">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void send(draft.trim());
          }}
        >
          <VoiceInput
            key={(id ?? "new") + (latest?.id ?? "")}
            disabled={busy || (!!id && !thread)}
            insert={(value) => {
              setDraft(
                (prev) => prev + (prev && !/\s$/.test(prev) ? " " : "") + value,
              );
              input.current?.focus();
            }}
          />
          <AutoSpeech />
          <textarea
            aria-label="Message Genie"
            ref={input}
            maxLength={1000}
            placeholder="Ask Genie for a meal…"
            value={draft}
            rows={2}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
          />
          <Button
            disabled={
              busy || draft.length > 1000 || !draft.trim() || (!!id && !thread)
            }
            aria-label="Send message"
            size="icon"
          >
            <ArrowUp />
          </Button>
        </form>
        {draft.length > 1000 && (
          <small role="alert">
            Shorten your message to 1,000 characters to send.
          </small>
        )}
        {busy && (
          <span className="sr-only" role="status">
            Working on your request…
          </span>
        )}
      </div>
    </main>
  );
}
