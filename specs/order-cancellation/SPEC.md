# order cancellation

## Feature overview

Customer order cancellation through the commerce API.

## User stories

As a customer I want to cancel before preparation.

## Functional requirements

Lock and advance the order before checking eligibility.

## Business rules

Restrict customer data to the authenticated account. Cancellation at PREPARING returns 409.

## API contracts

POST /api/orders/{id}/cancel. See /docs for request schemas.

## Data model

Orders retain their items and terminal state.

## Edge cases

Cancellation at PREPARING returns 409.

## Acceptance criteria

Verify the following outcome. Cancellation at PREPARING returns 409. Preserve unrelated accounts.

## Test cases

Run test_high_and_cancel, test_race_and_lifecycle in backend/tests/test_api.py.

## Implementation status

Implemented for Phase 1.
