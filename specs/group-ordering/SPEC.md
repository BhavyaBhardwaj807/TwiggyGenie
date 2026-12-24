# Group Ordering

## Feature overview

Plan one shared meal for a small party in a single restaurant.

## User stories

A vegetarian host can include Jain and eggetarian guests and keep a single checkout budget.

## Functional requirements

Parse a bounded English group statement with two to twelve guests, counted subgroups, diet, optional named allergen or preference per subgroup and shared budget. Present compatible unit prices, portions and totals.

## Business rules

Use the intersection of diet rules and the union of exclusions. One portion per person. Preserve owner constraints and stricter budgets. No split payment, independent baskets or mixed restaurants. A preference only changes ranking.

## API contracts

Use the authenticated chat and message stream. A group request only searches. Add selects the displayed portion count through MCP. Preview and approval use the existing controller.

## Data model

The conversation checkpoint holds subgroup counts, preferences, allergens, portions and budget. No new schema or separate group identity.

## Edge cases

Reject unknown subgroup language, mismatched counts and existing bags. Request clarification if no common meal fits. Recheck compatibility and portions at preview.

## Acceptance criteria

Two vegetarians, one Jain and one person who eats eggs under ₹1200 see a common eligible dish. A lower account limit prevails. No order until approval.

## Test cases

backend/tests/test_party.py verifies the three subgroups, account restrictions, cart quantities, rejected changes and checkout.

## Implementation status

Implemented for shared portions. Independent dish assignments and unconstrained natural language are outside this version.
