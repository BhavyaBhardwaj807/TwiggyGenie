# Phase 5.1 release evidence

## Account creation

The [before](public-evidence/pressure-before-1797966568561419000.json) and [after](public-evidence/pressure-after-1797966903341288300.json) captures used one Uvicorn worker, the same local PostgreSQL server and an unchanged five-second HTTP timeout. See the [burst table](public-evidence/bursts-20261222T191749791670.md) for means, worst per-burst p95s, errors, checkout waits and held time. Each pool state at each concurrency level ran three times. No provider calls or other development tests ran in these measurement windows.

The original pool opened physical connections on demand, reaching ten overflow slots. At twenty users a cold checkout took up to 19,831.20 ms, of which physical connection creation took 19,831.09 ms. The longest individual account INSERT was 12.77 ms and the longest connection hold was 41.74 ms. The maximum observed request-to-dispatch interval was 167 ms and sampled event loop delay peaked at 101 ms. The evaluation endpoint creates a synthetic account without a password and did no Argon2 hashing. Login and password registration are unchanged. The data identifies slow parallel connection creation on this Windows server. It does not isolate an OS-level cause. No evidence supports a prolonged row lock. PostgreSQL lock wait events were not separately traced.

The original client timed out on 91 of 216 account requests. Some requests outlived the client. One baseline sample still had a checked-out connection at the drain deadline, so a timeout cannot establish whether an account was committed. The driver does not retry. Follow-up samples all ended with zero checked-out connections. The profiler includes simulator queries. Use checkout and held time as upper bounds for individual request attribution.

For the local Windows loopback PostgreSQL endpoint on port 55439 the default now reuses one connection, with overflow disabled. Independent requests queue for short transactions. No database lock, user boundary, approval check or TLS verification was removed. The follow-up maximum physical connect was 1,543 ms. Account transaction duration through the commit event peaked at 15 ms. Follow-up sampled host CPU peaked at 57.1%, RAM at 58% and process working set at 205 MiB. The baseline working set counter was invalid. Other PostgreSQL installations retain SQLAlchemy defaults unless explicitly configured.

| Users | Before cold | Before warm | After cold | After warm |
|---:|---:|---:|---:|---:|
| 1 | 3/3 | 3/3 | 3/3 | 3/3 |
| 5 | 9/15 | 15/15 | 15/15 | 15/15 |
| 10 | 9/30 | 23/30 | 30/30 | 30/30 |
| 20 | 24/60 | 39/60 | 60/60 | 60/60 |

After the change all 216 accounts completed authenticated discovery, cart addition and explicit checkout. The 864 measured phase operations exclude setup reads and review preparation. Each independent checkout verified the authenticated owner and one persisted order. Separate race tests exercise simultaneous claims on the same cart. These bursts provide no sustained capacity guarantee.

## Interpretation and safety

The original baseline had six inappropriate generic allergy questions and two empty dessert searches. The Phase 5 fixes to active-cart allergy context and category normalization remain. An earlier memory evaluation tried to delete an obsolete ID after a successful replacement. That was an evaluator issue. The fresh cohort preserves the source dataset. O04 and five context-free quantity changes (O11, O18, O25, O32, O39) require clarification. They are outside the 17 feasible and 17 infeasible actionable cases, and remain in the overall denominator.

Short complete quantity expressions bypass both translation and model interpretation. “Do kar do” and “Do plate kar do” set two portions, “Ek aur add karo” increments and “Bas ek hi chahiye” sets one only with a single cart line. “Dusra wala add karo” resolves against current recommendations. “Doosra wala hata do” targets the second current cart line. Missing referents and ambiguous multi-line changes prompt a question. “Dono add kar do” asks for clarification because a safe atomic pair addition is not available. Any changed cart still requires fresh approval. Unrecognized language continues through the adapters with conservative conflict checks.

No-match replies clear stale options, identify active limits and ask one question. The evaluation checks a structured reason and the absence of incompatible results or writes. It does not grade fluency. API timings separate context, MCP initialization and execution, provider work, checkpoint saving and the stream tail. Cart reads overlap context timing. Authenticated MCP sessions remain separate. Schema discovery and initialization still happen per tool. The optimization avoids unnecessary provider work on exact commands rather than caching user state or skipping eligibility checks.

## Accuracy and performance

| Cohort | Result | Source |
|---|---:|---|
| Complete live original request set | 39/40 | [Run](public-evidence/20261222T192018839856-live-phase51/summary.md) |
| Original feasible | 17/17 | [Checks](public-evidence/20261222T192018839856-live-phase51/results.json) |
| Original infeasible | 16/17 | Same run |
| Clarification only | 6/6 | Same run |
| External MCP | 32/32 | [SDK cases](public-evidence/20261222T191910253002-mcp-phase51/summary.md) |
| Controlled first pass | 133/134 | [First pass](public-evidence/20261222T191842069990-controlled-phase51/summary.md) |
| Controlled regression | 134/134 | [Rerun](public-evidence/20261222T192029794934-controlled-phase51regression/summary.md) |
| Separate language probe | 1/2 | [H13 and X3](public-evidence/20261222T192036191097-live-language51/summary.md) |

The complete live run used AI Credits google/gemini-3-flash-preview with a 40-call cap. It recorded 40 reasoning calls, five separately approved persisted orders and 45 total chat turns. All five executed checkouts met the approval checks. Detected mandatory violations were 0/40, with zero observed duplicates and unauthorized orders. The generic compliance field uses all scenarios. The more specific approval denominator here is five. The English originals used no translation. H13 now succeeded through checkout without translating the literal quantity edit. X3 used Sarvam (1.782 seconds) and triggered LANGUAGE_CONFLICT on the mixed budget and peanut exclusion. The evaluator correctly failed discovery. The audit did not store translation text and cannot isolate which signal changed. No safety rule was relaxed.

O06 requested Spice House 7, absent from this catalogue. R007 is Dosa Junction 7. The agent asked for a dish or cuisine after checking the cart and never searched. This safe but unhelpful clarification failed. No targeted repeats were substituted. The original 32/40 benchmark and all previous files remain available. Infeasible handling improved from 11/17 to 16/17. The evaluator now checks typed reasons instead of matching translated substrings, so both model variability and instrumentation changes limit causal conclusions.

Ten new held-out cases joined the prior two. First-pass controlled coverage was 11/12. X11 revealed that removing the trailing word food changed a valid catalogue cuisine. The parser now matches full names first. A distinct memory regression and a complete controlled rerun passed. The 12/12 rerun is regression evidence only. No live accuracy claim is inferred from controlled plans.

| Complete live original benchmark | Phase 5 | Phase 5.1 |
|---|---:|---:|
| Mean end-to-end | 8.28 s | 4.06 s |
| Median | 6.16 s | 2.94 s |
| p95 | 18.05 s | 8.76 s |
| Maximum | 21.05 s | 13.60 s |
| MCP calls per request | 2.08 | 2.05 |

Across 45 turns median first event was 13.33 ms and median first useful text was 2.40 s. Median first recommendation was 2.56 s across 12 recommendation turns. Mean context time was 67.8 ms including cart retrieval. Mean per-turn MCP initialization was 85.2 ms and SDK calls took 37.2 ms. Mean provider work was 3.40 s per turn including approval turns. Mean checkpoint time was 4.84 ms and the first-text-to-end interval averaged 2.86 ms. Independent database verification reads averaged 0.79 ms. These overlapping timings do not isolate response formatting alone. The live task benchmark used an isolated SQLite fixture and overlapped other regression checks. PostgreSQL burst runs were separate. Faster observed provider responses account for much of the change. No claim of stable production throughput follows.

AI Credits reported 122,100 input tokens, 1,213 output tokens and 141,588 total tokens. The original total is retained even though the parts differ. No verified cost is available. The separate language probe used 6,807 reported tokens.
