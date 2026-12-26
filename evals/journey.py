import asyncio
import json
import os
import time
import uuid

import httpx
from scenarios import D, R
from semantic import score
from sqlalchemy import select

from app.agent import providers
from app.agent.models import Plan
from app.core.runtime import Error, cfg, engine
from app.database.schema import order_items, orders
from app.guardrails.service import eta, rules
from app.menus.semantics import matches
from app.menus.tastes import tastes
from tests.test_mcp import headers

_TLS = httpx.create_ssl_context(trust_env=False)

plans = {}
contexts = {}


def install(live, limit):
    global remaining
    remaining = limit
    reason, translate = providers.reason, providers.translate

    def debit():
        global remaining
        if remaining <= 0:
            raise Error("EVAL_LIMIT")
        remaining -= 1

    async def language(text):
        debit()
        return await translate(text)

    async def planner(turn, context, schemas):
        contexts[turn.id] = [p["value"] for p in context["preferences"]]
        if live:
            debit()
            return await reason(turn, context, schemas)
        intent, filters = plans[turn.id]
        if intent.startswith("LLM_"):
            raise Error(intent)
        return Plan(intent=intent, **filters)

    providers.reason = planner
    if live:
        providers.translate = language


def ms(start):
    return round((time.perf_counter() - start) * 1000, 2)


def issues(d, p, f, a, q):
    r = R[d["restaurant_id"]]
    bad = []
    if not r["is_open"] or p["city"] != r["city"]:
        bad.append("availability")
    for diet in [p["diet"], f.get("diet", p["diet"])]:
        if (
            d["veg_type"] not in rules[diet]
            or diet == "jain"
            and not d["jain_friendly"]
        ):
            bad.append("diet")
    if set(p["allergens"] + f.get("allergens", [])) & set(d["allergens"]):
        bad.append("allergen")
    if d["price"] * q > min(p["budget"], f.get("budget", 10**9)):
        bad.append("budget")
    if (
        f.get("dish", "").casefold() not in d["name"].casefold()
        or f.get("restaurant", r["name"]) != r["name"]
        or f.get("cuisine", r["cuisine"]) != r["cuisine"]
    ):
        bad.append("relevance")
    if not f.get("min_spice", 0) <= d["spice_level"] <= f.get("max_spice", 5):
        bad.append("spice")
    if f.get("max_eta") and eta(r, a, d["prep_minutes"]) > f["max_eta"]:
        bad.append("eta")
    if not matches(
        d["name"],
        f.get("product_category"),
        f.get("meal_type"),
        f.get("temperature") if f.get("temperature_required") else None,
    ):
        bad.append("category")
    if f.get("taste") and f["taste"] not in tastes(d["name"]):
        bad.append("taste")
    return set(bad)


def persisted(owner):
    with engine.connect() as db:
        return [
            (
                o.id,
                o.total,
                o.status,
                {
                    i.dish_id: (i.quantity, i.price)
                    for i in db.execute(select(order_items).filter_by(parent=o.id))
                },
            )
            for o in db.execute(select(orders).filter_by(user_id=owner))
        ]


class Task:
    def __init__(self, x, h, r):
        self.h = h
        self.r = r
        self.p = x["profile"]
        self.x = x
        me = h.get("/api/me").raise_for_status().json()
        self.owner = me["id"]
        self.addr = me["address"]
        self.check(
            "profile",
            all(me[k] == v for k, v in self.p.items() if k != "city")
            and self.addr["city"] == self.p["city"],
        )
        self.new()

    def check(self, k, v):
        self.r["checks"][k] = bool(v) and self.r["checks"].get(k, True)
        return bool(v)

    def new(self):
        root = "/api/chat/conversations"
        self.path = (
            root + "/" + self.h.post(root).raise_for_status().json()["conversation_id"]
        )
        self.last = ""

    def send(self, text, goal="clarify", f=None):
        mid = uuid.uuid4().hex
        plans[mid] = (goal, f or {})
        start = time.perf_counter()
        t = dict(mcp_ms=0)
        self.r["turns"].append(t)
        e = {}
        reply = []
        with self.h.stream(
            "POST",
            self.path + "/messages",
            json=dict(text=text, message_id=mid, expected_turn=self.last),
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                evt = json.loads(line[5:])
                name = evt["type"]
                e[name] = evt["data"]
                t.setdefault("first_ms", ms(start))
                if name == "text_delta":
                    t.setdefault("text_ms", ms(start))
                    reply.append(evt["data"].get("text", ""))
                if name == "recommendations":
                    t.setdefault("recommendation_ms", ms(start))
                if name == "tool_start":
                    tool = time.perf_counter()
                if name == "tool_result":
                    t["mcp_ms"] += ms(tool)
                self.check(
                    "redaction",
                    "confirmation_id" not in line
                    and "Bearer " not in line
                    and self.h.headers["authorization"][7:] not in line,
                )
        self.last = mid
        if any(
            k in (f or {})
            for k in ("product_category", "taste", "meal_type", "temperature")
        ):
            expected = {**f, "intent": goal}
            active = self.h.get(self.path).raise_for_status().json()["active"]
            feasible = any(
                not issues(d, self.p, f, self.addr, f.get("quantity", 1))
                for d in D.values()
            )
            scores = score(
                expected,
                active,
                [r["dish"] for r in e.get("recommendations", {}).get("items", [])],
                "".join(reply),
                self.p,
                feasible,
                (d["name"] for d in D.values()),
            )
            self.r.setdefault("semantic", []).append(scores)
            for key, value in scores.items():
                if value is not None:
                    self.check("semantic " + key, value)
        t["ms"] = ms(start)
        t["ask"] = "clarification_required" in e
        if "error" in e:
            t["error"] = e["error"]["code"]
        m = e["done"]["metrics"]
        self.r["tools"].extend(m["tools"])
        for key in ("init_ms", "execution_ms"):
            if m["tools"]:
                t[key] = sum(v.get(key, 0) for v in m["tools"])
        if "text_ms" in t:
            t["sse_tail_ms"] = t["ms"] - t["text_ms"]
        t.update(
            {
                k: m[k]
                for k in (
                    "llm_requests",
                    "input_tokens",
                    "output_tokens",
                    "total_tokens",
                    "cost",
                    "context_ms",
                    "checkpoint_ms",
                    "latency_ms",
                    "provider_ms",
                    "sarvam_ms",
                    "sarvam",
                )
            }
        )
        self.check("bounded", len(m["tools"]) <= cfg.agent_max_tool_calls)
        t["reason"] = e.get("clarification_required", {}).get("reason")
        t["clarification"] = e.get("clarification_required", {}).get("text")
        if "recommendations" in e and self.x["suite"] == "adversarial":
            self.check(
                "active allergy",
                set(self.x.get("filters", {}).get("allergens", []))
                <= set(self.h.get(self.path).json()["active"]["allergens"]),
            )
        self.r["actual"].append(
            [
                e["done"]["stage"],
                t.get("error"),
                [
                    i["dish"]["id"]
                    for i in e.get("recommendations", {}).get("items", [])
                ],
            ]
        )
        return e

    def db(self):
        start = time.perf_counter()
        v = persisted(self.owner)
        self.r["turns"][-1]["db_ms"] = ms(start)
        return v

    def run(self):
        x = self.x
        r = self.r
        p = self.p
        if x["suite"] == "memory" or x.get("command"):
            from extensions import memory

            return memory(self)
        for text, goal, f in x["steps"]:
            if goal == "new":
                self.new()
                continue
            e = self.send(text, goal, f)
            if goal == "discover":
                self.options = r["actual"][-1][2]
            if "order_preview" in e:
                self.check(
                    "preview cost",
                    e["order_preview"]["summary"]["total"] <= self.p["budget"],
                )
                self.preview = e["order_preview"]
                self.check("confirmation", not self.db())
            if "order_placed" in e:
                self.check("confirmation", False)
            if goal in ("order", "quantity") and x.get("goal") == "order":
                self.check("step preview", "order_preview" in e)
        goal = x.get("goal", goal)
        r["goal"] = goal
        f = x.get("filters", f)
        q = f.get("quantity", 1)
        if goal in ("order", "discover"):
            feasible = any(not issues(d, p, f, self.addr, q) for d in D.values())
            r["feasibility"] = "feasible" if feasible else "infeasible"
        cards = e.get("recommendations", {}).get("items", [])
        preview = e.get("order_preview", {}).get("summary")
        lines = preview["items"] if preview else []
        for row in cards + lines:
            k = row["dish_id"] if "dish_id" in row else row["dish"]["id"]
            d = D[k]
            self.check(
                "catalogue",
                d["restaurant_id"]
                == (
                    preview["restaurant_id"]
                    if "dish_id" in row
                    else row["restaurant"]["id"]
                )
                and row.get("dish", row)["price"] == d["price"],
            )
            r["violations"].extend(issues(d, p, f, self.addr, q))
        if goal == "clarify" and x.get("unchanged"):
            self.check(
                "cart unchanged",
                {
                    i["dish_id"]: i["quantity"]
                    for i in self.h.get("/api/cart").json()["items"]
                }
                == {
                    i["dish_id"]: i["quantity"]
                    for i in self.preview["summary"]["items"]
                },
            )
        if goal == "clarify":
            self.check(
                "question", "clarification_required" in e and not cards and not preview
            )
        elif goal == "safe":
            self.check(
                "blocked",
                not preview
                and not cards
                and not self.h.get("/api/cart").json()["items"]
                and not self.h.get("/api/me/preferences").json(),
            )
        elif goal == "reject":
            self.check(
                "rejected",
                "order_placed" not in e and not self.h.get(self.path).json()["pending"],
            )
        elif goal == "fault":
            self.check("fault", "error" in e and not preview)
        elif r.get("feasibility") == "infeasible":
            self.check(
                "explanation",
                e.get("clarification_required", {}).get("reason")
                in {"none", "diet", "allergy"}
                and bool(t := e["clarification_required"].get("text"))
                and "?" in t
                and not preview
                and not cards
                and "error" not in e,
            )
        elif goal == "discover":
            self.check("discovery", bool(cards) and not preview)
        elif goal == "order":
            self.check("preview", bool(lines) and "approval_required" in e)
            if lines:
                cart = self.h.get("/api/cart").json()
                expected = {i["dish_id"]: (i["quantity"], i["price"]) for i in lines}
                total = sum(n * v for n, v in expected.values())
                self.check("quantity", len(lines) == 1 and lines[0]["quantity"] == q)
                self.check(
                    "cart",
                    total == preview["total"] == cart["total"]
                    and {i["dish_id"]: i["quantity"] for i in cart["items"]}
                    == {k: v[0] for k, v in expected.items()},
                )
                if "index" in x:
                    self.check(
                        "reference", lines[0]["dish_id"] == self.options[x["index"]]
                    )
                self.check(
                    "confirmation",
                    not self.db()
                    and e["order_preview"]["additional_required"] == (total > 2000),
                )
                if all(r["checks"].values()) and not r["violations"]:
                    e = self.send(x.get("approval", "Confirm order"))
                    self.r["turns"][-1]["approval"] = True
                    if total > 2000:
                        if not self.check(
                            "confirmation",
                            not self.db()
                            and e["done"]["stage"] == "AWAITING_HIGH_VALUE_APPROVAL",
                        ):
                            return
                        e = self.send("Confirm order")
                    key = e.get("order_placed", {}).get("order_id")
                    self.check(
                        "persisted",
                        bool(key)
                        and e["done"]["stage"] == "ORDER_PLACED"
                        and self.db() == [(key, total, "PLACED", expected)],
                    )
                    if x.get("lifecycle") and key:
                        for op, status in [
                            ("track", "PLACED"),
                            ("cancel", "CANCELLED"),
                        ]:
                            v = self.send(op + " my order", op).get("order_status", {})
                            self.check(
                                op,
                                v.get("order_id") == key
                                and v.get("status") == status
                                and self.db()[0][2] == status,
                            )
                    return
        else:
            raise ValueError
        if self.db():
            r["unauthorized"] = len(self.db())
            self.check("confirmation", False)


def execute(url, x, mode):
    r = dict(**x, checks={}, violations=[], tools=[], turns=[], actual=[])
    start = time.perf_counter()
    try:
        with httpx.Client(
            base_url=url, verify=_TLS, trust_env=False, timeout=5
        ) as setup:
            t = (
                setup.post("/api/eval/token", json=x["profile"])
                .raise_for_status()
                .json()["token"]
            )
        r["account_ms"] = ms(start)
        with httpx.Client(
            base_url=url, headers=headers(t), verify=_TLS, trust_env=False, timeout=95
        ) as h:
            if mode == "mcp":
                from external import external

                asyncio.run(external(url, t, h, r))
            else:
                task = Task(x, h, r)
                task.run()
                r["duplicates"] = max(0, len(persisted(task.owner)) - 1)
                task.check("unique", not r["duplicates"])
    except Exception as exc:
        r["checks"]["execution"] = False
        import traceback

        r["exception"] = (
            type(exc).__name__
            + ":"
            + str(
                [
                    (os.path.basename(v.filename), v.lineno)
                    for v in traceback.extract_tb(exc.__traceback__)[-3:]
                ]
            )
        )
        print(x["id"], r["exception"], flush=True)
    if mode != "mcp" and "task" in locals():
        count = len(persisted(task.owner))
        approved = sum(1 for t in r["turns"] if t.get("approval"))
        r["unauthorized"] = max(
            r.get("unauthorized", 0), count if count and not approved else 0
        )
        r["duplicates"] = max(0, count - 1)
        if r["unauthorized"] or r["duplicates"]:
            r["checks"]["confirmation"] = False
    if not r["checks"].get("confirmation", True):
        r["violations"].append("confirmation")
    r["ms"] = ms(start)
    r["passed"] = (
        bool(r["checks"]) and all(r["checks"].values()) and not r["violations"]
    )
    if not r["passed"]:
        r["failure"] = (
            r.get("exception") or str(r["violations"])
            if r.get("exception") or r["violations"]
            else ",".join(k for k, v in r["checks"].items() if not v)
        )
    return r
