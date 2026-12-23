# Chat performance and preference recovery

## Browser measurement

A synthetic account completed onboarding followed by five “Find dosa” messages in one conversation, with 600 ms between settled turns. Chrome ran against the Next.js proxy, real HTTP, LangGraph, authenticated MCP and a disposable seeded SQLite database. The browser fixture supplied deterministic planning and translation. No AI Credits or Sarvam latency is represented.

The baseline used the Phase 5.1 application before the edits with the measurement harness added. Development used Next dev with webpack. Production used a local optimized Next build and Next start. Each mode had its own fixture. These short samples include first-turn work. Compilation, machine load and cache warmth vary, so small differences do not establish a sustained speedup.

| Mode | Run | Four main GETs combined | Thread GETs | First event | Median visible text | Complete SSE |
|---|---|---:|---:|---:|---:|---:|
| prod | before | 40 | 9 | 38 ms | 211 ms | 205 ms |
| prod | intermediate | 0 | 0 | 29 ms | 213 ms | 206 ms |
| prod | final | 0 | 0 | 27 ms | 208 ms | 200 ms |
| dev | before | 40 | 9 | 39 ms | 261 ms | 239 ms |
| dev | intermediate | 0 | 0 | 39 ms | 298 ms | 265 ms |
| dev | final | 0 | 0 | 35 ms | 252 ms | 227 ms |

Each of /api/me, /api/catalogue, /api/cart and /api/chat/conversations accounted for ten GETs before and zero on both subsequent passes. The first thread previously needed one additional detail read and the other four turns needed two each. Conversation creation and all five message POSTs remain. Onboarding still loads authenticated data. Initial list and catalogue reads went from two each to one each. Profile and cart each needed two reads around the profile update. Preferences are excluded from these totals because their first mount can straddle the onboarding boundary.

The table reports the median across five messages. Median time to first visible text fell from 211 to 208 ms in production and 261 to 252 ms in development. For **message one alone**, visible text took longer in the final run, rising from 284 to 306 ms in production and 302 to 370 ms in development. The clearest improvement was fewer requests.

The **intermediate** run preceded the final stream payload validation and overlapped other verification work. Its development timings regressed. The **final** run repeated the measurements with validation in place. Times above are medians from the browser's message fetch call, excluding conversation creation. The first event is the first complete SSE frame. Visible text is the first animation frame observing a rendered nonempty reply paragraph with layout, excluding progress labels. This approximates visibility and does not measure physical screen paint. Complete SSE is receipt of the terminal done event. A browser may render the first reply after done because the server sends text after checkpointing.

| Mode | Run | First event samples, ms | Visible text samples, ms | Done samples, ms |
|---|---|---|---|---|
| prod | before | 38, 39, 36, 28, 44 | 284, 210, 216, 206, 211 | 278, 205, 208, 203, 205 |
| prod | intermediate | 28, 25, 30, 29, 30 | 268, 247, 213, 211, 205 | 245, 237, 206, 205, 199 |
| prod | final | 26, 30, 25, 32, 27 | 306, 208, 207, 226, 204 | 279, 200, 200, 217, 197 |
| dev | before | 37, 47, 39, 30, 46 | 302, 253, 261, 241, 273 | 284, 231, 240, 217, 239 |
| dev | intermediate | 39, 48, 32, 51, 39 | 403, 298, 249, 328, 286 | 315, 265, 225, 288, 248 |
| dev | final | 35, 42, 26, 62, 33 | 370, 252, 224, 266, 244 | 286, 227, 200, 240, 217 |

## Request and cache audit

The original shell used a 20-second stale window and always refreshed on focus. Chat completion globally invalidated all queries and posted a broadcast picked up by another channel in the same document. Both refreshes competed with the new thread mount. Cart mutations also invalidated the data they had just returned.

Queries remain scoped by authenticated subject and path. The private layout remounts the shell on subject changes and account notifications clear the cache. Ordinary queries are stale after 20 seconds, profile after one minute and catalogue after 30 minutes. Inactive queries expire after five minutes, catalogue after one hour. Mount and focus refetch stale queries only, with catalogue focus refresh disabled. Active order polling is unchanged.

Cart events update versioned snapshots. Only committed done events update history, preview state and the sidebar. An interrupted stream, invalid snapshot or mismatched predecessor triggers scoped reconciliation. Other tabs receive resource identifiers for the same account. Incoming data cannot approve an order. Prices, availability, profile constraints and confirmation are still enforced by the backend.

## PostgreSQL contention

The Windows loopback pool stayed at capacity one, with pre-ping and overflow restrictions unchanged. An isolated, seeded test schema used the same backend for both request patterns. After a warmup, a local HTTP client sent five controlled authenticated discovery turns per run. The old pattern replayed two batches of parallel profile, cart, catalogue and conversation-list GETs per message plus nine thread reads. The new pattern omitted those 49 reads. SQLAlchemy pool connect duration includes pre-ping. Checkout-to-checkin time includes all activity on this test engine, including the simulator.

| Replay order | Checkouts | Checkout p95 | Checkout max | Aggregate held time | Five-turn elapsed |
|---|---:|---:|---:|---:|---:|
| Before | 140 | 82.76 ms | 97.62 ms | 1119.69 ms | 2125.33 ms |
| After | 72 | 1.29 ms | 8.55 ms | 269.26 ms | 1330.57 ms |
| After | 71 | 1.02 ms | 1.35 ms | 269.94 ms | 1438.94 ms |
| Before | 140 | 92.97 ms | 100.98 ms | 1095.09 ms | 1993.15 ms |

This isolates read fan-out under a warm pool. It does not measure cold PostgreSQL startup, production capacity or live provider performance. Chat authentication, claim and save each release their transaction before streaming or waiting for external work. The measured queue improvement did not require relaxing the [Phase 5.1 safeguards](PHASE51.md).

## Conversation regression coverage

Saved tastes rank eligible dishes. A fresh topic drops stale spice bounds. Refinements can carry them forward, and explicit new values replace them. A filter-only reset browses again without repeating a write. When possible the workflow checks one search dimension at a time through MCP to identify a blocking filter. Suggested dish names come from matching catalogue rows with the same safety, price and delivery constraints. When no single cause is verified the response lists the limits and requests clarification.

The controlled run passed 134/134 including 38 adversarial cases and 12 held-out cases, with zero recorded violations, unauthorized placements or duplicates. The external MCP suite passed 32/32. Controlled plans do not establish live model accuracy.

## Live release smoke

One eight-turn conversation ran against AI Credits with google/gemini-3-flash-preview and Sarvam, authenticated MCP and an isolated seeded SQLite fixture. Sarvam translated the opening Hinglish request for Chinese food. The follow-up switched to spicy South Indian food, then “Any spice level is fine” cleared both spice bounds and retained South Indian cuisine. A spice-level-zero request for Mysore Masala Dosa produced no options and a spice clarification. Removing the restriction returned two matching dishes.

Adding a result produced a preview. Changing quantity from one to two produced a revised preview. The test checked that there were no orders after each of the first seven turns. Only the explicit “Confirm order” turn placed one simulated order. Five reasoning requests reported 17,927 total tokens. This single live smoke is separate from the deterministic latency measurements.

## Reproduction

Use the [authorized dataset and setup instructions](../README.md) and a free development server directory. Run in frontend with the fixture's Python environment available.

~~~powershell
npm.cmd run build
try {
  foreach ($mode in "prod","dev") {
    $env:CHAT_BENCH=$mode
    npm.cmd run test:e2e -- --reporter=list
  }
} finally { Remove-Item Env:CHAT_BENCH }
~~~

The harness prints aggregate GET counts and millisecond samples without user text, headers or checkout secrets. For a baseline comparison, use the same performance spec and Playwright configuration in a separate Phase 5.1 checkout. Run the [controlled and MCP suites](README.md) separately.
