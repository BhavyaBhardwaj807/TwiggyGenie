# human in the loop checkout

## Feature overview

Read order_preview and approval_required. Send an explicit standalone approval as a new message. Above INR 2000 wait for the additional warning and a second approval.

## User stories

As a customer I want to inspect the exact total and approve only the displayed order.

## Functional requirements

Read order_preview and approval_required. Send an explicit standalone approval as a new message. Above INR 2000 wait for the additional warning and a second approval.

## Business rules

Only the controller can exchange or consume a confirmation. Verify ownership, version, address, safety, amount and expiry through MCP. The high-value exchange does not extend the deadline.

## API contracts

Use the authenticated conversation routes and event envelope in [README](../../README.md). Each turn belongs to the signed bearer subject.

## Data model

The conversations row holds a typed State, ordered Turn records and lease fields. A separate encrypted vault holds the pending handle. Commerce records remain authoritative.

## Edge cases

Expired previews require fresh review. Conditional or quoted approvals cannot place an order. Reuse a stable message_id for network retries.

## Acceptance criteria

Exercise the normal flow and the edge cases above against the local MCP server. Verify that other users cannot affect the conversation and that no bearer or confirmation secrets appear in events.

## Test cases

Run test_high, test_expired, test_race, test_adversarial in backend/tests/test_agent.py.

## Implementation status

Implemented in Phase 3. Provider-dependent behavior has deterministic test coverage. Live model capabilities require configured keys.

### Phase 4 browser acceptance

The browser submits the last displayed turn as expected_turn with a fresh message ID. The server rejects stale turns before vault access. Exercise two tabs at the first high-value approval and require a separate second action.

### Phase 5 regression coverage

Only complete explicit approval phrases are accepted, including Yes, confirm and Haan, order confirm kar do. Tests cover early disconnect after commit, restart while awaiting approval, stale high-value replay and authoritative order counts.
