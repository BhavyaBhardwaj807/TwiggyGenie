# Phase 6.1 release verification

## Simulation investigation

The historical log records only three event names. Those exception objects and stacks are unrecoverable. The instrumented pre-fix repeat passed 134/134 without errors. A controlled two-connection reproduction on an isolated SQLite database with three due orders produced SQLAlchemy OperationalError caused by sqlite3 OperationalError, SQLITE_BUSY. See the [complete sanitized reproduction stack](public-evidence/simulation-repro.json). This demonstrates a runtime race independent of teardown. Attribution of all three earlier events to that race is plausible and unproven.

The old worker scanned active rows through an open cursor before reserving a write. SQLite ignores FOR UPDATE. A concurrent request holding BEGIN IMMEDIATE could leave the simulator unable to upgrade its read lock when advance issued UPDATE. The worker now reserves the writer before selecting through the same transaction helper as API requests. On PostgreSQL it retains SKIP LOCKED. No pool expansion, exception suppression or retry that could replay checkout was added. Worker shutdown joins inside lifespan cleanup. The regression test commits a cancellation while two ticks wait, verifies all five stages and terminal cancellation across reopened connections, and checks sanitized failure reporting.

## Voice outcomes

| Synthetic set | Tasks | Intent | Word edits | Required markers | Reported tokens |
|---|---:|---:|---:|---:|---:|
| Phase 6 original | 19/22 | 21/22 | 15/100 | 22/22 | 41,015 |
| Phase 6.1 original | 21/22 | 21/22 | 15/100 | 22/22 | 33,510 |
| Phase 6.1 held-out | 11/12 | 12/12 | 6/51 | 12/12 | 25,486 |

[Baseline](public-evidence/voice-synthetic.json) and [separate cohort results](public-evidence/voice61.json) retain timings and verdicts without audio, transcripts or checkout data. The original STT median rose from 3,140.5 to 3,719 ms. No general speedup is established. The original voice uses priya, the 12 held-out utterances use shubh. They cover different pronunciations, English and Indian language mixing, ordinals, refusal, quantity and negation. Two stock voices are a limited proxy for accent variation. No human speaker or real microphone was tested. Use the [manual checklist](MICROPHONE.md).

The English exclusion recovered via constrained discovery. A standalone Hindi restriction tightened the active allergen set without translation. The original past-tense ordinal prompted the user with the exact second catalogue name. The held-out recognizer returned “At the second moment, please.” The inferred order intent did not supply a valid write command. Both misses remain scored against the original requested action. All nine negation, six quantity and three budget marker checks passed. These overlapping lexical checks do not certify semantic safety.

## Group and context

Tests cover a shared Jain-compatible meal for four with a stricter account budget, gluten and participant exclusions, checkout, stale approval after a quantity change, invalid subgroup counts, unsupported restrictions and an infeasible budget. A separate three-person case combined peanut and soy exclusions with account gluten exclusion. Each guest gets one portion of the same dish. Independent participant carts and incompatible mandatory items are unsupported.

Controlled ranking tests used eligible catalogue results and injected signals matching lower-ranked items. Two weather cases moved ranks two and three to first. One meal-period case moved rank two to first. The explicit Chinese request skipped the weather lookup. Tests also checked local time boundaries, expired cache and provider failure. This measures the ranking mechanism only. It provides no evidence of real-world preference uplift or current weather.

## Security review

The API authenticates both endpoints, checks conversation ownership before synthesis and validates bounded mono PCM WAV input before provider submission. Multipart form cleanup closes temporary files. The app does not archive raw speech. The diagnostic generator stores synthetic audio only under ignored .bootstrap. Text is delivered independently of playback. Replay uses the mounted clip, avoiding a shared cross-user cache. HTTP 429 and provider timeouts return errors without retrying a checkout. Before deployment review provider retention, HTTPS and proxy limits, enforce distributed quotas and monitor connection contention. See [architecture](../ARCHITECTURE.md).

## Live latency

Medians and nearest-rank p95 in milliseconds. The first five rows cover positive stage times on the 34-clip live suite, excluding bypassed steps. Remaining rows come from three production-build Chrome runs of each journey with synthetic microphone streams. The 15-turn rows include only the standard flow. Stop-to-review covers both flows. Context includes some MCP work. These durations overlap and must not be summed. For small samples p95 is the maximum. Other suites ran concurrently.

| Stage | n | Median | p95 |
|---|---:|---:|---:|
| STT across synthetic clips | 34 | 3547.0 | 6313 |
| Translation | 6 | 3867.5 | 4813.0 |
| Context | 23 | 672.0 | 1359.0 |
| Reasoning | 17 | 4078.0 | 15813.0 |
| MCP execution summed per turn | 24 | 281.0 | 985.0 |
| Audio conversion | 15 | 14.6 | 150.4 |
| Upload | 15 | 106 | 117 |
| Browser path STT | 15 | 1437 | 6813 |
| First SSE event | 15 | 22 | 34 |
| First visible reply across all standard turns | 15 | 299 | 6843 |
| SSE completion | 15 | 290 | 6810 |
| Speech synthesis | 3 | 3172 | 3172 |
| First visible discovery reply | 3 | 6599 | 6843 |
| Play to playable | 3 | 3391 | 3425 |
| Stop to transcript review | 21 | 1863 | 4938 |

The browser clock for visible text and SSE starts at reviewed submission. Playback starts separately on demand. The discovery-only median is more representative of open-ended model work than the aggregate across cart actions. The remaining latency is dominated by external calls. English controls and complete literal restrictions avoid translation, while mixed requests with uncertain safety signals still require validation.

## Regression results

116 backend tests passed with one Starlette dependency deprecation warning. After a clarification event-label cleanup and a stricter discovery fallback, the targeted voice, party and reliability tests passed 28/28. The controlled run passed 134/134 including 38 adversarial and 12 held-out cases. MCP passed 32/32. Neither final evaluation log contained simulation_failed. The 12 standard browser journeys, 11 frontend unit tests and six live browser journeys passed. Three standard journeys used reviewed speech confirmation. Three high-value journeys used spoken refusal then two deliberate UI approvals. Each verified exactly one simulated order. No human microphone or payment was used.

Clean npm ci, lint, typecheck, production build, Ruff checks in both directories and isolated SQLite migration to f06_name passed. PostgreSQL multi-worker load, representative speakers and production retention controls still need verification.

## Repeat locally

Use the Windows environment and isolated fixtures in [the voice runbook](VOICE.md). The live commands consume provider credits. Run the following from the repository root with the virtual environment active, private dataset and keys configured, and a built frontend.

~~~powershell
python evals/voice_samples.py
python evals/voice_eval.py
Set-Location frontend
$env:VOICE_LIVE="1"
try {
  npm.cmd run test:e2e -- --repeat-each=3 --reporter=list *> ../.bootstrap/browser61.log
} finally {
  Remove-Item Env:VOICE_LIVE
  Set-Location ..
}
python evals/voice_latency.py .bootstrap/speech/summary.json .bootstrap/browser61.log
python evals/runner.py --mode mcp --workers 1 --strict --tag release61
python evals/runner.py --suite all,heldout --workers 1 --strict --tag release61
~~~
