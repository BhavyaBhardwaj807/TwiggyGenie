from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.guardrails.service import Diet, normalize
from app.users.service import Input

Id = Annotated[str, Field(min_length=1, max_length=128)]
Count = Annotated[int, Field(strict=True, ge=1, le=999)]


class Restrictions(Input):
    max_eta: int | None = Field(None, gt=0, le=1440)
    diet: Diet | None = None
    allergens: list[str] = Field(default_factory=list, max_length=32)
    _validate = field_validator("allergens")(normalize)


class DishKey(Input):
    dish_id: Id


class SetQuantity(DishKey):
    quantity: Count

    budget: int | None = Field(None, strict=True, gt=0, le=100000000)
    constraints: Restrictions | None = None


class Card(Input):
    restaurant_id: Id
    version: int = Field(strict=True, ge=0)
    price: int = Field(strict=True, gt=0)
    name: str = Field(max_length=256)
    separate: bool = Field(False, strict=True)
    switch_from: Id | None = None


class Add(SetQuantity):
    card: Card | None = None


class Swap(SetQuantity):
    replacement_id: Id


class Confirm(Input):
    confirmation_id: Id


class OrderKey(Input):
    order_id: Id


class Dish(BaseModel):
    id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    allergens: list[str]
    spice_level: int
    price: int
    rating: float
    prep_minutes: int
    eta: int


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool


class Match(Restaurant):
    matching_dish: Dish
    eta: int


class Results(BaseModel):
    restaurants: list[Match]


class Menu(BaseModel):
    restaurant: Restaurant
    dishes: list[Dish]


class Line(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int


class Delivery(BaseModel):
    city: str
    line: str
    lat: float
    lng: float


class Active(BaseModel):
    diets: list[Diet]
    allergens: list[str]
    budget: int


class SavedBag(BaseModel):
    name: str
    items: list[Line]


class Cart(BaseModel):
    saved_bags: list[SavedBag] = Field(default_factory=list)
    restaurant_name: str | None = None
    items: list[Line]
    restaurant_id: str | None
    subtotal: int
    total: int
    eta: int | None
    constraints: Active
    version: int
    checkout_eligible: bool


class Summary(Cart):
    address: Delivery


class Approval(BaseModel):
    confirmation_id: str
    summary: Summary


class Preview(Approval):
    expires: float
    additional_required: bool


Status = Literal[
    "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"
]


class Order(BaseModel):
    order_id: str
    status: Status


class Event(BaseModel):
    status: Status
    at: float


class Tracking(Order):
    timeline: list[Event]
    estimated_delivery: float | None
    can_cancel: bool
