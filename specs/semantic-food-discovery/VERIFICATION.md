# Discovery relevance verification

## Cause and reproduction

The old `Workflow.find` passed a model-produced dish substring to MCP.
`Workflow.explain_miss` removed that substring on failure and returned the
resulting broad search as recommendation cards. The response still described
the request as a missing dish. The frontend rendered the supplied records.

An isolated replay of the previous `find` and `explain_miss` methods with a
mocked plan reproduced the failure using the authenticated MCP and seeded
catalogue. The original user's model output and production trace were unavailable.

## Before

- Input: “mujhe kuch meetha khana h”
- Mock plan: discover, dish = Meetha, taste = sweet.
- Tools: view_cart, search_restaurants with dish_name=Meetha, then
  search_restaurants without dish_name.
- Cards: Mysore Masala Dosa and Rasmalai (Combo).
- Reply: “In limits mein yeh dish nahi mili. Yeh options fit hain: Mysore Masala Dosa, Rasmalai (Combo).”

## After

- Same input and mocked plan.
- Grounded plan: discover, taste = sweet, no dish substring.
- Tools: view_cart, search_restaurants with taste=sweet and existing safety limits.
- Cards: Rasmalai (Combo), Peanut Chikki (Special), Rasmalai (Large),
  Fruit Custard (Regular), Rasmalai (Large).
- Reply names and prices the first matching cards. The test account excludes
  gluten, so Gulab Jamun is correctly absent from this replay.

## Test scope

The 32 multilingual craving cases produced 160 cards. All 160 matched the
test's category or spice threshold and the test account's dietary, allergen
and budget restrictions. Additional pipeline tests cover named dishes, no
matches, a single match, turn changes and combined restrictions.

The replay uses mocked model extraction. It does not establish live provider
accuracy. Taste tags are reviewed name-based categories and may need expansion
as the catalogue grows.

The backend suite reported 172 passed with one dependency deprecation warning.
Frontend Vitest reported 11 passed. TypeScript, ESLint and the production build
passed. Playwright reported 18 individual tests passing; its Windows process
did not exit after the final test and was interrupted during shutdown.

## Live verification

The approved run used AI Credits with `google/gemini-3-flash-preview`,
Sarvam translation, authenticated MCP, a disposable SQLite database and ten
synthetic browser accounts. No cart or checkout tools were permitted. The
models endpoint returned HTTP 200 and listed the configured model.

The first attempt in the restricted sandbox could not resolve the provider
host and returned no plans. After separate approval, the network-enabled run
completed. It made 11 model calls, 5 Sarvam translations and 30 authenticated
MCP calls. No inference retries were enabled.

| Case | Observed plan and outcome |
| --- | --- |
| Hinglish sweet | Sweet category, five sweet cards |
| Hindi sweet | Sweet category, five sweet cards |
| English sweet | Sweet category, five sweet cards |
| Hinglish spicy | Minimum spice 4, five matching cards |
| Cold drink | **Failed**. Refreshing category returned rasmalai and fruit custard. The catalogue has no beverage records and the plan cannot distinguish drinks from refreshing food. |
| Gulab Jamun under 200 | Named dish and ₹200 limit, five matching cards |
| Sweet with dairy allergy | Sweet category and dairy exclusion, five cards with no listed dairy |
| Sweet then spicy | Sweet results followed by spice ≥4 results with no carried-over sweet filter |
| Unknown dish | Zero matches, no unrelated fallback cards |
| Sweet under 1 | Zero matches, budget retained and no cards |

Manual core-intent scoring was 10/11 turns (9/10 scenarios). Card relevance
was 40/45 (88.9%). All 45 cards satisfied the recorded budget, listed-allergen
and open-restaurant constraints. This does not verify cross-contact safety.
The drink case remains unresolved.

The original browser sampling captured matching cards on 9/11 turns, including
two empty-result turns. Two samples were taken before React rendered the cards.
An offline browser replay of the recorded live recommendations then verified
all 45 card names and prices across 11/11 turns. The replay used no inference.
Text named matching cards or used a generic options label. The drink response
remained semantically unsuitable despite internal text/card consistency.

The provider reported 41,262 total tokens. Separately reported input and output
counts summed to 37,415 and 322 respectively, which do not reconcile to the
reported total. No price rates or billed cost were available. Backend turn
latency ranged from 2,234 to 11,016 ms, with a median of 5,672 ms. Browser
elapsed time ranged from 2,534 to 11,402 ms, with a median of 5,982 ms.

See [live traces](LIVE_VERIFICATION.json) for model plans, grounded plans,
MCP arguments and results, constraints, replies and usage. See
[browser replay](BROWSER_REPLAY.json) for the offline rendering checks.

## Playwright shutdown

The Windows webServer teardown attempted `taskkill`, which failed in this
environment with a Windows credential error. A process-tree diagnostic
confirmed that failure. A cooperative test server shutdown then exposed
referenced 300,000 and 3,600,000 ms TanStack Query GC timers in the Next
server bundle after the HTTP server had closed.

SSR queries now use infinite GC time, matching TanStack's server-side default.
Browser cache durations remain unchanged. Playwright's global setup owns the
test servers and requests their graceful shutdown, then waits for their exit.
The complete 18-test suite exited normally with code 0. The backend fixture
and Next shutdown endpoints exist only in the test servers.

Final regression checks reported 173 backend tests and 12 frontend tests
passing. TypeScript, ESLint and the production build passed.

## Category constraint follow-up

The earlier live trace for “kuch thanda peena hai” shows the model emitted
`taste=refreshing` with no category. MCP received `taste=refreshing` and returned
Rasmalai and Fruit Custard. The workflow had no product-category filter, and
the reply and cards faithfully displayed those unsuitable records. See
`LIVE_VERIFICATION.json` for that historical trace.

The revised plan separates explicit category, inferred category, temperature,
meal type and taste. The authenticated catalogue service enforces explicit
category on every search, including diagnostics. An offer to switch to food
requires an affirmative before a food search. No dataset records were changed.
The catalogue has no verified beverages or serving temperatures.

The targeted live run used four AI Credits requests, two Sarvam translations
and nine read-only MCP calls. No checkout or order was triggered. See
`CATEGORY_LIVE_VERIFICATION.json` for the actual plans, tool arguments, results,
replies, usage and browser cards. The cases were evaluated as follows.

| Request | Model and MCP outcome | Browser |
| --- | --- | --- |
| kuch thanda peena hai | beverage, cold; zero matches; offered food | 0 cards |
| something sweet to drink | beverage, sweet; zero matches; offered food | 0 cards |
| kuch thanda khana hai | food, cold required; no verified temperature matches | 0 cards |
| something refreshing please | flexible category, refreshing; catalogue food matches | 5 cards |

All four model plans matched the intended category distinction. Both beverage
requests correctly returned no food cards. Browser card names and prices matched
the SSE recommendations on all four turns. The cold-food reply in the live
trace was generic. A subsequent deterministic change explains the missing
temperature verification explicitly and is covered by a regression test.
No further paid inference was run after that change.

Provider-reported totals were 17,997 tokens. Separate input and output counts
were 16,783 and 143, which do not sum to the reported total. No cost was
reported. Backend latencies were 5,343, 2,266, 5,141 and 2,688 ms, with a
median of 3,915 ms. This four-turn sample is not a comparative benchmark.

The 26 independently authored semantic scenarios passed in the controlled
evaluation and 31 targeted authenticated pipeline tests passed. The full
backend suite passed 204 tests, frontend Vitest passed 12, and Playwright
passed 18 and exited normally. TypeScript, ESLint and the production build
passed. The category evaluator scores category, taste, specific dish, safety,
budget, no-result and text/card consistency separately. Empty card dimensions
are inapplicable, while correct empty results pass no-result and constraints.

The live run used 9 MCP calls, including four cart reads and five searches.
The earlier 11-turn trace used 30 calls, including 11 cart reads and 19
searches. The extra searches mostly checked alternative availability. Possible
future improvements include omitting unused tool schemas from the reasoning
prompt and avoiding redundant alternative searches when no change is wanted.
The previous trace translated five turns and this run translated two. No broad
performance changes were made. Name-based classifications need review when the
catalogue changes. Serving temperatures and beverage coverage require reliable
supplier metadata before those requests can return verified matches.
