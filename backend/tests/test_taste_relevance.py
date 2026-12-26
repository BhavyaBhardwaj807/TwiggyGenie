import json

import pytest

from app.agent import providers
from app.agent.models import Plan
from app.menus.tastes import tastes
from tests.test_mcp import url as url
from tests.test_memory import account as account
from tests.test_memory import send

# Each utterance is independently written. The fake model deliberately returns
# a savoury dish for broad cravings to exercise the real grounding and MCP path.
CASES = [
    ("I want something sweet", "sweet"),
    ("Show me some desserts", "sweet"),
    ("Something sweet to eat please", "sweet"),
    ("Craving a little dessert today", "sweet"),
    ("Any sweet dishes under 500?", "sweet"),
    ("mujhe kuch meetha khana h", "sweet"),
    ("kuch mitha ho jaye", "sweet"),
    ("aaj meetha khane ka mann hai", "sweet"),
    ("मेरे लिए कुछ मीठा दिखाओ", "sweet"),
    ("कुछ मिठाई खाने का मन है", "sweet"),
    ("sweet sa kuch suggest karo", "sweet"),
    ("koi dessert batao", "sweet"),
    ("Something tangy please", "tangy"),
    ("I feel like eating something sour", "tangy"),
    ("kuch khatta khane ka mann hai", "tangy"),
    ("कुछ खट्टा बताओ", "tangy"),
    ("Show a tangy snack", "tangy"),
    ("koi khatti cheez suggest karo", "tangy"),
    ("I want a light meal", "light"),
    ("Something light for lunch", "light"),
    ("kuch halka khana hai", "light"),
    ("कुछ हल्का खाना है", "light"),
    ("halke food options batao", "light"),
    ("Show me light food under 500", "light"),
    ("Something refreshing please", "refreshing"),
    ("I want a refreshing option", "refreshing"),
    ("kuch taaza sa khana hai", "refreshing"),
    ("कुछ ताज़ा बताओ", "refreshing"),
    ("I want something spicy", "spicy"),
    ("kuch teekha khana hai", "spicy"),
    ("कुछ तीखा खाने का मन है", "spicy"),
    ("Show spicy food under 500", "spicy"),
]


@pytest.fixture(scope="module")
def relevance_metrics(request):
    counts = {"cards": 0, "relevant": 0, "safe": 0}
    yield counts
    reporter = request.config.pluginmanager.get_plugin("terminalreporter")
    if reporter:
        reporter.write_line(f"Craving pipeline card metrics: {counts}")


@pytest.mark.parametrize(("utterance", "category"), CASES)
def test_cravings_through_agent_and_mcp(
    account, monkeypatch, utterance, category, relevance_metrics
):
    async def mistaken(*args):
        return Plan(
            intent="discover",
            dish="Mysore Masala Dosa",
            taste=category if category != "spicy" else None,
            min_spice=4 if category == "spicy" else None,
        )

    monkeypatch.setattr(providers, "reason", mistaken)
    state = send(account, utterance)
    recs = state["messages"][-1]["recommendations"]
    assert recs, state["messages"][-1]["reply"]
    catalogue = {d["id"]: d for d in account.get("/api/catalogue").json()["dishes"]}
    for rec in recs:
        dish = rec["dish"]
        relevance_metrics["cards"] += 1
        relevant = (
            dish["spice_level"] >= 4
            if category == "spicy"
            else category in tastes(dish["name"])
        )
        relevance_metrics["relevant"] += int(relevant)
        relevance_metrics["safe"] += int(
            dish["veg_type"] == "veg"
            and "gluten" not in dish["allergens"]
            and dish["price"] <= 800
        )
        assert dish["id"] in catalogue
        assert dish["name"] == catalogue[dish["id"]]["name"]
        assert dish["veg_type"] == "veg" and "gluten" not in dish["allergens"]
        assert dish["price"] <= 800
        if category == "spicy":
            assert dish["spice_level"] >= 4
        else:
            assert category in tastes(dish["name"])
            assert dish["name"] != "Mysore Masala Dosa"
    if category != "spicy":
        assert any(
            rec["dish"]["name"] in state["messages"][-1]["reply"] for rec in recs
        )
    assert not account.get("/api/cart").json()["items"]


def test_no_matches_and_new_intent(account, monkeypatch):
    async def extract(turn, *args):
        if "Rasmalai" in turn.original:
            return Plan(intent="discover", dish="Rasmalai")
        return Plan(intent="discover", taste="sweet", dish="Mysore Masala Dosa")

    monkeypatch.setattr(providers, "reason", extract)
    empty = send(account, "Show something sweet under 1")
    assert not empty["messages"][-1]["recommendations"]
    assert not empty["options"]
    state = send(account, "Find Rasmalai", empty["conversation_id"])
    # Budget persists until explicitly reset.
    assert not state["messages"][-1]["recommendations"]
    fresh = send(account, "Find Rasmalai")
    assert fresh["options"] and all("Rasmalai" in d["name"] for d in fresh["options"])


def test_one_match_and_turn_switch(account, monkeypatch):
    async def extract(turn, *args):
        text = turn.original
        if text == "Show something sweet":
            return Plan(intent="discover", taste="sweet", dish="Mysore Masala Dosa")
        if text == "Now something tangy":
            return Plan(intent="discover", taste="tangy", dish="Mysore Masala Dosa")
        return Plan(
            intent="discover",
            dish=chosen["dish"]["name"],
            restaurant=chosen["restaurant"]["name"],
        )

    monkeypatch.setattr(providers, "reason", extract)
    sweet = send(account, "Show something sweet")
    tangy = send(account, "Now something tangy", sweet["conversation_id"])
    assert tangy["options"] and all(
        "tangy" in tastes(d["name"]) for d in tangy["options"]
    )
    assert tangy["active"]["taste"] == "tangy"
    chosen = sweet["messages"][-1]["recommendations"][0]
    named = send(
        account, f"Find {chosen['dish']['name']} at {chosen['restaurant']['name']}"
    )
    assert len(named["options"]) == 1
    assert named["options"][0]["id"] == chosen["dish"]["id"]


def test_combined_constraints(account, monkeypatch):
    async def extract(*args):
        return Plan(intent="discover", taste="sweet", budget=400, allergens=["peanut"])

    monkeypatch.setattr(providers, "reason", extract)
    state = send(account, "Something sweet under 400 without peanuts")
    assert state["options"]
    for dish in state["options"]:
        assert "sweet" in tastes(dish["name"])
        assert dish["price"] <= 400 and dish["veg_type"] == "veg"
        assert not {"peanut", "gluten"}.intersection(dish["allergens"])


def test_observed_craving_trace(account, monkeypatch, capsys):
    async def extract(*args):
        return Plan(intent="discover", dish="Meetha", taste="sweet")

    monkeypatch.setattr(providers, "reason", extract)
    state = send(account, "mujhe kuch meetha khana h")
    turn = state["messages"][-1]
    assert state["active"]["taste"] == "sweet" and not state["active"]["dish"]
    assert turn["recommendations"]
    assert all("sweet" in tastes(r["dish"]["name"]) for r in turn["recommendations"])
    with capsys.disabled():
        print(
            json.dumps(
                {
                    "trace": "mock model -> grounded plan -> authenticated MCP -> cards",
                    "taste": state["active"]["taste"],
                    "dish_filter": state["active"]["dish"],
                    "tools": [x["name"] for x in turn["metrics"]["tools"]],
                    "cards": [r["dish"]["name"] for r in turn["recommendations"]],
                    "reply": turn["reply"],
                },
                ensure_ascii=True,
            )
        )


def test_named_hindi_dish_keeps_dish_filter(account, monkeypatch):
    async def extract(*args):
        return Plan(intent="discover", dish="Rasmalai", taste="sweet")

    monkeypatch.setattr(providers, "reason", extract)
    state = send(account, "मुझे रसमलाई चाहिए")
    assert state["active"]["dish"] == "Rasmalai"
    assert state["active"]["taste"] is None
    assert state["options"] and all("Rasmalai" in d["name"] for d in state["options"])


def test_negated_taste_does_not_override_positive_taste(account, monkeypatch):
    async def extract(*args):
        return Plan(intent="discover", taste="sweet", dish="Mysore Masala Dosa")

    monkeypatch.setattr(providers, "reason", extract)
    state = send(account, "Something not sweet but tangy")
    assert state["active"]["taste"] == "tangy"
    assert state["options"] and all(
        "tangy" in tastes(d["name"]) for d in state["options"]
    )
