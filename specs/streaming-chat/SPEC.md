# streaming chat

## Feature overview

POST /api/chat/conversations/{id}/messages with JSON text and an optional message_id. Parse text/event-stream records until done.

## User stories

As a customer I want to see which tools ran and receive a grounded reply.

## Functional requirements

POST /api/chat/conversations/{id}/messages with JSON text and an optional message_id. Parse text/event-stream records until done.

## Business rules

Each event has type, conversation_id, correlation_id, timestamp and data. Tool events omit arguments, secrets and raw results. Text deltas contain only rendered output.

## API contracts

Use the authenticated conversation routes and event envelope in [README](../../README.md). Each turn belongs to the signed bearer subject.

## Data model

The conversations row holds a typed State, ordered Turn records and lease fields. A separate encrypted vault holds the pending handle. Commerce records remain authoritative.

## Edge cases

On disconnect, refresh conversation and cart before further action. A write already in flight may have committed. A disconnect never grants approval.

## Acceptance criteria

Exercise the normal flow and the edge cases above against the local MCP server. Verify that other users cannot affect the conversation and that no bearer or confirmation secrets appear in events.

## Test cases

Run test_order, test_limits, test_changes in backend/tests/test_agent.py.

## Implementation status

Implemented in Phase 3. Provider-dependent behavior has deterministic test coverage. Live model capabilities require configured keys.

### Phase 4 browser acceptance

The browser validates correlation, conversation and message IDs, decodes UTF-8 incrementally and deduplicates SSE IDs. Tool events arrive during work. Text fragments follow checkpoint persistence. Test split Hindi bytes, malformed data and missing done.
