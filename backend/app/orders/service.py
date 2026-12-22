import hashlib
import secrets
import time

from app.carts.service import cart, empty, summary
from app.core.runtime import Error, add, cfg, change, one
from app.database.schema import confirmations, order_items, orders


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def preview(s, u):
    c = cart(s, u)
    data = summary(s, u, c)
    if not data["items"]:
        raise Error("EMPTY_CART")
    token = secrets.token_urlsafe(32)
    expires = time.time() + cfg.confirmation_seconds
    add(
        s,
        confirmations,
        id=digest(token),
        user_id=u["id"],
        cart_id=c["id"],
        version=c["version"],
        revision=u["revision"],
        summary=data,
        expires=expires,
        approved=False,
        consumed=False,
    )
    return dict(
        confirmation_id=token,
        expires=expires,
        additional_required=data["total"] > 2000,
        summary=data,
    )


def checkout(s, u, token, approve=False):
    if not token:
        raise Error("CONFIRMATION_REQUIRED")
    record = one(s, confirmations, id=digest(token), user_id=u["id"])
    if not record:
        raise Error("INVALID_CONFIRMATION")
    if record["consumed"]:
        raise Error("CONFIRMATION_USED")
    if time.time() >= record["expires"]:
        raise Error("CONFIRMATION_EXPIRED")
    c = cart(s, u)
    if (record["cart_id"], record["version"]) != (c["id"], c["version"]):
        raise Error("CART_CHANGED")
    if record["revision"] != u["revision"]:
        raise Error("PROFILE_CHANGED")
    data = summary(s, u, c)
    if data != record["summary"]:
        raise Error("CART_CHANGED")
    # Catalog locks may have delayed validation beyond the deadline.
    if time.time() >= record["expires"]:
        raise Error("CONFIRMATION_EXPIRED")
    high = data["total"] > 2000
    if approve:
        if not high or record["approved"]:
            raise Error("INVALID_STAGE")
        new = secrets.token_urlsafe(32)
        change(s, confirmations, record["id"], approved=True, id=digest(new))
        return dict(confirmation_id=new, summary=data)
    if high and not record["approved"]:
        raise Error("ADDITIONAL_CONFIRMATION_REQUIRED")
    change(s, confirmations, record["id"], consumed=True)
    order = add(
        s,
        orders,
        user_id=u["id"],
        confirmation_id=record["id"],
        restaurant_id=data["restaurant_id"],
        total=data["total"],
        address=data["address"],
        status="PLACED",
        updated=time.time(),
        step=cfg.step_seconds,
    )
    for item in data["items"]:
        add(s, order_items, parent=order["id"], **item)
    empty(s, c)
    return dict(id=order["id"], status="PLACED", summary=data)
