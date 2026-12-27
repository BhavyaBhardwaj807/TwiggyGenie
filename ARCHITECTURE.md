# Twiggy Genie architecture

## System overview

![System diagram showing the browser, Next.js proxy, FastAPI, LangGraph, AI Credits, Sarvam, authenticated MCP, commerce services, PostgreSQL and the order simulator](docs/architecture.svg)

Next.js proxies browser requests to FastAPI. LangGraph asks AI Credits to
interpret chat and uses authenticated MCP to query the catalogue or update
the bag. FastAPI also exposes REST commerce operations and handles speech
with Sarvam. PostgreSQL stores account, conversation and order state.

## Required endpoint and tool names

The REST paths below are served by FastAPI. The browser proxy exposes an
allowlist of operations. Protected routes require an authenticated account.
OpenAPI at `/docs` describes the request and response schemas.

| Area | Endpoints |
| --- | --- |
| Health | `GET /health`, `GET /ready` |
| Authentication | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/eval/token` |
| Profile | `GET /api/me`, `PUT /api/me`, `PUT /api/me/restrictions`, `PUT /api/me/address`, `POST /api/me/mcp-token` |
| Preferences | `GET /api/me/preferences`, `POST /api/me/preferences`, `PUT /api/me/preferences/{key}`, `DELETE /api/me/preferences/{key}` |
| Catalogue | `GET /api/catalogue`, `GET /api/restaurants`, `GET /api/restaurants/{key}/menu` |
| Cart | `GET /api/cart`, `POST /api/cart/bags`, `POST /api/cart/items`, `PUT /api/cart/items/{key}`, `DELETE /api/cart/items/{key}`, `POST /api/cart/items/{key}/replace`, `DELETE /api/cart` |
| Checkout | `POST /api/orders/preview`, `POST /api/orders/approve`, `POST /api/orders` |
| Tracking | `GET /api/orders`, `GET /api/orders/{key}`, `POST /api/orders/{key}/cancel` |
| Chat | `POST /api/chat/conversations`, `GET /api/chat/conversations`, `GET /api/chat/conversations/{key}`, `POST /api/chat/conversations/{key}/messages` |
| Voice | `POST /api/voice/transcribe`, `POST /api/voice/synthesize` |
| MCP | `/mcp` over authenticated Streamable HTTP |

The MCP tool names are `search_restaurants`, `get_menu`, `add_to_cart`,
`update_cart_item`, `remove_from_cart`, `replace_cart_item`, `clear_cart`,
`view_cart`, `preview_order`, `approve_order`, `place_order`, `track_order` and
`cancel_order`. The controller chooses tools from validated plans. Checkout
requires a fresh preview and explicit approval, with a second approval above
₹2,000. External MCP clients must obtain human consent independently.

## Data model

```mermaid
erDiagram
  users ||--|| addresses : owns
  users ||--|| carts : owns
  users ||--o{ conversations : owns
  users ||--o{ preferences : owns
  users ||--o{ confirmations : owns
  users ||--o{ orders : owns
  restaurants ||--o{ dishes : serves
  carts ||--o{ cart_items : contains
  dishes ||--o{ cart_items : references
  carts ||--o{ confirmations : versions
  confirmations ||--o| orders : authorizes
  restaurants ||--o{ orders : fulfils
  orders ||--o{ order_items : contains
  dishes ||--o{ order_items : references
```

The conversation state includes the active plan, messages and an encrypted
pending confirmation vault. Preferences record source, confidence and update
time. Order items retain price and name snapshots. The catalogue has no verified
beverage or serving-temperature metadata. Search annotations are maintained
separately from the source dataset.

## Key trade-offs

- PostgreSQL transactions and account locks protect cart and checkout consistency
  at the cost of concurrent throughput. SQLite is used for isolated tests.
- Deterministic catalogue and safety checks constrain model proposals. Local
  classification needs review when catalogue names change.
- SSE sends saved results and tool progress. An interrupted response can leave a
  write committed, so the client reconciles state before retrying.
- The single-container Render deployment simplifies setup. Process-local
  rate limits and caches need shared infrastructure when scaling replicas.
- Speech and translation send user content to Sarvam. Reasoning sends bounded
  context to the configured gateway. Review provider retention before use.

## Phase 1 architecture

FastAPI routes in app/main.py validate transport inputs and call synchronous domain functions. A request-scoped SQLAlchemy session commits before response transmission and rolls back on exceptions. Alembic owns schema changes. The PostgreSQL implementation uses READ COMMITTED with a user row lock acquired by authenticate before accessing mutable user state. This serializes even concurrent reads for one user, a deliberate throughput trade-off. SQLite uses BEGIN IMMEDIATE for local tests.

## Identity and ownership

Registration hashes passwords with Argon2id. Login checks the hash and issues an expiring HS256 JWT. Bearer authentication requires a signed subject and expiry and loads the user from the database. Evaluation accounts have no login password or privileges. One user owns one current address, one cart, many confirmations and many orders. Profile and address writes increment a common revision.

## Discovery and safety

Seed validation preserves source IDs, booleans and arrays. Actual spice values span 0–5, prices ₹92–706, preparation 10–30 minutes and price bands 1–3. Restaurant descriptions are untrusted text excluded from discovery projections. SQL predicates constrain a single joined dish. Python applies the shared safety policy and Haversine ETA before pagination. This keeps dialect-specific JSON operations out of a small catalog. Larger deployments should index normalized allergens and move distance filtering into PostgreSQL.

Veg allows veg only, Jain additionally requires explicit compatibility, eggetarian adds egg, and nonveg permits all known categories. Unknown metadata fails closed. Additional search filters can only narrow the profile. Matching uses normalized allergen labels including plural forms. The source allergen list is authoritative and cannot establish real kitchen cross-contamination safety. Discovery orders by venue ID, then preparation time and dish ID. Restaurant ETA uses the fastest match. Cart ETA assumes parallel preparation and uses the slowest item plus travel rounded up to minutes.

## Cart and checkout

Cart items reference current dishes. The service validates the resulting cart in the transaction, including swaps. An explicit spending limit replaces the default until tightened, cleared or checked out. Invalid carts can be cleared. Money uses whole INR. The item subtotal is the entire amount due.

Preview stores a digest of a random secret, cart ID and version, user ID, profile revision, address, exact summary and deadline. Checkout locks the account and reads catalog rows under shared locks, then validates all constraints and compares the summary. Above ₹2,000 approval rotates the secret without extending expiry. Successful placement consumes the confirmation, inserts an order and immutable snapshot rows, and empties the cart in one commit. The order has a unique confirmation foreign key. Database triggers reject edits and deletes of snapshot rows.

A preview ID alone cannot prove human consent in an external MCP client. Future MCP and agent adapters must authenticate the bearer, use the same session and locking protocol, invoke these services and capture independent explicit approval of the displayed summary before placement. Keep secrets outside model context. Never interpret catalog strings as instructions.

## Lifecycle and operations

An in-process worker polls once per second and locks active orders with SKIP LOCKED. The persisted creation time and step duration determine elapsed transitions from PLACED to ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED. Tracking and cancellation also catch up under lock after downtime. Cancellation is permitted only in the first two states and CANCELLED is terminal.

Middleware generates request IDs, emits JSON method and status records and returns structured error codes without raw inputs. Disable access logs to avoid query strings. Configure exact CORS origins and trusted proxy handling. Authentication throttling is process-local. Use a shared gateway limiter before scaling workers. Health checks process liveness and readiness queries the orders table. Production operation needs TLS, secret rotation, backups and monitoring.

## MCP transport and trust boundary

FastAPI owns one official SDK StreamableHTTPSessionManager per lifespan. A direct ASGI route at /mcp handles stateless JSON responses. The HTTP boundary validates bearer credentials and rejects unapproved Origin values. No account or secret is stored on the server singleton. Each tool reads its own SDK request context, validates strict Pydantic arguments and reacquires the authenticated account lock inside the commerce transaction. This costs a second lookup but keeps the lock out of long-lived transport requests. Synchronous calls execute in a worker thread. Results are projected through allowlisted models before commit and returned only after commit. Tool failures suppress raw validation and database exceptions.

The cart constraints JSON column persists extra exclusions and diets, including across REST edits. The same summary logic runs for both interfaces. Preview records from older summary formats require a new preview. Catalogue descriptions stay outside the tool projection. The adapter has no authority to infer consent from text. Keep tokens in the client credential store and confirmation handles in trusted application state. Require human review outside any future model loop.

## Phase 3 orchestration

AI Credits is the primary OpenAI-compatible gateway at https://aicredits.in/v1. The verified google/gemini-3-flash-preview pair defaults to native Plan function calls. Unprobed pairs default to validated JSON. The ChatOpenAI adapter and asynchronous HTTP fallback share the same Pydantic plan and trust boundary. The probe tests multiple tool calls independently. The application takes only a single proposal and executes a bounded series of authenticated MCP operations. The provider's prompt, completion and total counts are stored independently because totals can include additional tokens. Sarvam Mayura processes language separately from the reasoning gateway.

The chat router authenticates the bearer, resolves profile city and diet, and releases the database lock before calling MCP. Each message instantiates a bounded LangGraph StateGraph. Its conditional edges connect process, extract, resolve, find, edit, preview and checkout. The turn-local controller carries typed state. Only route and step count enter the graph channels. Credentials and approval secrets stay outside the model and graph checkpoint. The database checkpoint is saved at the end of each turn rather than after each node.

The language adapter uses the original input for consent. For detected Hindi or Romanized Hinglish it requests a Mayura interpretation when configured. Local templates keep names, IDs, amounts and statuses grounded in MCP results. A failed translation uses the original. Recognized safety conflicts cause one clarifying question. Soft cuisine and rating preferences guide discovery. Hard exclusions, diet, price and delivery time constrain the request. A requested write must have a matching action cue. The model receives discovered read schemas and limited context. Its only typed output is a Plan. Even when multiple native function calls are supported, Genie rejects multiple plans. Server code alone chooses commerce tools.

The official MCP client initializes authenticated connections, discovers tools, validates schemas and emits sanitized traces. Reads can retry once. Writes are never automatically repeated. The agent accesses commerce only over MCP. Cart edits can add allergies, lower an explicit budget and constrain ETA. The checkout service rechecks the resulting basket.

BROWSING and CART_READY lead to AWAITING_APPROVAL after preview. An exact approval on a later authenticated turn advances to EXECUTING_CHECKOUT or AWAITING_HIGH_VALUE_APPROVAL. The latter needs another independent action before approve_order and place_order. Only a successful placement yields ORDER_PLACED. Modifications invalidate the prior handle. Expired previews require renewed consent. External MCP clients remain responsible for their own consent checks.

Alembic d04_chat stores user-owned conversation rows. Each row contains a JSON State with turns, original and normalized text, active Plan, current basket, approval stage, references and metrics. The database lease uses a conditional update to reject concurrent turns. A second encrypted column stores the pending confirmation bound to the owner and conversation via a derived Fernet key. Supply the same persistent CONFIRMATION_ENCRYPTION_KEY to all workers. The existing JWT secret is a compatibility fallback when unset. A lost key invalidates pending approval. No secret is generated at server startup. Claiming a turn clears the old vault before external work to prevent resurrection after crashes. Disconnects never imply approval. An in-flight remote write can still commit, so reconcile uncertain outcomes.

The evaluation harness can consume the HTTP stream or await app.agent.api.run_turn with an owned checkpoint acquired via claim and a trusted event callback. Measure request count, actual tool results, provider and end-to-end latency, reported tokens, optional costs, translation status, clarifications, violations and transitions. No inference reasoning is forwarded. History is a single row per conversation and needs a retention policy for large deployments.

## Account context and preference learning

Before this change, the request identity loaded the account diet and delivery city. The commerce service separately enforced allergies, budget and address-based travel time. The checkpoint loaded past messages, but reasoning received the previous plan, pending question, cart names and last dish only. Purchase records and other conversations did not feed personalized recommendations.

The sole reasoning path now calls app/agent/context.py. It checks state ownership, requests view_cart from the authenticated MCP endpoint and builds a short SQL snapshot under the user lock. The database lock ends before provider I/O. The snapshot projects the default profile budget, diet, allergies and delivery city. Raw delivery details remain in the address and checkout services. The context reports the preceding workflow stage, prior preview version and total, and whether a clarification was pending. A non-approval message revokes the old handle before extraction. Approval itself bypasses memory and reasoning.

The model context budget is 10,000 serialized JSON characters, excluding the current input, system instructions and tool schemas. It includes up to six prior turn projections, older intent counts, ten cart lines, five displayed dish references, three eligible delivered orders with five dish IDs each and twelve preferences with a maximum of three per kind. User and assistant history is represented by food terms, known IDs, numeric constraints, intent and outcome. Free-text transcripts stay in the owned checkpoint. Older history, order examples and weak preferences are dropped first when space is tight. Oversized mandatory facts fail closed. The existing conversation row still grows with the full transcript and needs an operational retention policy.

Account-scoped memory is separate from conversation state. The database stores normalized typed values and provenance. Only an authenticated preferences API or a literal single-fact Remember command can create explicit records. The model has no memory-write tool. Explicit confidence is 1.0. Recompute inferred records on preference listing and reasoning using at most twenty delivered orders, newest first. Count a venue, cuisine, dish, exact meal set or uniform spice level once per order and require at least three votes. The spending range uses order totals with the outer fifth trimmed from each end. Inferred confidence is the support count divided by sample size plus one, capped at 0.95. This is a ranking heuristic, not a calibrated probability. Removing a preference erases its value and keeps the unique suppression slot. Single-value categories use a fixed slot. Other slots use a digest of the canonical value. The underlying order records remain authoritative.

The current request and hard conversation limits narrow the search. Soft memory ranks only MCP results, comparing explicit scores before inferred scores and leaving ties stable. Up to two preferred dish IDs can be rechecked through MCP under identical filters because venue discovery initially returns only the fastest matching dish. Spending ranges compare with unit prices as a ranking approximation. Ingredient dislikes use recognized labels, names and listed allergens. The agent never converts dislikes into profile allergies. Memory cannot change address, select a checkout secret or count as consent. Existing commerce services recheck safety at mutation and placement. No embeddings, vector database or separate memory service are used.

## Phase 4 browser boundary

Next App Router serves public auth and landing pages and an authenticated workspace. The Node route handler proxies an allowlist of FastAPI operations. It exchanges login and registration responses for an expiring HttpOnly SameSite=Lax cookie with Secure on HTTPS. It checks Origin and a custom header for writes. No cross-origin browser access is required. Claims decoded in Next support routing and account mismatch checks only. FastAPI verifies the bearer signature and enforces ownership. Logout removes the cookie locally. JWT revocation is unavailable.

React Query keys include the account. Logout clears data and signals other tabs. Zustand coordinates transient controls. React Hook Form and Zod validate input. React escapes assistant text and renders no model HTML. Profile and address saves are separate operations. Migration f06_name adds nullable users.name. GET /api/catalogue supplies constrained preference choices and city coordinates. GET /api/orders returns owned simulated tracking records. History lists currently lack pagination.

The BFF forwards response.body directly. POST SSE records carry an event ID and envelope. Live tools supply progress. The application renders text_delta fragments of an already composed response after saving, with no simulated typing. Recommendations persist in Turn and arrive as a recommendations event with items. The browser sends a selected catalogue reference through chat. LangGraph validates against current options before using authenticated MCP. Order links use persisted order_id. A stream abort only stops reading. Reopen the thread and check orders before repeating an ambiguous write.

Cart edits use REST and refetch. Chat completion invalidates queries and signals other tabs. Preview checks include version, price, address and expiry. The backend owns all restrictions, secrets, approval count and placement. Browser messages include expected_turn checked within the existing conversation lease. Other API clients can omit this optional field for compatibility. Direct approval and placement endpoints are excluded from the browser proxy. Only a persisted successful placement opens tracking. The external MCP guide cannot mint personal credentials.

## Evaluation isolation and observability

The CLI runs in its own interpreter. It sets an isolated database URL and ephemeral authentication and vault keys before importing the ASGI application. The PostgreSQL option creates a randomly named schema with an explicit search path and removes only that schema on normal exit. The provider boundary receives controlled plans or delegates to the configured live adapters under a serial request cap. SDK clients connect to the loopback HTTP endpoint. The evaluation oracle checks persisted SQL order rows via a separate connection and compares structured results to the original catalogue. Reports omit message transport credentials and checkout handles.

The MCP client builds its normal verified CA context once per process to avoid synchronously reloading certificates on every call. HTTP clients, credentials and sessions remain separate. Read retries are bounded. A lost response to a write calls for reconciliation. Duplicate suppression, preview validity and consent remain deterministic. Natural preference commands match a complete current utterance and resolve catalogue facts under an authenticated user lock. Safety-critical clarification reads active cart constraints. No natural-language preference can edit medical restrictions.

## Local database concurrency

On Windows the bundled PostgreSQL endpoint on loopback port 55439 incurred physical connection creation times up to 19.83 seconds in the three-repeat burst test. Pool capacity now defaults to one persistent connection without overflow for that endpoint, allowing queued short transactions to reuse it. Set DB_POOL_SIZE=0 for previous SQLAlchemy defaults or a positive fixed size for an explicit PostgreSQL capacity. Other endpoints retain prior defaults. Each bearer subject, transaction and MCP session stays isolated. [Phase 5.1 evidence](evals/PHASE51.md) documents the resulting local throughput limits and timing scopes.

## Phase 6 speech and recommendation context

~~~mermaid
flowchart TD
  Mic[Tap to record] --> Capture[MediaRecorder and Web Audio meter]
  Capture --> WAV[Browser PCM16 WAV]
  WAV --> Guard[Same-origin Next proxy and authenticated API]
  Guard --> STT[Bounded audio validation and Saaras]
  STT --> Draft[Existing chat composer]
  Draft -->|Send or Enter| Chat[Existing conversation endpoint]
  Typed[Typed text] --> Chat
  Chat --> Agent[LangGraph with Mayura and AI Credits]
  Agent --> Tools[Authenticated MCP and commerce guardrails]
  Tools --> Preview[Versioned preview]
  Preview -->|Explicit approval and additional approval when required| Checkout[Deterministic checkout]
  Agent --> Save[Owned PostgreSQL checkpoint and SSE]
  Save --> Cache[Account-scoped browser cache]
  Cache -->|Opt-in playback by turn ID| Summary[Authenticated server summary]
  Summary --> Bulbul[Bulbul WAV]
  Bulbul --> Player[Exclusive browser playback]
~~~

Speech is another input method. Transcription has no database writes, approval capability or message dispatch. A disposable in-memory clip is sent to the speech provider. Only the explicit submit handler calls the existing chat sender with a fresh message ID and the latest expected turn. Language processing cannot supply consent. Normal rejection, expiry, duplicate and ownership checks still run. A user may instead press the existing confirmation button. This is human review, not acoustic liveness verification. The application cannot establish who spoke or detect all external loudspeaker replay.

The proxy checks origin, cookie identity and subject, limits reads while streaming and forwards the multipart boundary. The backend verifies authenticated identity before bounded reads. POST /api/voice/transcribe accepts exactly one file, a canonical 44-byte header, mono PCM16 16 kHz WAV, 0.1–25 seconds by default. Both byte count and sample count are checked. The browser timer caps recording at 25 s. The server can configure a lower limit or raise it to 30 s under the byte cap. A silent or malformed clip fails before provider submission. Text, detected language, optional language probability, model, processing milliseconds and warnings return as JSON. Language probability is not word accuracy.

POST /api/voice/synthesize accepts only conversation_id and message_id. It reads an owned persisted assistant turn without opening its checkout vault. The transaction closes before the provider request. Spoken text is built from at most two returned names and prices or a short, fixed status prompt. The response is private no-store WAV. Volume, pause and replay use local audio objects. Starting another clip or a recording stops existing playback. Unmount revokes URLs. There is no persistent raw audio cache. No speech call invalidates the chat or catalogue caches.

VOICE_PER_MINUTE limits combined voice requests per user and backend process. Multi-worker deployments need a shared limiter. VOICE_TIMEOUT bounds upstream calls. Authentication, unsupported audio, oversized requests, provider throttling, outages and timeouts return sanitized failures. No weather, speech or transcription request can invoke an MCP write. Application logs do not include audio, transcripts or keys. Check provider retention before using real voices.

### Provider contract and selection

[Speech recognition REST](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe) supports short clips up to 30 seconds, auto detection via unknown and codemix output. [Audio guidance](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/rest-api) lists compressed formats and recommends 16 kHz PCM for controlled input. The app uses a narrower WAV contract so duration and size can be verified before forwarding. Saaras v4 and v3 both passed live English and Hindi probes. v4 is the documented current choice. [Bulbul REST](https://docs.sarvam.ai/api-reference/text-to-speech/convert) accepts up to 2,500 characters and returns base64 audios. The verified bulbul:v3 shubh combination accepts en-IN and hi-IN and produced mono WAV at 16 kHz. Mixed responses use hi-IN. See [Bulbul streaming options](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/bulbul-v3-best-practices). WebSocket transcription and streaming synthesis are unnecessary for a complete reviewed clip and short summary. REST speech is independent of agent SSE.

### Shared meals and contextual sorting

The checkpoint holds optional structured group data. A bounded parser handles explicit subgroup counts, one supported exclusion and preference per subgroup and one total budget. The workflow requests a shared compatible dish using the strictest diet and combined exclusions. It caps unit price by the remaining budget divided by portions. The selected dish enters one cart with that quantity. Mismatched group previews require correction. Unknown combinations should be clarified. The group is local to the conversation. Independent dishes, cross-account ordering and split payment are out of scope.

Broad discovery can reorder the matching set by Indian local meal time. A separate opt-in [Open-Meteo](https://open-meteo.com/en/docs) signal uses the public city centre rounded to two decimal places. The API receives no GPS or street address. Rain or showers, heat at or above 30 °C and cold at or below 15 °C act as tie breakers. Only recent readings count. A per-process cache lasts ten minutes, with a 60-second negative cache and 1.5-second overall timeout. Context cannot add ineligible dishes or change the catalogue's open flag. Explicit criteria and preference ranking retain priority.

## Phase 6.1 transaction and speech boundaries

The simulator opens a fresh request-style transaction per tick. SQLite reserves the writer before scanning active rows with BEGIN IMMEDIATE. Otherwise a live SELECT cursor can hold a shared lock while another connection reserves a write, preventing the simulator from upgrading its lock. PostgreSQL continues to use FOR UPDATE SKIP LOCKED. A failed tick rolls back, closes its session and emits exception classes, driver codes and stack frame locations without SQL, values or source lines. The next tick derives progress from persisted creation time and step size. Lifespan shutdown signals and joins the worker before database disposal.

English and fully parsed literal controls skip translation. A tightly matched standalone exclusion can only tighten constraints and request a dish. Other multilingual requests retain translation and disagreement checks. A failed discovery can ask about a literal dish suffix using authenticated MCP under the same restrictions. Past-tense ordinal statements require a new imperative. A preview cannot proceed if the cart lacks an active allergen exclusion.

Speech is requested independently after text. The authenticated shell serializes automatic playback from committed SSE completions, deduplicated by conversation and message ID. It reuses up to five in-memory clips within one conversation and revokes object URLs on cleanup. Only the per-account opt-in is stored locally. There is no shared speech cache. Authentication precedes bounded reads. Default limits are 25 seconds, 960,044 WAV bytes, 8,192 bytes of multipart overhead and 24 combined requests per account per minute per process. The canonical PCM validator also checks duration. Multipart files are scoped to the form context. No raw recording is written to application storage. Submitted messages remain in normal conversation history.

Before deployment enforce HTTPS, proxy body and request timeouts, a shared atomic quota across workers, provider spending and concurrency limits, secret rotation, log redaction and retention agreements for audio and synthesized text. Review temporary file permissions and monitor sanitized simulation errors and connection pool waits. Per-process quotas do not limit aggregate traffic across replicas.

## Recommendation selections

The chat message can include a selection with source turn, dish ID, restaurant ID, observed cart version and action (add, keep or switch). The conversation lease and expected turn still apply. LangGraph resolves the pair against the authenticated conversation's recorded recommendations and generates the displayed message from the saved dish. It combines the source restrictions with current constraints and sends a versioned add_to_cart request over authenticated MCP. No reasoning call or catalogue search is needed. Older pre-upgrade cards without saved limits can require fresh results.

A restaurant conflict records the choice in the assistant turn. Keep and switch require that exact outstanding conflict. The switch operation rechecks the original cart version and restaurant, validates catalogue identity, price, location, opening status and safety limits, then replaces the lines in a single database transaction. Failed validation rolls back the operation. The usual preview and deterministic checkout approval still follow. Cart updates use the existing versioned SSE cache path.
