# Twiggy Genie

## Phase 6 voice ordering

Use Chrome on localhost, 127.0.0.1 or HTTPS and allow microphone access for this site. Tap the microphone, speak and stop. The transcript appends to your draft. Edit it in the message box and use **Send** or Enter. Cancelling leaves your draft untouched. Verify names, negation, allergies, quantities and budgets every time. Switch freely between typed and reviewed speech. Text still works when voice fails.

Recording ends after 25 seconds or when stopped or cancelled. The browser converts audio to mono WAV. Sarvam AI processes clips and short spoken summaries. Twiggy Genie does not retain raw recordings in application storage. This makes no guarantee about Sarvam retention. Submitted transcripts become ordinary chat messages. Do not speak credentials. The speaker control reads an assistant summary. The speaker beside the microphone toggles automatic playback for new replies. It starts off and remembers your choice per account in this browser. If the browser blocks audio, tap Play on the reply. Audio itself never approves checkout.

### Resetting restrictions mid-chat

Open **Your bag → Edit**. Select a diet, specify medical allergies or choose **No allergies**, and enter a new budget. Confirm any removal of a saved allergy. **Save restrictions** replaces the profile settings and clears the current chat’s previous filters, group plan and checkout approval. The transcript stays visible. Request fresh recommendations before adding from a card. Compatible bag items stay in place. A conflicting bag can only be emptied by explicitly choosing **Clear bag and save**. Cancel leaves the original settings intact.

### Adding a recommendation

Each Add button selects the exact menu item shown, including on earlier recommendations. If another restaurant is already in the bag, choose **Keep my cart** or **Replace cart**. Replacement rechecks the item and current restrictions before committing. A new preview still requires separate checkout approval.

### Existing Windows workspace

After the [clean setup](#clean-setup-in-windows-powershell), use the same development servers. In PowerShell at the repository root update dependencies and run voice tests against isolated fixtures with the authorized dataset installed. Keep the existing backend/.env and add missing options from [the example](backend/.env.example). Set SARVAM_ENABLED and VOICE_ENABLED true. Use the backend SARVAM_API_KEY and AI Credits LLM_API_KEY. Do not set them in browser configuration.

~~~powershell
$env:Path="$PWD\.venv311\Scripts;$env:Path"
python -m pip install -r backend/requirements.txt
Set-Location frontend
npm.cmd ci
npm.cmd run build
npm.cmd run test:e2e
Set-Location ..
~~~

The [voice evaluation guide](evals/VOICE.md) covers live tests, costs, timing and limitations. [Recording](specs/voice-ordering/SPEC.md) and [speech](specs/spoken-assistant-responses/SPEC.md) describe the contracts. Existing checkout requires review and two distinct approvals above ₹2,000.

### Shared meals and context

Try “We are four people. Two are vegetarian, one is Jain, and one eats eggs. Total budget is ₹1200.” Choose one suggestion to add four portions. For explicit subgroup preferences try “Group of 3. Two are veg without peanuts prefer mild, one is Jain. Budget 600”. Use an empty bag. The [group grammar](specs/group-ordering/SPEC.md) supports one shared compatible meal, with the owner's stricter constraints preserved.

[Context ranking](specs/context-aware-recommendations/SPEC.md) uses Indian city time. Optional WEATHER_ENABLED=true sends only rounded city-centre coordinates to [Open-Meteo](https://open-meteo.com/en/docs). Weather is off by default. Results continue without it when unavailable. Review provider usage and attribution terms before deployment.

[Phase 5.1 evidence](evals/PHASE51.md) records 39/40 live cases. O06 missed the required explanation. The separate X3 language case stopped on conflicting translations. These measurements used local fixtures.

**New checkout** — Read the [dataset requirements](data/README.md) and follow [clean setup](#clean-setup-in-windows-powershell) before starting the frontend in a second terminal. The first startup block below is only for an existing pgserver installation.

Twiggy Genie includes a Next.js storefront. The backend provides conversational ordering, authenticated MCP and REST APIs using Python 3.12, FastAPI, SQLAlchemy Core 2, PostgreSQL, Alembic, Pydantic, Argon2id, PyJWT and pytest. Start with [architecture](ARCHITECTURE.md) and [product specs](specs).

## Start the already seeded Windows workspace

Run from the repository root. The local fallback uses Python 3.11 and the PostgreSQL binaries installed with pgserver. Keep the ignored backend/.env private. The database stays on disk after shutdown.

```powershell
$env:Path="$PWD\.venv\Lib\site-packages\pgserver\pginstall\bin;$PWD\.venv311\Scripts;$env:Path"
pg_ctl -D .pgdata -l postgres.log -o "-p 55439 -h 127.0.0.1" start
Set-Location backend
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
# After Ctrl+C
pg_ctl -D ../.pgdata stop
```

In a second PowerShell terminal from the repository root, use Node 24 (tested with 24.13.0). No Docker service is required for this workspace.

```powershell
Set-Location frontend
if (!(Test-Path node_modules)) { npm.cmd ci }
$env:APP_ORIGIN="http://127.0.0.1:3000"
npm.cmd run build
npm.cmd run start -- -H 127.0.0.1 -p 3000
```

Open [Twiggy Genie](http://127.0.0.1:3000), register, confirm allergies and enter a delivery address. Try “Bhai, mujhe dosa dikhao”, add a suggestion and review the bag. Orders and fulfilment are simulated. The landing photo is an AI-generated illustration. To develop, use `npm.cmd run dev -- -H 127.0.0.1` in place of build and start. Use the exact configured origin. See [frontend environment](frontend/.env.example) for service URLs. Never copy backend secrets into Next.js.

### Browser verification

Run from frontend with the backend Python dependencies available in the existing environment. Stop the local Next server before rebuilding. Windows tests use installed Chrome. Linux CI installs Chromium. Browser fixtures migrate and seed a disposable SQLite database and run the real API, LangGraph and MCP. Deterministic journeys replace reasoning and translation. The optional smoke check uses the configured providers and can consume credits. Screenshots use synthetic accounts.

```powershell
npm.cmd run lint
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
npm.cmd run test:e2e
$env:LIVE_SMOKE="1"
try { npm.cmd run test:e2e } finally { Remove-Item Env:LIVE_SMOKE }
```

See [workspace](specs/genie-workspace/SPEC.md), [profile](specs/profile-onboarding/SPEC.md), [cart](specs/live-cart/SPEC.md), [tracking](specs/order-tracking-interface/SPEC.md) and [MCP connection](specs/mcp-client-connection/SPEC.md).

## Clean setup in Windows PowerShell

Supply the three authorized JSON files first. Use Python 3.11 and Docker Desktop or supply an existing empty PostgreSQL database with schema creation privileges. For Compose, keep the generated password for the lifetime of the volume. Run this once in a fresh checkout.

```powershell
py -3.11 -m venv .venv311
$env:Path="$PWD\.venv311\Scripts;$env:Path"
python -m pip install -r backend/requirements.txt
$env:POSTGRES_PASSWORD=python -c "import secrets;print(secrets.token_hex(32))"
docker compose up -d db
Set-Location backend
$key=python -c "import secrets;print(secrets.token_hex(32))"
$vaultKey=python -c "import secrets;print(secrets.token_urlsafe(48))"
if (Test-Path .env) { throw "Existing .env found. Check it before continuing." }
@(
 "DATABASE_URL=postgresql+psycopg://postgres:$env:POSTGRES_PASSWORD@localhost/twiggy"
 "JWT_SECRET=$key"
 "CONFIRMATION_ENCRYPTION_KEY=$vaultKey"
 "EVAL_MODE=false"
) | Set-Content .env -Encoding ascii
python -m alembic upgrade head
python -m scripts.seed
python -m uvicorn app.main:app --no-access-log
```

For a disposable SQLite demo, skip password generation and Compose, then substitute DATABASE_URL=sqlite:///./twiggy.db in the new file. Use PostgreSQL for deployment. For chat, copy the LLM and Sarvam settings from [the example](backend/.env.example) into the private file and fill in your own keys before startup. Keep both generated secrets across restarts.

Wait for PostgreSQL to accept connections before migrating. With an existing server, skip Compose and use its connection URL. The seed reads only data/twiggy_genie_v1 JSON, skips existing IDs and reports invalid rows. The 40 intents are reserved for later evaluations. See [OpenAPI](http://127.0.0.1:8000/docs), /health and /ready.

## Deploy the frontend and backend together on Render

Create a Docker Web Service from the repository root with `./Dockerfile`,
the Free instance type, and `/ready` as its health check. Leave Docker
Command empty. Open the resulting Render HTTPS URL for the Next.js app.
FastAPI runs on loopback in the same container. Next.js serves the browser
API and forwards the health and MCP paths.

Set the backend secrets and provider settings from
[`backend/.env.example`](backend/.env.example) in Render. Use the seeded Neon
database for `DATABASE_URL` and keep the deployment's JWT and confirmation
encryption keys stable. Render's public URL supplies the default app origin.
For a custom domain, set `APP_ORIGIN` to its exact HTTPS origin. The image
excludes local environment files and the private dataset.

## Configuration

Settings read environment variables before backend/.env. DATABASE_URL and JWT_SECRET (at least 32 random characters) are required. EVAL_MODE defaults off. Set it true on the evaluator deployment only. CORS_ORIGINS accepts a JSON list of exact origins and defaults to empty. RATE defaults to 20 authentication requests per client IP per minute per process. TOKEN_SECONDS defaults to 3600, CONFIRMATION_SECONDS to 300, SPEED to 20 km/h, SIMULATOR to true and STEP_SECONDS to 60.

## Try an order

Each evaluation call creates an isolated user. For regular registration POST the same fields plus email and password (10–128 characters) to /api/auth/register. POST email and password to /api/auth/login. Both return a bearer token.

```powershell
$api="http://127.0.0.1:8000/api"
$body='{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$t=Invoke-RestMethod "$api/eval/token" -Method Post -ContentType application/json -Body $body
$h=@{Authorization="Bearer $($t.token)"}
Invoke-RestMethod "$api/restaurants?city=Bengaluru&is_open=true" -Headers $h
Invoke-RestMethod "$api/restaurants/R001/menu?max_price=500" -Headers $h
Invoke-RestMethod "$api/cart/items" -Headers $h -Method Post -ContentType application/json -Body '{"dish_id":"D0001","quantity":1}'
$p=Invoke-RestMethod "$api/orders/preview" -Headers $h -Method Post
$p.summary
# Run only after reviewing the summary
$body=@{confirmation_id=$p.confirmation_id} | ConvertTo-Json
$o=Invoke-RestMethod "$api/orders" -Headers $h -Method Post -ContentType application/json -Body $body
Invoke-RestMethod "$api/orders/$($o.id)" -Headers $h
```

Above ₹2,000 first send the confirmation body to POST /api/orders/approve after a second approval and use its new confirmation_id for placement. Keep all secrets out of URLs and logs.

## Tests

From backend, run `python -m pytest -q`, `ruff check .` and `ruff format --check .`. Tests default to a temporary SQLite file. Set TEST_DATABASE_URL to a dedicated PostgreSQL test database URL to exercise row locks. Tests create and drop a random isolated schema. CI uses PostgreSQL and Python 3.11 and 3.12.

## Limitations

One replaceable address and one restaurant per order. Choose **Add to separate bag** on a recommendation from another restaurant to save the current bag and start another. Switch between up to ten bags under **Other bags**. Prices and restrictions are checked again when switching. Budgets, reviews and checkouts apply to the active bag only. Registration and evaluation initially use city centres. PUT /api/me/address replaces the current address. Coordinates (latitude, longitude) are Bengaluru (12.9716,77.5946), Mumbai (19.076,72.8777), Delhi (28.6139,77.209), Pune (18.5204,73.8567), Chennai (13.0827,80.2707) and Hyderabad (17.385,78.4867). No delivery radius, payment capture, taxes or fees. Item subtotal is payable. No distributed throttling or token revocation. Voice is outside Phase 4. Use a private database directory outside cloud sync for operational deployments.

## Phase 2 — remote MCP

Run the migrations even on an existing Phase 1 database. The local Python 3.11 environment already has the pinned SDK. For a clean environment use the setup above. Start the existing workspace from the repository root in PowerShell.

```powershell
$env:Path="$PWD\.venv\Lib\site-packages\pgserver\pginstall\bin;$PWD\.venv311\Scripts;$env:Path"
pg_ctl -D .pgdata -l postgres.log -o "-p 55439 -h 127.0.0.1" start
Set-Location backend
python -m alembic upgrade head
python -m uvicorn app.main:app --no-access-log
```

In a second PowerShell window obtain a fresh isolated account. Do not print or commit the token.

```powershell
$payload='{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$env:TWIGGY_TOKEN=(Invoke-RestMethod http://127.0.0.1:8000/api/eval/token -Method Post -ContentType application/json -Body $payload).token
```

### Inspector

Use [MCP Inspector](https://github.com/modelcontextprotocol/inspector) with Node 24. The following PowerShell runs the verified CLI transport using a temporary config to keep credentials out of process arguments. Protect the temporary directory and clean up after use.

```powershell
$file=New-TemporaryFile
try {
  $entry=@{type="http";url="http://127.0.0.1:8000/mcp";headers=@{Authorization="Bearer $env:TWIGGY_TOKEN"}}
  $json=@{mcpServers=@{twiggy=$entry}} | ConvertTo-Json -Depth 6
  [IO.File]::WriteAllText($file.FullName,$json)
  $params=@("--cli","--config",$file.FullName,"--server","twiggy")
  npx.cmd -y "@modelcontextprotocol/inspector@2.13.0" @params --method tools/list
  npx.cmd -y "@modelcontextprotocol/inspector@2.13.0" @params --method tools/call --tool-name view_cart
} finally {
  Remove-Item -LiteralPath $file.FullName
}
```

For interactive use run `npx.cmd -y "@modelcontextprotocol/inspector@2.13.0" --web`, choose Streamable HTTP and enter http://127.0.0.1:8000/mcp with an Authorization header containing Bearer, a space and the evaluation token. Use the proxy or allow the exact browser origin through CORS_ORIGINS. Keep Inspector local.

### Cursor configuration example

Launch Cursor from a shell inheriting TWIGGY_TOKEN and add the following to .cursor/mcp.json. Restart after refreshing the environment. See [client configuration](https://cursor.com/docs/context/mcp). This example has not been exercised in Cursor.

```json
{"mcpServers":{"twiggy":{"url":"http://127.0.0.1:8000/mcp","headers":{"Authorization":"Bearer ${env:TWIGGY_TOKEN}"}}}}
```

### Example commerce workflow

Call each tool with the JSON shown. Use actual returned IDs in place of angle-bracket values.

```text
search_restaurants {"city":"Bengaluru","dish_name":"Mysore Masala Dosa","is_open":true,"max_price":500}
get_menu {"restaurant_id":"R001","max_price":500}
add_to_cart {"dish_id":"D0001","quantity":1,"budget":500,"constraints":{"allergens":["peanut"]}}
view_cart {}
preview_order {}
```

Show the exact items, amount, address and ETA. Wait for explicit approval. If additional_required is true, obtain a separate second approval and call approve_order with the preview confirmation_id. Use the replacement ID for placement. The preview alone cannot prove human consent.

```text
place_order {"confirmation_id":"<approved confirmation_id>"}
track_order {"order_id":"<returned order_id>"}
```

See [tool schemas and errors](specs/mcp-commerce-integration/SPEC.md). To test after stopping Uvicorn, keep PostgreSQL running and use the same backend shell. PostgreSQL tests use an isolated temporary schema. Set TEST_DATABASE_URL to a dedicated test server in shared environments.

```powershell
$env:TEST_DATABASE_URL=((Get-Content .env | Select-String '^DATABASE_URL=').Line.Substring(13))
python -m pytest -q
ruff check .
ruff format --check .
Remove-Item Env:TEST_DATABASE_URL
python -m pytest -q
pg_ctl -D ../.pgdata stop
```

For deployment expose /mcp unchanged through HTTPS, preserve Authorization, Accept and MCP headers, allow POST, GET and DELETE, and keep ASGI lifespan enabled. Restrict hosts and origins, disable body and credential logging, rate-limit at ingress, set a strong JWT_SECRET, use PostgreSQL, run migrations and seed before traffic. Enable EVAL_MODE only for the evaluator environment.

## Phase 3 — Genie

Genie uses LangGraph, authenticated Streamable HTTP MCP, AI Credits and optional Sarvam text translation. No voice or frontend service is needed. The [conversation](specs/conversational-ordering/SPEC.md) and [checkout](specs/human-in-the-loop-checkout/SPEC.md) specs describe the user flows.

### Provider settings

Use backend/.env or an environment secret manager. Never commit this file. Install backend/requirements.txt in the active environment on a fresh machine. Keep the existing PostgreSQL URL, JWT_SECRET and a separate CONFIRMATION_ENCRYPTION_KEY stable across restarts and workers. Generate the latter once with the following PowerShell command from backend after activating the environment. Back up the secret securely.

```powershell
python -c "from pathlib import Path; import secrets; from dotenv import dotenv_values; p=Path('.env'); dotenv_values(p).get('CONFIRMATION_ENCRYPTION_KEY') or p.open('a',encoding='utf8').write('\nCONFIRMATION_ENCRYPTION_KEY='+secrets.token_urlsafe(48)+'\n')"
```

- LLM_PROVIDER accepts aicredits, openai_compatible or openai-compatible. Set LLM_BASE_URL=https://aicredits.in/v1, LLM_MODEL=google/gemini-3-flash-preview and LLM_API_KEY. Never put the key in a URL.
- LLM_MODE=auto selects native function calling for this verified gateway/model pair and validated JSON elsewhere. Set tools, schema or json explicitly to override. The only model-callable function is Plan. Changing modes requires a restart. Unsupported calls fail closed. Plain JSON accepts a single fenced JSON object. ChatOpenAI is used when available, with an async HTTP adapter if the native client cannot import.
- SARVAM_ENABLED=true, SARVAM_TRANSLATION_MODEL=mayura:v1 and SARVAM_API_KEY enable [Mayura](https://docs.sarvam.ai/api/api-guides-tutorials/models/mayura) for detected Hindi and Hinglish. SARVAM_CHAT_MODEL=sarvam-105b is reserved. No speech API is called. The original and normalized user text go to the reasoning gateway. Translation sends user text to Sarvam. Do not enter secrets or private delivery instructions in chat.
- MCP_SERVER_URL defaults to http://127.0.0.1:8000/mcp. The agent limits are AGENT_MAX_TOOL_CALLS=12, AGENT_MAX_ITERATIONS=8 and AGENT_TIMEOUT_SECONDS=60.
- Optional LLM_INPUT_PER_MILLION and LLM_OUTPUT_PER_MILLION use a common currency. Unknown prices, missing usage or unexplained total-token differences leave cost null. Reported totals are preserved separately. Sarvam usage records translation status and latency.

### Start this workspace in PowerShell

```powershell
# Run from the repository root
$env:Path="$PWD\.venv\Lib\site-packages\pgserver\pginstall\bin;$PWD\.venv311\Scripts;$env:Path"
pg_ctl -D .pgdata -l postgres.log -o "-p 55439 -h 127.0.0.1" start
Set-Location backend
python -m alembic upgrade head
python -m uvicorn app.main:app --no-access-log
```

### Try a chat in a second PowerShell window

```powershell
$api="http://127.0.0.1:8000/api"
$body='{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":800}'
$t=Invoke-RestMethod "$api/eval/token" -Method Post -ContentType application/json -Body $body
$h=@{Authorization="Bearer $($t.token)"}
$root="$api/chat/conversations"
$c=Invoke-RestMethod $root -Method Post -Headers $h
$url="$root/$($c.conversation_id)"
function Send-GenieMessage([string]$Text) {
  $payload=@{text=$Text;message_id=[guid]::NewGuid().ToString()} | ConvertTo-Json
  (Invoke-WebRequest "$url/messages" -UseBasicParsing -Headers $h -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($payload))).Content
}
Send-GenieMessage 'Order Mysore Masala Dosa under 800 rupees, no peanuts.'
Send-GenieMessage 'Haan lekin quantity do kar do.'
Invoke-RestMethod $url -Headers $h
```

Review the latest preview before sending an independent `Send-GenieMessage 'Haan, order kar do.'`. Above ₹2,000 wait for the warning and send a second independent approval. A modification always supersedes approval. The sample buffers the SSE body in PowerShell. A streaming consumer should process records as they arrive.

### API and testing

POST /api/chat/conversations creates an account-owned conversation. GET the same path to list it or append /{id} for history. POST /{id}/messages with text and a stable message_id per distinct user action. Reuse that ID only for the same request. Conflicting writers and duplicate IDs return 409. Each SSE envelope contains type, correlation_id, conversation_id, timestamp and data. Events include message_start, language_processed, tool_start, tool_result, text_delta, clarification_required, cart_updated, order_preview, approval_required, order_placed, order_status, error and done. Only rendered text is streamed. The done event includes measured usage and timings.

From backend in the same environment after stopping Uvicorn, run:

```powershell
python -m scripts.probe
python -m pytest -q
$env:TEST_DATABASE_URL=((Get-Content .env | Select-String '^DATABASE_URL=').Line.Substring(13))
python -m pytest -q
Remove-Item Env:TEST_DATABASE_URL
ruff check .
ruff format --check .
pg_ctl -D ../.pgdata stop
```

The opt-in probe makes billable synthetic calls to test model listing, native single and multiple calls, schema output, streaming, JSON, usage and translation. Automated tests isolate credentials and use fake reasoning with real MCP requests. For a shared database configure a dedicated test URL instead.

The live AI Credits probe used google/gemini-3-flash-preview. Native responses carried typed arguments, including two Echo calls in one response. The application allows one validated Plan per turn. The local Windows runtime used HTTPX because Application Control blocked the native jiter extension required by ChatOpenAI. The live LangGraph smoke test used synthetic accounts, a loopback MCP server and an isolated database. It stopped at approval. Use `LLM_MODE=json` to run the same graph with plain JSON extraction. Use `LLM_MODE=schema` to request a provider JSON schema. A model listing alone does not establish these capabilities.

### Limitations

Language detection and negation checks are heuristic. Ask for clarification if translations disagree, references are ambiguous or a preference is unsupported. Search returns a bounded shortlist. The latest placed order can be referenced in the conversation. Reordering uses the last dish, with fresh validation. A new request may invalidate pending approval. Confirm current state after a network failure. There is no automatic retry of writes. Menu allergen labels do not guarantee kitchen cross-contact safety. Use TLS and disable request body, header and model tracing in deployments.

## Personalized memory

Run `python -m alembic upgrade head` from backend before starting the application. The account keeps taste preferences across sessions and conversations. Use the same registered account when testing login persistence. Each evaluation token creates a fresh account.

Save a preference with a standalone chat message such as `Remember my favourite cuisine is Chinese.`, `Remember dislike: onion`, `Remember spice: 2`, `Remember spend: 200-450` or `Remember meal: D0001,D0005`. These commands use a constrained English syntax. A normal recommendation request does not automatically save the wording as an instruction.

With the PowerShell authentication header from the chat example, manage preferences as follows.

```powershell
$memory="http://127.0.0.1:8000/api/me/preferences"
$pref=Invoke-RestMethod $memory -Headers $h -Method Post -ContentType application/json -Body '{"kind":"cuisine","value":"Chinese"}'
Invoke-RestMethod $memory -Headers $h -Method Get
$pref=Invoke-RestMethod "$memory/$($pref.id)" -Headers $h -Method Put -ContentType application/json -Body '{"kind":"cuisine","value":"Healthy"}'
Invoke-RestMethod "$memory/$($pref.id)" -Headers $h -Method Delete
```

GET returns explicit and inferred records with source, confidence and Unix timestamps. PUT also corrects learned preferences. A changed value can have a different ID. Deleting a learned value suppresses automatic recreation. Orders remain in purchase history. The supported kinds and examples are in the [memory specification](specs/personalized-user-memory/SPEC.md).

Genie learns recurring patterns from three or more delivered orders. It uses tastes to sort live catalogue matches after current constraints. For instance, a request for Chinese food takes priority over a previously saved South Indian preference. Dislikes affect rankings only. Enter medical allergies in the profile. The catalogue lacks full recipes, so ingredient matching cannot guarantee absence.

The model receives structured facts from recent messages, the delivery city, dietary constraints, a limited cart snapshot, recent relevant deliveries and selected preferences. Street address, coordinates, authentication credentials and confirmation handles stay outside this projection. Run `python -m pytest tests/test_memory.py -q` to exercise it.

## Phase 5 evaluation

Run from the repository root using the Windows environment in [evals/README.md](evals/README.md). See [run comparisons](evals/public-evidence/INDEX.md), [failure diagnoses](evals/public-evidence/failures.csv) and [walkthrough evidence](evals/EVIDENCE.md). The original dataset and the development database are preserved. Each independent CLI scenario uses a new evaluation account. The browser uses registration.

The [full live run](evals/public-evidence/20261222T012349028570-live-original/summary.md) used AI Credits with google/gemini-3-flash-preview. It correctly handled 32/40 original cases (80%), completed 15/17 feasible requests (88.2%), handled 11/17 infeasible requests correctly and clarified 6/6 standalone ambiguities. Five orders reached persisted placement. No mandatory violations were detected. Average MCP calls per task were 2.08. Mean, median, p95 and maximum latency were 8.28, 6.16, 18.05 and 21.05 seconds. The provider reported 122,100 input, 1,160 output and 146,828 total tokens. Cost is unavailable. The original English cohort did not exercise Sarvam. See separate live multilingual and browser evidence. Both dessert failures and six allergy explanations subsequently passed targeted retests. These repeats do not establish a new full-suite score.

Additional controlled coverage comprises 38 adversarial, 20 multilingual, 13 multi-turn, seven preference, four injected planner errors and two held-out cases. Direct MCP covers 32 separate scenarios. Local load tests repeat a single ordering task with different users. The live feasible target and concurrent reliability remain release gates. No live provider calls are required by CI.

Standalone preference expressions now include “I generally prefer South Indian food”, “Mujhe generally teekha khana pasand hai” and “मुझे आमतौर पर तीखा खाना पसंद है”. Only recognized current-message forms can write. Use Personalization for unsupported wording or ambiguous matches.

The [serial controlled reference](evals/public-evidence/20261222T013053770732-controlled-serial/summary.md) passed 124/124 including 40/40 original intents, up from 37/40 original cases at baseline. The external SDK suite passed 32/32. At 20 users the final cold-pool burst passed 9/20 and pre-opening the pool passed 17/20. See [walkthrough and release assessment](evals/EVIDENCE.md) for test boundaries and reproduction links.

## Phase 5.1 reliability and accuracy

The [release report](evals/PHASE51.md) and [reproduction commands](evals/README.md#phase-51-reproducibility) preserve the historical Phase 5 comparisons. The new complete live run handled 39/40 requests including 17/17 feasible, 16/17 infeasible and 6/6 clarification-only. Mean latency was 4.06 s and p95 was 8.76 s. No mandatory violations were detected. The separate language probe passed H13 and failed X3 safely on translation disagreement. The expanded controlled suite passed 133/134 on first exposure and 134/134 in regression. All 32 direct MCP scenarios passed.

The Windows local database pool change eliminated the observed account timeouts in the repeat experiment. All 864 measured operations passed including six 20-user bursts. Single-connection queuing limits parallel SQL throughput. This local result is not a production capacity estimate.

## Phase 6.1 release checks

The original synthetic voice suite reached 21/22 tasks (previously 19/22). The separate held-out set reached 11/12. Both ordinal misses required clarification. These results do not establish physical microphone or regional accent reliability. See the [release report](evals/RELEASE61.md) and [human speaker checklist](evals/MICROPHONE.md). Recording sends audio to Sarvam, and playback sends assistant text. Provider retention terms require review before public use.
