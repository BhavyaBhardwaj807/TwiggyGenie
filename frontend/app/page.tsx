import Image from "next/image";
import Link from "next/link";
import {
  ArrowUpRight,
  ArrowRight,
  Languages,
  Leaf,
  ShoppingBag,
  SlidersHorizontal,
  Sparkles,
  Plug,
  CheckCheck,
} from "lucide-react";
import { Brand, Mark } from "@/components/brand";
import { Button } from "@/components/ui/button";
import { now } from "@/lib/server";
import { cookies } from "next/headers";
import { session, claims } from "@/lib/server";
export default async function Home() {
  const signed =
    (claims((await cookies()).get(session)?.value ?? "")?.exp ?? 0) >
    now() / 1000;
  const start = signed ? "/chat" : "/register";
  return (
    <main className="landing">
      <header className="site wrap">
        <Brand />
        <nav>
          <a href="#how">How it works</a>
          <a href="#preferences">Personalization</a>
          <a href="#connect">Connect AI</a>
        </nav>
        <div className="row">
          {!signed && (
            <Link className="loginLink" href="/login">
              Log in
            </Link>
          )}
          <Button asChild variant="dark">
            <Link href={start}>
              {signed ? "Open Genie" : "Get started"}
              <ArrowUpRight size={17} />
            </Link>
          </Button>
        </div>
      </header>
      <section className="hero wrap">
        <div className="intro">
          <div className="eyebrow">
            <Sparkles size={16} /> Your AI food companion
          </div>
          <h1>
            Your cravings.
            <br />
            Your preferences.
            <br />
            <em>
              Just ask Genie.
              <svg viewBox="0 0 360 20" fill="none" aria-hidden>
                <path
                  d="M4 17 Q140 -3 355 9 Q164 5 93 17"
                  stroke="currentColor"
                  strokeWidth="3"
                  strokeLinecap="round"
                />
              </svg>
            </em>
          </h1>
          <p>
            Tell Genie what you’re in the mood for, in English, Hindi or
            Hinglish. Find a meal that fits your taste, diet and budget.
          </p>
          <div className="row">
            <Button asChild>
              <Link href={start}>
                Start ordering <ArrowRight size={20} />
              </Link>
            </Button>
            <a className="textlink" href="#how">
              See how it works
            </a>
          </div>
          <div className="simulation">
            <span /> Simulated ordering · No real payments or deliveries
          </div>
        </div>
        <div className="feast">
          <Image
            src="/feast.png"
            alt="Illustrative paneer biryani with mint and raita"
            fill
            priority
            sizes="(max-width:800px) 95vw, 48vw"
          />
          <div className="bubble">
            <Mark size={30} />
            <div>
              <small>TRY ASKING GENIE</small>
              <strong>“Kuch spicy, under ₹300?”</strong>
            </div>
          </div>
          <div className="sticker">
            <Leaf size={19} />
            Diet-aware
          </div>
        </div>
      </section>
      <section className="band" id="how">
        <div className="wrap steps">
          {[
            [
              Languages,
              "Say it your way",
              "Chat naturally in English, हिंदी or Hinglish.",
            ],
            [
              SlidersHorizontal,
              "Make it yours",
              "Discover dishes around your diet, allergies and budget.",
            ],
            [
              ShoppingBag,
              "Check your bag",
              "Edit quantities and see your total while you chat.",
            ],
            [
              CheckCheck,
              "You confirm",
              "Review every order before the simulation starts.",
            ],
          ].map(([Icon, title, desc]) => {
            const I = Icon as typeof Leaf;
            return (
              <article key={String(title)}>
                <I />
                <h3>{String(title)}</h3>
                <p>{String(desc)}</p>
              </article>
            );
          })}
        </div>
      </section>
      <section className="wrap extras">
        <article id="preferences">
          <Sparkles />
          <h2>A taste for the familiar.</h2>
          <p>
            Save your usual dishes, correct what Genie learns from repeat orders
            or forget a preference anytime.
          </p>
          <Link href={signed ? "/memory" : start}>
            Explore memory <ArrowRight />
          </Link>
        </article>
        <article id="connect">
          <Plug />
          <h2>Bring your own assistant.</h2>
          <p>
            Connect a compatible AI client over authenticated MCP. Your profile
            and checkout rules travel with you.
          </p>
          <Link href={signed ? "/connect" : "/login"}>
            Connect your assistant <ArrowRight />
          </Link>
        </article>
      </section>
      <footer className="wrap">
        <Brand />
        <small>Representative food imagery · Simulated fulfilment</small>
      </footer>
    </main>
  );
}
