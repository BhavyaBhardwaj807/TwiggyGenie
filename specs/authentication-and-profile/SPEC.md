# authentication and profile

## Feature overview

Customer authentication and profile through the commerce API.

## User stories

As a customer I want to manage my delivery details and dietary limits.

## Functional requirements

Use the signed subject and isolate each synthetic account.

## Business rules

Restrict customer data to the authenticated account. Expired JWT returns 401.

## API contracts

POST /api/auth/register, /api/auth/login, /api/eval/token. GET and PUT /api/me. PUT /api/me/address. See /docs for request schemas.

## Data model

Users own one current address and cart.

## Edge cases

Expired JWT returns 401.

## Acceptance criteria

Verify the following outcome. Expired JWT returns 401. Preserve unrelated accounts.

## Test cases

Run test_auth, test_binding in backend/tests/test_api.py.

## Implementation status

Implemented for Phase 1.
