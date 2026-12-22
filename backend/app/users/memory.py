"""Structured taste preferences. No authority over medical constraints or checkout."""

import hashlib
import json
import re
import time
from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator
from sqlalchemy import select

from app.core.runtime import Error, add, change, one
from app.database.schema import (
    dishes,
    order_items,
    orders,
    restaurants,
)
from app.database.schema import preferences as prefs

CUISINES = {
    "Desserts",
    "Seafood",
    "Chinese",
    "Street Food",
    "Biryani",
    "South Indian",
    "Healthy",
    "North Indian",
}
INGREDIENTS = set(
    "onion garlic tomato mushroom coriander cilantro ginger chilli chili capsicum paneer tofu cheese butter cream milk dairy curd yogurt coconut potato cabbage carrot corn peas spinach broccoli peanut cashew almond nuts mustard sesame egg meat chicken mutton fish prawn seafood shellfish soy gluten wheat rice sugar mint lemon pickle mayonnaise olive pineapple beans cauliflower brinjal pepper cumin".split()
)
Kind = Literal["cuisine", "dish", "restaurant", "dislike", "spice", "spend", "meal"]


class Preference(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Kind
    value: str | int | list[int] | list[str]

    @model_validator(mode="after")
    def canonical(self):
        k, v = self.kind, self.value
        if isinstance(v, str):
            v = v.strip()
            if k == "cuisine":
                v = v.title()
            if k == "dislike":
                v = v.lower()
            if k in ("restaurant", "dish"):
                v = v.upper()
        valid = False
        if k == "spice":
            valid = type(v) is int and 0 <= v <= 5
        elif k == "spend":
            valid = (
                isinstance(v, list)
                and len(v) == 2
                and all(type(n) is int for n in v)
                and 0 <= v[0] <= v[1] <= 100000000
            )
        elif k == "meal":
            valid = (
                isinstance(v, list)
                and 1 <= len(v) <= 8
                and all(isinstance(i, str) and re.fullmatch("D[0-9]{4}", i) for i in v)
            )
            if valid:
                v = sorted(set(v))
        elif isinstance(v, str):
            valid = (
                k == "cuisine"
                and v in CUISINES
                or k == "dislike"
                and v in INGREDIENTS
                or k == "dish"
                and re.fullmatch("D[0-9]{4}", v)
                or k == "restaurant"
                and re.fullmatch("R[0-9]{3}", v)
            )
        if not valid:
            raise ValueError("Invalid preference")
        self.value = v
        return self

    @property
    def slot(self):
        return (
            "single"
            if self.kind in ("spice", "spend")
            else hashlib.sha256(json.dumps(self.value).encode()).hexdigest()
        )


def recent(s, user_id):
    # Cap learning evidence by order, not item count. Never select addresses or confirmation digests.
    q = (
        select(
            orders.c.id,
            orders.c.total,
            orders.c.restaurant_id,
            restaurants.c.cuisine,
            restaurants.c.city,
        )
        .join(restaurants)
        .where(orders.c.user_id == user_id, orders.c.status == "DELIVERED")
        .order_by(orders.c.created.desc(), orders.c.id)
        .limit(20)
    )
    history = {
        r.id: dict(
            total=r.total,
            restaurant=r.restaurant_id,
            cuisine=r.cuisine,
            city=r.city,
            items=[],
        )
        for r in s.execute(q)
    }
    if history:
        q = (
            select(order_items.c.parent, order_items.c.dish_id, dishes.c.spice_level)
            .join(dishes)
            .where(order_items.c.parent.in_(history))
            .order_by(order_items.c.dish_id)
        )
        for r in s.execute(q):
            history[r.parent]["items"].append((r.dish_id, r.spice_level))
    return list(history.values())


def infer(history):
    counts = Counter()
    for order in history:
        ids = tuple(i for i, _ in order["items"])
        counts["restaurant", order["restaurant"]] += 1
        counts["cuisine", order["cuisine"]] += 1
        for dish in set(ids):
            counts["dish", dish] += 1
        if 1 <= len(ids) <= 8:
            counts["meal", ids] += 1
        levels = {level for _, level in order["items"]}
        if len(levels) == 1:
            counts["spice", levels.pop()] += 1
    if len(history) >= 3:
        totals = sorted(o["total"] for o in history)
        trim = len(totals) // 5
        counts["spend", (totals[trim], totals[-1 - trim])] = len(totals)
    for (kind, value), n in counts.most_common():
        if n < 3:
            continue
        try:
            p = Preference(
                kind=kind, value=list(value) if isinstance(value, tuple) else value
            )
        except ValidationError:
            continue
        yield p, round(min(0.95, n / (len(history) + 1)), 3)


def refresh(s, user_id, history):
    # All callers hold the account row lock. Respect edits and permanent opt-outs.
    existing = {
        (r.kind, r.slot): r
        for r in s.execute(prefs.select().filter_by(user_id=user_id))
    }
    active = set()
    for p, confidence in infer(history):
        key = (p.kind, p.slot)
        if key in active:
            continue
        active.add(key)
        row = existing.get(key)
        if row is None:
            add(
                s,
                prefs,
                user_id=user_id,
                kind=p.kind,
                slot=p.slot,
                value=p.value,
                updated=time.time(),
                confidence=confidence,
                source="inferred",
                suppressed=False,
            )
        elif (
            not row.suppressed
            and row.source == "inferred"
            and (row.confidence != confidence or row.value != p.value)
        ):
            change(
                s,
                prefs,
                row.id,
                value=p.value,
                confidence=confidence,
                updated=time.time(),
            )
    for key, row in existing.items():
        if key not in active and row.source == "inferred" and not row.suppressed:
            s.execute(prefs.delete().filter_by(id=row.id, user_id=user_id))


def visible(s, user_id):
    q = (
        prefs.select()
        .filter_by(user_id=user_id, suppressed=False)
        .order_by(
            prefs.c.source,
            prefs.c.confidence.desc(),
            prefs.c.updated.desc(),
            prefs.c.id,
        )
    )
    for row in s.execute(q):
        try:
            p = Preference(kind=row.kind, value=row.value)
        except ValidationError:
            continue
        if p.slot != row.slot:
            continue
        yield dict(
            id=row.id,
            **p.model_dump(),
            created=row.created,
            updated=row.updated,
            source=row.source,
            confidence=row.confidence,
        )


def listing(s, user_id):
    refresh(s, user_id, recent(s, user_id))
    return list(visible(s, user_id))


def forget(s, user_id, key):
    row = one(s, prefs, id=key, user_id=user_id, suppressed=False)
    if not row:
        raise Error("PREFERENCE_NOT_FOUND", 404)
    change(s, prefs, key, suppressed=True, value=None, updated=time.time())


def remember(s, user_id, p, key=None):
    if p.kind == "restaurant" and not one(s, restaurants, id=p.value):
        raise Error("RESTAURANT_NOT_FOUND", 404)
    if p.kind in ("dish", "meal"):
        ids = [p.value] if p.kind == "dish" else p.value
        rows = (
            s.execute(select(dishes.c.restaurant_id).where(dishes.c.id.in_(ids)))
            .scalars()
            .all()
        )
        if len(rows) != len(ids) or len(set(rows)) != 1:
            raise Error("INVALID_DISH_SELECTION", 422)
    target = one(s, prefs, user_id=user_id, kind=p.kind, slot=p.slot)
    if key:
        old = one(s, prefs, id=key, user_id=user_id, suppressed=False)
        if not old:
            raise Error("PREFERENCE_NOT_FOUND", 404)
        if old["kind"] != p.kind:
            raise Error("PREFERENCE_KIND_CHANGED", 422)
        if not target or key != target["id"]:
            forget(s, user_id, key)
    values = dict(
        value=p.value,
        source="explicit",
        confidence=1.0,
        updated=time.time(),
        suppressed=False,
    )
    if target:
        new_id = target["id"]
        change(s, prefs, new_id, **values)
    else:
        new_id = add(s, prefs, user_id=user_id, kind=p.kind, slot=p.slot, **values)[
            "id"
        ]
    return next(r for r in visible(s, user_id) if r["id"] == new_id)
