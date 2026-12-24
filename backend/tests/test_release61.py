from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace

from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError

from app import main
from app.agent import party, providers, weather
from app.agent.models import Plan
from app.core import runtime
from app.database.schema import orders
from app.simulator import service
from tests.test_mcp import url as url
from tests.test_memory import account as account
from tests.test_memory import send


def test_lifecycle(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "orders.db"))
    monkeypatch.setattr(runtime, "engine", engine)
    now = 100
    monkeypatch.setattr(service, "time", SimpleNamespace(time=lambda: now))
    with engine.begin() as conn:
        orders.create(conn)
        for i in range(3):
            conn.execute(
                orders.insert().values(
                    id=str(i),
                    created=100,
                    user_id="u",
                    confirmation_id=str(i),
                    restaurant_id="r",
                    address={},
                    total=1,
                    status="PLACED",
                    updated=100,
                    step=60,
                )
            )

    def statuses():
        with engine.connect() as c:
            return c.execute(orders.select().order_by(orders.c.id)).mappings().all()

    assert statuses()[0]["status"] == "PLACED"
    now = 160
    started = Event()
    with ThreadPoolExecutor(2) as pool:
        with engine.begin() as writer:
            writer.exec_driver_sql("BEGIN IMMEDIATE")
            writer.execute(
                orders.update().where(orders.c.id == "1").values(status="CANCELLED")
            )

            @event.listens_for(engine, "before_cursor_execute")
            def reservation(conn, cursor, statement, *args):
                if statement == "BEGIN IMMEDIATE":
                    started.set()

            first = pool.submit(main.simulation_step)
            second = pool.submit(main.simulation_step)
            assert started.wait(3)
        first.result()
        second.result()
    for index, status in enumerate(service.states[1:], 1):
        now = 100 + 60 * index
        engine.dispose()
        main.simulation_step()
        assert [r["status"] for r in statuses()] == [status, "CANCELLED", status]
    engine.dispose()


def test_trace():
    try:
        raise OperationalError("sensitive", {}, ValueError("secret"))
    except OperationalError as exc:
        trace = main.simulation_error(exc)
    assert (
        trace["chain"][0]["frames"]
        and "sensitive" not in str(trace)
        and "secret" not in str(trace)
    )


def test_history_is_not_consent(account):
    prior = send(account)
    key = prior["conversation_id"]
    state = send(account, "I added the second item.", key)
    assert prior["options"][1]["name"] in state["question"]
    assert not state["pending"] and not state["cart"]["items"]
    assert state["options"] == prior["options"]
    state = send(account, "Add the second option please.", key)
    assert state["cart"]["items"][0]["dish_id"] == prior["options"][1]["id"]


def test_recover(account, monkeypatch):
    async def reason(*args):
        return Plan(intent="discover", dish="Noise dosa")

    monkeypatch.setattr(providers, "reason", reason)
    state = send(account, "Noise dosa without peanuts")
    assert state["question"] and state["options"] and not state["pending"]
    assert "peanut" in state["active"]["allergens"]
    assert all(
        "dosa" in x["name"].lower() and "peanut" not in x["allergens"]
        for x in state["options"]
    )
    state = send(account, "दूध बिल्कुल नहीं होना चाहिए।", state["conversation_id"])
    assert (
        set(state["active"]["allergens"]) >= {"dairy", "peanut"}
        and not state["options"]
    )


def test_multiple_allergens(account):
    phrase = (
        "Group of 3. Two are veg without peanuts, one is jain without soy. Budget 800"
    )
    state = send(account, phrase)
    assert state["options"]
    assert all(
        d["jain_friendly"]
        and not set(d["allergens"]) & {"gluten", "soy", "peanut"}
        and d["price"] * 3 <= 800
        for d in state["options"]
    )
    state = send(account, phrase.replace("800", "2"))
    assert state["question"] and not state["options"] and not state["pending"]


def test_context_ranking(account, monkeypatch):
    monkeypatch.setattr(party, "meal", lambda city: None)
    calls = []
    signal = None

    async def hint(city):
        calls.append(city)
        return signal

    monkeypatch.setattr(weather, "hint", hint)
    base = send(account)["options"]
    for index in [1, 2]:
        signal = ("heat", (base[index]["name"].lower(),))
        ranked = send(account)["options"]
        assert ranked[0]["id"] == base[index]["id"]
        assert all("gluten" not in x["allergens"] for x in ranked)
    signal = None
    monkeypatch.setattr(
        party, "meal", lambda city: ("breakfast", (base[1]["name"].lower(),))
    )
    assert send(account)["options"][0]["id"] == base[1]["id"]
    send(account, "Chinese please")
    assert len(calls) == 4


def test_weather_expiry(monkeypatch):
    import asyncio

    monkeypatch.setattr(weather.cfg, "weather_enabled", True)
    monkeypatch.setattr(weather, "cache", {"Delhi": (0, ("rain", ("soup",)))})
    calls = []

    async def unavailable(*args, **kw):
        calls.append(1)
        raise TimeoutError

    monkeypatch.setattr(weather.httpx.AsyncClient, "get", unavailable)
    assert asyncio.run(weather.hint("Delhi")) is None and calls == [1]
