# genie workspace

## Feature overview

Use one conversation to find food and review an order.

## User stories

I can switch chats and inspect what Genie did.

## Functional requirements

Show saved titles, composer, structured food options, tool trace and cart. Use drawers on narrow screens.

## Business rules

Show actual tool results and catalogue data. Render untrusted text literally.

## API contracts

POST and GET /api/chat/conversations, GET /{id} and POST /{id}/messages under that prefix.

## Data model

Turn recommendations contain dish, restaurant and reasons. The current checkpoint controls review actions.

## Edge cases

Abort reading on navigation. Reopen the conversation to reconcile interrupted writes.

## Acceptance criteria

Reload restores messages. An older recommendation cannot add a dish after options change.

## Test cases

Browser journeys A, B and E exercise ordering and Unicode history.

## Implementation status

Implemented in Phase 4.
