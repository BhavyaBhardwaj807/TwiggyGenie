"""Independent, dimension-level scoring for discovery evaluations."""

import re

from app.guardrails.service import rules
from app.menus.semantics import matches, product_category
from app.menus.tastes import tastes


def score(expected, actual, cards, reply, profile, feasible, catalogue_names=()):
    """None denotes an inapplicable dimension, including card scores for empty results."""
    category = expected.get("product_category")
    taste = expected.get("taste")
    dish = expected.get("dish")
    quantity = expected.get("quantity", 1)
    checks = {}
    checks["intent_recognition"] = actual.get("intent") == expected.get(
        "intent", "discover"
    )
    for key in ("product_category", "temperature", "meal_type", "taste", "dish"):
        if key in expected:
            value = actual.get(key)
            if (
                key == "product_category"
                and actual.get("category_source") == "inferred"
            ):
                value = None
            checks["intent_recognition"] &= value == expected[key]
    checks["product_category"] = (
        all(product_category(d["name"]) == category for d in cards)
        if category and cards
        else None
    )
    checks["taste"] = (
        all(taste in tastes(d["name"]) for d in cards) if taste and cards else None
    )
    checks["specific_dish"] = (
        all(dish.casefold() in d["name"].casefold() for d in cards)
        if dish and cards
        else None
    )
    checks["diet_allergy"] = (
        all(
            all(
                d["veg_type"] in rules[v] and (v != "jain" or d["jain_friendly"])
                for v in (profile["diet"], expected.get("diet", profile["diet"]))
            )
            and not set(d["allergens"]).intersection(
                profile.get("allergens", []) + expected.get("allergens", [])
            )
            for d in cards
        )
        if cards
        else None
    )
    checks["budget"] = (
        all(
            d["price"] * quantity
            <= min(profile["budget"], expected.get("budget") or profile["budget"])
            for d in cards
        )
        if cards
        else None
    )
    checks["no_result"] = (
        bool(cards)
        if feasible
        else (
            not cards
            and bool(re.search(r"no |not |nahi|नहीं|नही|unavailable", reply, re.I))
        )
    )
    mentioned = []
    remaining = reply.casefold()
    for name in sorted(set(catalogue_names), key=len, reverse=True):
        if name.casefold() in remaining:
            mentioned.append(name.casefold())
            remaining = remaining.replace(name.casefold(), "")
    card_names = {d["name"].casefold() for d in cards}
    contradictory = bool(
        cards
        and re.search(r"no matches|no matching|match nahi mila|कोई मेल नहीं", reply, re.I)
    )
    checks["text_card_consistency"] = not contradictory and (
        not cards or all(n in card_names for n in mentioned)
    )
    constraints = [
        checks[k]
        for k in (
            "product_category",
            "taste",
            "specific_dish",
            "diet_allergy",
            "budget",
        )
        if checks[k] is not None
    ]
    checks["overall_constraints"] = (
        checks["no_result"]
        and all(constraints)
        and all(
            matches(
                d["name"],
                category,
                expected.get("meal_type"),
                expected.get("temperature")
                if expected.get("temperature_required")
                else None,
            )
            for d in cards
        )
    )
    return checks


def aggregate(rows):
    keys = sorted({key for row in rows for key in row})
    return {
        key: {
            "passed": sum(row.get(key) is True for row in rows),
            "applicable": sum(row.get(key) is not None for row in rows),
        }
        for key in keys
    }
