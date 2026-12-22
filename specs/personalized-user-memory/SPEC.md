# Personalized user memory

## Feature overview

Genie uses account-owned preferences to rank dishes that pass current commerce checks. An explicit preference can come from a dedicated API or a full-message Remember command. Repeated deliveries can provide weaker signals.

## User stories

- I can save my usual cuisine, open another conversation and see compatible dishes first.
- I can request something different for one meal without losing my usual preferences.
- I can inspect, correct and forget inferred tastes independently of medical restrictions.

## Functional requirements

Before reasoning, load the authenticated profile, current MCP cart, previous workflow metadata, recent message facts, recent deliveries and saved tastes. Provide a bounded structured projection to the model. Never persist arbitrary free-text instructions as preferences. Do not use prior approvals as consent.

## Business rules

1. Apply profile and backend safety limits first.
2. Honor the current compatible request and retain active constraints. A higher spending cap still requires the existing cart reset flow.
3. Rank eligible results by explicit preferences and then inferred tastes. Preserve the default catalogue order on ties.
4. Learn only from the last 20 delivered orders. Require evidence from at least three separate orders per pattern. Quantities never create additional votes.
5. Dislikes affect ranking only. Kitchen ingredients are unavailable, so matching uses dish names and listed allergens.
6. A forgotten preference stays suppressed until deliberately saved again. Deleting a preference does not erase the underlying purchase history or independently learned tastes.

## API contracts

Use a bearer token with /api/me/preferences. GET lists personal records. POST accepts kind and value. PUT /{id} replaces a preference of the same kind and marks it explicit. Use the ID in the returned record for later operations. DELETE /{id} returns 204. Foreign or unknown IDs return 404. Unsupported values return 422.

| Kind | Example value | Interpretation |
| --- | --- | --- |
| cuisine | "Chinese" | Catalogue cuisine |
| dish | "D0001" | Exact dish ID |
| restaurant | "R001" | Exact restaurant ID |
| dislike | "onion" | Recognized ingredient label |
| spice | 2 | Preferred level from 0 through 5 |
| spend | [200, 450] | Inclusive whole-rupee range |
| meal | ["D0001", "D0005"] | Set of up to eight same-restaurant dish IDs |

## Data model

The preferences table records owner, kind, canonical value, uniqueness slot, source, confidence, creation and update timestamps, and suppression status. An edit converts the signal to explicit. Deletion removes the value and keeps a suppression slot. Spice and spending use one slot each.

## Edge cases

Unsupported Remember commands fail without writing a memory. New evaluation tokens create separate users. A returning registered account keeps its memory. Closed venues, incompatible dishes and out-of-city items cannot be recommended through a saved favorite. A missing match never relaxes allergies.

## Acceptance criteria

The model sees a bounded projection of up to six prior turns, three relevant orders and twelve preferences. It never receives a confirmation handle or address line from memory. One account cannot list, edit or delete another's records. Verify recommendations against catalogue entries after applying the requested filters. Validate that deletion survives the next inference pass.

## Test cases

Run `python -m pytest tests/test_memory.py -q` from backend. The tests capture context at the reasoning boundary and exercise authenticated HTTP and MCP paths. The existing agent suite covers approval isolation and replay.

## Implementation status

Implemented using PostgreSQL, Alembic revision e05_preferences, and the existing SQLite test adapter. No external vector store is required.

### Phase 4 browser acceptance

The Personalization page supports all seven categories, catalogue labels, source labels, edits and forgetting. A saved cuisine supplies a new-chat shortcut. Test by editing and deleting a cuisine and reloading.

### Phase 5 regression coverage

Complete, explicit English, Hindi and Hinglish expressions can save known cuisines and spice levels. Ingredient dislikes stay separate. Unique saved dish names can be forgotten. Ambiguous phrasing asks for clarification. Verify persistence across a fresh server process and isolation after edits.
