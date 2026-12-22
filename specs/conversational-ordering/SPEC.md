# conversational ordering

## Feature overview

POST messages with a dish, cuisine or constraints. Genie searches open venues in the current address city, uses the cart budget, resolves references and previews a successful nonempty edit.

## User stories

As a customer I want to find a meal within my limits and change the basket over several turns.

## Functional requirements

POST messages with a dish, cuisine or constraints. Genie searches open venues in the current address city, uses the cart budget, resolves references and previews a successful nonempty edit.

## Business rules

Use discovered MCP schemas. The model returns a validated Plan and never supplies the executable checkout call. Resolve quantities against a unique line or last referenced dish.

## API contracts

Use the authenticated conversation routes and event envelope in [README](../../README.md). Each turn belongs to the signed bearer subject.

## Data model

The conversations row holds a typed State, ordered Turn records and lease fields. A separate encrypted vault holds the pending handle. Commerce records remain authoritative.

## Edge cases

Ambiguous requests get one question. No match offers a different dish with the same exclusions. Unknown write results must be reconciled before another mutation.

## Acceptance criteria

Exercise the normal flow and the edge cases above against the local MCP server. Verify that other users cannot affect the conversation and that no bearer or confirmation secrets appear in events.

## Test cases

Run test_order, test_changes, test_jain, test_limits in backend/tests/test_agent.py.

## Implementation status

Implemented in Phase 3. Provider-dependent behavior has deterministic test coverage. Live model capabilities require configured keys.

### Phase 4 browser acceptance

Discovery returns structured recommendations with dish, restaurant and matching reasons. Card selection must reference a current option. Test adding a card, changing quantity and tracking the resulting order.

### Phase 5 regression coverage

A grounded dish phrase with an explicit portion count can request a preview. Reject extra conditions and ungrounded writes. Relative cuisine refinements retain the earlier cuisine. Category-only dessert requests use catalogue cuisine.
