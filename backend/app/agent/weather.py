"""Optional city-only signal. No account or restaurant coordinates."""

import asyncio
import math
import time

import httpx

from app.core.runtime import cfg
from app.users.service import centers

cache = {}


async def hint(city):
    if not cfg.weather_enabled or city not in centers:
        return None
    now = time.monotonic()
    if city in cache and cache[city][0] > now:
        return cache[city][1]
    lat, lon = centers[city]
    # Suppress duplicate lookups during the request and briefly after errors.
    cache[city] = (now + 60, None)
    try:
        async with (
            asyncio.timeout(1.5),
            httpx.AsyncClient(timeout=1.2, trust_env=False) as client,
        ):
            r = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params=dict(
                    latitude=round(lat, 2),
                    longitude=round(lon, 2),
                    current="temperature_2m,rain,showers",
                    timeformat="unixtime",
                ),
            )
            data = r.raise_for_status().json()["current"]
            temp, rain, showers, stamp = (
                data[k] for k in ("temperature_2m", "rain", "showers", "time")
            )
            if (
                not all(
                    type(x) in (float, int) and math.isfinite(x)
                    for x in (temp, rain, showers, stamp)
                )
                or not -60 <= temp <= 60
                or min(rain, showers) < 0
                or abs(time.time() - stamp) > 2400
            ):
                return None
    except (
        TimeoutError,
        httpx.HTTPError,
        KeyError,
        TypeError,
        ValueError,
        OverflowError,
    ):
        return None
    result = None
    if rain + showers > 0:
        result = ("rain", ("samosa", "pakora", "soup", "chai"))
    elif temp >= 30:
        result = ("heat", ("juice", "lassi", "cooler", "salad"))
    elif temp <= 15:
        result = ("cold", ("soup", "dal", "curry", "chai"))
    cache[city] = (now + 600, result)
    return result
