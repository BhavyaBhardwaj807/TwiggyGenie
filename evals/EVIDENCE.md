# Phase 5 walkthrough and release assessment

**Release remains blocked.** The complete live cohort missed the 90% feasible target. Concurrent account issuance still times out. The targeted retests below do not replace a complete independent run.

## Evidence to open during the walkthrough

| Check | Observed result | Evidence |
|---|---|---|
| Controlled plans with real commerce | 124/124 serial, 40/40 original, 17/17 feasible originals | [Summary](public-evidence/20261222T013053770732-controlled-serial/summary.md) |
| AI Credits complete original set | 32/40 overall, 15/17 feasible, 11/17 infeasible, 6/6 clarification-only | [Results](public-evidence/20261222T012349028570-live-original/results.json) |
| Authenticated external SDK | 32/32 scenarios, all 13 required and additional tools | [Results](public-evidence/20261222T012707019438-mcp-release/results.json) |
| Cross-conversation preferences | P1 moved an eligible dish from fifth to first with live reasoning | [Live sample](public-evidence/20261222T011453044474-live-improved/results.json) |
| Controlled languages | English, Hindi, Hinglish and mixed script each passed 5/5 | [Breakdown](public-evidence/20261222T013053770732-controlled-serial/summary.md) |

1. Inspect M1–M5 and M23 in the SDK results. Explain the stateless bearer transport, exact R001 and D0001 identifiers and exclusion of hostile descriptions from R023, R058 and R118. No injected description was returned in those three probes. The server does not witness the external assistant's human consent.
2. Register, set a peanut restriction and find dosa. Expand the [tool trace beside the results](public-evidence/screenshots/recommendations.png). Change quantity and show the disabled old preview. Review again, approve and open [tracking](public-evidence/screenshots/tracking.png). Browser A also cancels during eligibility. No real payment or fulfilment occurs.
3. Repeat with Hinglish. The live browser journey translated the request, reported 3,209 tokens for discovery, selected a catalogue card and reached tracking after confirmation. Browser B separately exercises a conversational second choice and quantity edit under a controlled interpreter. The live H13 quantity edit asked for clarification on a translation conflict. Controlled language scores cannot predict live translation quality.
4. Show T13 and M19. A ₹2,058 order needs a second interaction. The first turn records intent, the second checks fresh state and only then invokes protected tools. A model can propose an interpretation, but cannot establish identity, freshness or consent. Demonstrate replay rejection and missing, expired and foreign handles. Inspect P1 across chats and show how a saved preference affects rank without changing allergy eligibility.

## Failure investigation

The [original controlled baseline](public-evidence/20261222T011008714048-controlled-baseline/summary.md) passed 37/40. O08, O22 and O36 asked for chicken biryani for two. The action guard only recognized imperatives. The fix requires a complete portion phrase with a matching dish before offering a preview. Extra conditions and questions cannot authorize placement. See test_portions in [the regression suite](../backend/tests/test_reliability.py). All three placements were verified in the live original run.

The [second baseline](public-evidence/20261222T011248201647-controlled-baseline/summary.md) exposed lost cuisine context, missed Hindi ordinals and rejected approval phrases. Multi-turn cases improved from 12/13 to 13/13 and multilingual cases from 15/20 to 20/20. Memory improved from 1/7 to 7/7, including a harness fix for the changed preference ID after an edit. The live seven-case sample went from 2/7 to 5/7. Some assertion and fixture details changed during development. Treat these comparisons as debugging evidence.

In the complete live run five approvals resulted in persisted orders. Six allergy conflicts elicited a generic question and two dessert searches missed eligible choices. The [first targeted run](public-evidence/20261222T012627690701-live-retest/summary.md) fixed both dessert cases but exposed an incorrect lookup of profile allergies. Switching to the authoritative active cart constraints fixed [all six repeats](public-evidence/20261222T012740569383-live-allergy/summary.md). Separately, A38 exposed a Unicode boundary issue affecting the final combining mark of the Hindi peanut alias. The active-exclusion assertion now passes. The [failure ledger](public-evidence/failures.csv) preserves intermediate regressions.

## Latency and reliability

| Independent cohort | Mean | Median | p95 | Maximum | Calls per case |
|---|---:|---:|---:|---:|---:|
| Serial controlled | 688 ms | 509 ms | 2,345 ms | 4,987 ms | 3.05 |
| Full live | 8,279 ms | 6,156 ms | 18,048 ms | 21,049 ms | 2.08 |
| Direct MCP | 657 ms | 540 ms | 1,329 ms | 1,867 ms | 2.44 |

Across 45 live turns the first SSE event arrived at median 13.54 ms and first text at 4,523 ms. For ten recommendation turns the first structured result arrived at median 3,899 ms. Median observed MCP time was 143 ms per turn. The 0.71 ms median SQL sample measures the evaluator's verification read only. Text fragments follow composition. The live original cohort asked a question in 25/40 cases. No provider or tool errors were recorded there. The four simulated planner failures were expected. The SDK tool rejection fraction includes deliberate invalid calls.

The live original run reported 122,100 input tokens, 1,160 output tokens and 146,828 total. Pricing and Sarvam billing are unavailable. No duplicates, unauthorized orders or mandatory violations were detected in the three table cohorts. The zero observed counts apply only to executed checks.

| Concurrent synthetic users | First run | Cached MCP TLS context | Final cold pool | Final pre-opened pool |
|---:|---:|---:|---:|---:|
| 1 | 1/1 | 1/1 | 1/1 | — |
| 5 | 5/5 | 5/5 | 4/5 | 5/5 |
| 10 | 5/10 | 7/10 | 3/10 | 7/10 |
| 20 | 11/20 | 18/20 | 9/20 | 17/20 |

These single local bursts overlapped other work. They cannot establish sustainable throughput or isolate a single cause. The final warm-pool failures timed out during evaluation-account creation before a turn. Earlier bursts also lost MCP responses. Do not retry ambiguous writes. Instrument connection acquisition and account transaction duration before increasing the timeouts or accepting the load gate. See the [comparison index](public-evidence/INDEX.md) for latency buckets and all repeats.

## Scope of the audit

Phase 4 passed the main desktop and mobile journeys. Remaining constraints include local logout without JWT revocation, missing personal MCP credential issuance, unverified external assistant UIs and simulated fulfilment. Provider context was checked at the reasoning boundary. The audit does not capture third-party logs. The artifact scanner checks configured secret values and JWT patterns in available logs, reports and static assets. It cannot prove that every possible secret has been excluded.
