# menu browsing

## Feature overview

Customer menu browsing through the commerce API.

## User stories

As a customer I want to see safe choices and arrival estimates.

## Functional requirements

Exclude profile conflicts and add rounded-up travel minutes to preparation time.

## Business rules

Restrict customer data to the authenticated account. Malformed allergen metadata excludes the dish.

## API contracts

GET /api/restaurants/R001/menu?max_eta=30. See /docs for request schemas.

## Data model

Dishes reference restaurants and ETA uses the current address.

## Edge cases

Malformed allergen metadata excludes the dish.

## Acceptance criteria

Verify the following outcome. Malformed allergen metadata excludes the dish. Preserve unrelated accounts.

## Test cases

Run test_menu, test_rules in backend/tests/test_api.py.

## Implementation status

Implemented for Phase 1.
