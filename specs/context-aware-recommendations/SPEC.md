# Context Aware Recommendations

## Feature overview

Use local meal periods and optional public city weather to sort eligible recommendations.

## User stories

A diner browsing general ideas can see dishes suited to the time of day.

## Functional requirements

Use Indian Standard Time in supported cities. Prefer breakfast from 05–11, lunch from 11–16, evening snacks from 16–19 and dinner from 19–23. Optionally consult Open-Meteo for rain, heat or cold.

## Business rules

Rank only available MCP results. Preserve hard limits and explicit dish, cuisine, restaurant and rating requests. Preference and subgroup ranking take priority over contextual tie breaking.

## API contracts

Existing discovery stream and recommendation reasons. Optional GET to Open-Meteo using rounded city centre only.

## Data model

Keep city weather for ten minutes in process. Cache errors briefly. No precise device location or durable weather history.

## Edge cases

Unknown cities, malformed or stale readings, disabled weather and timeouts contribute no weather score. Do not infer operating hours.

## Acceptance criteria

The same city maps to the correct meal period across UTC boundaries. Repeated reads reuse cached weather. Provider failure leaves discovery available.

## Test cases

backend/tests/test_party.py exercises time, missing cities, weather caching and timeout fallback.

## Implementation status

Time is enabled for general discovery. Weather requires WEATHER_ENABLED=true.
