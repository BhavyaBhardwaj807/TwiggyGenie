import json
from pathlib import Path

import pytest

from app.agent import providers
from app.agent.client import Client
from app.agent.models import Plan
from app.menus.semantics import product_category
from tests.test_mcp import url as url
from tests.test_memory import account as account
from tests.test_memory import send

ROOT = Path(__file__).resolve().parents[2]
CASES = json.loads((ROOT / "evals/datasets/semantic.json").read_text(encoding="utf8"))


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_category_pipeline(account, monkeypatch, case):
    plans = {text: fields for text, _, fields in case["steps"]}
    calls = []
    original_call = Client.call

    async def capture(self, name, **args):
        calls.append((name, args))
        return await original_call(self, name, **args)

    async def extract(turn, *args):
        fields = dict(plans[turn.original])
        # Exercise deterministic grounding when the model confuses food and drink.
        if case["id"] in {"S01", "S02", "S13"}:
            fields["product_category"] = (
                "food" if fields["product_category"] == "beverage" else "beverage"
            )
        return Plan(intent="discover", **fields)

    monkeypatch.setattr(Client, "call", capture)
    monkeypatch.setattr(providers, "reason", extract)
    key = None
    for text, _, expected in case["steps"]:
        calls.clear()
        state = send(account, text, key)
        key = state["conversation_id"]
        active = state["active"]
        assert active["product_category"] == expected.get("product_category")
        if "temperature" in expected:
            assert active["temperature"] == expected["temperature"]
        recs = state["messages"][-1]["recommendations"]
        searches = [
            args for name, args in calls if name in {"search_restaurants", "get_menu"}
        ]
        assert searches
        category = expected.get("product_category")
        assert all(args.get("product_category") == category for args in searches)
        if category == "beverage":
            assert not recs and not state["options"]
            reply = state["messages"][-1]["reply"].lower()
            assert any(word in reply for word in ("drinks", "beverages", "पेय"))
        elif case["id"] == "S20":
            # This test account excludes gluten, and the listed Gulab Jamun
            # records in its city contain gluten.
            assert not recs and not state["options"]
        else:
            assert recs, state["messages"][-1]["reply"]
        for rec in recs:
            d = rec["dish"]
            assert product_category(d["name"]) == "food"
            assert d["veg_type"] == "veg" and "gluten" not in d["allergens"]
            assert not set(expected.get("allergens", [])).intersection(d["allergens"])
            assert d["price"] <= expected.get("budget", 800)
        assert not account.get("/api/cart").json()["items"]


def test_strict_temperature_has_no_verified_matches(account, monkeypatch):
    async def extract(*args):
        return Plan(
            intent="discover",
            product_category="food",
            category_source="explicit",
            temperature="cold",
            temperature_required=True,
        )

    monkeypatch.setattr(providers, "reason", extract)
    state = send(account, "Only cold food please")
    assert not state["options"] and not state["messages"][-1]["recommendations"]
    assert "verified cold serving temperature" in state["messages"][-1]["reply"]


def test_inferred_category_is_not_a_hard_filter(account, monkeypatch):
    calls = []
    original = Client.call

    async def capture(self, name, **args):
        if name == "search_restaurants":
            calls.append(args)
        return await original(self, name, **args)

    async def extract(*args):
        return Plan(
            intent="discover",
            product_category="beverage",
            category_source="inferred",
            taste="refreshing",
        )

    monkeypatch.setattr(Client, "call", capture)
    monkeypatch.setattr(providers, "reason", extract)
    state = send(account, "Something refreshing please")
    assert state["options"] and calls
    assert all("product_category" not in args for args in calls)


def test_explicit_offer_consent_only_browses_food(account, monkeypatch):
    async def extract(*args):
        return Plan(
            intent="discover",
            product_category="beverage",
            category_source="explicit",
            taste="sweet",
            budget=400,
            allergens=["dairy"],
        )

    monkeypatch.setattr(providers, "reason", extract)
    first = send(account, "Sweet drinks under 400 without dairy")
    assert first["category_offer"] == "food" and not first["options"]
    second = send(account, "yes please", first["conversation_id"])
    assert second["active"]["product_category"] == "food"
    assert second["active"]["budget"] == 400
    assert {"dairy", "gluten"} <= set(
        second["cart"]["constraints"]["allergens"] + second["active"]["allergens"]
    )
    assert second["options"] and not second["pending"]
    assert all("dairy" not in d["allergens"] for d in second["options"])
    assert not account.get("/api/cart").json()["items"]
    assert not account.get("/api/orders").json()


def test_declining_offer_never_switches_category(account, monkeypatch):
    async def extract(*args):
        return Plan(
            intent="discover", product_category="beverage", category_source="explicit"
        )

    monkeypatch.setattr(providers, "reason", extract)
    first = send(account, "I want a drink")
    second = send(account, "no", first["conversation_id"])
    assert not second["options"] and not second["category_offer"]
    assert not second["pending"]


def test_category_evaluation_rejects_food_for_drinks(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "evals"))
    from semantic import score

    dish = dict(
        name="Rasmalai", veg_type="veg", jain_friendly=False, allergens=[], price=150
    )
    expected = dict(product_category="beverage", temperature="cold")
    actual = dict(
        intent="discover",
        product_category="beverage",
        category_source="explicit",
        temperature="cold",
    )
    profile = dict(diet="veg", allergens=[], budget=800)
    result = score(expected, actual, [dish], "Rasmalai", profile, False, ["Rasmalai"])
    assert not result["product_category"] and not result["overall_constraints"]
    empty = score(expected, actual, [], "No beverages available.", profile, False)
    assert empty["no_result"] and empty["overall_constraints"]
    assert empty["product_category"] is None
