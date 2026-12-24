import time
from concurrent.futures import ThreadPoolExecutor

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.runtime import Error, cfg, engine
from app.database.schema import orders
from app.guardrails.service import check, eta
from app.main import app

base = dict(city="Bengaluru", diet="nonveg", allergens=[], budget=5000)
item = dict(dish_id="D0001", quantity=1)
cart = "/api/cart"
items = cart + "/items"
order = "/api/orders"


def user(**kw):
    c = TestClient(app)
    t = c.post("/api/eval/token", json={**base, **kw}).json()["token"]
    c.headers["Authorization"] = "Bearer " + t
    return c


def code(r):
    return r.json()["error"]["code"]


def preview(c):
    return dict(confirmation_id=c.post(order + "/preview").json()["confirmation_id"])


def test_auth():
    c = TestClient(app)
    cred = dict(email="client@example.com", password="long enough password")
    assert c.post("/api/auth/register", json={**base, **cred}).status_code == 200
    assert c.post("/api/auth/login", json=cred).json()["token"]
    assert (
        c.post("/api/auth/login", json={**cred, "password": "invalid pass"}).status_code
        == 401
    )
    for token in [
        "bad",
        jwt.encode(dict(sub="x", exp=1), cfg.jwt_secret, algorithm="HS256"),
    ]:
        assert (
            c.get("/api/me", headers={"Authorization": "Bearer " + token}).status_code
            == 401
        )


def test_menu():
    c = user(diet="veg")
    q = dict(city="Bengaluru", dish_name="Mysore Masala Dosa", max_price=343)
    r = c.get("/api/restaurants", params=q).json()
    assert r[0]["id"] == "R001" and "description" not in r[0]
    menu = "/api/restaurants/R001/menu"
    assert c.get(menu, params=q).json()[0]["id"] == "D0001"
    assert not c.get(menu, params={**q, "max_eta": 1}).json()
    assert "R001" not in [
        x["id"]
        for x in c.get("/api/restaurants", params={**q, "max_price": 342}).json()
    ]
    assert eta({"lat": 0, "lng": 0}, {"lat": 0, "lng": 1}, 10) == 344
    closed = c.get("/api/restaurants?is_open=false").json()[0]["id"]
    d = c.get(f"/api/restaurants/{closed}/menu").json()[0]
    assert code(c.post(items, json=dict(item, dish_id=d["id"]))) == "RESTAURANT_CLOSED"


@pytest.mark.parametrize(
    "diet,kind,jain,allergens,expected",
    [
        ("veg", "egg", False, [], "DIET_VIOLATION"),
        ("jain", "veg", False, [], "DIET_VIOLATION"),
        ("jain", "veg", True, [], None),
        ("eggetarian", "egg", False, [], None),
        ("eggetarian", "nonveg", False, [], "DIET_VIOLATION"),
        ("veg", "veg", False, ["peanut"], "ALLERGEN_CONFLICT"),
        ("jain", "veg", True, ["tree_nut"], "ALLERGEN_CONFLICT"),
        ("veg", "veg", False, ["unknown"], "UNSAFE_METADATA"),
    ],
)
def test_rules(diet, kind, jain, allergens, expected):
    try:
        check(
            dict(veg_type=kind, jain_friendly=jain, allergens=allergens),
            diet,
            ["Peanuts", "tree nuts"],
        )
    except Error as e:
        assert e.code == expected
    else:
        assert expected is None


def test_cart():
    c = user(budget=300)
    assert code(c.post(items, json=item)) == "BUDGET_EXCEEDED"
    assert code(c.post(items, json=dict(item, quantity=0))) == "INVALID_QUANTITY"
    assert c.post(items, json=dict(item, budget=700)).json()["version"] == 1
    path = items + "/D0001"
    assert c.put(path, json=dict(quantity=2)).json()["total"] == 686
    assert code(c.put(path, json=dict(quantity=3))) == "BUDGET_EXCEEDED"
    assert (
        code(c.post(path + "/replace", json=dict(item, dish_id="bad")))
        == "DISH_NOT_FOUND"
    )
    assert c.get(cart).json()["version"] == 2
    assert (
        c.post(path + "/replace", json=dict(item, dish_id="D0002")).json()["items"][0][
            "dish_id"
        ]
        == "D0002"
    )
    assert (
        code(c.post(items, json=dict(item, dish_id="D0026"))) == "RESTAURANT_CONFLICT"
    )
    assert c.delete(items + "/D0002").json()["total"] == 0


def test_binding(monkeypatch):
    c, b = user(), user()
    assert c.get("/api/me").json()["id"] != b.get("/api/me").json()["id"]
    c.post(items, json=item)
    assert not b.get(cart).json()["items"]
    assert code(c.post(order)) == "CONFIRMATION_REQUIRED"
    p = preview(c)
    assert code(b.post(order, json=p)) == "INVALID_CONFIRMATION"
    c.post(items, json=item)
    assert code(c.post(order, json=p)) == "CART_CHANGED"
    p = preview(c)
    c.put("/api/me", json=dict(diet="veg", budget=999, allergens=[]))
    assert code(c.post(order, json=p)) == "PROFILE_CHANGED"
    p = preview(c)
    c.put("/api/me/address", json=dict(city="Pune", line="Road", lat=18, lng=73))
    assert code(c.post(order, json=p)) == "PROFILE_CHANGED"
    monkeypatch.setattr(cfg, "confirmation_seconds", -1)
    assert code(c.post(order, json=preview(c))) == "CONFIRMATION_EXPIRED"


def test_high_and_cancel():
    c = user()
    c.post(items, json=dict(item, quantity=6))
    p = preview(c)
    assert code(c.post(order, json=p)) == "ADDITIONAL_CONFIRMATION_REQUIRED"
    new = c.post(order + "/approve", json=p).json()["confirmation_id"]
    assert code(c.post(order, json=p)) == "INVALID_CONFIRMATION"
    path = order + "/" + c.post(order, json=dict(confirmation_id=new)).json()["id"]
    b = user()
    assert b.get(path).status_code == b.post(path + "/cancel").status_code == 404
    assert c.post(path + "/cancel").json()["status"] == "CANCELLED"
    assert c.get(path).json()["status"] == "CANCELLED"


def test_race_and_lifecycle():
    c = user()
    c.post(items, json=item)
    p = preview(c)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: c.post(order, json=p), range(2)))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert code(c.post(order, json=p)) == "CONFIRMATION_USED"
    key = next(r.json()["id"] for r in results if r.status_code == 200)
    path = order + "/" + key
    for i, status in enumerate(
        ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    ):
        with engine.begin() as con:
            con.execute(
                orders.update().filter_by(id=key).values(created=time.time() - 60 * i)
            )
        assert c.get(path).json()["status"] == status
        if i >= 2:
            assert code(c.post(path + "/cancel")) == "CANNOT_CANCEL"


def test_eval_controls(monkeypatch):
    from app.main import hits

    hits.clear()
    c = TestClient(app)
    monkeypatch.setattr(cfg, "eval_mode", False)
    assert c.post("/api/eval/token", json=base).status_code == 404
    monkeypatch.setattr(cfg, "eval_mode", True)
    assert c.post("/api/eval/token", json=dict(base, admin=True)).status_code == 422
    monkeypatch.setattr(cfg, "rate", 2)
    assert c.post("/api/eval/token", json=base).status_code == 429


def test_recheck():
    from app.database.schema import restaurants

    c = user()
    c.post(items, json=item)
    p = preview(c)

    def opened(value):
        with engine.begin() as con:
            con.execute(restaurants.update().filter_by(id="R001").values(is_open=value))

    try:
        opened(False)
        assert code(c.post(order, json=p)) == "RESTAURANT_CLOSED"
        assert code(c.post(order + "/preview")) == "RESTAURANT_CLOSED"
    finally:
        opened(True)
    assert c.post(order, json=p).status_code == 200


def test_bad_seed(tmp_path):
    import json
    from pathlib import Path

    from sqlalchemy.orm import Session

    from scripts.seed import seed

    d = json.loads(
        Path("../data/twiggy_genie_v1/dishes.json").read_text(encoding="utf8")
    )[0]
    (tmp_path / "restaurants.json").write_text("[]")
    (tmp_path / "dishes.json").write_text(
        json.dumps(
            [
                dict(d, restaurant_id="R999"),
                dict(d, allergens=None),
                dict(d, jain_friendly="false"),
            ]
        )
    )
    with Session(engine) as s:
        assert seed(s, tmp_path)["dishes"]["invalid"] == 3


def test_snapshot():
    from sqlalchemy.exc import DBAPIError

    from app.database.schema import order_items

    c = user()
    c.post(items, json=item)
    key = c.post(order, json=preview(c)).json()["id"]
    with pytest.raises(DBAPIError, match="immutable"):
        with engine.begin() as con:
            con.execute(order_items.update().filter_by(parent=key).values(price=1))
    assert c.get(order + "/" + key).json()["items"][0]["price"] == 343


def test_profile_restrictions_reset_only_empty_bag():
    c = user()
    assert c.post(items, json={**item, "budget": 500}).is_success
    assert c.delete(items + "/" + item["dish_id"]).is_success
    before = c.get(cart).json()
    assert before["constraints"]["budget"] == 500
    settings = dict(
        diet="veg",
        allergens=["soy"],
        budget=1000,
        reset_empty_version=before["version"],
    )
    assert c.put("/api/me", json=settings).status_code == 200
    after = c.get(cart).json()
    assert after["constraints"] == dict(diets=["veg"], allergens=["soy"], budget=1000)
    assert c.put("/api/me", json=settings).status_code == 409
    assert c.post(items, json=item).is_success
    full = c.get(cart).json()
    settings.update(reset_empty_version=full["version"], diet="jain")
    assert c.put("/api/me", json=settings).status_code == 409
    assert c.get(cart).json() == full
    assert c.get("/api/me").json()["diet"] == "veg"


@pytest.mark.parametrize("diet", ["eggetarian", "nonveg"])
def test_replace_personal_diet_after_last_item_removed(diet):
    from app.database.schema import carts, conversations

    c = user(diet="veg", allergens=["egg"])
    chat = c.post("/api/chat/conversations").json()["conversation_id"]
    with engine.begin() as con:
        state = con.scalar(
            conversations.select()
            .with_only_columns(conversations.c.state)
            .filter_by(id=chat)
        )
        state["active"]["diet"] = "jain"
        con.execute(conversations.update().filter_by(id=chat).values(state=state))
        con.execute(
            carts.update()
            .filter_by(user_id=state["user_id"])
            .values(
                budget=500,
                constraints={
                    "diets": ["veg", "jain"],
                    "allergens": ["soy"],
                    "max_eta": 45,
                },
            )
        )
    settings = dict(
        diet=diet,
        budget=1000,
        allergens=["egg"],
        replace_diet_version=0,
        conversation_id=chat,
    )
    assert c.put("/api/me", json=settings).is_success
    limits = c.get(cart).json()["constraints"]
    assert limits == dict(diets=[diet], allergens=["egg", "soy"], budget=500)
    assert c.get("/api/chat/conversations/" + chat).json()["active"]["diet"] is None
    assert c.put("/api/me", json=settings).status_code == 409


def test_full_reset_is_atomic_and_requires_explicit_removals():
    c = user(allergens=["soy"])
    assert c.post(items, json=item).is_success
    before = c.get(cart).json()
    previous = preview(c)
    path = "/api/me/restrictions"
    payload = dict(
        version=before["version"], settings=dict(diet="veg", budget=1, allergens=[])
    )
    assert code(c.put(path, json=payload)) == "ALLERGY_CONFIRMATION_REQUIRED"
    payload["remove_allergens"] = ["soy"]
    assert code(c.put(path, json=payload)) == "BUDGET_EXCEEDED"
    assert c.get(cart).json() == before
    assert c.get("/api/me").json()["allergens"] == ["soy"]
    assert c.put(path, json={**payload, "clear_bag": True}).is_success
    assert c.get(cart).json()["items"] == []
    assert code(c.post(order, json=previous)) == "CART_CHANGED"
    assert code(c.put(path, json=payload)) == "CART_CHANGED"


def test_reset_rejects_foreign_conversation():
    foreign = user().post("/api/chat/conversations").json()["conversation_id"]
    c = user()
    req = dict(
        version=0,
        conversation_id=foreign,
        settings=dict(diet="jain", budget=200, allergens=[]),
    )
    assert c.put("/api/me/restrictions", json=req).status_code == 404
    assert c.get("/api/me").json()["diet"] == "nonveg"
