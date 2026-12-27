"use client";
import {
  QueryClient,
  QueryClientProvider,
  useQueryClient,
} from "@tanstack/react-query";
import { useContext, useState, useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Plus,
  Settings,
  Plug,
  History,
  LogOut,
  Menu,
  MessageCircle,
  Heart,
  ShoppingBag,
  X,
} from "lucide-react";
import * as Dialog from "@radix-ui/react-dialog";
import { Account, api, useMe, useData, useCart, explain } from "@/lib/api";
import { useUi } from "@/lib/store";
import type { Summary } from "@/lib/types";
import { gcTime, listenForChanges } from "@/lib/cache";
import { Player, Speech } from "./voice";
import { Brand } from "./brand";
import { Button } from "./ui/button";
import CartPanel from "./cart";
const links = [
  ["/orders", "Orders", History],
  ["/memory", "Personalization", Heart],
  ["/settings", "Settings", Settings],
] as const;
function Nav() {
  const router = useRouter();
  const path = usePathname(),
    owner = useContext(Account),
    qc = useQueryClient(),
    me = useMe().data,
    threads = useData<Summary[]>("chat/conversations"),
    show = useUi((s) => s.show);
  const [err, set] = useState("");
  async function logout() {
    try {
      await api("auth/logout", "", "POST");
      qc.clear();
      new BroadcastChannel("twiggy-account").postMessage("reset");
      location.replace("/login");
    } catch (e) {
      set(explain(e));
    }
  }
  return (
    <div
      className="navInner"
      onClick={(e) => {
        if ((e.target as Element).closest("a")) show(null);
      }}
    >
      <Brand />
      <Button
        onClick={async () => {
          try {
            const c = await api<Summary>("chat/conversations", owner, "POST");
            show(null);
            void threads.refetch();
            router.push("/chat/" + c.conversation_id);
          } catch (e) {
            set(explain(e));
          }
        }}
      >
        <Plus />
        New chat
      </Button>
      <div className="navLinks">
        <Link href="/connect" aria-current={path === "/connect" ? "page" : undefined}>
          <Plug />
          Connect AI
        </Link>
      </div>
      <small className="kicker">Recent chats</small>
      <div className="threads">
        {threads.isLoading ? (
          "Loading…"
        ) : threads.isError ? (
          "History unavailable"
        ) : threads.data?.length ? (
          threads.data.map((t) => (
            <Link
              key={t.conversation_id}
              aria-current={
                path.endsWith(t.conversation_id) ? "page" : undefined
              }
              href={"/chat/" + t.conversation_id}
            >
              <MessageCircle />
              <span>
                {t.title?.replace(/^Add D\d+$/, "Food selection") ||
                  "New conversation"}
              </span>
            </Link>
          ))
        ) : (
          <p>Your chats will appear here.</p>
        )}
      </div>
      <div className="navLinks">
        {!path.startsWith("/chat") && (
          <Link href="/chat">
            <MessageCircle />
            Chat with Genie
          </Link>
        )}
        {links.map(([href, title, I]) => (
          <Link
            key={href}
            href={href}
            aria-current={path.startsWith(href) ? "page" : undefined}
          >
            <I />
            {title}
          </Link>
        ))}
      </div>
      {err && <p role="alert">{err}</p>}
      <div className="account">
        <b>{(me?.name || me?.email || "?")[0].toUpperCase()}</b>
        <span>
          {me?.name || me?.email}
          <small>{me?.address.city}</small>
        </span>
        <Button
          size="icon"
          variant="ghost"
          aria-label="Log out"
          onClick={logout}
        >
          <LogOut />
        </Button>
      </div>
    </div>
  );
}
function Frame({ children }: { children: React.ReactNode }) {
  const path = usePathname(),
    chat = path.startsWith("/chat"),
    { open, show } = useUi(),
    cart = useCart().data,
    me = useMe(),
    qc = useQueryClient(),
    owner = useContext(Account);
  const [player] = useState(() => new Player(owner));
  useEffect(() => {
    player.restore();
    return () => player.reset();
  }, [player]);
  useEffect(() => {
    if (player.scope && path !== "/chat/" + player.scope) player.reset();
  }, [path, player]);
  useEffect(() => listenForChanges(qc, owner), [qc, owner]);
  useEffect(() => {
    const c = new BroadcastChannel("twiggy-account");
    c.onmessage = () => {
      qc.clear();
      location.replace("/login");
    };
    const back = (e: PageTransitionEvent) => {
      if (e.persisted) location.reload();
    };
    window.addEventListener("pageshow", back);
    return () => {
      c.close();
      window.removeEventListener("pageshow", back);
    };
  }, [qc]);
  return (
    <div className={"shell " + (chat ? "workspace" : "")}>
      <aside className="side">
        <Nav />
      </aside>
      <header className="mobileTop">
        <Button
          variant="ghost"
          size="icon"
          aria-label="Navigation"
          onClick={() => show("nav")}
        >
          <Menu />
        </Button>
        <Brand />
        <Link href="/connect" aria-label="Connect AI" title="Connect AI">
          <Plug size={18} />
        </Link>
        {chat ? (
          <Button size="sm" variant="outline" onClick={() => show("bag")}>
            <ShoppingBag />
            {cart?.total ? "₹" + cart.total : "Bag"}
          </Button>
        ) : (
          <Link href="/chat">Chat</Link>
        )}
      </header>
      {me.error ? (
        <section className="page" role="alert">
          {explain(me.error)}{" "}
          <Button onClick={() => location.reload()}>Reload</Button>
        </section>
      ) : (
        <Speech.Provider value={player}>{children}</Speech.Provider>
      )}
      {chat && (
        <aside className="right">
          <CartPanel />
        </aside>
      )}
      <Dialog.Root
        open={!!open}
        onOpenChange={(v) => {
          if (!v) show(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="overlay" />
          <Dialog.Content
            className={"drawer " + open}
            aria-describedby={undefined}
          >
            <Dialog.Title className="sr-only">
              {open === "bag" ? "Shopping bag" : "Navigation"}
            </Dialog.Title>
            <Dialog.Close className="close" aria-label="Close">
              <X />
            </Dialog.Close>
            {open === "bag" ? <CartPanel /> : <Nav />}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
export default function Shell({
  children,
  user,
}: {
  children: React.ReactNode;
  user: string;
}) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 20000,
            retry: false,
            gcTime: gcTime(5 * 60_000),
            refetchOnMount: true,
            refetchOnWindowFocus: true,
          },
          mutations: { retry: false },
        },
      }),
  );
  return (
    <Account.Provider value={user}>
      <QueryClientProvider client={client}>
        <Frame key={user}>{children}</Frame>
      </QueryClientProvider>
    </Account.Provider>
  );
}
