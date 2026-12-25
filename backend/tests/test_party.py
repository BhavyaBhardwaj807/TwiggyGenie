from datetime import datetime, timezone

import pytest

from app.agent import party
from tests.test_agent import chat as chat
from tests.test_mcp import url as url
from tests.test_memory import account as account
from tests.test_memory import send

group = "We are four people. Two are vegetarian, one is Jain, and one eats eggs. Total budget is ₹1200."


def test_shared_meal(account):
    state = send(account, group)
    assert state["group"]["portions"] == 4 and state["options"]
    assert not state["pending"]
    assert all(
        d["jain_friendly"] and d["price"] * 4 <= 800 and "gluten" not in d["allergens"]
        for d in state["options"]
    )
    preview = send(
        account, "Add " + state["options"][0]["id"], state["conversation_id"]
    )
    assert preview["pending"]["summary"]["items"][0]["quantity"] == 4
    assert preview["pending"]["summary"]["total"] <= 800
    assert not account.get("/api/orders").json()
    placed = send(account, "Confirm order", state["conversation_id"])
    assert placed["stage"] == "ORDER_PLACED" and placed["group"] is None


def test_group_preview_guard(chat):
    chat(group)
    s = chat.state()
    assert s["options"] and s["group"]["budget"] == 1200
    chat("Add " + s["options"][0]["id"])
    assert chat.state()["pending"]
    chat("Make it two")
    assert not chat.state()["pending"]
    chat("yes")
    assert not chat.h.get("/api/orders").json()


def test_group_invalid(account):
    for text in [
        group.replace("four", "five"),
        group.replace("Jain", "vegan"),
        group.replace("vegetarian", "vegetarian allergic to unknown"),
    ]:
        state = send(account, text)
        assert state["question"] and not state["pending"] and not state["options"]
    p = party.parse(
        "Group of 3. Two are veg without peanuts prefer mild, one is jain. Budget 600"
    )
    assert p.guests[0].preference == "mild" and p.allergens == ["peanut"]


@pytest.mark.parametrize(
    "utc,expected",
    [
        (2, "breakfast"),
        (7, "lunch"),
        (12, "evening snacks"),
        (15, "dinner"),
        (20, None),
    ],
)
def test_city_time(utc, expected):
    now = datetime(2026, 1, 1, utc, tzinfo=timezone.utc)
    assert (party.meal("Delhi", now) or (None,))[0] == expected
    assert party.meal("unknown", now) is None


def test_weather_cache_and_failure(monkeypatch):
    import asyncio
    import time

    from app.agent import weather

    calls = []

    class Response:
        def raise_for_status(self):
            return self

        def json(self):
            return {
                "current": dict(time=time.time(), temperature_2m=32, rain=0, showers=0)
            }

    async def get(self, url, params):
        calls.append(params)
        if len(calls) > 1:
            raise TimeoutError
        return Response()

    monkeypatch.setattr(weather.cfg, "weather_enabled", True)
    monkeypatch.setattr(weather, "cache", {})
    monkeypatch.setattr(weather.httpx.AsyncClient, "get", get)
    for _ in range(2):
        assert asyncio.run(weather.hint("Delhi"))[0] == "heat"
    assert len(calls) == 1
    assert asyncio.run(weather.hint("Pune")) is None
    assert asyncio.run(weather.hint("unknown")) is None
    assert len(calls) == 2


def test_hindi_reset(chat):
    chat("Find spicy dosa")
    chat("अब spice level matter नहीं करता।")
    assert chat.state()["active"]["min_spice"] is None
