from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.agent.party import Party
from app.guardrails.service import Diet, normalize
from app.mcp.models import Cart, Dish, Restaurant, Summary
from app.menus.semantics import CategorySource, MealType, ProductCategory, Temperature
from app.menus.tastes import Taste

Intent = Literal[
    "discover",
    "restaurant",
    "menu",
    "order",
    "quantity",
    "remove",
    "replace",
    "clear",
    "cart",
    "preview",
    "confirm",
    "reject",
    "track",
    "cancel",
    "clarify",
    "remember",
]


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    intent: Intent
    product_category: ProductCategory | None = None
    category_source: CategorySource | None = None
    temperature: Temperature | None = None
    temperature_required: bool = False
    meal_type: MealType | None = None
    taste: Taste | None = None
    diet: Diet | None = None
    allergens: list[
        Literal["peanut", "tree_nut", "egg", "dairy", "gluten", "shellfish", "soy"]
    ] = []
    budget: int | None = Field(None, gt=0, le=100000000)
    max_eta: int | None = Field(None, gt=0, le=1440)
    quantity: int | None = Field(None, gt=0, le=999)
    cuisine: str | None = None
    dish: str | None = None
    restaurant: str | None = None
    min_spice: int | None = Field(None, ge=0, le=5)
    max_spice: int | None = Field(None, ge=0, le=5)
    less_spicy: bool = False
    high_rating: bool = False
    _check = field_validator("allergens", mode="before")(normalize)


class Pending(BaseModel):
    summary: Summary
    expires: float
    additional_required: bool


class Stats(BaseModel):
    context_ms: float = 0
    checkpoint_ms: float = 0
    llm_requests: int = 0
    tools: list[dict] = []
    provider_ms: float = 0
    sarvam_ms: float = 0
    sarvam: str = "unused"
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    transport: str | None = None
    cost: float | None = None
    clarifications: int = 0
    violations: int = 0
    transitions: list[str] = []
    latency_ms: float = 0


class Recommendation(BaseModel):
    restaurant: Restaurant
    dish: Dish
    reasons: list[str] = []


class Selection(BaseModel, extra="forbid"):
    source: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    dish_id: str = Field(min_length=1, max_length=128)
    restaurant_id: str = Field(min_length=1, max_length=128)
    version: int = Field(strict=True, ge=0)
    action: Literal["add", "switch", "separate", "keep"] = "add"


class Turn(BaseModel):
    conflict: Selection | None = None
    limits: Plan | None = None
    recommendations: list[Recommendation] = []
    order_id: str | None = None
    id: str
    original: str
    normalized: str
    language: str
    reply: str = ""
    intent: Intent = "clarify"
    error: str | None = None
    metrics: Stats = Stats()


class State(BaseModel):
    reset_since: int = 0
    diet_since: int = 0
    group: Party | None = None
    conversation_id: str
    user_id: str
    stage: Literal[
        "BROWSING",
        "CART_READY",
        "AWAITING_APPROVAL",
        "AWAITING_HIGH_VALUE_APPROVAL",
        "EXECUTING_CHECKOUT",
        "ORDER_PLACED",
    ] = "BROWSING"
    messages: list[Turn] = []
    active: Plan = Plan(intent="clarify")
    cart: Cart | None = None
    pending: Pending | None = None
    question: str | None = None
    category_offer: ProductCategory | None = None
    last_dish: Dish | None = None
    restaurant_id: str | None = None
    order_id: str | None = None
    options: list[Dish] = []


class Message(BaseModel):
    selection: Selection | None = None
    expected_turn: str | None = Field(None, max_length=64)
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=1000)
    message_id: str | None = Field(None, pattern=r"^[a-zA-Z0-9_-]{1,64}$")


class Event(BaseModel):
    type: Literal[
        "message_start",
        "recommendations",
        "language_processed",
        "tool_start",
        "tool_result",
        "text_delta",
        "clarification_required",
        "cart_updated",
        "order_preview",
        "approval_required",
        "order_placed",
        "order_status",
        "error",
        "done",
    ]
    conversation_id: str
    correlation_id: str
    timestamp: float
    data: dict
