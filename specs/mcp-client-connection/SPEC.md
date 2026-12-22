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

External clients use /api/auth/login then the configured /mcp endpoint.

## Data model

No personal integration token store. Credentials stay in the external client.

## Edge cases

Expired tokens require login. Client compatibility varies.

## Acceptance criteria

The guide never embeds a credential or suggests an evaluation login.

## Test cases

Inspect /connect and verify the authenticated tool list with the backend MCP tests.

## Implementation status

Implemented in Phase 4.
