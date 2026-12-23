import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.runtime import engine
from app.database.schema import dishes, restaurants
from app.guardrails.service import normalize


class Record(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", allow_inf_nan=False, str_min_length=1
    )
    name: str
    rating: float = Field(ge=0, le=5)


class Restaurant(Record):
    id: str = Field(pattern="^R[0-9]{3}$")
    city: Literal["Bengaluru", "Delhi", "Mumbai", "Pune", "Chennai", "Hyderabad"]
    cuisine: str
    description: str
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    open_hours: str = Field(
        pattern=r"^([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d$"
    )
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class Dish(Record):
    id: str = Field(pattern="^D[0-9]{4}$")
    restaurant_id: str
    veg_type: Literal["veg", "nonveg", "egg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[str]
    price: int = Field(gt=0, le=1000000)
    prep_minutes: int = Field(gt=0, le=1440)


def seed(s, path=Path(__file__).resolve().parents[2] / "data/twiggy_genie_v1"):
    import time

    parents = set()
    report = {}
    for t, model in [(restaurants, Restaurant), (dishes, Dish)]:
        seen = set(s.scalars(select(t.c.id)))
        batch = []
        invalid = skipped = 0
        for raw in json.loads((path / (t.name + ".json")).read_text(encoding="utf8")):
            try:
                obj = model.model_validate(raw)
                if t is dishes:
                    normalize(obj.allergens)
                    if obj.restaurant_id not in parents:
                        raise ValueError
            except ValueError:
                invalid += 1
                continue
            if obj.id in seen:
                skipped += 1
            else:
                seen.add(obj.id)
                batch.append(dict(obj.model_dump(), created=time.time()))
        if batch:
            s.execute(t.insert(), batch)
        parents = seen
        report[t.name] = dict(imported=len(batch), invalid=invalid, skipped=skipped)
    return report


if __name__ == "__main__":
    with Session(engine) as s, s.begin():
        report = seed(s)
    print(report)
