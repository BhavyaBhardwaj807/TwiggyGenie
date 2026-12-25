from contextlib import contextmanager

import pytest

from app.core.runtime import engine
from app.database.schema import dishes, restaurants, users
from tests.test_mcp import url as url
from tests.test_memory import account as account
from tests.test_memory import send


def card(state, index=0):
    turn = state["messages"][-1]
    item = turn["recommendations"][index]
    return dict(
        source=turn["id"],
        dish_id=item["dish"]["id"],
        restaurant_id=item["restaurant"]["id"],
        version=state["cart"]["version"],
        action="add",
    )


def click(h, state, selection):
    path = "/api/chat/conversations/" + state["conversation_id"]
    data = dict(
        text="Confirm order",
        selection=selection,
        expected_turn=state["messages"][-1]["id"],
    )
    response = h.post(path + "/messages", json=data).raise_for_status()
    assert "event: done" in response.text
    result = h.get(path).json()
    last = result["messages"][-1]
    assert last["metrics"]["llm_requests"] == 0
    assert not any(
        tool["name"]
        in {"search_restaurants", "get_menu", "place_order", "approve_order"}
        for tool in last["metrics"]["tools"]
    )
    assert not h.get("/api/orders").json()
    return result


@pytest.mark.parametrize("slot", [0, 2, -1])
def test_exact_card(account, slot):
    state = send(account)
    selection = card(state, slot)
    state = send(account, "Show dinner options", state["conversation_id"])
    result = click(account, state, selection)
    assert result["pending"], result["messages"][-1]["error"]
    line = result["cart"]["items"][0]
    assert (
        line["dish_id"] == selection["dish_id"]
        and result["cart"]["restaurant_id"] == selection["restaurant_id"]
    )
    assert result["messages"][-1]["original"] == "Add " + line["name"]
    stale = click(account, result, selection)
    assert stale["messages"][-1]["error"] == "CART_CHANGED"
    assert stale["cart"]["items"][0]["quantity"] == 1
    if line["price"] * 2 <= 800:
        again = click(
            account, stale, dict(selection, version=result["cart"]["version"])
        )
        assert again["cart"]["items"][0]["quantity"] == 2


@contextmanager
def temporary(table, key, **updates):
    with engine.begin() as conn:
        row = conn.execute(table.select().filter_by(id=key)).mappings().one()
        conn.execute(table.update().filter_by(id=key).values(**updates))
    try:
        yield
    finally:
        with engine.begin() as conn:
            conn.execute(
                table.update().filter_by(id=key).values(**{k: row[k] for k in updates})
            )


def test_switch(account):
    state = send(account)
    a, b = card(state), card(state, -1)
    assert a["restaurant_id"] != b["restaurant_id"]
    added = click(account, state, a)
    before = account.get("/api/cart").json()
    b["version"] = before["version"]
    conflict = click(account, added, b)
    assert conflict["messages"][-1]["conflict"] == b
    assert not conflict["pending"]
    assert account.get("/api/cart").json() == before
    keep = click(account, conflict, dict(b, action="keep"))
    assert account.get("/api/cart").json() == before
    invalid = click(account, keep, dict(b, action="switch"))
    assert invalid["messages"][-1]["error"] == "STALE_RECOMMENDATION"
    conflict = click(account, invalid, b)
    with temporary(restaurants, b["restaurant_id"], is_open=False):
        closed = click(account, conflict, dict(b, action="switch"))
        assert closed["messages"][-1]["error"] == "RESTAURANT_CLOSED"
        assert account.get("/api/cart").json() == before
    conflict = click(account, closed, b)
    after = click(account, conflict, dict(b, action="switch"))
    assert after["pending"] and [x["dish_id"] for x in after["cart"]["items"]] == [
        b["dish_id"]
    ]


@pytest.mark.parametrize(
    "changes,error",
    [
        ({"allergens": ["gluten"]}, "ALLERGEN_CONFLICT"),
        ({"veg_type": "nonveg"}, "DIET_VIOLATION"),
        ({"price": 9999}, "STALE_RECOMMENDATION"),
        ({"name": "Similar dish"}, "STALE_RECOMMENDATION"),
    ],
)
def test_changed_card(account, changes, error):
    state = send(account)
    selection = card(state)
    with temporary(dishes, selection["dish_id"], **changes):
        result = click(account, state, selection)
        assert result["messages"][-1]["error"] == error
        assert not account.get("/api/cart").json()["items"]


def test_limits_and_identity(account):
    state = send(account)
    selection = card(state)
    invalid = click(account, state, dict(selection, restaurant_id="other"))
    assert invalid["messages"][-1]["error"] == "STALE_RECOMMENDATION"
    with temporary(users, state["user_id"], budget=1):
        blocked = click(account, invalid, selection)
        assert blocked["messages"][-1]["error"] == "BUDGET_EXCEEDED"
    with temporary(restaurants, selection["restaurant_id"], city="Delhi"):
        missing = click(account, blocked, selection)
        assert missing["messages"][-1]["error"] == "DISH_NOT_FOUND"
    assert not account.get("/api/cart").json()["items"]


def test_delhi_card_selection(url, monkeypatch):
    import httpx

    from app.agent import providers
    from app.agent.models import Plan
    from app.core.runtime import cfg
    from tests.test_mcp import headers, token

    monkeypatch.setattr(cfg, "mcp_server_url", url + "/mcp")

    async def extract(turn, *args):
        if "Paneer" in turn.original:
            return Plan(
                intent="menu",
                restaurant="Tadka Express 33",
                dish="Paneer Butter Masala",
                diet="jain",
            )
        return Plan(
            intent="discover",
            dish="Peanut Chikki (Regular)",
            restaurant="Tiffin Darbar 63",
            diet="jain",
        )

    monkeypatch.setattr(providers, "reason", extract)
    with httpx.Client(
        base_url=url,
        headers=headers(token(url, city="Delhi", diet="veg", budget=1000)),
        trust_env=False,
        timeout=60,
    ) as h:
        state = send(h, "Show Jain Paneer Butter Masala at Tadka Express 33")
        matches = [
            i
            for i, d in enumerate(state["options"])
            if d["name"] == "Paneer Butter Masala"
        ]
        assert len(matches) >= 2
        pick = card(state, matches[1])
        added = click(h, state, pick)
        assert added["cart"]["items"][0]["dish_id"] == pick["dish_id"]
        state = send(
            h,
            "Find Jain Peanut Chikki (Regular) at Tiffin Darbar 63",
            state["conversation_id"],
        )
        assert state["options"][0]["price"] == 187
        conflict = click(h, state, card(state))
        assert (
            "Tadka Express 33" in conflict["question"]
            and "Tiffin Darbar 63" in conflict["question"]
        )
        assert conflict["messages"][-1]["original"] == "Add Peanut Chikki (Regular)"
        assert h.get("/api/cart").json()["items"] == added["cart"]["items"]


def test_diet_reset_discovery_and_add(url, monkeypatch):
    import httpx

    from app.agent import providers
    from app.agent.models import Plan
    from app.core.runtime import cfg
    from tests.test_mcp import headers, token

    monkeypatch.setattr(cfg, "mcp_server_url", url + "/mcp")

    async def extract(turn, context, schemas):
        if "South Indian" in turn.original:
            return Plan(intent="discover", cuisine="South Indian", diet="veg")
        if turn.original == "Jain food":
            return Plan(intent="discover", diet="jain")
        assert context["active"]["diet"] is None
        assert all(not row["diet"] for row in context["history"]["recent"])
        return Plan(
            intent="discover", dish="non veg" if "non veg" in turn.original else None
        )

    monkeypatch.setattr(providers, "reason", extract)
    with httpx.Client(
        base_url=url,
        headers=headers(
            token(url, city="Delhi", diet="nonveg", allergens=["soy"], budget=1000)
        ),
        trust_env=False,
        timeout=60,
    ) as h:
        state = send(h, "Jain food")
        key = state["conversation_id"]
        first = click(h, state, card(state))
        line = first["cart"]["items"][0]
        removed = (
            h.delete("/api/cart/items/" + line["dish_id"]).raise_for_status().json()
        )
        assert "jain" in removed["constraints"]["diets"]
        h.put(
            "/api/me",
            json=dict(
                diet="nonveg",
                allergens=["soy"],
                budget=1000,
                replace_diet_version=removed["version"],
                conversation_id=key,
            ),
        ).raise_for_status()
        state = send(h, "Show dinner options", key)
        assert any(x["veg_type"] == "nonveg" for x in state["options"])
        state = send(h, "Show non veg options", key)
        assert state["options"] and all(
            x["veg_type"] == "nonveg" and "soy" not in x["allergens"]
            for x in state["options"]
        )
        pick = card(state)
        result = click(h, state, pick)
        assert (
            result["pending"]
            and result["cart"]["items"][0]["dish_id"] == pick["dish_id"]
        )
        assert "jain" not in result["cart"]["constraints"]["diets"]
        paused = send(h, "Not yet", key)
        miss = send(h, "Show vegetarian South Indian food", key)
        reply = miss["messages"][-1]["reply"]
        assert "Delhi" in reply and "South Indian" in reply and "veg" in reply, reply
        assert "nonveg" not in reply and "alternatives" in reply
        assert miss["cart"]["items"] == paused["cart"]["items"]
        assert not miss["pending"] and not miss["options"]


def test_legacy_card_add(account):
    state = send(account)
    selected = card(state)
    result = send(account, "Add " + selected["dish_id"], state["conversation_id"])
    assert (
        result["pending"]
        and result["cart"]["items"][0]["dish_id"] == selected["dish_id"]
    )
    assert not any(
        t["name"] in {"search_restaurants", "get_menu"}
        for t in result["messages"][-1]["metrics"]["tools"]
    )


def test_reset_mid_chat_keeps_compatible_bag_but_expires_preview(account):
    prior = send(account, "Show Jain dinner under 700")
    selected = card(prior)
    state = click(account, prior, selected)
    assert state["pending"]
    key = state["conversation_id"]
    payload = dict(
        version=state["cart"]["version"],
        conversation_id=key,
        settings=dict(diet="nonveg", budget=1200, allergens=["gluten"]),
    )
    path = "/api/me/restrictions"
    assert account.put(path, json=payload).status_code == 409
    payload["expected_turn"] = state["messages"][-1]["id"]
    assert account.put(path, json=payload).is_success
    reset = account.get("/api/chat/conversations/" + key).json()
    assert reset["messages"] == state["messages"]
    assert (
        not reset["pending"]
        and not reset["options"]
        and reset["active"]["budget"] is None
    )
    assert reset["cart"]["items"] == state["cart"]["items"]
    assert reset["cart"]["constraints"] == dict(
        diets=["nonveg"], budget=1200, allergens=["gluten"]
    )
    send(account, "Confirm order", key)
    assert not account.get("/api/orders").json()
    send(account, "Show dinner options", key)
    assert not account.contexts[-1]["history"]["recent"]
    stale = click(
        account, account.get("/api/chat/conversations/" + key).json(), selected
    )
    assert stale["messages"][-1]["error"] == "STALE_RECOMMENDATION"


def test_separate_bags(account):
    state = send(account)
    a, b = card(state), card(state, -1)
    first = click(account, state, a)
    b["version"] = first["cart"]["version"]
    conflict = click(account, first, b)
    second = click(account, conflict, dict(b, action="separate"))
    c = account.get("/api/cart").json()
    assert second["pending"], second["messages"][-1]["error"]
    assert c["items"][0]["dish_id"] == b["dish_id"]
    assert c["saved_bags"][0]["items"] == first["cart"]["items"]
    action = dict(index=0, version=c["version"])
    with temporary(restaurants, a["restaurant_id"], is_open=False):
        assert account.post("/api/cart/bags", json=action).status_code == 409
        assert account.get("/api/cart").json() == c
    restored = account.post("/api/cart/bags", json=action).raise_for_status().json()
    assert restored["items"] == first["cart"]["items"]
    assert restored["saved_bags"][0]["items"] == c["items"]
    assert account.post("/api/cart/bags", json=action).status_code == 409
    cleared = account.delete("/api/cart").raise_for_status().json()
    assert cleared["saved_bags"] == restored["saved_bags"]
    assert not account.get("/api/orders").json()
