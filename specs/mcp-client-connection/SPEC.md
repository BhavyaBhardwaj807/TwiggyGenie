# mcp client connection

## Feature overview

Explain external assistant access.

## User stories

I can configure a local MCP client without exporting a browser session.

## Functional requirements

Show environment endpoint, tools, Inspector steps and a Cursor example.

## Business rules

Use Streamable HTTP with bearer authentication and explicit human approval.

## API contracts

The signed-in Connect AI page calls `POST /api/me/mcp-token` through the same-origin proxy. The backend issues a 15-minute bearer credential scoped to `/mcp` and returns it with a no-store response. Issuance uses the authenticated session and does not pass through the IP-based login limiter. Clients use Streamable HTTP with the bearer credential.

## Data model

No personal integration token store. Credentials stay in the external client.

## Edge cases

Expired tokens can be replaced from Connect AI while the browser session is valid. Inspector uses its server-side proxy connection.

## Acceptance criteria

The guide never embeds a credential or suggests an evaluation login.

## Test cases

Inspect /connect and verify the authenticated tool list with the backend MCP tests.

## Implementation status

Implemented in Phase 4.
