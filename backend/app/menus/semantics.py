"""Reviewed search classifications for the v1 catalogue.

These are local search annotations, not supplier claims. Unknown names remain
unclassified. The source dataset has no product or serving-temperature field.
"""

import re
from typing import Literal

ProductCategory = Literal["food", "beverage"]
Temperature = Literal["cold", "hot", "room"]
MealType = Literal["breakfast", "lunch", "dinner", "snack", "dessert"]
CategorySource = Literal["explicit", "inferred"]

FOODS = frozenset(
    """aloo paratha|bhel puri|butter chicken|chettinad chicken|chicken kathi roll|
    chilli paneer|chocolate brownie|chole bhature|crab masala|dabeli|dal makhani|
    egg biryani|egg fried rice|fish fry|fruit custard|grilled chicken bowl|
    gulab jamun|hyderabadi chicken biryani|idli sambar|jeera rice|kadai paneer|
    kung pao chicken|lemon rice|masala dosa|medu vada|millet khichdi|
    mutton biryani|mysore masala dosa|paneer biryani|paneer butter masala|
    paneer tikka salad|pani puri|pav bhaji|peanut chikki|prawn curry|quinoa salad|
    rasmalai|rava upma|rogan josh|schezwan fried rice|sprouts chaat|vada pav|
    veg dum biryani|veg hakka noodles|veg manchurian|veg thali (coastal)""".replace(
        "\n", ""
    )
    .replace("    ", "")
    .split("|")
)

# Narrow, conventional menu groupings. No serving temperatures are supplied
# by the dataset, so a hard temperature requirement cannot currently match.
MEALS: dict[str, frozenset[str]] = {
    "dessert": frozenset(
        {
            "chocolate brownie",
            "fruit custard",
            "gulab jamun",
            "rasmalai",
            "peanut chikki",
        }
    ),
    "snack": frozenset(
        {"bhel puri", "dabeli", "pani puri", "vada pav", "medu vada", "peanut chikki"}
    ),
    "breakfast": frozenset(
        {
            "aloo paratha",
            "idli sambar",
            "masala dosa",
            "mysore masala dosa",
            "rava upma",
        }
    ),
}
TEMPERATURES: dict[str, frozenset[str]] = {}
BEVERAGES: frozenset[str] = frozenset()


def base_name(name: str) -> str:
    return re.sub(r" \((?:regular|large|special|combo)\)$", "", name.casefold()).strip()


def product_category(name: str) -> ProductCategory | None:
    base = base_name(name)
    if base in FOODS:
        return "food"
    if base in BEVERAGES:
        return "beverage"
    return None


def matches(name: str, category=None, meal_type=None, temperature=None) -> bool:
    base = base_name(name)
    return (
        (not category or product_category(name) == category)
        and (not meal_type or base in MEALS.get(meal_type, ()))
        and (not temperature or base in TEMPERATURES.get(temperature, ()))
    )
