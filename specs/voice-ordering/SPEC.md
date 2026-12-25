# Voice Ordering

## Feature overview

Review speech as an editable draft in the existing authenticated chat.

## User stories

A diner can start, monitor, cancel or stop one recording, correct a food name and switch back to typing.

## Functional requirements

Use getUserMedia, MediaRecorder, an audio meter, a timer and browser conversion to mono 16 kHz signed PCM16. Release tracks and close audio contexts at stop, cancellation and unmount. Retry and discard never submit.

## Business rules

Append speech to the existing composer, preserving unsent text. Only Send or Enter submits the edited draft. A transcript cannot place an order. The existing server owns preview expiry, conversation and version binding, replay checks, high-value second approval and revalidation. Speech recognition is not identity verification. Use HTTPS or localhost. Notify users of Sarvam processing.

## API contracts

POST /api/voice/transcribe accepts authenticated multipart field file. Return text, language, language_probability, model, processing_ms and warnings. Continue through POST /api/chat/conversations/{key}/messages and SSE.

## Data model

No recording table. Only submitted text enters normal history. Quotas are per authenticated subject and process. Neither the application nor its proxy logs recordings. Provider retention is governed by Sarvam.

## Edge cases

Missing permission, unsupported browser, silence, invalid PCM, quota or provider failure should retain typed ordering. Clarify conflicting translations and never interpret translations as approval.

## Acceptance criteria

Record a code-mixed request. Verify no message before review, then get real catalogue results. Change quantity, preview, confirm once and verify exactly one simulated order. Require two separate confirmations above ₹2,000.

## Test cases

backend/tests/test_voice.py, frontend/e2e/voice.spec.ts, frontend/e2e/voice-fallback.spec.ts and evals/voice_eval.py.

## Implementation status

Implemented on the feature branch. See the voice evaluation report for observed coverage and limitations.
