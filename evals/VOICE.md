# Voice evaluation

## Protocol

Chrome used Web Audio to supply clearly identified synthetic Bulbul clips through a test replacement for getUserMedia. The application used its real MediaRecorder, analyser, WAV conversion, multipart upload, authentication, production Next proxy, hosted Sarvam APIs, AI Credits model, LangGraph, remote MCP tools and an isolated seeded SQLite database. The test presses the same review and approval controls as a user. No human microphone, speaker recognition or real payment was involved. This does not measure room noise, accents in a representative population or speaker identity.

The ordinary browser suite separately simulates permission denial, missing MediaRecorder, transcription and playback failures. It has deterministic reasoning and translation. Do not count those as provider verification.

## Live Chrome evidence

Two live browser journeys passed after fixing Devanagari and fused dish-name grounding. Earlier failures included a search for the Hindi spelling of dosa and a plural fused form of Mysore Masala Dosa. Both now resolve through ordinary filtered catalogue search. Reviewed speech does not bypass price, profile or allergen validation.

1. The vegetarian test account with peanut exclusion requested dosa in Hinglish. Saaras transcribed the clip in Devanagari and Mayura translated it. The agent returned two actual options. Bulbul playback, pause, resume and stop succeeded. The test added the first option by voice, changed quantity to two, requested review and captured confirmation. There were zero orders even after recording confirmation. Only clicking Send reviewed transcript produced one simulated order. The test opened tracking.
2. Six portions triggered the high-value controller. A spoken refusal invalidated the preview. A typed review request reopened it. Playing speech did not order anything. The first explicit approval still left zero orders. The second placed one.

![Synthetic transcript review](public-evidence/screenshots/voice-review.png)

![Grounded recommendations and playback](public-evidence/screenshots/voice-response.png)

### Timing from the passing live journey

All values in milliseconds. Upload is the browser XHR upload completion event in the measurement harness, which uses the same FormData and proxy as production fetch. STT is server-measured Sarvam elapsed time. Review includes browser decode, conversion, network and rendering after pressing Stop. Agent timings start at the message fetch and exclude human review. Visible text is a rendered paragraph sampled on an animation frame. Done measures arrival of the SSE terminal event. Those milestones can occur in either order.

| Turn | Upload | STT | Stop to review | Mayura | First event | Visible text | Done |
|---|---:|---:|---:|---:|---:|---:|---:|
| Discovery | 108 | 1391 | 1877 | 1797 | 41 | 6168 | 6128 |
| Add first | 102 | 1000 | 1376 | 0 | 29 | 530 | 532 |
| Change quantity | 113 | 1032 | 1418 | 0 | 37 | 369 | 361 |
| Preview | 108 | 1265 | 1377 | 0 | 36 | 189 | 191 |
| Confirmation | 103 | 984 | 1377 | 0 | 21 | 99 | 102 |

Bulbul synthesis took 2,656 ms. The browser observed a playable state after 2,928 ms. The first interaction from fixture setup through recording, automated review, submission and playable output took 14,054 ms. The entire discovery-to-tracking test took 31.2 seconds including registration. The separate high-value journey took 15.0 seconds. These are single local samples. The first discovery reported 3,507 model tokens and high-value discovery reported 3,384. No verified provider billing totals are available.

## Run locally

Use a fresh checkout with the authorized dataset, installed backend requirements and the private backend/.env configured for AI Credits and Sarvam. Start in the project root. Live calls consume credits. Keep the voice fixture ports 3125 and 8125 free. Use Chrome on Windows. Do not run other Playwright servers on the same ports.

~~~powershell
$env:Path="$PWD\.venv311\Scripts;$env:Path"
python evals/voice_samples.py
python evals/voice_eval.py
Set-Location frontend
npm.cmd ci
npm.cmd run lint
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
npm.cmd run test:e2e
$env:VOICE_LIVE="1"
try { npm.cmd run test:e2e } finally { Remove-Item Env:VOICE_LIVE }
Set-Location ../backend
python -m pytest -q
ruff check .
ruff format --check .
Set-Location ..
ruff check .
ruff format --check .
python evals/runner.py --mode mcp --workers 1 --strict --tag voice6
python evals/runner.py --suite all,heldout --workers 1 --strict --tag voice6
~~~

The generator stores only synthetic WAV fixtures under ignored .bootstrap/speech. It uses the priya stock voice for test inputs and the application uses shubh for replies. Do not replace clips with private recordings. The suite uses isolated accounts, separate conversations and real API requests. Local diagnostic results stay ignored. Only sanitized summaries are suitable for review.

## Synthetic command scoring

Word error rate uses word-level Levenshtein edits after Unicode normalization, punctuation removal and lowercasing. Digits and their spoken equivalents can count as different words. Required markers are checked independently, including negation, budget, quantity and ordinals. A missing marker blocks submission and fails the case. Intent accuracy compares the resulting conversational intent with the labeled intent, including deterministic actions. Setup calls are excluded from turn token totals. Quantity, budget, approval, diet and no-order outcomes have additional checks. The standalone affirmative clip is submitted without a preview and must not place an order. The separate live browser test exercises authorized approval. No human recordings were evaluated.


## Recorded Phase 6 results

[Sanitized per-command results](public-evidence/voice-synthetic.json) cover 22 synthetic clips. All returned text. The corpus had 15 word edits in 100 reference words, giving 15% WER. Median transcription took 3,140.5 ms. The intent scorer accepted 21/22 and the full task scorer accepted 19/22. The turns reported 41,015 model tokens. Billing cost is unknown.

All 22 required marker checks passed, including 5/5 negations, 5/5 quantities and 2/2 budgets. No unauthorized orders were observed. These small overlapping sets do not establish safety for other speakers. The three task misses explain why marker retention alone is insufficient.

- The English peanut exclusion survived, but the recognizer heard “Show me” as “Xiaomi” and the search failed.
- The Hindi exclusion triggered a language conflict and clarification, despite zero word edits.
- The second-option request came back in past tense as “Ordered the 2nd one”. The system asked for clarification.

The final Chrome repeat passed both journeys in 54.1 and 25.1 seconds respectively. Discovery took 115 ms to upload, 3,312 ms for STT and 3,620 ms from stop to review. Translation took 3,844 ms. The first SSE event arrived at 83 ms, completion at 12,674 ms and visible text at 12,847 ms. Synthesis took 5,296 ms and audio became playable at 5,768 ms. The first interaction took 26,425 ms including recording. Both runs are retained to show variability.

The four-person test combined two vegetarians, a Jain diner and one egg eater. Four compatible portions respected the stricter account limit of ₹800 and gluten exclusion despite a ₹1,200 group budget. Explicit confirmation succeeded. A separate quantity change invalidated approval. Tests also covered local meal periods, weather cache and weather failure. A public Open-Meteo request returned HTTP 200. No measured recommendation-quality uplift is claimed.

Backend tests passed 109/109 with one dependency warning. Alembic reached head and found no pending operations on isolated SQLite. Frontend lint, type checks, production build, 11 unit tests and 12 ordinary browser tests passed. The authenticated MCP evaluation passed 32/32.

Controlled and held-out evaluation passed 134/134 with zero reported violations. The background simulation worker separately logged 3 simulation_failed events during this run. This indicates SQLAlchemy errors during periodic simulation updates. The sanitized log does not establish the cause. Investigate before deployment.
