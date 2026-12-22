from math import asin, ceil, cos, radians, sin, sqrt
from typing import Literal

from app.core.runtime import Error, cfg

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
rules = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


def normalize(values):
    if not isinstance(values, list):
        raise ValueError("metadata")
    result = set()
    for v in values:
        if not isinstance(v, str):
            raise ValueError("metadata")
        k = v.strip().lower().replace(" ", "_").replace("-", "_").removesuffix("s")
        k = {
            "moongfali": "peanut",
            "moongphali": "peanut",
            "mungfali": "peanut",
            "mungphali": "peanut",
            "मूंगफली": "peanut",
            "anda": "egg",
            "अंडा": "egg",
            "doodh": "dairy",
            "दूध": "dairy",
            "milk": "dairy",
            "soya": "soy",
            "treenut": "tree_nut",
            "shellfishe": "shellfish",
        }.get(k, k)
        if k not in {
            "dairy",
            "soy",
            "egg",
            "tree_nut",
            "shellfish",
            "peanut",
            "gluten",
        }:
            raise ValueError("unknown allergen")
        result.add(k)
    return sorted(result)


def check(d, diet, allergies):
    try:
        if d["veg_type"] not in rules["nonveg"] or type(d["jain_friendly"]) is not bool:
            raise ValueError
        if set(normalize(allergies)) & set(normalize(d["allergens"])):
            raise Error("ALLERGEN_CONFLICT")
        if d["veg_type"] not in rules[diet] or (
            diet == "jain" and not d["jain_friendly"]
        ):
            raise Error("DIET_VIOLATION")
    except (KeyError, ValueError, TypeError):
        raise Error("UNSAFE_METADATA")


def eta(r, a, prep):
    x, y = map(radians, [r["lat"], a["lat"]])
    h = (
        sin((x - y) / 2) ** 2
        + cos(x) * cos(y) * sin(radians(r["lng"] - a["lng"]) / 2) ** 2
    )
    return prep + ceil(12742 * asin(sqrt(min(1, h))) * 60 / cfg.speed)
