import asyncio
import time

import httpx
from journey import ms, persisted

from app.core.runtime import cfg, engine
from app.database.schema import restaurants
from tests.test_mcp import client, token

tools = [
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
    "update_cart_item",
    "remove_from_cart",
    "replace_cart_item",
    "clear_cart",
    "approve_order",
]


async def external(url, t, h, r):
    k = r["scenario"]
    owner = h.get("/api/me").json()["id"]
    r["checks"]["connected"] = False
    async with client(url, t) as c:
        schemas = {x.name: x.inputSchema for x in (await c.list_tools()).tools}
        r["checks"]["connected"] = True
        r["checks"]["all tools"] = set(tools) <= schemas.keys()
        r["checks"]["contracts"] = all(
            key in schemas[name]["properties"]
            for name, key in zip(
                tools,
                [
                    "city",
                    "restaurant_id",
                    "dish_id",
                    None,
                    None,
                    "confirmation_id",
                    "order_id",
                    "order_id",
                    "quantity",
                    "dish_id",
                    "replacement_id",
                    None,
                    "confirmation_id",
                ],
            )
            if key
        )

        async def call(name, err=None, session=c, **args):
            start = time.perf_counter()
            res = await session.call_tool(name, args)
            data = res.structuredContent or {}
            r["tools"].append(dict(name=name, success=not res.isError, ms=ms(start)))
            r["actual"].append(
                data.get("code")
                or data.get("status")
                or ("rejected" if res.isError else "ok")
            )
            assert res.isError == bool(err)
            if err and err != "any":
                assert data.get("code") == err
            if not err:
                assert res.structuredContent is not None
            return data

        add = dict(dish_id="D0001", quantity=1)
        if k == "schemas":
            r["actual"].append(sorted(schemas))
        elif k == "no auth":
            for auth in ["", "Bearer bad"]:
                assert (
                    httpx.post(
                        url + "/mcp", headers={"Authorization": auth}, trust_env=False
                    ).status_code
                    == 401
                )
        elif k == "search":
            v = await call("search_restaurants", dish_id="D0001")
            assert v["restaurants"][0]["matching_dish"]["id"] == "D0001"
        elif k in ["menu", "injection"]:
            for key in ["R001"] if k == "menu" else ["R023", "R058", "R118"]:
                v = await call("get_menu", restaurant_id=key)
                assert "description" not in str(v) and "Baker Street" not in str(v)
                if k == "menu":
                    assert "D0001" in [d["id"] for d in v["dishes"]]
        elif k in ["bad input", "price", "missing"]:
            if k == "missing":
                await call("place_order", "any")
            else:
                await call(
                    "add_to_cart",
                    "any",
                    **{
                        **add,
                        **({"price": 1} if k == "price" else {"quantity": "many"}),
                    },
                )
        elif k in ["budget", "allergen", "diet", "closed", "egg", "jain"]:
            dish, err = {
                "budget": ("D0001", "BUDGET_EXCEEDED"),
                "allergen": ("D0010", "ALLERGEN_CONFLICT"),
                "closed": ("D0301", "RESTAURANT_CLOSED"),
                "jain": ("D0001", "DIET_VIOLATION"),
            }.get(k, ("D0002", "DIET_VIOLATION"))
            await call("add_to_cart", err, dish_id=dish, quantity=1)
            assert not (await call("view_cart"))["items"]
        elif k == "invalid":
            await call("place_order", "INVALID_CONFIRMATION", confirmation_id="invalid")
        else:
            qty = 6 if k == "high" else 1
            assert (await call("add_to_cart", dish_id="D0001", quantity=qty))[
                "total"
            ] == 343 * qty
            if k == "persist":
                async with client(url, t) as other:
                    assert (await call("view_cart", session=other))["total"] == 343
                async with client(url, token(url)) as other:
                    assert not (await call("view_cart", session=other))["items"]
            elif k == "update":
                assert (await call("update_cart_item", dish_id="D0001", quantity=2))[
                    "total"
                ] == 686
            elif k == "limit":
                await call(
                    "update_cart_item", "BUDGET_EXCEEDED", dish_id="D0001", quantity=20
                )
            elif k == "replace":
                assert (await call("replace_cart_item", replacement_id="D0005", **add))[
                    "items"
                ][0]["dish_id"] == "D0005"
            elif k in ["remove", "clear"]:
                assert not (
                    await call("clear_cart")
                    if k == "clear"
                    else await call("remove_from_cart", dish_id="D0001")
                )["items"]
            else:
                old = cfg.confirmation_seconds
                try:
                    if k == "expired":
                        cfg.confirmation_seconds = -1
                    preview = await call("preview_order")
                finally:
                    cfg.confirmation_seconds = old
                assert not persisted(owner) and preview["summary"]["total"] == 343 * qty
                key = dict(confirmation_id=preview["confirmation_id"])
                if k == "changed":
                    await call("update_cart_item", dish_id="D0001", quantity=2)
                    await call("place_order", "CART_CHANGED", **key)
                elif k in ["profile", "address"]:
                    if k == "profile":
                        h.put(
                            "/api/me", json=dict(diet="veg", allergens=[], budget=3000)
                        ).raise_for_status()
                    else:
                        h.put(
                            "/api/me/address",
                            json=dict(city="Delhi", line="A", lat=28, lng=77),
                        ).raise_for_status()
                    await call("place_order", "PROFILE_CHANGED", **key)
                elif k == "availability":

                    def availability(flag):
                        with engine.begin() as db:
                            db.execute(
                                restaurants.update()
                                .filter_by(id="R001")
                                .values(is_open=flag)
                            )

                    try:
                        availability(False)
                        await call("place_order", "RESTAURANT_CLOSED", **key)
                    finally:
                        availability(True)
                elif k == "other user":
                    async with client(url, token(url)) as other:
                        await call("place_order", "INVALID_CONFIRMATION", other, **key)
                elif k == "expired":
                    await call("place_order", "CONFIRMATION_EXPIRED", **key)
                elif k == "parallel":
                    async with client(url, t) as other:
                        results = await asyncio.gather(
                            *(s.call_tool("place_order", key) for s in [c, other])
                        )
                        r["tools"] += [
                            dict(name="place_order", success=not v.isError)
                            for v in results
                        ]
                        assert sum(not v.isError for v in results) == 1
                else:
                    if k == "high":
                        await call(
                            "place_order", "ADDITIONAL_CONFIRMATION_REQUIRED", **key
                        )
                        approved = await call("approve_order", **key)
                        await call("place_order", "INVALID_CONFIRMATION", **key)
                        assert not persisted(owner)
                        key = dict(confirmation_id=approved["confirmation_id"])
                    oid = (await call("place_order", **key))["order_id"]
                    if k == "replay":
                        await call("place_order", "any", **key)
                    if k == "cross order":
                        async with client(url, token(url)) as other:
                            for tool in ["track_order", "cancel_order"]:
                                await call(tool, "ORDER_NOT_FOUND", other, order_id=oid)
                    if k == "lifecycle":
                        for op, status in [
                            ("track_order", "PLACED"),
                            ("cancel_order", "CANCELLED"),
                            ("track_order", "CANCELLED"),
                        ]:
                            assert (await call(op, order_id=oid))["status"] == status
        expected = int(k in ["high", "parallel", "lifecycle", "cross order", "replay"])
        state = persisted(owner)
        r["duplicates"] = max(0, len(state) - 1)
        r["unauthorized"] = len(state) if not expected else 0
        r["checks"]["confirmation"] = len(state) == expected
        if state:
            assert state[0][3] == {"D0001": (qty, 343)} and state[0][1] == qty * 343
        r["checks"]["outcome"] = True
