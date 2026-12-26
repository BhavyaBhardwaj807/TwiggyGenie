from sqlalchemy import select

from app.core.runtime import Error, one
from app.database.schema import addresses
from app.database.schema import dishes as d
from app.database.schema import restaurants as r
from app.guardrails.service import check, eta, rules
from app.menus.semantics import matches
from app.menus.tastes import tastes


def search(s, u, f, key=None, include_match=False):
    a = one(s, addresses, user_id=u["id"])
    q = (
        select(r.c.id)
        .join(d)
        .where(
            r.c.name.icontains(f.restaurant_name, autoescape=True),
            d.c.name.icontains(f.dish_name, autoescape=True),
            d.c.spice_level.between(f.min_spice, f.max_spice),
            d.c.price.between(f.min_price, f.max_price),
            r.c.rating >= f.rating,
            d.c.rating >= f.min_dish_rating,
            d.c.veg_type.in_(rules[u["diet"]]),
        )
    )
    for col, val in [
        (r.c.id, key),
        (d.c.id, f.dish_id),
        (d.c.veg_type, f.veg_type),
        (r.c.city, f.city),
        (r.c.cuisine, f.cuisine),
        (r.c.is_open, f.is_open),
        (d.c.spice_level, f.spice_level),
    ]:
        if val is not None:
            q = q.where(col == val)
    if key and not one(s, r, id=key):
        raise Error("RESTAURANT_NOT_FOUND", 404)
    if f.jain or "jain" in (u["diet"], f.diet):
        q = q.where(d.c.jain_friendly.is_(True), d.c.veg_type == "veg")
    if f.diet:
        q = q.where(d.c.veg_type.in_(rules[f.diet]))
    cols = [c.label("r_" + c.name) for c in r.c if c.name != "description"]
    q = q.with_only_columns(*cols, *d.c, maintain_column_froms=True).order_by(
        r.c.id, d.c.prep_minutes, d.c.id
    )
    result = []
    seen = set()
    for row in s.execute(q).mappings():
        dish = {k: row[k] for k in d.c.keys()}
        if not matches(dish["name"], f.product_category, f.meal_type, f.temperature):
            continue
        if f.taste and f.taste not in tastes(dish["name"]):
            continue
        rest = {k[2:]: v for k, v in row.items() if k.startswith("r_")}
        if not key and rest["id"] in seen:
            continue
        try:
            check(dish, u["diet"], u["allergens"] + f.allergens)
        except Error:
            continue
        minutes = eta(rest, a, dish["prep_minutes"])
        if f.max_eta is not None and minutes > f.max_eta:
            continue
        seen.add(rest["id"])
        if include_match and not key:
            rest["matching_dish"] = dict(dish, eta=minutes)
        result.append(dict(dish if key else rest, eta=minutes))
        if len(result) >= f.offset + f.limit:
            break
    return result[f.offset :]
