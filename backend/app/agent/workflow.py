import asyncio
import re
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agent import context as memory_context
from app.agent import party, policy, providers, weather
from app.agent.models import Pending, Plan, Recommendation, Selection
from app.core.runtime import Error, cfg
from app.mcp.models import Cart, Dish


class Flow(TypedDict):
    route: str
    steps: int


class Workflow:
    def __init__(self, state, turn, secret, client, emit, profile):
        self.s, self.t, self.secret, self.client, self.emit, self.profile = (
            state,
            turn,
            secret,
            client,
            emit,
            profile,
        )
        self.p = Plan(intent="clarify")
        self.preferences = []
        self.selection = None
        self.card = None
        # Non-approval turns revoke checkout before reasoning. Only descriptive metadata survives.
        self.previous = dict(
            previous_stage=state.stage,
            clarification_pending=bool(state.question),
            preview_active=False,
        )
        if state.pending:
            self.previous.update(
                previous_total=state.pending.summary.total,
                previous_version=state.pending.summary.version,
            )
        self.call = client.call

    def stage(self, value):
        if value != self.s.stage:
            self.t.metrics.transitions.append(value)
        self.s.stage = value

    def invalidate(self):
        self.secret = None
        self.s.pending = None
        self.stage("CART_READY" if self.s.cart and self.s.cart.items else "BROWSING")

    def say(self, key):
        return policy.line(self.t.language, key)

    def ask(self, key):
        self.t.metrics.clarifications += 1
        self.t.reply = self.s.question = self.say(key)
        self.emit("clarification_required", text=self.t.reply, reason=key)
        return END

    async def select_card(self):
        s, t, choice = self.s, self.t, self.selection
        self.invalidate()
        t.original = t.normalized = "Selected recommendation"
        source = next(
            (m for m in s.messages[s.reset_since :] if m.id == choice.source), None
        )
        item = (
            next(
                (
                    r
                    for r in source.recommendations
                    if r.dish.id == choice.dish_id
                    and r.restaurant.id == choice.restaurant_id
                ),
                None,
            )
            if source
            else None
        )
        if not item or (source.limits is None and source is not s.messages[-1]):
            raise Error("STALE_RECOMMENDATION")
        if choice.action != "add":
            if s.messages[-1].conflict != choice.model_copy(update={"action": "add"}):
                raise Error("STALE_RECOMMENDATION")
            if choice.action == "keep":
                t.original = t.normalized = "Keep my cart"
                t.reply = "Your cart is unchanged."
                return END
        separate = choice.action == "separate"
        switching = choice.action == "switch" or separate
        if separate and s.group:
            raise Error("STALE_RECOMMENDATION")
        t.original = t.normalized = (
            "Add to a separate bag: "
            if separate
            else "Switch restaurant and add "
            if switching
            else "Add "
        ) + item.dish.name
        t.intent = "order"
        s.cart = Cart.model_validate(await self.call("view_cart"))
        if choice.version != s.cart.version or (switching and not s.cart.restaurant_id):
            raise Error("CART_CHANGED")
        if s.group and s.cart.items and not switching:
            return self.clarification(
                "The group already has a shared meal. Review your bag before changing it."
            )
        prior = source.limits or s.active
        diets = {s.active.diet}
        if source in s.messages[s.diet_since :]:
            diets.add(prior.diet)
        diet = next(
            (v for v in ("jain", "veg", "eggetarian", "nonveg") if v in diets), None
        )
        self.p = Plan(
            intent="order",
            dish=item.dish.name,
            quantity=s.group.portions if s.group else 1,
            diet=diet,
            budget=min(
                x
                for x in (s.cart.constraints.budget, s.active.budget, prior.budget)
                if x
            ),
            max_eta=min(
                (x for x in (prior.max_eta, s.active.max_eta) if x), default=None
            ),
            allergens=sorted(set(prior.allergens + s.active.allergens)),
        )
        self.choice = item.dish
        self.card = dict(
            restaurant_id=item.restaurant.id,
            version=choice.version,
            price=item.dish.price,
            name=item.dish.name,
            separate=separate,
            switch_from=s.cart.restaurant_id if switching else None,
        )
        self.venue = item.restaurant.name
        return "edit"

    async def process(self):
        offer = self.s.category_offer
        self.s.category_offer = None
        if self.selection:
            return await self.select_card()
        t = self.t
        t.language = providers.language(t.original)
        # A narrow reply to a pending category offer is browsing consent only.
        # It cannot authorize checkout or a cart mutation.
        if (
            offer == "food"
            and not self.s.pending
            and self.s.stage in {"BROWSING", "CART_READY"}
            and policy.clean(t.original)
            in {"yes", "yes please", "sure", "okay", "haan", "हाँ", "हां"}
        ):
            self.invalidate()
            self.p = self.s.active.model_copy(
                update={
                    "intent": "discover",
                    "product_category": "food",
                    "category_source": "explicit",
                    "dish": None,
                    "meal_type": None,
                    "restaurant": None,
                    "cuisine": None,
                }
            )
            self.s.active = self.p
            self.s.question = None
            t.intent = "discover"
            return "resolve"
        if policy.uncertain_allergy(t.original):
            self.invalidate()
            return self.ask("conflict")
        memory_reply = await memory_context.natural_command(
            self.profile["id"], t.original
        )
        if memory_reply:
            self.invalidate()
            t.intent = "remember"
            t.reply = memory_reply
            if "?" in memory_reply:
                t.metrics.clarifications += 1
                self.emit("clarification_required", text=t.reply)
            return END
        if re.match(r"^remember\b", t.original, re.I):
            self.invalidate()
            t.intent = "remember"
            await memory_context.save_command(self.profile["id"], t.original)
            t.reply = "Preference saved."
            return END
        if policy.approval(t.original) or policy.rejection(t.original):
            if (
                len(self.s.messages) > self.s.reset_since
                and t.language == "en"
                and self.s.messages[-1].language != "en"
            ):
                t.language = self.s.messages[-1].language
        elif (
            t.language != "en"
            and not policy.cart_phrase(t.original)
            and not policy.filter_only(t.original)
            and not policy.exclusion_only(t.original)
            and not policy.blocked(t.original)
            and cfg.sarvam_enabled
            and cfg.sarvam_api_key.get_secret_value()
        ):
            start = time.monotonic()
            try:
                # Keep identifiers out of translation. Actual order and dish IDs are resolved from original text only.
                if not re.search(r"\b(?:[RD]\d{3,}|[a-f0-9]{32})\b", t.original, re.I):
                    t.normalized = await providers.translate(t.original)
                    t.metrics.sarvam = "translated"
            except Exception:
                t.metrics.sarvam = "fallback"
            finally:
                t.metrics.sarvam_ms = (time.monotonic() - start) * 1000
        self.emit("language_processed", language=t.language, sarvam=t.metrics.sarvam)
        if policy.approval(t.original):
            t.intent = "confirm"
            if not self.secret or not self.s.pending:
                return self.ask("missing")
            if self.s.pending.expires <= time.time():
                self.invalidate()
                return "preview"
            if (
                self.s.pending.additional_required
                and self.s.stage == "AWAITING_APPROVAL"
            ):
                self.stage("AWAITING_HIGH_VALUE_APPROVAL")
                self.t.reply = f"₹{self.s.pending.summary.total} " + self.say("high")
                self.emit(
                    "approval_required",
                    stage=self.s.stage,
                    total=self.s.pending.summary.total,
                )
                return END
            if self.s.stage == (
                "AWAITING_HIGH_VALUE_APPROVAL"
                if self.s.pending.additional_required
                else "AWAITING_APPROVAL"
            ):
                return "checkout"
            return self.ask("missing")
        self.invalidate()
        if policy.rejection(t.original) or policy.blocked(t.original):
            t.intent = "reject"
            t.reply = self.say("stop")
            return END
        if exclusions := policy.exclusion_only(t.original):
            t.intent = "clarify"
            active = self.s.active
            active.allergens = sorted(set(active.allergens) | exclusions)
            return self.clarification(
                "इनसे बचेंगे। क्या ढूँढूँ?"
                if t.language == "hi"
                else "I'll exclude "
                + ", ".join(sorted(exclusions))
                + " from searches. What should I find?",
                reason="allergy",
            )
        if policy.past_selection(t.original):
            index = policy.reference_index(t.original)
            t.intent = "clarify"
            if index is not None and index < len(self.s.options):
                return self.clarification(
                    f"Did you mean to add {self.s.options[index].name}? Nothing changed. Say ‘add the {['first', 'second'][index]} one’ to add it.",
                    keep_options=True,
                    reason="which",
                )
            return self.ask("which")
        if policy.clean(t.original) == "review my cart":
            t.intent = "preview"
            return "preview"
        return "extract"

    async def extract(self):
        t, s = self.t, self.s
        started = time.monotonic()
        context = await memory_context.build(s, self.profile, self.call, self.previous)
        t.metrics.context_ms = (time.monotonic() - started) * 1000
        self.preferences = context["preferences"]
        try:
            group = party.parse(t.original)
        except ValueError:
            return self.clarification(
                "Please specify every subgroup, dietary needs and a shared budget. I can offer one compatible dish from one restaurant."
            )
        if group:
            if s.cart.items:
                return self.clarification(
                    "Your bag already contains items. Clear it first to plan one shared meal from one restaurant."
                )
            budget = min(
                group.budget, s.active.budget or group.budget, s.cart.constraints.budget
            )
            p = Plan(
                intent="discover",
                quantity=group.portions,
                budget=budget,
                diet=group.diet,
                allergens=group.allergens,
            )
            t.intent = "discover"
            # Intersect with the previous safety envelope, not with food words
            # from another subgroup's soft preference.
            self.p = policy.reconcile(
                t.model_copy(update={"original": "", "normalized": ""}), p, s.active
            )
            s.active = self.p
            s.group = group
            s.question = None
            return "resolve"
        action = policy.cart_phrase(t.original)
        if action:
            items = s.cart.items
            if action == "both":
                return self.ask("which")
            if action == "select":
                p = Plan(intent="order", quantity=1)
            elif action == "remove":
                index = policy.reference_index(t.original)
                if index is None or index >= len(items):
                    return self.ask("which")
                self.cart_target = items[index]
                p = Plan(intent="remove")
            else:
                if len(items) != 1:
                    return self.ask("which")
                count = {"one": 1, "two": 2, "increment": items[0].quantity + 1}[action]
                if count > 999:
                    raise Error("INVALID_QUANTITY")
                p = Plan(intent="quantity", quantity=count)
        elif reset := policy.reset_search(t.original, s.active):
            p = reset
        elif re.fullmatch(r"Add D[0-9]{4}", t.original):
            # Legacy cards carried just a dish ID. Resolve only a recorded option.
            key = t.original[4:]
            source = next(
                (
                    m
                    for m in reversed(s.messages)
                    if any(x.dish.id == key for x in m.recommendations)
                ),
                None,
            )
            if not source or not any(d.id == key for d in s.options):
                raise Error("STALE_TURN")
            match = next(x for x in source.recommendations if x.dish.id == key)
            self.selection = Selection(
                source=source.id,
                dish_id=key,
                restaurant_id=match.restaurant.id,
                version=s.cart.version,
            )
            return await self.select_card()
        else:
            p = await providers.reason(t, context, self.client.schemas)
        if p.intent == "discover" and policy.requested_kind(t.original):
            if re.fullmatch(
                r"(?:non[ -]?veg(?:etarian)?|eggs?)(?: dishes| food| options| meals)?",
                p.dish or "",
                re.I,
            ):
                p.dish = None
        policy.ground(t.original, p, s.active)
        memory_context.prevent_promotion(p, t, self.preferences)
        self.p = policy.reconcile(t, p, s.active)
        t.intent = p.intent
        s.question = None
        if p.intent == "clarify" and policy.possible_allergy_conflict(
            t.original, s.cart.constraints.allergens
        ):
            return self.ask("allergy")
        if p.intent in {"clarify", "reject", "confirm", "remember"}:
            return self.ask("clarify")
        if not action and not policy.permitted(t.original, p.intent, p.dish):
            return self.ask("conflict")
        if (
            p.intent in ("order", "discover", "restaurant", "menu", "replace")
            and re.search(r"chicken|mutton|चिकन", t.original, re.I)
            and self.profile["diet"] != "nonveg"
        ):
            return self.ask("diet")
        if p.intent == "order" and not any(
            [
                policy.reference_index(t.original) is not None,
                p.dish,
                p.restaurant,
                p.cuisine,
                p.diet,
                p.min_spice,
                p.budget,
                p.allergens,
                p.max_eta,
                re.search(
                    r"\bD\d{4}\b|first|second|previous|repeat|pichla|that",
                    t.original,
                    re.I,
                ),
            ]
        ):
            return self.ask("clarify")
        if p.intent == "preview" and (
            set(self.p.allergens) - set(s.cart.constraints.allergens)
            or (self.p.diet and self.p.diet not in s.cart.constraints.diets)
        ):
            return self.ask("conflict")
        if s.group and p.intent in {"discover", "menu", "restaurant", "order"}:
            if p.intent == "order" and (
                s.cart.items or (p.quantity not in (None, 1, s.group.portions))
            ):
                return self.clarification(
                    "This group needs one shared meal. Clear the bag before choosing a different option."
                )
            self.p.quantity = s.group.portions
        if s.group and p.intent in {"replace", "quantity"}:
            return self.clarification(
                "Keep one portion per person. Clear the bag to change the group size."
            )
        s.active = self.p
        return "resolve"

    def clarification(self, text, keep_options=False, reason="group"):
        if not keep_options:
            self.s.options = []
        self.t.metrics.clarifications += 1
        self.s.question = self.t.reply = text
        self.emit("clarification_required", text=text, reason=reason)
        return END

    async def resolve(self):
        p, s, t = self.p, self.s, self.t
        if p.intent == "cart":
            t.reply = self.describe(s.cart)
            self.emit("cart_updated", **s.cart.model_dump())
            return END
        if p.intent == "preview":
            return "preview"
        if p.intent in ("track", "cancel"):
            match = re.search(r"\b[a-f0-9]{32}\b", t.original)
            key = match[0] if match else s.order_id
            if not key:
                return self.ask("missing")
            data = await self.call(
                "track_order" if p.intent == "track" else "cancel_order", order_id=key
            )
            t.order_id = data["order_id"]
            self.emit("order_status", **data)
            t.reply = f"{data['order_id']} · {data['status']}"
            return END
        if p.intent in ("order", "discover", "restaurant", "menu", "replace"):
            return "find"
        return "edit"

    def reference(self):
        if hasattr(self, "cart_target"):
            return self.cart_target
        items = self.s.cart.items
        matches = [
            x
            for x in items
            if x.dish_id.lower() in self.t.original.lower()
            or x.name.lower() in self.t.original.lower()
        ]
        if len(matches) == 1:
            return matches[0]
        if len(items) == 1:
            return items[0]
        if self.s.last_dish and not matches:
            return next((x for x in items if x.dish_id == self.s.last_dish.id), None)

    async def find(self):
        p, s, t = self.p, self.s, self.t
        original = t.original
        swap = p.intent == "replace"
        target = self.reference() if swap else None
        if swap and not target:
            return self.ask("which")
        key = re.search(r"\bR\d{3}\b", original, re.I)
        rid = (
            key[0].upper()
            if key
            else (
                s.cart.restaurant_id
                if swap or p.intent == "order"
                else s.restaurant_id
                if p.intent == "menu" and not p.restaurant
                else None
            )
        )
        explicit = re.search(r"\bD\d{4}\b", original, re.I)
        selected = explicit[0].upper() if explicit else None
        if p.intent == "order" and not selected:
            if (index := policy.reference_index(original)) is not None:
                if len(s.options) <= index:
                    return self.ask("which")
                selected = s.options[index].id
            elif re.search("repeat|pichla", original, re.I):
                if not s.last_dish:
                    return self.ask("which")
                selected = s.last_dish.id
        qty = p.quantity or (target.quantity if target else 1)
        budget = min(s.cart.constraints.budget, p.budget or s.cart.constraints.budget)
        free = (
            budget
            - (s.cart.total if p.intent in ("order", "replace") else 0)
            + (target.quantity * target.price if target else 0)
        )
        if s.group and free < qty:
            return self.clarification(
                "The shared budget cannot cover one portion per person. Try a smaller group in a new chat."
            )
        if free < qty:
            raise Error("BUDGET_EXCEEDED")
        filters = dict(
            city=self.profile["city"],
            is_open=True,
            allergens=sorted(set(s.cart.constraints.allergens + p.allergens)),
            max_price=free // qty,
            limit=100,
        )
        if selected:
            filters["dish_id"] = selected
        elif kind := policy.requested_kind(original):
            filters["veg_type"] = kind
        # MCP already applies the authenticated diet. Preserve stricter cart
        # restrictions in discovery and in every diagnostic search as well.
        diets = set(s.cart.constraints.diets) | {p.diet}
        for diet in ("jain", "veg", "eggetarian"):
            if diet in diets:
                filters["diet"] = diet
                break
        for name in ("cuisine", "min_spice", "max_spice", "max_eta", "taste"):
            if getattr(p, name) is not None:
                filters[name] = getattr(p, name)
        if p.product_category and p.category_source != "inferred":
            filters["product_category"] = p.product_category
        if p.meal_type:
            filters["meal_type"] = p.meal_type
        if p.temperature and p.temperature_required:
            filters["temperature"] = p.temperature
        if p.restaurant:
            filters["restaurant_name"] = p.restaurant
        if p.dish and not selected:
            filters["dish_name"] = p.dish
        if p.less_spicy and swap:
            if not s.last_dish or target.dish_id != s.last_dish.id:
                return self.ask("which")
            if not s.last_dish.spice_level:
                return self.ask("none")
            filters["max_spice"] = min(
                filters.get("max_spice", 5), s.last_dish.spice_level - 1
            )
        pairs = []
        if rid:
            menu = await self.call("get_menu", restaurant_id=rid, **filters)
            pairs = [(menu["restaurant"], d) for d in menu["dishes"]]
        else:
            found = (await self.call("search_restaurants", **filters))["restaurants"]
            if p.intent == "menu" and len(found) == 1:
                menu = await self.call(
                    "get_menu", restaurant_id=found[0]["id"], **filters
                )
                pairs = [(menu["restaurant"], d) for d in menu["dishes"]]
            else:
                pairs = [(r, r["matching_dish"]) for r in found]
        alternative = None
        if (
            not pairs
            and not rid
            and not s.group
            and p.intent == "discover"
            and not selected
            and filters.get("allergens")
            and not p.restaurant
        ):
            # A stray leading word can obscure a dish. Offer a literal suffix
            # as a question only, retaining every safety filter.
            phrase = re.fullmatch(
                r"[a-zA-Z]{3,20} ([a-zA-Z -]{3,40}) without (?:peanuts?|gluten|dairy|soy|eggs?)",
                policy.clean(original),
            )
            if phrase and len(t.metrics.tools) < cfg.agent_max_tool_calls:
                candidate = phrase[1].strip()
                found = (
                    await self.call(
                        "search_restaurants", **{**filters, "dish_name": candidate}
                    )
                )["restaurants"]
                pairs = [
                    (r, r["matching_dish"])
                    for r in found
                    if candidate in r["matching_dish"]["name"].lower()
                ]
                if pairs:
                    alternative = candidate
        # Discovery returns only the fastest match per venue. Ask MCP for preferred
        # IDs as well, retaining all current filters and leaving room for checkout.
        if (
            pairs
            and not selected
            and p.intent in ("discover", "restaurant", "menu", "order")
        ):
            seen = {dish["id"] for _, dish in pairs}
            wanted = []
            for pref in self.preferences:
                if pref["kind"] == "dish":
                    wanted.append(pref["value"])
                if pref["kind"] == "meal":
                    wanted.extend(pref["value"])
            for dish_id in list(dict.fromkeys(wanted))[:2]:
                if (
                    dish_id in seen
                    or len(t.metrics.tools) + 3 >= cfg.agent_max_tool_calls
                ):
                    continue
                if rid:
                    more = await self.call(
                        "get_menu", restaurant_id=rid, dish_id=dish_id, **filters
                    )
                    pairs.extend((more["restaurant"], d) for d in more["dishes"])
                else:
                    more = await self.call(
                        "search_restaurants", dish_id=dish_id, **filters
                    )
                    pairs.extend((r, r["matching_dish"]) for r in more["restaurants"])
        pairs = [
            (r, d)
            for r, d in pairs
            if (not selected or d["id"] == selected)
            and (not target or d["id"] != target.dish_id)
        ]
        if not pairs:
            s.options = []
            limits = [
                *([filters["diet"]] if "diet" in filters else []),
                *([filters["veg_type"]] if "veg_type" in filters else []),
                *["exclude " + v for v in filters["allergens"]],
            ]
            if p.max_eta:
                limits.append(f"{p.max_eta} min")
            if p.min_spice is not None:
                limits.append(f"spice ≥ {p.min_spice}/5")
            if p.max_spice is not None:
                limits.append(f"spice ≤ {p.max_spice}/5")
            if p.cuisine:
                limits.append(p.cuisine)
            limits.extend([f"₹{budget}", f"×{qty}"])
            label = {
                "en": "No matching options with these limits",
                "hi": "इन शर्तों पर कोई मेल नहीं मिला",
            }.get(t.language, "In limits mein match nahi mila")
            detail = label + " (" + ", ".join(dict.fromkeys(limits)) + "). "
            question = self.say("none").split(". ")[-1].split("। ")[-1]
            if p.product_category == "beverage" and p.category_source != "inferred":
                detail = {
                    "en": "No beverages are available in the catalogue under these limits. Would you like food options instead?",
                    "hi": "इन शर्तों में कैटलॉग में कोई पेय उपलब्ध नहीं है। क्या खाने के विकल्प दिखाऊँ?",
                }.get(
                    t.language,
                    "In limits mein catalogue mein drinks available nahi hain. Chaho toh food options dikhaun?",
                )
                self.s.category_offer = "food"
                t.reply = s.question = detail
                t.metrics.clarifications += 1
                self.emit("clarification_required", text=t.reply, reason="none")
                return END
            if p.temperature and p.temperature_required:
                temperature = p.temperature
                detail = {
                    "en": f"The catalogue has no matching items with a verified {temperature} serving temperature. Please tell me if you would like a different search.",
                    "hi": "इन शर्तों में परोसने के तापमान की पुष्टि वाला कोई विकल्प नहीं मिला। क्या आप कुछ और खोजना चाहेंगे?",
                }.get(
                    t.language,
                    "In limits mein serving temperature verify nahi ho paaya. Chaho toh kuch aur search kar sakte hain.",
                )
                t.reply = s.question = detail
                t.metrics.clarifications += 1
                self.emit("clarification_required", text=t.reply, reason="none")
                return END
            if p.taste or p.dish:
                topic = p.dish or p.taste
                detail = {
                    "en": f"No matches for {topic} under your current limits. ",
                    "hi": f"इन शर्तों में {topic} नहीं मिला। ",
                }.get(t.language, f"In limits mein {topic} ka match nahi mila. ")
            if (
                not selected
                and not rid
                and p.intent in ("discover", "restaurant", "order")
            ):
                reason, explanation, matches = await self.explain_miss(filters)
                if reason == "cuisine" and not s.group:
                    detail, question = explanation, ""
                else:
                    detail += explanation
            if s.group:
                detail += f"No single restaurant has a shared option for {s.group.portions} portions under these restrictions. Try another dish. "
            t.reply = s.question = detail + question
            t.metrics.clarifications += 1
            self.emit("clarification_required", text=t.reply, reason="none")
            return END
        meal = climate = None
        if p.intent == "discover" and not (
            p.dish or p.cuisine or p.restaurant or p.high_rating or selected
        ):
            meal = party.meal(self.profile["city"])
            climate = await weather.hint(self.profile["city"])

            def contextual(pair):
                return sum(
                    any(term in pair[1]["name"].lower() for term in signal[1])
                    for signal in (meal, climate)
                    if signal
                )

            pairs.sort(key=contextual, reverse=True)
        if self.preferences:
            pairs.sort(
                key=lambda pair: memory_context.rank(pair, self.preferences),
                reverse=True,
            )
        if s.group:
            pairs.sort(key=lambda x: party.score(s.group, x), reverse=True)
        if p.high_rating:
            pairs.sort(key=lambda x: -x[1]["rating"])
        # Search returns the fastest dish per venue, often all vegetarian.
        # Supply variety only for open-ended discovery under the same limits.
        if (
            p.intent == "discover"
            and not s.group
            and not selected
            and not rid
            and not p.dish
            and not p.restaurant
            and not p.high_rating
            and not alternative
            and not re.search(
                r"\b(no|not|avoid|without|exclude|except|never|nahi|mat|bina)\b|नहीं|बिना|मत ",
                original,
                re.I,
            )
            and "veg_type" not in filters
            and not diets.intersection({"veg", "jain"})
            and len(t.metrics.tools) < cfg.agent_max_tool_calls
        ):
            kind = "egg" if "eggetarian" in diets else "nonveg"
            if not any(d["veg_type"] == kind for _, d in pairs[:5]):
                extra = await self.call("search_restaurants", **filters, veg_type=kind)
                if extra["restaurants"]:
                    venue = extra["restaurants"][0]
                    candidate = venue["matching_dish"]
                    pairs = [pair for pair in pairs if pair[1]["id"] != candidate["id"]]
                    pairs.insert(1, (venue, candidate))
        r, d = pairs[0]
        s.options = [Dish.model_validate(x) for _, x in pairs[:5]]
        s.restaurant_id = r["id"]
        if p.intent not in ("order", "replace"):
            for venue, dish in pairs[:5]:
                reasons = []
                if climate and any(term in dish["name"].lower() for term in climate[1]):
                    reasons.append("Suggested for " + climate[0] + " · Open-Meteo")
                if meal and any(term in dish["name"].lower() for term in meal[1]):
                    reasons.append("Suggested for " + meal[0])
                if s.group:
                    reasons.append(
                        f"{qty} portions · ₹{dish['price'] * qty} total · {s.group.diet} compatible"
                    )
                for pref in self.preferences:
                    k, value = pref["kind"], pref["value"]
                    if (
                        k == "cuisine"
                        and value == venue["cuisine"]
                        and pref["source"] == "explicit"
                    ):
                        reasons.append("Saved cuisine")
                    if k == "dish" and value == dish["id"]:
                        reasons.append(
                            "Saved dish"
                            if pref["source"] == "explicit"
                            else "Often ordered"
                        )
                    if k == "spice" and value == dish["spice_level"]:
                        reasons.append("Preferred spice level")
                    if k == "spend" and value[0] <= dish["price"] <= value[1]:
                        reasons.append("Within your usual range")
                t.recommendations.append(
                    Recommendation(restaurant=venue, dish=dish, reasons=reasons)
                )
            self.emit(
                "recommendations", items=[row.model_dump() for row in t.recommendations]
            )
            t.reply = self.say("options")
            if p.taste and p.intent == "discover":
                names = list(
                    dict.fromkeys(
                        f"{dish['name']} (₹{dish['price']})" for _, dish in pairs[:5]
                    )
                )
                listed = ", ".join(names[:3])
                t.reply = {
                    "en": f"Here are matching options: {listed}.",
                    "hi": f"ये विकल्प उपलब्ध हैं: {listed}।",
                }.get(t.language, f"Ye options mil rahe hain: {listed}.")
            if p.temperature and not p.temperature_required:
                note = {
                    "en": " Serving temperature is not listed.",
                    "hi": " परोसने का तापमान सूची में नहीं है।",
                }.get(
                    t.language, " Serving temperature catalogue mein listed nahi hai."
                )
                t.reply += note
            if alternative:
                t.reply = s.question = (
                    f"Did you mean {alternative}? These matches keep your exclusions. Nothing was added."
                )
                t.metrics.clarifications += 1
            if s.group:
                t.reply = f"{s.group.people} people ({s.group.label()}). Choose one shared dish, {qty} portions, up to ₹{budget} total. Add selects all {qty} portions."
            return END
        self.choice = Dish.model_validate(d)
        return "edit"

    async def explain_miss(self, filters):
        """Probe one dimension at a time. Never modify active constraints or the bag."""
        probes = [
            (("min_spice", "max_spice"), "spice"),
            (("cuisine",), "cuisine"),
            (("restaurant_name",), "restaurant"),
        ]
        for keys, label in probes:
            if not any(k in filters for k in keys):
                continue
            if len(self.t.metrics.tools) >= cfg.agent_max_tool_calls:
                break
            query = {k: v for k, v in filters.items() if k not in keys}
            query["limit"] = 2
            matches = (await self.call("search_restaurants", **query))["restaurants"]
            if not matches:
                continue
            if label == "cuisine":
                names = ", ".join(
                    dict.fromkeys(r["matching_dish"]["name"] for r in matches)
                )
                if label == "cuisine" and not self.s.group:
                    return (
                        label,
                        self.say("miss_cuisine")
                        .format(
                            city=filters["city"],
                            cuisine=filters["cuisine"],
                            names=names,
                            diet=filters.get("diet") or filters.get("veg_type") or "",
                        )
                        .replace(" ()", ""),
                        [],
                    )
                if label == "cuisine":
                    return label, "", []
                return label, self.say("miss_dish").format(names=names) + " ", matches
            return label, self.say("miss_" + label) + " ", []
        return None, "", []

    async def edit(self):
        p, s = self.p, self.s
        old = self.reference()
        if p.intent not in ("clear", "order") and not old:
            return self.ask("which")
        limits = dict(
            budget=min(
                s.cart.constraints.budget, p.budget or s.cart.constraints.budget
            ),
            constraints=dict(diet=p.diet, allergens=p.allergens, max_eta=p.max_eta),
        )
        if p.intent == "clear":
            result = await self.call("clear_cart")
            s.active = Plan(intent="clear")
            s.group = None
            s.last_dish = None
        elif p.intent == "order":
            limit = min(
                s.cart.constraints.budget, p.budget or s.cart.constraints.budget
            )
            try:
                result = await self.call(
                    "add_to_cart",
                    dish_id=self.choice.id,
                    quantity=p.quantity or 1,
                    budget=limit,
                    constraints=limits["constraints"],
                    **({"card": self.card} if self.card else {}),
                )
            except Error as exc:
                if not self.card or exc.code != "RESTAURANT_CONFLICT":
                    raise
                self.t.conflict = self.selection
                return self.clarification(
                    f"Your cart contains items from {s.cart.restaurant_name or 'another restaurant'}. {self.choice.name} is from {self.venue}. "
                    + (
                        "Keep your cart or replace it with this selection?"
                        if s.group
                        else "Add it to a separate bag to keep both. Each bag checks out separately."
                    ),
                    keep_options=True,
                    reason="restaurant",
                )
            if self.card:
                s.active = p
                s.question = None
            s.last_dish = self.choice
        elif p.intent == "remove":
            result = await self.call("remove_from_cart", dish_id=old.dish_id)
        else:
            qty = p.quantity or (old.quantity if p.intent == "replace" else None)
            if not qty:
                return self.ask("which")
            if (
                p.budget
                and s.cart.total
                - old.quantity * old.price
                + qty * (self.choice.price if p.intent == "replace" else old.price)
                > p.budget
            ):
                raise Error("BUDGET_EXCEEDED")
            if p.intent == "replace":
                result = await self.call(
                    "replace_cart_item",
                    dish_id=old.dish_id,
                    replacement_id=self.choice.id,
                    **limits,
                    quantity=qty,
                )
                s.last_dish = self.choice
            else:
                result = await self.call(
                    "update_cart_item", dish_id=old.dish_id, quantity=qty, **limits
                )
        s.cart = Cart.model_validate(result)
        self.invalidate()
        self.emit("cart_updated", **result)
        if not s.cart.items:
            self.t.reply = self.say("empty")
            return END
        return "preview"

    def describe(self, c):
        if not c.items:
            return self.say("empty")
        return (
            ", ".join(f"{x.quantity} × {x.name}" for x in c.items)
            + f" · ₹{c.total} · {c.eta} min"
        )

    async def preview(self):
        data = await self.call("preview_order")
        pending = Pending.model_validate(data)
        c = pending.summary
        if set(self.s.active.allergens) - set(c.constraints.allergens):
            return self.ask("allergy")
        group = self.s.group
        if group and (
            len(c.items) != 1
            or c.items[0].quantity != group.portions
            or group.diet not in c.constraints.diets
            or set(group.allergens) - set(c.constraints.allergens)
            or c.total > group.budget
        ):
            return self.clarification(
                "This bag does not match the group. Clear it and choose one compatible shared dish."
            )
        if (self.s.active.max_eta and c.eta > self.s.active.max_eta) or (
            self.s.active.budget and c.total > self.s.active.budget
        ):
            return self.ask("conflict")
        self.s.cart = Cart.model_validate(data["summary"])
        self.s.pending = pending
        self.secret = data["confirmation_id"]
        self.stage("AWAITING_APPROVAL")
        self.emit("order_preview", **pending.model_dump())
        self.emit("approval_required", stage=self.s.stage)
        self.t.reply = (
            (
                ("Checkout for this bag only · " if c.saved_bags else "")
                + self.describe(c)
            )
            + f" · {c.address.line}, {c.address.city}\n"
            + self.say("approve")
        )
        return END

    async def checkout(self):
        s = self.s
        self.stage("EXECUTING_CHECKOUT")
        token = self.secret
        if s.pending.additional_required:
            token = (await self.call("approve_order", confirmation_id=token))[
                "confirmation_id"
            ]
        await asyncio.sleep(0)
        result = await self.call("place_order", confirmation_id=token)
        self.invalidate()
        s.order_id = result["order_id"]
        s.cart = None
        s.active = Plan(intent="clarify")
        s.group = None
        self.stage("ORDER_PLACED")
        self.t.order_id = s.order_id
        self.emit("order_placed", **result)
        self.t.reply = f"{self.say('placed')} · {s.order_id} · {result['status']}"
        return END

    async def run(self):
        graph = StateGraph(Flow)

        def wrap(fn):
            async def node(state):
                if state["steps"] >= cfg.agent_max_iterations:
                    raise Error("ITERATION_LIMIT")
                return {"route": await fn(), "steps": state["steps"] + 1}

            return node

        for name in (
            "process",
            "extract",
            "resolve",
            "find",
            "edit",
            "preview",
            "checkout",
        ):
            graph.add_node(name, wrap(getattr(self, name)))
            graph.add_conditional_edges(name, lambda state: state["route"])
        graph.add_edge(START, "process")
        await graph.compile().ainvoke(
            {"route": "process", "steps": 0},
            config={"recursion_limit": cfg.agent_max_iterations + 2},
        )
