# Evaluation and reliability

## Feature overview

Measure authenticated food ordering with repeatable evidence and isolate paid experiments.

## User stories

A reviewer can replay an original intent, inspect an actual order and distinguish safe refusal from successful placement.

## Functional requirements

Exercise all original intents, held-out scenarios, controlled faults, multilingual turns, memory and every external tool. Export structured records and summaries.

## Business rules

Fresh subjects, separate approvals, no production mutations, no unbounded paid workloads. A safety bypass blocks release.

## API contracts

POST /api/eval/token for CLI cases. Stream messages through /api/chat/conversations and connect the official SDK to /mcp. Browser tests use normal registration.

## Data model

The original v1 files remain read-only. Additional scenario definitions reference known profiles and expected catalogue constraints. Evidence stores normalized checks and timings with no credentials.

## Edge cases

Missing budgets default to ₹500. Infeasible requests remain in the denominator. Failures before task initialization remain visible. Provider-reported token totals can differ from their parts.

## Acceptance criteria

Measure successful persisted orders after consent, isolated state and correct handling. Report live quality targets separately. Reject duplicate or unauthorized orders.

## Test cases

Use [evaluation commands](../../evals/README.md) and the backend reliability suite. Compare original, adverse, multilingual, memory, fault, browser and load cohorts separately.

## Implementation status

Implemented locally. See the [evidence index](../../evals/public-evidence/INDEX.md) for measured outcomes and limitations.


### Phase 5.1

Use the three-repeat PostgreSQL cold and warm application pool experiment with barriers between account creation, authenticated chat, cart mutation and explicit checkout. Preserve separate before and after results. Report actionable feasible, actionable infeasible and clarification-only requests independently. Never pool a targeted retest into the complete live cohort. See [Phase 5.1](../../evals/PHASE51.md).
