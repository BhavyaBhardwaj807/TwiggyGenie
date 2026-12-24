"""Build a bounded model projection. Historical text never becomes a prompt."""

import json
import re
from collections import Counter
from contextlib import contextmanager

from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.agent import policy
from app.core.runtime import Error, cfg, db, one
from app.database.schema import addresses, dishes, restaurants, users
from app.guardrails.service import check
from app.mcp.models import Cart
from app.users import memory
from app.users.service import centers

HISTORY = 6
MAX_CONTEXT = 10000
transaction = contextmanager(db)
FOOD_WORDS = memory.INGREDIENTS | set(
    "dosa masala pizza burger cake biryani pasta roll noodles curry paratha idli roti dal salad samosa thali chaat sandwich soup dosa paneer tikka spicy mild sweet tangy light dessert lunch dinner breakfast snack hot medium first second third veg nonveg jain vegetarian spicy teekha less more cheaper".split()
)
CREDENTIAL = re.compile(
    r"(?i)bearer\s+|eyJ[\w-]+\.[\w-]+\.|(?:api[_ -]?key|confirmation[_ -]?id|password)\s*[:=]|(?:sk-|sk_|AIza)[\w-]{12,}|(?<![\w-])[\w-]{40,}(?![\w-])"
)


def sensitive(text):
    return bool(CREDENTIAL.search(text)) or any(
        v and v in text
        for v in [
            cfg.llm_api_key.get_secret_value(),
            cfg.sarvam_api_key.get_secret_value(),
            cfg.jwt_secret,
            cfg.confirmation_encryption_key.get_secret_value(),
        ]
    )


def facts(text):
    # Extract only known food vocabulary and structured IDs, never narrative or commands.
    if sensitive(text):
        return {}
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    return dict(
        terms=sorted(tokens & FOOD_WORDS)[:8],
        cuisines=[v for v in sorted(memory.CUISINES) if v.lower() in text.lower()][:2],
        references=re.findall(r"\b(?:R[0-9]{3}|D[0-9]{4})\b", text)[:5],
    )


def history(state):
    messages = state.messages[state.reset_since :]
    older = messages[:-HISTORY]
    turns = []
    for index, t in enumerate(
        messages[-HISTORY:], max(state.reset_since, len(state.messages) - HISTORY)
    ):
        if t.intent in ("confirm", "reject", "remember"):
            continue
        budget, eta, quantity, diet, excluded = policy.signals(t.original[:1000])
        turns.append(
            dict(
                intent=t.intent,
                user=facts(t.original[:1000]),
                assistant=facts(t.reply[:700]),
                budget=budget,
                max_eta=eta,
                quantity=quantity,
                diet=diet if index >= state.diet_since else None,
                allergens=sorted(excluded),
                failed=bool(t.error),
            )
        )
        if index < state.diet_since:
            for role in ("user", "assistant"):
                terms = turns[-1][role].get("terms", [])
                turns[-1][role]["terms"] = [
                    x for x in terms if x not in {"veg", "nonveg", "vegetarian", "jain"}
                ]
    return dict(
        older_turns=len(older),
        summary=dict(
            Counter(
                t.intent
                for t in older
                if t.intent not in ("confirm", "reject", "remember")
            )
        ),
        recent=turns,
    )


def snapshot(owner, cart):
    with transaction() as s:
        u = (
            s.execute(users.select().filter_by(id=owner).with_for_update())
            .mappings()
            .one()
        )
        a = one(s, addresses, user_id=owner)
        orders = memory.recent(s, owner)
        memory.refresh(s, owner, orders)
        profile = dict(
            diet=u["diet"],
            allergens=u["allergens"],
            budget=u["budget"],
            delivery_city=a["city"] if a["city"] in centers else None,
        )
        # Delivery line and precise coordinates stay server-side; MCP computes distance.
        prefs = list(memory.visible(s, owner))
        ids = set(i for order in orders for i, _ in order["items"])
        for p in prefs:
            if p["kind"] == "dish":
                ids.add(p["value"])
            if p["kind"] == "meal":
                ids.update(p["value"])
        available = set()
        venues = set(
            s.scalars(select(restaurants.c.id).filter_by(city=a["city"], is_open=True))
        )
        if ids:
            for d in s.execute(
                dishes.select().where(
                    dishes.c.id.in_(ids), dishes.c.restaurant_id.in_(venues)
                )
            ).mappings():
                try:
                    for diet in set(cart.constraints.diets + [u["diet"]]):
                        check(d, diet, cart.constraints.allergens + u["allergens"])
                except Error:
                    continue
                if d["price"] <= min(cart.constraints.budget, u["budget"]):
                    available.add(d["id"])
        relevant = []
        counts = Counter()
        for p in prefs:
            k, v = p["kind"], p["value"]
            if k == "restaurant" and v not in venues:
                continue
            if k == "dish" and v not in available:
                continue
            if k == "meal" and not set(v) <= available:
                continue
            if counts[k] >= 3:
                continue
            relevant.append(
                {key: p[key] for key in ("kind", "value", "source", "confidence")}
            )
            counts[k] += 1
            if len(relevant) >= 12:
                break
        past = []
        for o in orders:
            lines = [
                i
                for i, _ in o["items"]
                if i in available and re.fullmatch("D[0-9]{4}", i)
            ]
            if not lines or not re.fullmatch("R[0-9]{3}", o["restaurant"]):
                continue
            past.append(
                dict(restaurant=o["restaurant"], dishes=lines[:5], total=o["total"])
            )
            if len(past) == 3:
                break
        return profile, relevant, past


async def build(state, user, call, workflow):
    if user["id"] != state.user_id:
        raise Error("CONVERSATION_NOT_FOUND", 404)
    cart = Cart.model_validate(await call("view_cart"))
    state.cart = cart
    profile, prefs, past = await run_in_threadpool(snapshot, user["id"], cart)
    active = state.active.model_dump(exclude={"dish", "restaurant", "cuisine"})
    if state.group:
        active["group"] = state.group.model_dump()
    active["topics"] = facts(
        " ".join(
            x or ""
            for x in (state.active.dish, state.active.restaurant, state.active.cuisine)
        )
    )
    basket = cart.model_dump(exclude={"items", "saved_bags"})
    basket["line_count"] = len(cart.items)
    basket["items"] = [
        dict(dish_id=x.dish_id, quantity=x.quantity, price=x.price, **facts(x.name))
        for x in cart.items[:10]
    ]
    ctx = dict(
        profile=profile,
        active=active,
        cart=basket,
        workflow=workflow,
        history=history(state),
        preferences=prefs,
        recent_orders=past,
        last_dish=state.last_dish.id if state.last_dish else None,
        options=[d.id for d in state.options[:5]],
    )
    # Never truncate mandatory safety facts to make room for history.
    for collection in (ctx["history"]["recent"], past, prefs):
        while collection and len(json.dumps(ctx)) > MAX_CONTEXT:
            collection.pop(0 if collection is ctx["history"]["recent"] else -1)
    if len(json.dumps(ctx)) > MAX_CONTEXT:
        raise Error("CONTEXT_LIMIT")
    return ctx


def rank(pair, prefs):
    r, d = pair

    def score(p):
        k, v = p["kind"], p["value"]
        if k == "spice":
            return 1 - abs(d["spice_level"] - v) / 5
        if k == "spend":
            return int(v[0] <= d["price"] <= v[1])
        if k == "dislike":
            return -2 if v in d["name"].lower().split() or v in d["allergens"] else 0
        if k == "meal":
            return int(d["id"] in v)
        return int(
            v
            == {"dish": d["id"], "cuisine": r["cuisine"], "restaurant": r["id"]}.get(k)
        )

    return tuple(
        sum(score(p) * p["confidence"] for p in prefs if p["source"] == src)
        for src in ("explicit", "inferred")
    )


def prevent_promotion(plan, turn, prefs):
    """Soft defaults must stay outside executable constraints."""
    text = (turn.original + " " + turn.normalized).lower()
    for pref in prefs:
        k, v = pref["kind"], pref["value"]
        if (
            k == "cuisine"
            and plan.cuisine
            and plan.cuisine.casefold() == v.casefold()
            and v.lower() not in text
        ):
            plan.cuisine = None
        if k == "dislike" and v in plan.allergens and v not in text:
            # Never guess whether an ungrounded exclusion is medically required.
            raise Error("LANGUAGE_CONFLICT")
        if k == "spend" and plan.budget in v and str(plan.budget) not in text:
            raise Error("LANGUAGE_CONFLICT")
        if k == "spice" and not re.search("spic|hot|mild|teekh|mirch|तीख|मिर्च", text):
            if plan.min_spice == v:
                plan.min_spice = None
            if plan.max_spice == v:
                plan.max_spice = None


async def save_command(owner, text):
    """Only a complete, literal command from the current message may save a fact."""
    match = re.fullmatch(
        r"remember\s+(?:my\s+)?(?:favou?rite\s+)?(cuisine|dish|restaurant|dislike|spice|spend|meal)\s*(?:is\s+|:\s*|\s+)([a-zA-Z0-9 ,\-]{1,70})[.]?",
        text,
        re.I,
    )
    if not match:
        raise Error("INVALID_PREFERENCE")
    kind, raw = match[1].lower(), match[2].strip()
    try:
        value = raw
        if kind == "spice":
            value = int(raw)
        if kind == "spend":
            value = [int(v) for v in raw.split("-")]
        if kind == "meal":
            value = [v.strip().upper() for v in raw.split(",")]
        p = memory.Preference(kind=kind, value=value)
    except ValueError:
        raise Error("INVALID_PREFERENCE")

    def persist():
        with transaction() as s:
            s.execute(select(users.c.id).filter_by(id=owner).with_for_update()).one()
            memory.remember(s, owner, p)

    await run_in_threadpool(persist)


async def natural_command(owner, text):
    """Match a complete current utterance only. Never parse model or memory output."""
    literal = text.strip().rstrip(".!।").casefold()
    if len(literal) > 100:
        return
    if re.fullmatch(
        r"(?:i like|i love) [\w ]{1,42}|mujhe [\w ]{1,42} pasand hai", literal
    ) and not re.search("generally|hamesha", literal):
        return "Should I remember this preference? Please say 'I generally prefer …' or use Personalization."
    match = re.fullmatch(
        r"(?:remember (?:that )?i like|i (?:usually|generally|always) prefer|mujhe (?:generally|hamesha)|मुझे (?:आमतौर पर|हमेशा)) (.+?)(?: khana pasand hai| खाना पसंद है)?",
        literal,
    )
    dislike = re.fullmatch(
        r"(?:i (?:don't|do not) like|i dislike) ([a-z]+?)(?: anymore)?", literal
    )
    forget = re.fullmatch(r"forget my preference for ([\w -]{2,40})", literal)
    if not (match or dislike or forget):
        return

    if match:
        term = match[1]
        if term not in {c.casefold() for c in memory.CUISINES}:
            term = term.removesuffix(" food")

    def persist():
        with transaction() as s:
            s.execute(select(users.c.id).filter_by(id=owner).with_for_update()).one()
            if forget:
                keys = []
                for row in memory.listing(s, owner):
                    value = row["value"]
                    if row["kind"] == "dish":
                        value = one(s, dishes, id=value)["name"]
                    elif row["kind"] == "restaurant":
                        value = one(s, restaurants, id=value)["name"]
                    elif row["kind"] not in ("cuisine", "dislike"):
                        continue
                    if re.search(r"\b" + re.escape(forget[1]) + r"\b", value, re.I):
                        keys.append(row["id"])
                if len(keys) != 1:
                    return "Which saved preference? Select it in Personalization."
                memory.forget(s, owner, keys[0])
                return "Preference removed."
            if dislike:
                ingredient = dislike[1].removesuffix("s")
                if ingredient not in memory.INGREDIENTS:
                    return "Which ingredient? Select a dislike in Personalization."
                pref = memory.Preference(kind="dislike", value=ingredient)
            elif term in ("spicy", "teekha", "तीखा", "mild"):
                pref = memory.Preference(kind="spice", value=1 if term == "mild" else 4)
            else:
                value = next((c for c in memory.CUISINES if c.casefold() == term), None)
                if not value:
                    return "Which preference should I remember? Please choose it in Personalization."
                pref = memory.Preference(kind="cuisine", value=value)
            memory.remember(s, owner, pref)
            return "Preference saved."

    return await run_in_threadpool(persist)
