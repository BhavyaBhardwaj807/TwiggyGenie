import asyncio
import base64
import hashlib
import hmac
import re
import time
from contextlib import contextmanager, suppress

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPBearer
from starlette.concurrency import run_in_threadpool

from app.agent.client import Client
from app.agent.context import sensitive
from app.agent.models import Event, Message, State, Turn
from app.agent.workflow import Workflow
from app.auth.service import authenticate
from app.core.runtime import Error, add, cfg, db, engine, one, uid
from app.database.schema import addresses
from app.database.schema import conversations as c

router = APIRouter(prefix="/api/chat/conversations", tags=["Genie"])
transaction = contextmanager(db)


def identity(auth=Depends(HTTPBearer(auto_error=False))):
    if not auth:
        raise Error("AUTH_REQUIRED", 401)
    with transaction() as s:
        u = authenticate(s, auth.credentials)
        return dict(
            id=u["id"], diet=u["diet"], city=one(s, addresses, user_id=u["id"])["city"]
        )


@router.post("")
def create(user=Depends(identity)):
    key = uid()
    state = State(user_id=user["id"], conversation_id=key)
    with transaction() as s:
        add(
            s,
            c,
            id=key,
            user_id=user["id"],
            state=state.model_dump(),
            updated=time.time(),
            until=0,
        )
    return {"conversation_id": key}


@router.get("")
def listing(user=Depends(identity)):
    with engine.connect() as con:
        return [
            dict(r)
            for r in con.execute(
                c.select()
                .with_only_columns(
                    c.c.id.label("conversation_id"),
                    c.c.updated,
                    c.c.state["messages"][0]["original"].as_string().label("title"),
                )
                .where(c.c.user_id == user["id"])
                .order_by(c.c.updated.desc())
            ).mappings()
        ]


def owned(con, key, user):
    row = (
        con.execute(c.select().filter_by(id=key, user_id=user["id"])).mappings().first()
    )
    if not row:
        raise Error("CONVERSATION_NOT_FOUND", 404)
    return row


@router.get("/{key}")
def history(key: str, user=Depends(identity)):
    with engine.connect() as con:
        return owned(con, key, user)["state"]


def cipher(user, key):
    return Fernet(
        base64.urlsafe_b64encode(
            hmac.new(
                (
                    cfg.confirmation_encryption_key.get_secret_value() or cfg.jwt_secret
                ).encode(),
                f"chat:{user}:{key}".encode(),
                hashlib.sha256,
            ).digest()
        )
    )


def claim(key, user, mid, expected=None):
    with engine.begin() as con:
        now = time.time()
        # Lease acquisition and reading the checkpoint are one short transaction.
        result = con.execute(
            c.update()
            .filter_by(id=key, user_id=user["id"])
            .where(c.c.until <= now)
            .values(lease=mid, until=now + cfg.agent_timeout_seconds + 30)
        )
        row = owned(con, key, user)
        if result.rowcount != 1:
            raise Error("CONVERSATION_BUSY")
        state = State.model_validate(row["state"])
        if any(m.id == mid for m in state.messages):
            raise Error("DUPLICATE_MESSAGE")
        if expected is not None and expected != (
            state.messages[-1].id if state.messages else ""
        ):
            raise Error("STALE_TURN")
        secret = None
        if row["vault"]:
            try:
                secret = cipher(user["id"], key).decrypt(row["vault"].encode()).decode()
            except InvalidToken:
                state.pending = None
                state.stage = "CART_READY"
        # A crash during this turn must not resurrect an earlier approval.
        if secret:
            con.execute(
                c.update()
                .filter_by(id=key)
                .values(
                    vault=None,
                    state={**row["state"], "pending": None, "stage": "CART_READY"},
                )
            )
        return state, secret


def save(state, mid, secret):
    key = state.conversation_id
    vault = (
        cipher(state.user_id, key).encrypt(secret.encode()).decode() if secret else None
    )
    with engine.begin() as con:
        updated = time.time()
        r = con.execute(
            c.update()
            .filter_by(id=key, user_id=state.user_id, lease=mid)
            .values(
                state=state.model_dump(mode="json"),
                vault=vault,
                updated=updated,
                lease=None,
                until=0,
            )
        )
        if r.rowcount != 1:
            raise Error("LEASE_LOST")
    return updated


async def run_turn(state, secret, user, token, message, mid, emit):
    start = time.monotonic()
    turn = Turn(id=mid, original=message.text, normalized=message.text, language="en")
    client = Client(token, turn.metrics, emit)
    flow = Workflow(state, turn, secret, client, emit, user)
    flow.selection = message.selection
    try:
        async with asyncio.timeout(cfg.agent_timeout_seconds):
            await flow.run()
    except asyncio.CancelledError:
        flow.invalidate()
        turn.error = "INTERRUPTED"
        raise
    except Exception as exc:
        flow.invalidate()
        code = (
            exc.code
            if isinstance(exc, Error)
            else "AGENT_TIMEOUT"
            if isinstance(exc, TimeoutError)
            else "AGENT_ERROR"
        )
        turn.error = code
        if code in {
            "BUDGET_EXCEEDED",
            "BUDGET_INCREASE",
            "DIET_VIOLATION",
            "ALLERGEN_CONFLICT",
            "LANGUAGE_CONFLICT",
        }:
            turn.metrics.violations += 1
        emit("error", code=code)
        if code == "LANGUAGE_CONFLICT":
            flow.ask("conflict")
        else:
            turn.reply = (
                flow.say("unknown")
                if code == "WRITE_OUTCOME_UNKNOWN"
                else f"{flow.say('error')} · {code}"
            )
    finally:
        turn.metrics.latency_ms = 1000 * (time.monotonic() - start)
        if turn.recommendations:
            turn.limits = state.active.model_copy(deep=True)
        state.messages.append(turn)
        checkpoint = time.monotonic()
        updated = await asyncio.shield(run_in_threadpool(save, state, mid, flow.secret))
        turn.metrics.checkpoint_ms = (time.monotonic() - checkpoint) * 1000
    for chunk in re.findall(r"\S+\s*", turn.reply):
        emit("text_delta", text=chunk)
        await asyncio.sleep(0)
    # Publish ordering and preview state only after the leased checkpoint commits.
    emit(
        "done",
        stage=state.stage,
        metrics=turn.metrics.model_dump(),
        updated=updated,
        title=state.messages[0].original,
        active_diet=state.active.diet,
        group_order=bool(state.group),
        original=turn.original,
        conflict=turn.conflict.model_dump() if turn.conflict else None,
        order_id=turn.order_id,
        intent=turn.intent,
        pending=state.pending.model_dump() if state.pending else None,
    )


@router.post("/{key}/messages", response_class=StreamingResponse)
async def messages(
    key: str,
    message: Message,
    request: Request,
    user=Depends(identity),
    auth=Depends(HTTPBearer()),
):
    token = auth.credentials
    if token in message.text or sensitive(message.text):
        raise Error("CREDENTIAL_IN_MESSAGE", 422)
    mid = message.message_id or uid()
    state, secret = await run_in_threadpool(
        claim, key, user, mid, message.expected_turn
    )
    queue = asyncio.Queue()

    def emit(kind, **data):
        queue.put_nowait(
            Event(
                type=kind,
                correlation_id=request.state.id,
                conversation_id=key,
                timestamp=time.time(),
                data=data,
            )
        )

    async def stream():
        emit("message_start", message_id=mid)

        async def produce():
            try:
                await run_turn(state, secret, user, token, message, mid, emit)
            except Exception:
                emit("error", code="CHECKPOINT_FAILED")
                emit("done", stage="INTERRUPTED")
            finally:
                queue.put_nowait(None)

        task = asyncio.create_task(produce())
        try:
            while (event := await queue.get()) is not None:
                yield f"id: {uid()}\nevent: {event.type}\ndata: {event.model_dump_json()}\n\n"
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
