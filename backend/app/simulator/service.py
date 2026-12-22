import time

from app.core.runtime import Error, cfg, change, rows
from app.database.schema import order_items, orders

states = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def advance(s, o, now):
    if cfg.simulator and o["status"] in states[:-1]:
        i = min(4, int(max(0, now - o["created"]) / o["step"]))
        if i > states.index(o["status"]):
            o.update(status=states[i], updated=o["created"] + i * o["step"])
            change(s, orders, o["id"], status=o["status"], updated=o["updated"])


def tick(s):
    for row in s.execute(
        orders.select()
        .where(orders.c.status.in_(states[:-1]))
        .with_for_update(skip_locked=True)
    ).mappings():
        advance(s, dict(row), time.time())


def track(s, u, key, cancel=False):
    row = (
        s.execute(orders.select().filter_by(user_id=u["id"], id=key).with_for_update())
        .mappings()
        .first()
    )
    if not row:
        raise Error("ORDER_NOT_FOUND", 404)
    o = dict(row)
    advance(s, o, time.time())
    if cancel:
        if o["status"] not in states[:2]:
            raise Error("CANNOT_CANCEL")

        o.update(status="CANCELLED", updated=time.time())
        change(s, orders, key, status="CANCELLED", updated=o["updated"])
    cancelled = o["status"] == "CANCELLED"
    last = (
        min(1, int((o["updated"] - o["created"]) / o["step"]))
        if cancelled and cfg.simulator
        else (0 if cancelled else states.index(o["status"]))
    )
    o["timeline"] = [
        dict(status=status, at=o["created"] + i * o["step"])
        for i, status in enumerate(states[: last + 1])
    ]
    if cancelled:
        o["timeline"].append(dict(status="CANCELLED", at=o["updated"]))
    o["estimated_delivery"] = (
        o["created"] + 4 * o["step"] if cfg.simulator and not cancelled else None
    )
    o["can_cancel"] = o["status"] in states[:2]
    o.pop("confirmation_id")
    return dict(o, items=rows(s, order_items, parent=key))
