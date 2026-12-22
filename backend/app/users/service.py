from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.runtime import Error, add, change, one
from app.database.schema import addresses, carts, users
from app.guardrails.service import Diet, normalize

centers = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.076, 72.8777),
    "Delhi": (28.6139, 77.209),
    "Pune": (18.5204, 73.8567),
    "Chennai": (13.0827, 80.2707),
    "Hyderabad": (17.385, 78.4867),
}


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, str_strip_whitespace=True
    )


class Profile(Input):
    name: str | None = Field(None, min_length=1, max_length=80)
    diet: Diet
    allergens: list[str]
    budget: int = Field(strict=True, gt=0, le=100000000)
    _validate = field_validator("allergens")(normalize)


class Evaluation(Profile):
    city: str


class Address(Input):
    city: str = Field(min_length=1, max_length=80)
    line: str = Field(min_length=1, max_length=400)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


def create(s, p, email=None, password=None):
    if p.city not in centers:
        raise Error("INVALID_CITY", 422)
    u = add(
        s,
        users,
        email=email,
        name=p.name,
        password=password,
        diet=p.diet,
        budget=p.budget,
        allergens=p.allergens,
        revision=0,
    )
    key = u["id"]
    lat, lng = centers[p.city]
    add(s, addresses, user_id=key, line="City centre", city=p.city, lat=lat, lng=lng)
    add(s, carts, user_id=key, version=0, budget=None)
    return u


def profile(s, u):
    return dict(
        id=u["id"],
        email=u["email"],
        **Profile.model_validate(u, extra="ignore").model_dump(),
        address=one(s, addresses, user_id=u["id"]),
    )


def update(s, u, p):
    fields = p.model_dump(exclude_unset=True)
    if isinstance(p, Address):
        change(s, addresses, one(s, addresses, user_id=u["id"])["id"], **fields)
        fields = {}
    change(s, users, u["id"], revision=u["revision"] + 1, **fields)
    return profile(s, one(s, users, id=u["id"]))
