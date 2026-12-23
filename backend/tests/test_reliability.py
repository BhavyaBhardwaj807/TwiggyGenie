import asyncio
import os
import secrets
import socket
import subprocess
import sys
import time
from contextlib import asynccontextmanager, contextmanager

import httpx
import pytest
from pydantic import SecretStr

from app.agent import client, policy, providers
from app.agent.models import Plan, Turn
from app.core.runtime import Error, cfg
from tests.test_agent import chat as chat
from tests.test_mcp import headers, token
from tests.test_mcp import url as url
from tests.test_memory import account as account
from tests.test_memory import prefs, send, store


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("I generally prefer South Indian food.", "South Indian"),
        ("I always prefer Street Food", "Street Food"),
        ("Remember that I like spicy food.", 4),
        ("Mujhe generally teekha khana pasand hai.", 4),
        ("मुझे आमतौर पर तीखा खाना पसंद है।", 4),
        ("I don't like mushrooms anymore.", "mushroom"),
    ],
)
def test_literal(account, text, value):
    before = account.get("/api/me").json()
    send(account, text)
    assert [v["value"] for v in account.get(prefs).json()] == [value]
    assert account.get("/api/me").json()["allergens"] == before["allergens"]


def test_forget(account):
    store(account, "dish", "D0001")
    send(account, "Forget my preference for dosa.")
    assert not account.get(prefs).json()
    send(account, "I like spicy food")
    assert not account.get(prefs).json()


def test_portions():
    for text in ["Chicken biryani for two", "vegetable curry for three"]:
        p = Plan(intent="discover", dish=text.split(" for ")[0])
        policy.ground(text, p, Plan(intent="clarify"))
        assert p.intent == "order" and p.quantity in (2, 3)
        assert policy.permitted(text, p.intent, p.dish)
        assert not policy.permitted("Do not " + text, p.intent, p.dish)
        assert not policy.permitted(text + "?", p.intent, p.dish)


@pytest.mark.parametrize("kind", ["timeout", "rate", "malformed", "invalid"])
def test_wire_faults(monkeypatch, kind):
    calls = []

    def respond(req):
        calls.append(1)
        if kind == "timeout":
            raise httpx.ReadTimeout("fixture", request=req)
        if kind == "rate":
            return httpx.Response(429, json={"error": {"message": "limited"}})
        content = "{" if kind == "malformed" else '{"intent":"unsupported"}'
        return httpx.Response(
            200,
            json=dict(
                id="x",
                model="fixture",
                object="chat.completion",
                created=1,
                choices=[
                    dict(
                        index=0,
                        message=dict(role="assistant", content=content),
                        finish_reason="stop",
                    )
                ],
            ),
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            orig = providers.chat
            monkeypatch.setattr(providers, "chat", lambda: orig(http_async_client=http))
            monkeypatch.setattr(cfg, "llm_api_key", SecretStr(secrets.token_hex(16)))
            monkeypatch.setattr(cfg, "llm_mode", "json")
            with pytest.raises(Error) as ex:
                await providers.reason(
                    Turn(id="a", original="hello", normalized="hello", language="en"),
                    {},
                    {},
                )
            assert ex.value.code == {
                "timeout": "LLM_TIMEOUT",
                "rate": "LLM_RATE_LIMIT",
            }.get(kind, "LLM_INVALID_RESPONSE")
            assert len(calls) == 1

    asyncio.run(run())


@pytest.mark.parametrize("typ", [TimeoutError, ConnectionError])
def test_mcp_outage(chat, monkeypatch, typ):
    @asynccontextmanager
    async def fail(_):
        raise typ()
        yield

    monkeypatch.setattr(client, "connect", fail)
    r = chat("Order dosa")
    assert r["error"]["code"] == "MCP_UNAVAILABLE"
    assert len(r["done"]["metrics"]["tools"]) == 2
    assert chat.h.get("/api/orders").json() == []


def test_checkpoint_restart():
    # Recreate the ASGI process while retaining the session, DB and encryption key.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = "http://127.0.0.1:" + str(port)

    @contextmanager
    def server():
        env = {
            **os.environ,
            "MCP_SERVER_URL": base + "/mcp",
            "LLM_API_KEY": "",
            "SARVAM_API_KEY": "",
        }
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--port",
                str(port),
                "--host",
                "127.0.0.1",
                "--no-access-log",
                "--log-level",
                "error",
            ],
            env=env,
        )
        try:
            with httpx.Client(trust_env=False, timeout=0.5) as h:
                for _ in range(160):
                    if proc.poll() is not None:
                        pytest.fail("startup failed")
                    try:
                        if h.get(base + "/ready").status_code == 200:
                            break
                    except (httpx.ConnectError, httpx.TimeoutException):
                        pass
                    time.sleep(0.1)
                else:
                    pytest.fail("startup timeout")
            yield
        finally:
            proc.terminate()
            proc.wait(15)

    with server():
        auth = headers(token(base))
        with httpx.Client(
            base_url=base, headers=auth, timeout=60, trust_env=False
        ) as h:
            store(h, "cuisine", "Healthy")
            h.post(
                "/api/cart/items", json={"dish_id": "D0001", "quantity": 1}
            ).raise_for_status()
            root = "/api/chat/conversations"
            path = root + "/" + h.post(root).json()["conversation_id"] + "/messages"
            assert (
                "event: order_preview"
                in h.post(
                    path, json={"text": "Review my cart", "message_id": "review"}
                ).text
            )
    with (
        server(),
        httpx.Client(base_url=base, headers=auth, timeout=60, trust_env=False) as h,
    ):
        assert h.get(prefs).json()[0]["value"] == "Healthy"
        body = {
            "text": "Confirm order",
            "message_id": "confirm",
            "expected_turn": "review",
        }
        assert "event: order_placed" in h.post(path, json=body).text
        assert h.post(path, json=body).status_code == 409
        assert len(h.get("/api/orders").json()) == 1


@pytest.mark.parametrize(
    "text",
    [
        "Order dosa without peenuts",
        "Order without peanuts but add peanuts",
        "No glutten please",
    ],
)
def test_unclear_exclusion(chat, text):
    assert "clarification_required" in chat(text)
    assert not chat.h.get("/api/cart").json()["items"]


def test_db_snapshot_interruption(chat, monkeypatch):
    from sqlalchemy.exc import OperationalError

    from app.agent import context

    def outage(*args):
        raise OperationalError("fixture", None, Exception())

    with monkeypatch.context() as patch:
        patch.setattr(context, "snapshot", outage)
        assert "error" in chat("Order dosa")
    assert not chat.h.get("/api/cart").json()["items"]
    assert "order_preview" in chat("Order dosa")


def test_disconnect_after_commit(chat, monkeypatch):
    import threading

    committed = threading.Event()
    release = threading.Event()
    orig = client.Client.call

    async def delayed(self, name, **args):
        data = await orig(self, name, **args)
        if name == "place_order":
            committed.set()
            await asyncio.to_thread(release.wait, 5)
        return data

    monkeypatch.setattr(client.Client, "call", delayed)
    chat("Order dosa", "preview")
    body = {
        "text": "Confirm order",
        "expected_turn": "preview",
        "message_id": "dropped",
    }
    try:
        with chat.h.stream("POST", chat.path + "/messages", json=body) as stream:
            assert stream.status_code == 200
            assert committed.wait(30)
    finally:
        release.set()
    assert chat.h.post(chat.path + "/messages", json=body).status_code == 409
    assert len(chat.h.get("/api/orders").json()) == 1


def test_cancelled_meals(account):
    for _ in range(3):
        with account.stream(
            "POST", "/api/cart/items", json={"dish_id": "D0001", "quantity": 1}
        ) as r:
            r.raise_for_status()
            r.read()
        path = (
            "/api/chat/conversations/"
            + account.post("/api/chat/conversations").json()["conversation_id"]
        )
        assert (
            "event: order_preview"
            in account.post(path + "/messages", json={"text": "Review my cart"}).text
        )
        assert (
            "event: order_placed"
            in account.post(path + "/messages", json={"text": "Confirm order"}).text
        )
        key = account.get("/api/orders").json()[0]["id"]
        assert (
            account.post("/api/orders/" + key + "/cancel").json()["status"]
            == "CANCELLED"
        )
    assert account.get(prefs).json() == []


def test_hindi_marks_and_exclusions():
    assert policy.signals("मुझे बिना मूंगफली वाला डोसा दिखाओ")[4] == {"peanut"}
    assert policy.signals("बिना दूध और अंडा")[4] == {"dairy", "egg"}


def test_category_and_conflict():
    p = Plan(intent="discover", dish="dessert")
    policy.ground("Please find a dessert", p, Plan(intent="clarify"))
    assert p.cuisine == "Desserts" and not p.dish
    assert policy.possible_allergy_conflict("shrimp curry", ["shellfish"])
    assert not policy.possible_allergy_conflict("eggless cake", ["egg"])


def test_allergy_clarification_uses_active_constraints(account, monkeypatch):
    async def unclear(*args):
        return Plan(intent="clarify")

    monkeypatch.setattr(providers, "reason", unclear)
    state = send(account, "Wheat wraps please")
    assert "allergies" in state["question"]
    assert not state["pending"]


@pytest.mark.parametrize(
    "phrase,qty",
    [
        ("Do kar do.", 2),
        ("Do plate kar do", 2),
        ("Ek aur add karo", 2),
        ("Bas ek hi chahiye", 1),
    ],
)
def test_current_line(chat, phrase, qty):
    chat("Order dosa under 800")
    result = chat(phrase)
    assert result["order_preview"]["summary"]["items"][0]["quantity"] == qty
    assert result["done"]["metrics"]["llm_requests"] == 0
    assert not chat.h.get("/api/orders").json()


def test_ambiguous_quantity_and_ordinal(chat):
    for phrase in [
        "Do kar do",
        "Dono add kar do",
        "Dusra wala add karo",
        "Doosra wala hata do",
    ]:
        assert "clarification_required" in chat(phrase)
    chat("Order dosa")
    assert "clarification_required" in chat("Doosra wala hata do")
    assert len(chat.h.get("/api/cart").json()["items"]) == 1
    chat.h.post(
        "/api/cart/items", json=dict(dish_id="D0005", quantity=1)
    ).raise_for_status()
    rows = chat.h.get("/api/cart").json()["items"]
    assert len(rows) == 2
    assert "clarification_required" in chat("Ek aur add karo")
    assert (
        chat("Doosra wala hata do")["cart_updated"]["items"][0]["dish_id"]
        == rows[0]["dish_id"]
    )
    assert len(chat.h.get("/api/cart").json()["items"]) == 1
