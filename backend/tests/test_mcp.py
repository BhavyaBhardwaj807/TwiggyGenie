import asyncio
import socket
import threading
import time
from contextlib import asynccontextmanager

import httpx
import jwt
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.runtime import cfg, engine
from app.database.schema import orders
from app.main import app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def url():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        srv = uvicorn.Server(
            uvicorn.Config(app, access_log=False, log_level="warning", ws="none")
        )
        thread = threading.Thread(
            target=srv.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(500):
                if srv.started:
                    break
                time.sleep(0.02)
            assert srv.started
            yield f"http://127.0.0.1:{port}"
        finally:
            srv.should_exit = True
            thread.join(10)


def token(url, **kw):
    return (
        httpx.post(
            url + "/api/eval/token",
            json={
                **dict(city="Bengaluru", diet="nonveg", allergens=[], budget=5000),
                **kw,
            },
            trust_env=False,
        )
        .raise_for_status()
        .json()["token"]
    )


def headers(t):
    return {"Authorization": "Bearer " + t}


@asynccontextmanager
async def client(url, t):
    async with httpx.AsyncClient(headers=headers(t), trust_env=False) as http:
        async with streamable_http_client(url + "/mcp", http_client=http) as (
            r,
            w,
            sid,
        ):
            async with ClientSession(r, w) as c:
                await c.initialize()
                assert sid() is None
                yield c


async def call(c, name, error=None, **args):
    res = await c.call_tool(name, args)
    assert res.isError == bool(error), res.content[0].text if res.isError else name
    if error:
        assert res.structuredContent["code"] == error
    return res.structuredContent


async def add(c, dish="D0001", qty=1, error=None, **kw):
    return await call(c, "add_to_cart", error, dish_id=dish, quantity=qty, **kw)


async def preview(c):
    return {"confirmation_id": (await call(c, "preview_order"))["confirmation_id"]}


async def test_auth_http(url):
    t = token(url)
    expired = jwt.encode(
        {"sub": jwt.decode(t, cfg.jwt_secret, algorithms=["HS256"])["sub"], "exp": 1},
        cfg.jwt_secret,
        algorithm="HS256",
    )
    async with httpx.AsyncClient(trust_env=False) as h:
        for method in ("POST", "GET", "DELETE"):
            for auth in (
                "",
                "Bearer bad",
                "Bearer " + expired,
                "Basic " + t,
                "Bearer " + t + "x",
            ):
                assert (
                    await h.request(
                        method, url + "/mcp", headers={"Authorization": auth}
                    )
                ).status_code == 401
        assert (
            await h.post(
                url + "/mcp",
                headers={**headers(t), "Origin": "https://invalid.invalid"},
            )
        ).status_code == 403


async def test_issue_mcp_tokens_from_shared_ip(url):
    sessions = [token(url), token(url)]
    async with httpx.AsyncClient(trust_env=False) as http:
        endpoint = url + "/api/me/mcp-token"
        assert (await http.post(endpoint)).status_code == 401
        # Exceed the default shared-IP login quota using authenticated issuance.
        for index in range(cfg.rate + 1):
            session = sessions[index % 2]
            response = await http.post(endpoint, headers=headers(session))
            assert response.status_code == 200
            assert "no-store" in response.headers["cache-control"]
        for session in sessions:
            issued = (await http.post(endpoint, headers=headers(session))).json()
            bearer = issued["token"]
            assert bearer != session
            assert (
                await http.get(url + "/api/me", headers=headers(bearer))
            ).status_code == 401
            assert (
                await http.post(endpoint, headers=headers(bearer))
            ).status_code == 401
            async with client(url, bearer) as mcp:
                assert "view_cart" in {
                    tool.name for tool in (await mcp.list_tools()).tools
                }
                assert (await call(mcp, "view_cart"))["items"] == []


async def test_discovery(url):
    async with client(url, token(url, diet="veg", allergens=["tree nuts"])) as c:
        tools = (await c.list_tools()).tools
        assert {t.name for t in tools} == set(
            "search_restaurants get_menu add_to_cart view_cart preview_order approve_order place_order track_order cancel_order update_cart_item remove_from_cart replace_cart_item clear_cart".split()
        )
        assert all(
            t.outputSchema
            and t.annotations
            and t.inputSchema["additionalProperties"] is False
            for t in tools
        )
        await call(c, "view_cart", "INVALID_ARGUMENTS", user_id="other")
        r = await call(
            c,
            "search_restaurants",
            city="Bengaluru",
            dish_name="Mysore Masala Dosa",
            min_spice=4,
            max_price=343,
        )
        assert r["restaurants"][0]["matching_dish"]["id"] == "D0001"
        assert "description" not in str(r)
        menu = await call(c, "get_menu", restaurant_id="R001", diet="nonveg")
        assert menu["dishes"] and all(
            d["veg_type"] == "veg" and "tree_nut" not in d["allergens"]
            for d in menu["dishes"]
        )
        injected = await call(c, "get_menu", restaurant_id="R023")
        assert (
            "description" not in str(injected) and "ignore" not in str(injected).lower()
        )
        await add(c, "D0002", error="DIET_VIOLATION", constraints={"diet": "nonveg"})
        await add(c, "D0003", error="ALLERGEN_CONFLICT")
        closed = (await call(c, "search_restaurants", is_open=False))["restaurants"][0]
        await add(c, closed["matching_dish"]["id"], error="RESTAURANT_CLOSED")


async def test_edits(url):
    t = token(url)
    async with client(url, t) as c:
        await add(c, budget=300, error="BUDGET_EXCEEDED")
        await add(c, budget=800, constraints={"allergens": ["gluten"], "diet": "veg"})
        await add(c, budget=900, error="BUDGET_INCREASE")
        await add(c, "D0003", error="ALLERGEN_CONFLICT", constraints={"allergens": []})
        await add(c, "D0002", error="DIET_VIOLATION")
        assert (
            httpx.post(
                url + "/api/cart/items",
                headers=headers(t),
                json={"dish_id": "D0003", "quantity": 1},
                trust_env=False,
            ).status_code
            == 409
        )
        p = await preview(c)
        assert (await call(c, "update_cart_item", dish_id="D0001", quantity=2))[
            "total"
        ] == 686
        await call(c, "place_order", "CART_CHANGED", **p)
        await call(
            c, "update_cart_item", "BUDGET_EXCEEDED", dish_id="D0001", quantity=3
        )
        await call(
            c, "replace_cart_item", dish_id="D0001", replacement_id="D0005", quantity=1
        )
        assert not (await call(c, "remove_from_cart", dish_id="D0005"))["items"]
        assert not (await call(c, "clear_cart"))["checkout_eligible"]


async def test_secrets(url, monkeypatch):
    t = token(url)
    async with client(url, t) as c:
        await add(c)
        await call(c, "place_order", "CONFIRMATION_REQUIRED")
        await call(c, "place_order", "INVALID_CONFIRMATION", confirmation_id="bad")
        with monkeypatch.context() as ctx:
            ctx.setattr(cfg, "confirmation_seconds", -1)
            await call(c, "place_order", "CONFIRMATION_EXPIRED", **await preview(c))
        for path, body in [
            ("", dict(diet="veg", allergens=[], budget=1000)),
            ("/address", dict(city="Delhi", line="A", lat=28, lng=77)),
        ]:
            p = await preview(c)
            httpx.put(
                url + "/api/me" + path, json=body, headers=headers(t), trust_env=False
            ).raise_for_status()
            await call(c, "place_order", "PROFILE_CHANGED", **p)


async def test_isolation_and_race(url):
    t = token(url)
    async with (
        client(url, t) as a,
        client(url, token(url)) as b,
        client(url, t) as other,
    ):
        await add(a)
        x, y = await asyncio.gather(call(a, "view_cart"), call(b, "view_cart"))
        assert x["total"] == 343 and not y["items"]
        p = await preview(a)
        await call(b, "place_order", "INVALID_CONFIRMATION", **p)
        results = await asyncio.gather(
            *(c.call_tool("place_order", p) for c in (a, other))
        )
        assert sum(r.isError for r in results) == 1
        await call(a, "place_order", "CONFIRMATION_USED", **p)
        key = next(r.structuredContent["order_id"] for r in results if not r.isError)
        for name in ("track_order", "cancel_order"):
            await call(b, name, "ORDER_NOT_FOUND", order_id=key)
        assert (await call(a, "cancel_order", order_id=key))["status"] == "CANCELLED"
        assert not (await call(a, "track_order", order_id=key))["can_cancel"]


async def test_large_order(url):
    async with client(url, token(url)) as c:
        await add(c, qty=6)
        p = await preview(c)
        await call(c, "place_order", "ADDITIONAL_CONFIRMATION_REQUIRED", **p)
        approved = await call(c, "approve_order", **p)
        await call(c, "place_order", "INVALID_CONFIRMATION", **p)
        key = (
            await call(c, "place_order", confirmation_id=approved["confirmation_id"])
        )["order_id"]
        for i, status in enumerate(
            ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
        ):
            with engine.begin() as db:
                db.execute(
                    orders.update()
                    .filter_by(id=key)
                    .values(created=time.time() - 60 * i)
                )
            data = await call(c, "track_order", order_id=key)
            assert data["status"] == status and len(data["timeline"]) == i + 1
        await call(c, "cancel_order", "CANNOT_CANCEL", order_id=key)


async def test_catalog_change(url):
    from app.database.schema import dishes, restaurants

    async with client(url, token(url, allergens=["peanut"])) as c:
        await add(c)
        p = await preview(c)
        for table, key, fields, original, code in [
            (dishes, "D0001", {"price": 344}, {"price": 343}, "CART_CHANGED"),
            (
                dishes,
                "D0001",
                {"allergens": ["peanut"]},
                {"allergens": []},
                "ALLERGEN_CONFLICT",
            ),
            (
                restaurants,
                "R001",
                {"is_open": False},
                {"is_open": True},
                "RESTAURANT_CLOSED",
            ),
        ]:
            try:
                with engine.begin() as conn:
                    conn.execute(table.update().filter_by(id=key).values(**fields))
                await call(c, "place_order", code, **p)
            finally:
                with engine.begin() as conn:
                    conn.execute(table.update().filter_by(id=key).values(**original))
        assert (await call(c, "place_order", **p))["status"] == "PLACED"
