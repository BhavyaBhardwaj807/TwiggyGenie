# cart management

## Feature overview

Customer cart management through the commerce API.

## User stories

As a customer I want to change quantities and swap dishes.

## Functional requirements

Commit one version increment per successful mutation and retain explicit budgets.

## Business rules

Restrict customer data to the authenticated account. A failed swap leaves quantities and version unchanged.

## API contracts

GET or DELETE /api/cart. POST /api/cart/items. PUT or DELETE /api/cart/items/{id}. POST /api/cart/items/{id}/replace. See /docs for request schemas.

## Data model

Cart items are unique per cart and dish.

## Edge cases

A failed swap leaves quantities and version unchanged.

## Acceptance criteria

Verify the following outcome. A failed swap leaves quantities and version unchanged. Preserve unrelated accounts.

## Test cases

Run test_cart in backend/tests/test_api.py.

## Implementation status

Implemented through Phase 2.

## MCP acceptance criteria

MCP edits use add_to_cart, update_cart_item, replace_cart_item, remove_from_cart and clear_cart. view_cart returns only the authenticated cart. Persist additional diets and allergens in carts.constraints. Explicit limits cannot increase. Removing the last line retains restrictions until clear or purchase. Check test_edits for cross-interface enforcement.
