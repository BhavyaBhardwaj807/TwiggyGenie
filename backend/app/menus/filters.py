from typing import Literal

from pydantic import Field, field_validator

from app.guardrails.service import Diet, normalize
from app.menus.semantics import MealType, ProductCategory, Temperature
from app.menus.tastes import Taste
from app.users.service import Input


class Filters(Input):
    product_category: ProductCategory | None = None
    meal_type: MealType | None = None
    temperature: Temperature | None = None
    taste: Taste | None = None
    city: str | None = None
    restaurant_name: str = ""
    dish_id: str | None = None
    dish_name: str = ""
    cuisine: str | None = None
    veg_type: Literal["veg", "egg", "nonveg"] | None = None
    diet: Diet | None = None
    jain: bool = False
    allergens: list[str] = []
    min_spice: int = Field(0, ge=0, le=5)
    max_spice: int = Field(5, ge=0, le=5)
    spice_level: int | None = Field(None, ge=0, le=5)
    min_price: int = Field(0, ge=0)
    max_price: int = Field(100000000, ge=0)
    rating: float = Field(0, ge=0, le=5)
    min_dish_rating: float = Field(0, ge=0, le=5)
    max_eta: int | None = Field(None, ge=0)
    is_open: bool | None = None
    offset: int = Field(0, ge=0)
    limit: int = Field(25, gt=0, le=100)
    _normalize = field_validator("allergens")(normalize)
