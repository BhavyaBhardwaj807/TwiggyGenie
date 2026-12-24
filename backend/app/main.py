import json
import logging
import threading
import time
import traceback
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import EmailStr, Field, StrictInt
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app.agent.api import router
from app.auth.service import authenticate, login, register, token
from app.carts.service import cart, mutate, summary
from app.core.runtime import Error, cfg, db, engine, uid
from app.database.schema import dishes, orders
from app.database.schema import restaurants as venues
from app.mcp.server import endpoint, manager
from app.menus.filters import Filters
from app.orders.service import checkout, preview
from app.restaurants.service import search
from app.simulator.service import tick, track
from app.users import memory
from app.users.service import (
    Address,
    Evaluation,
    Input,
    Profile,
    centers,
    create,
    profile,
    update,
)
from app.voice import voice

log = logging.getLogger("uvicorn.error")


def simulation_error(exc):
    # Exclude SQL, parameters, exception messages, source lines and local values.
    chain = []
    while exc:
        chain.append(
            dict(
                type=type(exc).__name__,
                code=getattr(exc, "sqlite_errorname", None)
                or getattr(exc, "sqlstate", None),
                frames=[
                    (Path(f.filename).name, f.lineno, f.name)
                    for f in traceback.extract_tb(exc.__traceback__)
                ],
            )
        )
        exc = exc.__cause__ or exc.__context__
    return dict(event="simulation_failed", chain=chain)


def simulation_step():
    # Use the same SQLite writer reservation as request transactions. PostgreSQL
    # continues to use row-level FOR UPDATE SKIP LOCKED in tick.
    with contextmanager(db)() as session:
        tick(session)


def worker(stop):
    while not stop.wait(1):
        try:
            simulation_step()
        except SQLAlchemyError as exc:
            log.error(json.dumps(simulation_error(exc)))


@asynccontextmanager
async def lifespan(app):
    stop = threading.Event()
    thread = threading.Thread(target=worker, args=(stop,), daemon=True)
    if cfg.simulator:
        thread.start()
    try:
        app.state.mcp = manager()
        async with app.state.mcp.run():
            yield
    finally:
        stop.set()
        if thread.is_alive():
            thread.join()


app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
app.add_route("/mcp", endpoint)
app.include_router(router)
app.include_router(voice)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origins,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "MCP-Protocol-Version",
        "Mcp-Session-Id",
        "Last-Event-ID",
    ],
)


def failure(req, code, status):
    return JSONResponse(
        {"error": {"code": code, "request_id": req.state.id}}, status_code=status
    )


@app.middleware("http")
async def request_id(req, call_next):
    req.state.id = uid()
    try:
        res = await call_next(req)
    except Exception as exc:
        log.error(json.dumps(dict(request_id=req.state.id, error=type(exc).__name__)))
        res = failure(req, "INTERNAL_ERROR", 500)
    res.headers["X-Request-ID"] = req.state.id
    log.info(
        json.dumps(
            dict(request_id=req.state.id, status=res.status_code, method=req.method)
        )
    )
    return res


@app.exception_handler(Error)
async def domain(req, e):
    return failure(req, e.code, e.status)


@app.exception_handler(RequestValidationError)
async def validation(req, e):
    return failure(
        req,
        "INVALID_QUANTITY"
        if any("quantity" in x["loc"] for x in e.errors())
        else "INVALID_REQUEST",
        422,
    )


@app.exception_handler(HTTPException)
async def http(req, e):
    return failure(req, "HTTP_" + str(e.status_code), e.status_code)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/ready")
def ready():
    try:
        with engine.connect() as con:
            con.exec_driver_sql("SELECT id FROM orders LIMIT 1")
    except SQLAlchemyError:
        raise Error("DATABASE_UNAVAILABLE", 503)
    return health()


lock = threading.Lock()
hits = {}


def limit(req: Request):
    with lock:
        now = time.monotonic()
        for k in list(hits):
            if hits[k][0] <= now:
                del hits[k]
        counter = hits.setdefault(req.client.host, [now + 60, 0])
        counter[1] += 1
        if counter[1] > cfg.rate:
            raise Error("RATE_LIMITED", 429)


S = Annotated[Session, Depends(db, scope="function")]


def current(
    s: S,
    auth: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
):
    if not auth:
        raise Error("AUTH_REQUIRED", 401)
    return authenticate(s, auth.credentials)


U = Annotated[dict, Depends(current, scope="function")]


class Credentials(Input):
    model_config = {"str_strip_whitespace": False}
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class Registration(Evaluation, Credentials):
    model_config = {"str_strip_whitespace": False}


@app.post("/api/auth/register", dependencies=[Depends(limit)])
def signup(s: S, p: Registration):
    return register(s, p)


@app.post("/api/auth/login", dependencies=[Depends(limit)])
def signin(s: S, p: Credentials):
    return login(s, p)


@app.post("/api/eval/token", dependencies=[Depends(limit)])
def evaluation(s: S, p: Evaluation):
    if not cfg.eval_mode:
        raise Error("DISABLED", 404)
    return token(create(s, p))


@app.get("/api/me")
def me(s: S, u: U):
    return profile(s, u)


@app.put("/api/me")
def edit(s: S, u: U, p: Profile):
    return update(s, u, p)


@app.put("/api/me/address")
def address(s: S, u: U, p: Address):
    return update(s, u, p)


F = Annotated[Filters, Query()]


@app.get("/api/restaurants")
def restaurants(s: S, u: U, f: F):
    return search(s, u, f)


@app.get("/api/restaurants/{key}/menu")
def menu(key: str, s: S, u: U, f: F):
    return search(s, u, f, key)


class Quantity(Input):
    quantity: StrictInt
    budget: StrictInt | None = None


class Item(Quantity):
    dish_id: str


@app.get("/api/cart")
def view(s: S, u: U):
    return summary(s, u, cart(s, u))


@app.post("/api/cart/items")
def add_item(s: S, u: U, p: Item):
    return mutate(s, u, "add", **p.model_dump())


@app.put("/api/cart/items/{key}")
def edit_item(key: str, s: S, u: U, p: Quantity):
    return mutate(s, u, "update", key, **p.model_dump())


@app.delete("/api/cart/items/{key}")
def remove(key: str, s: S, u: U):
    return mutate(s, u, "remove", key)


@app.post("/api/cart/items/{key}/replace")
def swap(key: str, s: S, u: U, p: Item):
    return mutate(s, u, "replace", key, p.quantity, p.budget, p.dish_id)


@app.delete("/api/cart")
def clear(s: S, u: U):
    return mutate(s, u, "clear")


class Confirmation(Input):
    confirmation_id: str | None = None


@app.post("/api/orders/preview")
def review(s: S, u: U):
    return preview(s, u)


@app.post("/api/orders/approve")
def approve(s: S, u: U, p: Confirmation):
    return checkout(s, u, p.confirmation_id, True)


@app.post("/api/orders")
def place(s: S, u: U, p: Confirmation | None = None):
    return checkout(s, u, p and p.confirmation_id)


@app.get("/api/catalogue")
def catalogue(s: S, u: U):
    return dict(
        cities=centers,
        ingredients=sorted(memory.INGREDIENTS),
        restaurants=[
            dict(r)
            for r in s.execute(
                select(
                    venues.c.id, venues.c.name, venues.c.city, venues.c.cuisine
                ).order_by(venues.c.name)
            ).mappings()
        ],
        dishes=[
            dict(r)
            for r in s.execute(
                select(dishes.c.id, dishes.c.name, dishes.c.restaurant_id).order_by(
                    dishes.c.name
                )
            ).mappings()
        ],
    )


@app.get("/api/orders")
def history(s: S, u: U):
    keys = s.scalars(
        select(orders.c.id)
        .where(orders.c.user_id == u["id"])
        .order_by(orders.c.created.desc())
    ).all()
    return [track(s, u, key) for key in keys]


@app.get("/api/orders/{key}")
def status(key: str, s: S, u: U):
    return track(s, u, key)


@app.post("/api/orders/{key}/cancel")
def cancel(key: str, s: S, u: U):
    return track(s, u, key, True)


@app.get("/api/me/preferences")
def preferences(s: S, u: U):
    return memory.listing(s, u["id"])


@app.post("/api/me/preferences")
def remember(s: S, u: U, p: memory.Preference):
    return memory.remember(s, u["id"], p)


@app.put("/api/me/preferences/{key}")
def edit_preference(key: str, s: S, u: U, p: memory.Preference):
    return memory.remember(s, u["id"], p, key)


@app.delete("/api/me/preferences/{key}", status_code=204)
def forget_preference(key: str, s: S, u: U):
    memory.forget(s, u["id"], key)
