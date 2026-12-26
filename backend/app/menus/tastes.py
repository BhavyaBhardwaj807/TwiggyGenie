"""Catalogue food categories reviewed against dish names.

Tags describe search relevance only. They never establish dietary or allergy safety.
Unknown names remain unclassified until reviewed.
"""

import re
from typing import Literal

Taste = Literal["sweet", "tangy", "light", "refreshing"]

TAGS: dict[str, frozenset[str]] = {
    "chocolate brownie": frozenset({"sweet"}),
    "fruit custard": frozenset({"sweet", "light", "refreshing"}),
    "gulab jamun": frozenset({"sweet"}),
    "rasmalai": frozenset({"sweet", "refreshing"}),
    "peanut chikki": frozenset({"sweet"}),
    "lemon rice": frozenset({"tangy"}),
    "pani puri": frozenset({"tangy"}),
    "bhel puri": frozenset({"tangy"}),
    "sprouts chaat": frozenset({"tangy", "light"}),
    "paneer tikka salad": frozenset({"light"}),
    "quinoa salad": frozenset({"light"}),
    "millet khichdi": frozenset({"light"}),
    "idli sambar": frozenset({"light"}),
}

# Common script variants used to ground named dishes before applying taste.
NAME_ALIASES = {
    "gulab jamun": ("गुलाब जामुन", "gulab jamoon"),
    "rasmalai": ("रसमलाई", "रस मलाई", "ras malai"),
    "mysore masala dosa": ("मैसूर मसाला डोसा",),
    "fruit custard": ("फ्रूट कस्टर्ड",),
}


def named_in_text(name: str, text: str) -> bool:
    base = re.sub(r" \((?:regular|large|special|combo)\)$", "", name.casefold())
    return base in text.casefold() or any(
        alias in text.casefold() for alias in NAME_ALIASES.get(base, ())
    )


def tastes(name: str) -> frozenset[str]:
    base = re.sub(r" \((?:regular|large|special|combo)\)$", "", name.casefold())
    return TAGS.get(base, frozenset())
