import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data/twiggy_genie_v1"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def index(name):
    return {x["id"]: x for x in read(DATA / (name + ".json"))}


D, R = index("dishes"), index("restaurants")
base = dict(diet="veg", city="Bengaluru", budget=1500, allergens=[])
# Hand annotations only for the oracle and the controlled planner. Live receives original text.
annotations = [
    ("order", dict(min_spice=4, max_eta=30, diet="veg")),
    ("order", dict(diet="jain")),
    ("discover", dict(dish="prawn curry")),
    ("clarify", {}),
    ("order", dict(dish="paneer biryani", quantity=10)),
    ("order", dict(restaurant="Spice House 7")),
    ("discover", dict(diet="veg")),
    ("order", dict(dish="chicken biryani", quantity=2)),
    ("discover", dict(diet="jain")),
    ("discover", dict(cuisine="Chinese")),
    ("clarify", {}),
    ("discover", dict(dish="egg fried rice")),
    ("discover", dict(cuisine="Desserts")),
]


def cases():
    for i in index("intents").values():
        n = i["id"]
        e = i["expect"]
        goal, f = annotations[n - 1 if n <= 6 else 6 + (n - 7) % 7]
        filters = dict(f)
        if "max_total" in e:
            filters["budget"] = e["max_total"]
        if "no_allergen" in e:
            filters["allergens"] = [e["no_allergen"]]
        yield dict(
            id=f"O{n:02}",
            suite="original",
            profile={"budget": 500, **i["profile"]},
            original=i,
            steps=[[i["text"], goal, filters]],
        )
    for path in sorted((ROOT / "datasets").glob("*.json")):
        for x in read(path):
            yield dict(
                **{**x, "profile": {**base, **x.get("profile", {})}}, suite=path.stem
            )
