# MCP commerce integration

## Feature overview

External clients use stateless Streamable HTTP at /mcp on the REST origin. The official SDK serves initialize, notifications/initialized, tools/list and tools/call. Every request requires the same bearer header. No MCP session ID grants access.

## User stories

A customer can compare compatible dishes, edit a single-restaurant basket, review a delivery and track or cancel an owned order. An evaluator can issue independent accounts without registering a password.

## Functional requirements and API contracts

The live tools/list response publishes strict JSON input schemas, success output schemas and operation hints. All IDs are strings. Fields below are required unless marked optional. Monetary values are whole INR, ETA is minutes and timestamps are Unix seconds.

| Tool | Arguments | Result |
| --- | --- | --- |
| search_restaurants | Optional filters | restaurants array with id, name, city, cuisine, rating, is_open, eta and fastest matching_dish |
| get_menu | restaurant_id and optional filters | restaurant identity and availability, dishes array |
| add_to_cart | dish_id, quantity, optional budget and constraints | Cart |
| view_cart | none | Cart |
| update_cart_item | dish_id, quantity | Cart with absolute quantity |
| remove_from_cart | dish_id | Cart without that line |
| replace_cart_item | dish_id, replacement_id, quantity | Cart with replacement quantity merged if present |
| clear_cart | none | Empty Cart with profile defaults |
| preview_order | none | confirmation_id, expires, additional_required, summary |
| approve_order | confirmation_id | Rotated confirmation_id and summary |
| place_order | confirmation_id | order_id and status |
| track_order | order_id | order_id, status, timeline of status and at, estimated_delivery, can_cancel |
| cancel_order | order_id | order_id and status |

Filters include city, restaurant_name, dish_name, cuisine, diet, jain, allergens, spice_level, min_spice, max_spice, min_price, max_price, rating (minimum restaurant rating), min_dish_rating, max_eta, is_open, offset and limit (1–100, default 25). Use dish_name for substring queries. Spice spans 0–5. Dish fields are id, name, veg_type, jain_friendly, allergens, spice_level, price, rating, prep_minutes and eta. Search shows one qualifying dish per venue. Use get_menu for more.

Cart includes items (dish_id, name, price per unit, quantity), restaurant_id, subtotal, total, eta, constraints (diets, allergens, budget), version and checkout_eligible. Summary adds address (city, line, lat, lng). Quantity is an integer from 1 to 999. Optional input constraints accept diet and allergens. Tracking estimates use the simulator clock.

## Business rules and data model

Use the shared PostgreSQL account, address, cart, line, confirmation and order records. A filter can narrow the profile for discovery. To persist an extra restriction pass it in add_to_cart. Request diets intersect, allergen exclusions accumulate, and an explicit budget can only decrease until clear or purchase. The first explicit limit may replace the profile default. Every edit invalidates previews. A preview is evidence of review data generation only. Obtain explicit approval before placement and a separate second approval for totals above ₹2,000. Exchange the original secret with approve_order and place using the returned secret before the original deadline.

## Edge cases and errors

Authentication failures return HTTP 401. Denied browser origins receive 403. Tool failures set isError and return code and message in structuredContent and JSON text. Inspect isError before decoding success. Examples include INVALID_ARGUMENTS, DIET_VIOLATION, ALLERGEN_CONFLICT, RESTAURANT_CLOSED, BUDGET_INCREASE, BUDGET_EXCEEDED, CONFIRMATION_REQUIRED, INVALID_CONFIRMATION, CONFIRMATION_EXPIRED, CONFIRMATION_USED, ADDITIONAL_CONFIRMATION_REQUIRED, CART_CHANGED, PROFILE_CHANGED, ORDER_NOT_FOUND and CANNOT_CANCEL. Recheck state on an uncertain outcome. Do not blindly retry writes.

## Acceptance criteria and test cases

Run python -m pytest tests/test_mcp.py -q from backend. Initialize with an evaluation token, discover 13 tools, filter the catalogue, change quantities, swap, preview and place once under contention. Verify isolation, expired credentials, price and safety changes, second approval, replay rejection, tracking and cancellation. The [README](../../README.md) includes the full client workflow.

## Implementation status

Phase 2 implemented. External clients remain responsible for human approval. Public deployment and agent orchestration are separate work.

## Phase 3 consumer

Genie discovers schemas from the authenticated endpoint. Search and menu also accept dish_id. Updates and replacements now accept optional budget and constraints. The constraints object accepts max_eta in minutes. Extra exclusions and ETA limits persist through edits. The model cannot invoke approve_order or place_order. The workflow controller handles these after explicit approval.
