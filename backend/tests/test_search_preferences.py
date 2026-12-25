from app.agent import policy, providers
from app.agent.models import Plan, Turn
from tests.test_mcp import url as url
from tests.test_memory import account as account
from tests.test_memory import send, store


def test_switch_and_reset(account, monkeypatch):
    store(account, "cuisine", "Chinese")
    store(account, "spice", 4)

    async def sticky(*args):
        return Plan(intent="discover", cuisine="Chinese", min_spice=4)

    monkeypatch.setattr(providers, "reason", sticky)
    first = send(account, "Spicy Chinese food under 600, no peanuts")
    key = first["conversation_id"]
    second = send(account, "Show mild South Indian food", key)
    assert second["active"]["max_spice"] == 1
    assert second["active"]["min_spice"] is None
    assert second["active"]["cuisine"] == "South Indian"
    result = send(account, "any spice level is fine", key)
    assert result["active"]["min_spice"] is result["active"]["max_spice"] is None
    assert result["active"]["cuisine"] == "South Indian"
    assert result["active"]["budget"] == 600
    assert "peanut" in result["active"]["allergens"]
    items = result["messages"][-1]["recommendations"]
    assert items
    for item in items:
        assert item["restaurant"]["cuisine"] == "South Indian"
        d = item["dish"]
        assert d["price"] <= 600 and d["veg_type"] == "veg"
        assert not {"peanut", "gluten"}.intersection(d["allergens"])
    fresh = send(account, "Show dinner options")
    assert fresh["active"]["min_spice"] is fresh["active"]["cuisine"] is None


def test_filter_followup():
    prior = Plan(
        intent="discover", cuisine="Chinese", min_spice=4, budget=500, diet="jain"
    )
    for text, low, high in [
        ("more options", 4, None),
        ("try dosa", None, None),
        ("no spice", None, 0),
        ("spice level 2", 2, 2),
        ("any spice level is fine but mild only", None, 1),
    ]:
        turn = Turn(id="m", original=text, normalized=text, language="en")
        current = policy.reconcile(turn, Plan(intent="discover", min_spice=4), prior)
        assert (current.min_spice, current.max_spice) == (low, high)
        assert current.budget == 500 and current.diet == "jain"


def test_empty_search_suggests_only_catalogue_results(account, monkeypatch):
    async def missing(*args):
        return Plan(intent="discover", dish="UnlistedMealXYZ")

    monkeypatch.setattr(providers, "reason", missing)
    result = send(account, "Find UnlistedMealXYZ under 500 without peanuts")
    assert result["options"] and not result["pending"]
    reply = result["messages"][-1]["reply"]
    assert result["messages"][-1]["recommendations"]
    assert "UnlistedMealXYZ" not in reply
    catalogue = account.get("/api/catalogue").json()
    assert any(d["name"] in reply for d in catalogue["dishes"])
    for item in result["messages"][-1]["recommendations"]:
        assert item["dish"]["price"] <= 500
        assert "peanut" not in item["dish"]["allergens"]
    assert result["active"]["budget"] == 500
    assert not account.get("/api/cart").json()["items"]
    tiny = send(account, "Find UnlistedMealXYZ under 1")
    assert "Other dishes that fit:" not in tiny["question"]
    assert not tiny["options"]


def test_spice_diagnosis_and_retry(account, monkeypatch):
    async def dosa(*args):
        return Plan(intent="discover", dish="Mysore Masala Dosa")

    monkeypatch.setattr(providers, "reason", dosa)
    result = send(account, "Find Mysore Masala Dosa with spice level 0")
    assert "spice level rules out" in result["question"]
    assert not result["options"]
    retry = send(account, "any spice level is fine", result["conversation_id"])
    assert retry["options"] and all(
        d["name"].startswith("Mysore Masala Dosa") for d in retry["options"]
    )
    assert not retry["pending"]
