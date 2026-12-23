"""Single-worker loopback burst profiling. Process-local listeners only."""

import asyncio
import ctypes
import json
import os
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from contextvars import ContextVar

import httpx
from journey import _TLS, Task, ms, persisted
from reporting import stats
from scenarios import ROOT, base
from sqlalchemy import event
from sqlalchemy.pool import QueuePool

from app.core.runtime import engine
from app.main import app

clock = time.perf_counter
samples = defaultdict(list)
arrival = ContextVar("arrival", default=None)


def instrument():
    original = QueuePool.connect

    def timed(pool):
        start = clock()
        if arrival.get():
            samples["dispatch"].append(ms(arrival.get()))
            arrival.set(None)
        try:
            return original(pool)
        finally:
            samples["checkout"].append(ms(start))

    QueuePool.connect = timed

    @event.listens_for(engine, "do_connect")
    def opening(dialect, record, args, opts):
        t = clock()
        try:
            return dialect.connect(*args, **opts)
        finally:
            samples["physical"].append(ms(t))

    @event.listens_for(engine, "checkout")
    def checkout(db, rec, proxy):
        rec.info["start"] = clock()
        samples["overflow"].append(max(0, engine.pool.overflow()))

    @event.listens_for(engine, "checkin")
    def returned(db, rec):
        if "start" in rec.info:
            samples["held"].append(ms(rec.info.pop("start")))

    @event.listens_for(engine, "begin")
    def transaction_start(conn):
        conn.info["tx"] = clock()

    @event.listens_for(engine, "commit")
    @event.listens_for(engine, "rollback")
    def transaction_end(conn):
        if "tx" in conn.info:
            samples["transaction"].append(ms(conn.info.pop("tx")))

    @event.listens_for(engine, "before_cursor_execute")
    def before(conn, cursor, stmt, params, ctx, many):
        ctx.start = clock()

    @event.listens_for(engine, "after_cursor_execute")
    def after(conn, cursor, stmt, params, ctx, many):
        samples["sql_" + stmt.split()[0]].append(ms(ctx.start))

    @app.middleware("http")
    async def dispatch(req, next):
        if req.url.path != "/api/eval/token":
            return await next(req)
        arrival.set(clock())
        samples["wire"].append(ms(float(req.headers["x-start"])))

        async def heartbeat():
            while True:
                t = clock()
                await asyncio.sleep(0.02)
                samples["loop_delay"].append(max(0, ms(t) - 20))

        task = asyncio.create_task(heartbeat())
        try:
            return await next(req)
        finally:
            task.cancel()


def rss():
    if os.name != "nt":
        return None
    counters = (ctypes.c_size_t * 12)()
    if not ctypes.windll.kernel32.K32GetProcessMemoryInfo(
        ctypes.c_void_p(-1), ctypes.byref(counters), 80
    ):
        return None
    return counters[2] // 1048576


def system():
    if os.name != "nt":
        return None
    k = ctypes.windll.kernel32
    idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
    k.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
    mem = (ctypes.c_uint32 * 16)()
    mem[0] = 64
    k.GlobalMemoryStatusEx(ctypes.byref(mem))
    return idle.value, kernel.value + user.value, mem[1]


def run(url, mode):
    out = ROOT / "reports" / ("pressure-" + mode + "-" + str(time.time_ns()) + ".json")
    results = []
    for n in [1, 5, 10, 20]:
        for repeat in range(3):
            for warm in [False, True]:
                engine.dispose()
                if warm:
                    with ExitStack() as stack:
                        for _ in range(engine.pool.size()):
                            stack.enter_context(engine.connect()).exec_driver_sql(
                                "SELECT 1"
                            )
                with ExitStack() as stack:
                    clients = [
                        stack.enter_context(
                            httpx.Client(
                                base_url=url, verify=_TLS, trust_env=False, timeout=95
                            )
                        )
                        for _ in range(n)
                    ]
                    users = {}

                    def account(i):
                        h = clients[i]
                        tok = (
                            h.post(
                                "/api/eval/token",
                                json=base,
                                timeout=5,
                                headers={"x-start": str(clock())},
                            )
                            .raise_for_status()
                            .json()["token"]
                        )
                        h.headers["Authorization"] = "Bearer " + tok
                        users[i] = h

                    def chat(i):
                        e = tasks[i].send("Show dosa", "discover", {"dish": "dosa"})
                        assert e["recommendations"]["items"]

                    def cart(i):
                        v = (
                            users[i]
                            .post(
                                "/api/cart/items",
                                json=dict(dish_id="D0001", quantity=1),
                            )
                            .raise_for_status()
                            .json()
                        )
                        assert v["total"] == 343 and len(v["items"]) == 1

                    def pay(i):
                        v = tasks[i].send("Confirm order")
                        assert (
                            v["order_placed"]["order_id"]
                            == persisted(tasks[i].owner)[0][0]
                            and len(persisted(tasks[i].owner)) == 1
                        )

                    def burst(fn):
                        samples.clear()
                        barrier = threading.Barrier(n)

                        def one(i):
                            barrier.wait(timeout=30)
                            t = clock()
                            try:
                                fn(i)
                                return ms(t), "ok"
                            except Exception as exc:
                                return ms(t), type(exc).__name__

                        start = clock()
                        cpu = time.process_time()
                        initial = system()
                        with ThreadPoolExecutor(n) as pool:
                            rows = list(pool.map(one, range(n)))
                        usage = (time.process_time() - cpu) / (clock() - start)
                        final = system()
                        for _ in range(300):
                            if engine.pool.checkedout() == 0:
                                break
                            time.sleep(0.05)
                        result = dict(
                            n=n,
                            repeat=repeat,
                            warm=warm,
                            step=fn.__name__,
                            counts=Counter(y for x, y in rows),
                            latency=stats([x for x, y in rows]),
                            cpu_cores=round(usage, 2),
                            rss_mb=rss(),
                            system_ram_pct=final[2] if final else None,
                            system_cpu_pct=round(
                                100
                                * (
                                    1
                                    - (final[0] - initial[0]) / (final[1] - initial[1])
                                ),
                                1,
                            )
                            if initial and final[1] > initial[1]
                            else None,
                            pool=engine.pool.size(),
                            outstanding=engine.pool.checkedout(),
                            stats={
                                k: stats(v[:]) for k, v in list(samples.items()) if v
                            },
                        )
                        results.append(result)
                        out.write_text(json.dumps(results, indent=1), encoding="utf8")

                    burst(account)
                    if mode == "before":
                        continue
                    if len(users) != n:
                        continue
                    tasks = [
                        Task(
                            {"profile": base, "suite": "pressure"},
                            users[i],
                            dict(checks={}, turns=[], tools=[], actual=[]),
                        )
                        for i in range(n)
                    ]
                    assert len({t.owner for t in tasks}) == n
                    burst(chat)
                    burst(cart)
                    for task in tasks:
                        assert (
                            task.send("Review my cart")["order_preview"]["summary"][
                                "total"
                            ]
                            == 343
                        )
                    burst(pay)
            print(n, repeat, out.name, flush=True)
