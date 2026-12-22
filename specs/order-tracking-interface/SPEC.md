# order tracking interface

## Feature overview

Track simulated orders after placement.

## User stories

I can check status and cancel while eligible.

## Functional requirements

Show order ID, restaurant, items, amount, recorded times and progress.

## Business rules

Use server lifecycle from placed through accepted, preparing, out for delivery and delivered. Cancellation is terminal.

## API contracts

GET /api/orders and /api/orders/{id}, POST /api/orders/{id}/cancel.

## Data model

Owned order records supply the current stage and timeline.

## Edge cases

Stop refreshing terminal orders. A cancellation can race preparation.

## Acceptance criteria

Only the owner sees their orders. Follow the success link to tracking.

## Test cases

Journey A and backend order isolation regression.

## Implementation status

Implemented in Phase 4.
