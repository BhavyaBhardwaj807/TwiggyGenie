# Spoken Assistant Responses

## Feature overview

Play a short, grounded summary of a saved assistant turn.

## User stories

A diner can listen, pause, resume, replay, mute or stop, and keep typing during provider failures.

## Functional requirements

Request synthesis on manual playback or once per completed SSE reply after opt-in. Queue new automatic replies, stop playback on recording, and clear the bounded replay cache on conversation change. The speaker icon remembers opt-in per account in the current browser.

## Business rules

Automatic speech requires explicit opt-in. There is no unrestricted text proxy and no microphone loopback. Never speak input text, tool payloads, addresses, database IDs, tokens, checkout handles or internal reasoning. Audio is informational only.

## API contracts

POST /api/voice/synthesize takes conversation_id and message_id under the authenticated account and returns private no-store WAV audio. Foreign or missing messages return 404.

## Data model

Read the owner-scoped checkpoint. Select catalogue names and prices from up to two recommendations. Use fixed safe prompts for other turn types. No persistent audio cache.

## Edge cases

Uncommitted messages have no playback action. Handle missing messages, 429, malformed output, provider timeouts and autoplay restrictions without suppressing text.

## Acceptance criteria

Verify automatic playback after opt-in, manual fallback when blocked and no playback on history load. Verify pause, resume and stop, one concurrent clip and no order from playback.

## Test cases

Backend isolation and schema tests, live browser playback and failure fallback in the voice browser suite.

## Implementation status

Manual playback by default. An opt-in control reads new responses only. English and Hindi summaries cover code-mixed requests.
