# order tracking

## Feature overview

Customer order tracking through the commerce API.

## User stories

As a customer I want to track my delivery after a restart.

## Functional requirements

Compute progress from persisted creation time and step duration.

## Business rules

Restrict customer data to the authenticated account. Other users receive 404.

## API contracts

GET /api/orders/{id}. See /docs for request schemas.

## Data model

Orders persist status and last transition time.

## Edge cases

Other users receive 404.

## Acceptance criteria

Verify the following outcome. Other users receive 404. Preserve unrelated accounts.

## Test cases

Run test_race_and_lifecycle in backend/tests/test_api.py.

## Implementation status

Implemented for Phase 1.
