from app.core.runtime import Error, add, change, one, rows
from app.database.schema import addresses, cart_items, carts, dishes, restaurants
from app.guardrails.service import check, eta, normalize


def cart(s, u):
    return one(s, carts, user_id=u["id"])


def summary(s, u, c):
    constraints = c["constraints"] or {}
    diets = sorted(set([u["diet"], *constraints.get("diets", [])]))
    allergens = normalize(u["allergens"] + constraints.get("allergens", []))
    items = []
    total = prep = 0
    rid = None
    a = one(s, addresses, user_id=u["id"])
    limit = c["budget"] if c["budget"] is not None else u["budget"]
    for i in sorted(rows(s, cart_items, parent=c["id"]), key=lambda i: i["dish_id"]):
        d = (
            s.execute(
                dishes.select().filter_by(id=i["dish_id"]).with_for_update(read=True)
            )
            .mappings()
            .one()
        )
        if rid and rid != d["restaurant_id"]:
            raise Error("RESTAURANT_CONFLICT")
        rid = d["restaurant_id"]
        r = (
            s.execute(restaurants.select().filter_by(id=rid).with_for_update(read=True))
            .mappings()
            .one()
        )
        if not r["is_open"]:
            raise Error("RESTAURANT_CLOSED")
        for diet in diets:
            check(d, diet, allergens)
        q = i["quantity"]
        total += q * d["price"]
        prep = max(prep, d["prep_minutes"])
        items.append(
            dict(dish_id=d["id"], price=d["price"], name=d["name"], quantity=q)
        )
    if total > limit:
        raise Error("BUDGET_EXCEEDED")
    minutes = eta(r, a, prep) if rid else None
    if minutes and constraints.get("max_eta") and minutes > constraints["max_eta"]:
        raise Error("ETA_EXCEEDED")
    return dict(
        items=items,
        subtotal=total,
        checkout_eligible=bool(items),
        constraints=dict(diets=diets, allergens=allergens, budget=limit),
        restaurant_id=rid,
        total=total,
        budget=limit,
        address=dict(a),
        version=c["version"],
        eta=minutes,
    )


def empty(s, c):
    s.execute(cart_items.delete().filter_by(parent=c["id"]))
    change(s, carts, c["id"], version=c["version"] + 1, budget=None, constraints=None)


def mutate(
    s,
    u,
    action,
    dish_id=None,
    quantity=1,
    budget=None,
    replacement=None,
    constraints=None,
):
    c = cart(s, u)
    key = c["id"]
    if action == "clear":
        empty(s, c)
    else:
        if type(quantity) is not int or not 1 <= quantity <= 999:
            raise Error("INVALID_QUANTITY", 422)
        if budget is not None and (
            type(budget) is not int or not 0 < budget <= 100000000
        ):
            raise Error("INVALID_BUDGET", 422)
        if c["budget"] is not None and budget is not None and budget > c["budget"]:
            raise Error("BUDGET_INCREASE")
        active = c["constraints"] or {}
        if constraints:
            limits = [v for v in (active.get("max_eta"), constraints.max_eta) if v]
            active = dict(
                max_eta=min(limits) if limits else None,
                diets=sorted(
                    set(
                        active.get("diets", [])
                        + ([constraints.diet] if constraints.diet else [])
                    )
                ),
                allergens=normalize(
                    active.get("allergens", []) + constraints.allergens
                ),
            )
        old = one(s, cart_items, parent=key, dish_id=dish_id)
        if action != "add" and not old:
            raise Error("ITEM_NOT_FOUND", 404)
        if action in ("replace", "remove"):
            s.execute(cart_items.delete().filter_by(id=old["id"]))
        if action != "remove":
            target = replacement if action == "replace" else dish_id
            if not one(s, dishes, id=target):
                raise Error("DISH_NOT_FOUND", 404)
            existing = one(s, cart_items, parent=key, dish_id=target)
            if existing:
                if action != "update":
                    quantity += existing["quantity"]
                if quantity > 999:
                    raise Error("INVALID_QUANTITY")
                change(s, cart_items, existing["id"], quantity=quantity)
            else:
                add(s, cart_items, parent=key, dish_id=target, quantity=quantity)
        change(
            s,
            carts,
            key,
            version=c["version"] + 1,
            constraints=active,
            budget=budget if budget is not None else c["budget"],
        )
    return summary(s, u, cart(s, u))
