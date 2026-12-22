# conversation history

## Feature overview

POST and GET /api/chat/conversations. GET /api/chat/conversations/{id} returns an owned checkpoint with history, references and pending summary.

## User stories

As a customer I want to resume a conversation without another account seeing it.

## Functional requirements

POST and GET /api/chat/conversations. GET /api/chat/conversations/{id} returns an owned checkpoint with history, references and pending summary.

## Business rules

Acquire a timed database lease per message. Reject duplicate message_id values and competing writers with HTTP 409. Keep credentials outside history.

## API contracts

Use the authenticated conversation routes and event envelope in [README](../../README.md). Each turn belongs to the signed bearer subject.

## Data model

The conversations row holds a typed State, ordered Turn records and lease fields. A separate encrypted vault holds the pending handle. Commerce records remain authoritative.

## Edge cases

Unknown or foreign conversation IDs return 404. A crash during processing invalidates pending authorization and the lease expires after the configured deadline plus 30 seconds.

## Acceptance criteria

Exercise the normal flow and the edge cases above against the local MCP server. Verify that other users cannot affect the conversation and that no bearer or confirmation secrets appear in events.

## Test cases

Run test_order, test_race in backend/tests/test_agent.py.

## Implementation status

Implemented in Phase 3. Provider-dependent behavior has deterministic test coverage. Live model capabilities require configured keys.
