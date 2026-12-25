from app.core.runtime import Error, add, change, one, rows
from app.database.schema import addresses, cart_items, carts, dishes, restaurants
from app.guardrails.service import check, eta, normalize


def cart(s, u):
    return one(s, carts, user_id=u["id"])


def saved_only(c):
    bags = (c["constraints"] or {}).get("saved", [])
    return {"saved": bags} if bags else None


def snapshot(s, u, c):
    data = summary(s, u, c)
    return dict(
        name=one(s, restaurants, id=data["restaurant_id"])["name"],
        restaurant_id=data["restaurant_id"],
        items=data["items"],
        constraints={k: v for k, v in (c["constraints"] or {}).items() if k != "saved"},
        budget=data["constraints"]["budget"],
    )


def manage_bag(s, u, index, version, discard):
    c = cart(s, u)
    bags = list((c["constraints"] or {}).get("saved", []))
    if version != c["version"] or not 0 <= index < len(bags):
        raise Error("CART_CHANGED")
    bag = bags.pop(index)
    if discard:
        change(
            s,
            carts,
            c["id"],
            constraints={**c["constraints"], "saved": bags},
            version=version + 1,
        )
    else:
        if rows(s, cart_items, parent=c["id"]):
            bags.append(snapshot(s, u, c))
        venue = one(s, restaurants, id=bag["restaurant_id"])
        if not venue or venue["city"] != one(s, addresses, user_id=u["id"])["city"]:
            raise Error("DISH_NOT_FOUND")
        s.execute(cart_items.delete().filter_by(parent=c["id"]))
        for item in bag["items"]:
            dish = one(s, dishes, id=item["dish_id"])
            if (
                not dish
                or dish["restaurant_id"] != venue["id"]
                or dish["name"] != item["name"]
            ):
                raise Error("STALE_RECOMMENDATION")
            add(
                s,
                cart_items,
                parent=c["id"],
                dish_id=dish["id"],
                quantity=item["quantity"],
            )
        change(
            s,
            carts,
            c["id"],
            constraints={**bag["constraints"], "saved": bags},
            budget=min(bag["budget"], u["budget"]),
            version=version + 1,
        )
    return summary(s, u, cart(s, u))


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
        saved_bags=[
            dict(name=b["name"], items=b["items"]) for b in constraints.get("saved", [])
        ],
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
    change(
        s,
        carts,
        c["id"],
        version=c["version"] + 1,
        budget=None,
        constraints=saved_only(c),
    )


def mutate(
    s,
    u,
    action,
    dish_id=None,
    quantity=1,
    budget=None,
    replacement=None,
    constraints=None,
    card=None,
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
                saved=active.get("saved", []),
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
        if card:
            # authenticate locks the account. Validate and switch inside this transaction.
            if action != "add" or c["version"] != card.version:
                raise Error("CART_CHANGED")
            dish = (
                s.execute(
                    dishes.select().filter_by(id=dish_id).with_for_update(read=True)
                )
                .mappings()
                .first()
            )
            if not dish:
                raise Error("DISH_NOT_FOUND")
            if (
                dish["restaurant_id"] != card.restaurant_id
                or dish["price"] != card.price
                or dish["name"] != card.name
            ):
                raise Error("STALE_RECOMMENDATION")
            venue = (
                s.execute(
                    restaurants.select()
                    .filter_by(id=card.restaurant_id)
                    .with_for_update(read=True)
                )
                .mappings()
                .first()
            )
            if not venue or venue["city"] != one(s, addresses, user_id=u["id"])["city"]:
                raise Error("DISH_NOT_FOUND")
            if not venue["is_open"]:
                raise Error("RESTAURANT_CLOSED")
            for diet in [u["diet"], *active.get("diets", [])]:
                check(dish, diet, u["allergens"] + active.get("allergens", []))
            if quantity * dish["price"] > min(
                u["budget"], budget or u["budget"], c["budget"] or u["budget"]
            ):
                raise Error("BUDGET_EXCEEDED")
            current = rows(s, cart_items, parent=key)
            rid = (
                one(s, dishes, id=current[0]["dish_id"])["restaurant_id"]
                if current
                else None
            )
            if card.switch_from:
                if rid != card.switch_from or rid == card.restaurant_id:
                    raise Error("CART_CHANGED")
                if card.separate:
                    if len(active.get("saved", [])) >= 9:
                        raise Error("BAG_LIMIT")
                    active["saved"] = [*active.get("saved", []), snapshot(s, u, c)]
                s.execute(cart_items.delete().filter_by(parent=key))
            elif rid and rid != card.restaurant_id:
                raise Error("RESTAURANT_CONFLICT")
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
    result = summary(s, u, cart(s, u))
    if card and result["total"] > u["budget"]:
        raise Error("BUDGET_EXCEEDED")
    return result
