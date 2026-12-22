from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
)
from sqlalchemy import Column as C

metadata = MetaData()


def table(name, *cols):
    return Table(
        name,
        metadata,
        C("id", String, primary_key=True),
        C("created", Float, nullable=False),
        *cols,
    )


def field(name, t=String, **kw):
    return C(name, t, nullable=False, **kw)


def ref(name, target, **kw):
    return C(name, String, ForeignKey(target + ".id"), index=True, nullable=False, **kw)


def owner():
    return ref("user_id", "users", unique=True)


users = table(
    "users",
    C("email", String, unique=True),
    C("name", String(80)),
    C("password", String),
    field("diet"),
    field("allergens", JSON),
    field("budget", Integer),
    field("revision", Integer),
    CheckConstraint("budget > 0"),
)


def location():
    return field("city", index=True), field("lat", Float), field("lng", Float)


addresses = table("addresses", owner(), field("line"), *location())
restaurants = table(
    "restaurants",
    field("name", index=True),
    *location(),
    field("description"),
    field("cuisine", index=True),
    field("rating", Float),
    field("open_hours"),
    field("is_open", Boolean),
    field("price_band", Integer),
)
dishes = table(
    "dishes",
    ref("restaurant_id", "restaurants"),
    field("name", index=True),
    field("veg_type"),
    field("jain_friendly", Boolean),
    field("spice_level", Integer),
    field("allergens", JSON),
    field("price", Integer),
    field("prep_minutes", Integer),
    field("rating", Float),
    CheckConstraint("price > 0"),
)
carts = table(
    "carts",
    owner(),
    field("version", Integer),
    C("budget", Integer),
    C("constraints", JSON),
)


def items(name, parent, *extra):
    return table(
        name,
        ref("parent", parent),
        ref("dish_id", "dishes"),
        field("quantity", Integer),
        CheckConstraint("quantity between 1 and 999"),
        UniqueConstraint("parent", "dish_id"),
        *extra,
    )


cart_items = items("cart_items", "carts")
confirmations = table(
    "confirmations",
    ref("user_id", "users"),
    ref("cart_id", "carts"),
    field("version", Integer),
    field("revision", Integer),
    field("summary", JSON),
    field("expires", Float),
    field("approved", Boolean),
    field("consumed", Boolean),
)
orders = table(
    "orders",
    ref("user_id", "users"),
    ref("confirmation_id", "confirmations", unique=True),
    ref("restaurant_id", "restaurants"),
    field("address", JSON),
    field("total", Integer),
    field("status", index=True),
    field("updated", Float),
    field("step", Float),
)
order_items = items("order_items", "orders", field("name"), field("price", Integer))

conversations = table(
    "conversations",
    ref("user_id", "users"),
    field("state", JSON),
    field("updated", Float),
    C("vault", String),
    C("lease", String),
    field("until", Float),
)


Index("ix_orders_recent", orders.c.user_id, orders.c.status, orders.c.created)
preferences = table(
    "preferences",
    ref("user_id", "users"),
    field("kind"),
    field("slot"),
    field("value", JSON),
    field("source"),
    field("confidence", Float),
    field("updated", Float),
    field("suppressed", Boolean),
    CheckConstraint("confidence between 0 and 1"),
    CheckConstraint("source in ('explicit','inferred')"),
    UniqueConstraint("user_id", "kind", "slot"),
)
