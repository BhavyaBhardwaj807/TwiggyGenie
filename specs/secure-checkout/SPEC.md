# secure checkout

## Feature overview

Customer secure checkout through the commerce API.

## User stories

As a customer I want to review an exact total before ordering.

## Functional requirements

Validate ownership, version, profile, summary and expiry under lock.

## Business rules

Restrict customer data to the authenticated account. Two concurrent placements yield one success.

## API contracts

POST /api/orders/preview then /api/orders/approve above INR 2000 then /api/orders. See /docs for request schemas.

## Data model

One confirmation can create one order with snapshot items.

## Edge cases

Two concurrent placements yield one success.

## Acceptance criteria

Verify the following outcome. Two concurrent placements yield one success. Preserve unrelated accounts.

## Test cases

Run test_binding, test_high_and_cancel, test_race_and_lifecycle in backend/tests/test_api.py.

## Implementation status

Implemented through Phase 2.

## MCP acceptance criteria

Call preview_order, present the exact summary and obtain explicit approval. Above INR 2000 obtain separate second approval and exchange the original secret with approve_order. Call place_order with the current secret. A preview cannot prove human consent. Test replay, concurrent consumption and catalogue changes in tests/test_mcp.py.

## Phase 3 conversation approval

Persist the encrypted handle separately from the visible summary. Require an exact standalone user approval after the latest preview and a second independent approval for high-value purchases. Invalidate prior authorization on changes. Never retry ambiguous placement automatically. See [human approval](../human-in-the-loop-checkout/SPEC.md).
