# live cart

## Feature overview

Keep one server-owned bag visible while ordering.

## User stories

I can compare prices, change quantities and check the total before approval.

## Functional requirements

Support card additions, quantity changes, replacement, removal, clearing and review.

## Business rules

Keep one restaurant per bag. On an individual order, a conflicting recommendation can start a separate bag with explicit consent. Preserve up to nine inactive bags on the account. Version-check switches and removals, revalidate restored items, invalidate old previews and check out only the active bag. Recheck budget, diet, availability and allergies on the server.

## API contracts

GET and DELETE /api/cart, PUT and DELETE /api/cart/items/{key}, POST /api/cart/items/{key}/replace. Card clicks use chat.

## Data model

Track version, constraints, address, lines and total in the account query cache.

## Edge cases

Invalidate approvals after changes. Reconcile failed writes before another action.

## Acceptance criteria

Changed quantities update the bag and disable old reviews.

## Test cases

Journey A changes quantity. Journey D exercises invalid items and expiry.

## Implementation status

Implemented in Phase 4.
