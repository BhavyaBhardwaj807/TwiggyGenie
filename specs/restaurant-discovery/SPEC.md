# restaurant discovery

## Feature overview

Customer restaurant discovery through the commerce API.

## User stories

As a customer I want to find restaurants with a compatible dish.

## Functional requirements

Apply all filters to one dish and return each restaurant once.

## Business rules

Restrict customer data to the authenticated account. Exclude a venue if only different dishes satisfy the filters.

## API contracts

GET /api/restaurants?city=Bengaluru&max_price=343. See /docs for request schemas.

## Data model

Restaurants join dishes by restaurant_id.

## Edge cases

Exclude a venue if only different dishes satisfy the filters.

## Acceptance criteria

Verify the following outcome. Exclude a venue if only different dishes satisfy the filters. Preserve unrelated accounts.

## Test cases

Run test_menu in backend/tests/test_api.py.

## Implementation status

Implemented for Phase 1.
