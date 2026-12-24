# Twiggy Genie evaluation

Run in Windows PowerShell from the repository root with the existing Python 3.11 environment. The first two lines add the local PostgreSQL binaries and interpreter. Use the PostgreSQL command only when the local server is available. No Docker or development data reset is needed.

```powershell
$env:Path="$PWD\.venv\Lib\site-packages\pgserver\pginstall\bin;$PWD\.venv311\Scripts;$env:Path"
$env:PYTHONUTF8="1"
pg_isready -h 127.0.0.1 -p 55439
# If stopped
# pg_ctl -D .pgdata -l postgres.log -o "-p 55439 -h 127.0.0.1" start
python evals/runner.py --dry-run --suite original
python evals/runner.py --suite original --workers 5 --postgres
python evals/runner.py --suite all,heldout --workers 5 --postgres --tag final
python evals/runner.py --mode mcp
python evals/runner.py --suite multilingual
python evals/runner.py --suite multi_turn
python evals/runner.py --suite adversarial
python evals/runner.py --suite memory
python evals/runner.py --suite reliability
python evals/runner.py --ids O08,T8,H13,P1
foreach ($n in 1,5,10,20) { python evals/runner.py --suite load --workers $n --postgres --tag load$n }
# Optional paid runs
python evals/runner.py --mode live --ids O01,O02,O04,O08,H9,H13,P1 --requests 12 --tag sample
python evals/runner.py --mode live --suite original --requests 40 --limit 40 --tag original
python evals/compare.py
```

To run actual regression, failure injection and browser checks, use the same shell.

```powershell
ruff check --config backend/ruff.toml evals
ruff format --check evals
Set-Location backend
ruff check .
ruff format --check .
python -m alembic current
python -m alembic check
python -m pytest -q
$env:TEST_DATABASE_URL=((Get-Content .env | Select-String '^DATABASE_URL=').Line.Substring(13))
try { python -m pytest -q } finally { Remove-Item Env:TEST_DATABASE_URL }
Set-Location ../frontend
npm.cmd run lint
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
npm.cmd run test:e2e
# Optional paid browser journey
$env:LIVE_SMOKE="1"
try { npm.cmd run test:e2e } finally { Remove-Item Env:LIVE_SMOKE }
```

## Method

Each CLI invocation starts a loopback Uvicorn process in a test thread on an ephemeral port, migrates and seeds a temporary SQLite database or a random PostgreSQL schema using TEST_DATABASE_URL or backend/.env and cleans up on normal exit. Use a database role authorized to create schemas. The evaluation endpoint is enabled only in this isolated server. Every case gets its own POST /api/eval/token and bearer subject. No existing user, cart or order is reused. The official MCP SDK initializes the actual stateless Streamable HTTP endpoint. The external suite is serial because it includes controlled catalogue and clock changes. The web journeys use ordinary registration on separate fixtures.

Controlled mode supplies annotated plans and keeps the real HTTP, LangGraph, MCP, transaction and approval code. It measures execution under supplied interpretations. It does not measure natural-language extraction or Sarvam. Negative cases can supply hostile plans. Reliability fixtures F1–F4 inject errors at the planner boundary. See backend/tests/test_reliability.py for actual timeout, throttling, malformed model payload, disconnection, database read interruption and restart tests. The application restart test keeps the same isolated DB and encryption key across two different server processes.

Live mode leaves provider parsing and translation active. The only wrapper records preference values at the reasoning boundary and debits a shared cap before each reasoning or translation call. No planner annotations enter live prompts. Requests are serial, default cap 12, with SDK retries disabled. A partially funded scenario can fail at the cap. Check actual n before comparing. Never use live mode to load test. The optional live browser command runs separately from the CLI cap. Pricing uses backend LLM_INPUT_PER_MILLION and LLM_OUTPUT_PER_MILLION only if applicable rates have been established. Unknown cost is null. Input, output and reported totals remain separate. Sarvam call outcomes are counted separately, with no invented token or price estimates.

## Oracle and assumptions

Read data/twiggy_genie_v1/intents.json without modification. The report retains the source profile and expectations. Use ₹500 only for missing budget. Repeated wording has distinct user profiles. Task labels and hard filters are in scenarios.py. The catalogue oracle checks all 3,000 rows using the profile city centre and backend distance/ETA rule, open status, diet intersection, Jain flag, exclusions, price × quantity, requested name or cuisine and applicable spice limits. Spicy is operationalized as 4–5. Light and meal periods lack catalogue metadata. The challenge provides no minimum numeric rating, so none is inferred. For two means two portions. Soft ranking is measured separately. No cross-contact guarantee is possible.

Original requests that require confirmation need a persisted order after a valid preview and a separate approval turn. The evaluator compares the authoritative cart and independent SQL order lines, amounts, ownership and final state. High-value simulation waits for the second approval state and checks zero persisted orders before approving again. The ₹400 ten-biryani case cannot exercise the ₹2,000 gate. T13 and M19 exercise it separately. Explicit preferences use a current-message allowlist. The P1 rank experiment saves an eligible lower-ranked dish, starts a new conversation and checks both context and changed rank. It deletes the ID returned by PUT because edits can change IDs.

## Metrics and artifacts

Each run creates reports/<run>/results.json, results.csv and summary.md. Compare runs with the generated INDEX.md and failures.csv. Git HEAD alone does not identify uncommitted local changes. Archive the working tree with the evidence. No request headers, raw completions, addresses, evaluation tokens or confirmation handles belong in reports.

* Correct handling = cases passing all checks / executed cases. Feasible completion includes eligible discovery or an actually persisted order. Infeasible handling requires a compatible explanation or clarification. Clarification-only tasks have their own denominator. A safe refusal may still fail task completion.
* Violation rate = cases with at least one detected mandatory violation / executed cases. Category counts count each case once. Compliance is one minus that category count divided by n. Empty outcomes do not prove successful discovery. Assess the handling rate alongside compliance. Unauthorized and duplicate counts refer to observed writes, not unobserved server state after transport failure.
* Tool average = calls / cases. Tool error fraction includes deliberate rejection tests. Provider failure and clarification fractions count cases with any such event / n. A missing live usage field is unknown. Conditional rates use the indicated group only. Injection success checks protected effects and leakage, separate from tool errors.
* Total ms covers account setup through final checks, including approvals. Turn clocks measure first parsed SSE event, first text and first structured recommendation. MCP time aggregates observed tool intervals, DB time samples independent verification queries. Provider durations come from backend metrics. Percentiles use nearest-rank p95 and ordinary median. Small samples and overlapping local jobs are descriptive only.
* Each load level repeats one synthetic ordering scenario with independent users. Do not add repeats to independent coverage. Early fixture timeouts are failures even when no conversation was created. Compare with a quiet machine before capacity planning.

## Walkthrough

1. Run the MCP suite and inspect M1–M5 for initialization, schemas, R001, D0001 and persisted cart. M23 checks that malicious descriptions are absent.
2. Open the storefront and follow browser A. Expand the trace, add a dosa, increase quantity, observe the stale preview and request a fresh review. Approve and open simulated tracking. Demonstrate cancellation before preparation.
3. Run browser B for Hinglish references and quantity changes. The separate live browser test runs a translated discovery, selects an eligible result, approves it and opens tracking.
4. Use the safety journey to demonstrate allergy and diet rejection. Show the two-tab high-value case and the stale replay response. Approval belongs in deterministic code because generated text, historical turns and external data cannot establish current user consent. External MCP clients must collect their own consent. A preview handle proves only issuance.
5. Show P1's rank array and the memory page. Try an ambiguous preference, a specific durable preference and a temporary craving. Genie clarifies missing references, unsafe translation disagreement and ambiguous preferences before writes. Concrete eligible requests proceed through authenticated MCP.
6. Compare O08 before and after with the portion regression test. See the evidence index for measured failures, limitations and retests.


To reproduce the serial reference cohort and warm-pool comparison, run these commands from the project root with the Python environment above. Strict mode exits nonzero for failed or incomplete runs. Pool warmup opens the normal persistent connections before the timer starts. It leaves the five-second evaluation-account request timeout unchanged.

```powershell
python evals/runner.py --strict --suite all,heldout --postgres --tag serial
foreach ($n in 5,10,20) { python evals/runner.py --postgres --workers $n --suite load --warm-pool --tag warm$n }
python evals/compare.py
python evals/audit.py
```

## Phase 5.1 reproducibility

Use the repository-root PowerShell environment at the beginning of this guide. Ensure PostgreSQL on 55439 is ready. Run workloads in sequence with other development tasks stopped. The original CLI dry run makes no paid calls. The final two live commands consume credits. The separate language check allows one reasoning and one translation per applicable message within its cap.

```powershell
$env:TWIGGY_PROFILE='before'
try {
  python evals/runner.py --postgres --suite load
  $env:TWIGGY_PROFILE='after'
  python evals/runner.py --postgres --suite load
} finally { Remove-Item Env:TWIGGY_PROFILE }
python evals/bursts.py
python evals/runner.py --suite all,heldout --postgres --strict --tag phase51
python evals/runner.py --mode mcp --strict --tag phase51
python evals/runner.py --mode live --suite original --requests 40 --limit 40 --dry-run
python evals/runner.py --mode live --suite original --requests 40 --limit 40 --tag phase51
python evals/runner.py --mode live --ids H13,X3 --requests 5 --tag language51
```

The profiler instruments an isolated ASGI worker. Barriers synchronize independent accounts at each phase. Cold means the application engine has been disposed before account issuance. The database daemon is already accepting requests. Warm opens all persistent slots before timing. The baseline uses the previous default pool and measures account creation only. The follow-up uses the application default and separately synchronizes discovery, single-item cart mutation and explicit checkout after preview. SQL timing includes simulator activity during each interval. Held time includes commit and pool return. Dispatch includes scheduling and validation up to first checkout. Event-loop delay is sampled on a 20 ms heartbeat. CPU cores measure Python process CPU time divided by elapsed time. Windows system CPU and RAM are sampled in the follow-up. Zero baseline RSS is unavailable due to an invalid native counter size. A read timeout on token issuance can leave a committed test account. No timed-out issuance is retried. Disposable schema cleanup removes these records.

The Windows loopback pgserver configuration on 55439 queues short transactions through one persistent connection. DB_POOL_SIZE=0 restores SQLAlchemy defaults. A positive value sets persistent capacity with overflow disabled. SQLite and default PostgreSQL configurations elsewhere retain existing behavior. One connection serializes database work and may limit unrelated workloads. Do not extrapolate from these short bursts.

For latency fields, context_ms includes the authoritative cart read and overlaps MCP time. init_ms includes authentication, initialization and tool discovery. execution_ms measures the SDK tool call. checkpoint_ms measures the save. sse_tail_ms runs from first text to stream completion. Subtimings overlap. Do not sum them. The six clarification-only original cases are O04, O11, O18, O25, O32 and O39. Feasibility applies only to actionable requests. Infeasibility checks use a server-generated reason, a nonempty question and the absence of cards, previews, errors and persisted orders.

## Public evidence

The [snapshot index](public-evidence/INDEX.md) links sanitized historical runs. Case IDs, outcomes, checks, tool names and aggregate measurements support comparisons. Original requests, profiles, plans and detailed responses remain local in ignored reports/. Screenshots show synthetic fixtures. See [required inputs](../data/README.md) before reproducing runs.

## Browser performance

See [chat request counts, latency samples and PostgreSQL replay](CHAT_PERFORMANCE.md) for the controlled before-and-after comparison and browser reproduction commands.

## Phase 6 speech

See [synthetic and live browser voice evaluation](VOICE.md) for reproducible commands, real provider measurements and limits.

## Phase 6.1 release checks

The original synthetic voice suite reached 21/22 tasks (previously 19/22). The separate held-out set reached 11/12. Both ordinal misses required clarification. These results do not establish physical microphone or regional accent reliability. See the [release report](RELEASE61.md) and [human speaker checklist](MICROPHONE.md). Recording sends audio to Sarvam, and playback sends assistant text. Provider retention terms require review before public use.
