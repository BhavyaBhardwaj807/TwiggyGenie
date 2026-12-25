"""Bounded grammar for one shared, compatible meal. Never infer consent."""

import re
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel

from app.users.memory import CUISINES
from app.users.service import centers

numbers = "one two three four five six seven eight nine ten eleven twelve".split()
number = r"(?:[1-9]|1[0-2]|" + "|".join(numbers) + r")"
opening = re.compile(r"^(?:we are |group of |there are )(" + number + r")\b")
diet_names = {
    "vegetarian": "veg",
    "veg": "veg",
    "jain": "jain",
    "eats eggs": "eggetarian",
    "eat eggs": "eggetarian",
    "eggetarian": "eggetarian",
    "nonveg": "nonveg",
    "non-vegetarian": "nonveg",
}
allergy_names = {
    "peanuts": "peanut",
    "peanut": "peanut",
    "groundnuts": "peanut",
    "milk": "dairy",
    "dairy": "dairy",
    "gluten": "gluten",
    "soy": "soy",
    "egg": "egg",
    "eggs": "egg",
    "tree nuts": "tree_nut",
    "shellfish": "shellfish",
}


class Guests(BaseModel):
    count: int
    diet: str
    allergens: list[str]
    preference: str | None


class Party(BaseModel):
    people: int
    portions: int
    budget: int
    guests: list[Guests]

    @property
    def allergens(self):
        return sorted({a for g in self.guests for a in g.allergens})

    @property
    def diet(self):
        return next(
            x
            for x in ("jain", "veg", "eggetarian", "nonveg")
            if any(g.diet == x for g in self.guests)
        )

    def label(self):
        return ", ".join(
            f"{g.count} {g.diet}"
            + (" without " + " / ".join(g.allergens) if g.allergens else "")
            + (f" prefers {g.preference}" if g.preference else "")
            for g in self.guests
        )


def count(text):
    return int(text) if text.isdigit() else numbers.index(text) + 1


def parse(text):
    text = text.lower().strip(" .!")
    match = opening.match(text)
    if not match:
        return None
    people = count(match[1])
    rest = re.sub(r"^(?: people| of us| guests)?[.,:; ]*", "", text[match.end() :])
    budget = re.search(
        r"\b(?:total |shared )?budget(?: is| of)?[: ]+₹?\s*([1-9]\d{0,7})$", rest
    )
    if not budget:
        raise ValueError
    guests = []
    for part in re.split(
        r"[.,;]\s*(?:and )?|\s+and\s+", rest[: budget.start()].strip(" ,.;")
    ):
        m = re.fullmatch(
            r"("
            + number
            + r") (?:are |is )?(vegetarians?|veg|jains?|eggetarians?|eats? eggs|nonveg|non-vegetarians?)(?: (?:with no|no|allergic to|without) ([a-z ]+?))?(?: prefers? ([a-z ]+))?",
            part.strip(),
        )
        if not m:
            raise ValueError
        diet = diet_names.get(m[2]) or diet_names.get(m[2].removesuffix("s"))
        allowed = {c.lower(): c for c in CUISINES} | {"mild": "mild", "spicy": "spicy"}
        if (
            not diet
            or (m[3] and m[3] not in allergy_names)
            or (m[4] and m[4] not in allowed)
        ):
            raise ValueError
        guests.append(
            Guests(
                count=count(m[1]),
                diet=diet,
                allergens=[allergy_names[m[3]]] if m[3] else [],
                preference=allowed.get(m[4]),
            )
        )
    if sum(g.count for g in guests) != people:
        raise ValueError
    return Party(people=people, portions=people, budget=int(budget[1]), guests=guests)


def score(group, pair):
    r, d = pair
    return sum(
        g.count
        for g in group.guests
        if g.preference == r["cuisine"]
        or (g.preference == "mild" and d["spice_level"] <= 1)
        or (g.preference == "spicy" and d["spice_level"] >= 4)
    )


def meal(city, now=None):
    # All supported cities observe IST year-round.
    if city not in centers:
        return None
    hour = (
        (now or datetime.now(timezone.utc))
        .astimezone(timezone(timedelta(hours=5, minutes=30)))
        .hour
    )
    if 5 <= hour < 11:
        return "breakfast", ("dosa", "idli", "poha", "upma", "paratha")
    if 11 <= hour < 16:
        return "lunch", ("rice", "biryani", "thali", "rajma")
    if 16 <= hour < 19:
        return "evening snacks", ("chaat", "samosa", "sandwich", "pakora")
    if 19 <= hour < 23:
        return "dinner", ("dal", "curry", "roti", "paneer", "thali")
    return None
