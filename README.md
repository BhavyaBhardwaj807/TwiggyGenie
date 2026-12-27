# Twiggy Genie

Find food and build an order by typing or speaking in English, Hindi or Hinglish. Genie recommends dishes from a real catalogue, checks your dietary restrictions and budget, and asks you to review the bag before placing a **simulated order**.

![Twiggy Genie chat with recommendation cards, tool progress and the order bag](evals/public-evidence/screenshots/recommendations.png)

[Connect an MCP client](#connect-an-mcp-client) · [Run locally](#run-locally) · [Try the demo](#try-the-demo) · [Architecture and API](ARCHITECTURE.md) · [Evaluation evidence](evals/README.md)

## Connect an MCP client

Twiggy Genie exposes its catalogue, cart, checkout and tracking as **13 authenticated MCP tools**. A compatible assistant can search the same dishes as the storefront, work with your account’s cart and track simulated orders. The server rechecks dietary restrictions, listed allergens, budget and cart validity.

1. **Get your endpoint.** After signing in, open `/connect` in the storefront to see the configured MCP URL. For local development use `http://127.0.0.1:8000/mcp`. For the bundled Render deployment use `https://<your-service>.onrender.com/mcp`.
2. **Get a bearer token.** Log in through `POST /api/auth/login` on the FastAPI backend with your registered email and password. The response contains `token`. It expires after one hour by default. Log in again to refresh it. The Next.js storefront login issues a browser cookie, so a hosted MCP client needs a bearer token minted by a directly accessible backend using the same account database and signing configuration.
3. **Connect and verify.** In MCP Inspector, select **Streamable HTTP**, enter the endpoint and set the `Authorization` header to `Bearer <token>`. Connect, open **Tools**, select **List Tools**, then call `view_cart` with `{}` to check the connection without changing the cart.

### Cursor configuration

For a local PowerShell session, obtain a token without printing it. For a hosted setup, use the directly accessible FastAPI HTTPS URL as the login base and the configured public `/mcp` URL in the client configuration.

```powershell
$twiggyApi = 'http://127.0.0.1:8000'
$twiggyLogin = Get-Credential -Message 'Enter your Twiggy Genie email and password'
$env:TWIGGY_TOKEN = (Invoke-RestMethod "$twiggyApi/api/auth/login" `
  -Method Post -ContentType 'application/json' -Body (@{
    email = $twiggyLogin.UserName
    password = $twiggyLogin.GetNetworkCredential().Password
  } | ConvertTo-Json)).token
Remove-Variable twiggyLogin
```

Launch Cursor from the environment containing `TWIGGY_TOKEN` and add this example to `.cursor/mcp.json`. Cursor compatibility has not been verified. Keep the token in your environment or client secret store.

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": {
        "Authorization": "Bearer ${env:TWIGGY_TOKEN}"
      }
    }
  }
}
```

| Workflow | MCP tools |
| --- | --- |
| Browse | `search_restaurants`, `get_menu` |
| Manage the cart | `view_cart`, `add_to_cart`, `update_cart_item`, `remove_from_cart`, `replace_cart_item`, `clear_cart` |
| Review and order | `preview_order`, `approve_order`, `place_order` |
| Track or cancel | `track_order`, `cancel_order` |

External assistants must show the `preview_order` summary and obtain explicit human approval before `place_order`. Above ₹2,000, obtain a second independent approval, call `approve_order`, and pass its replacement confirmation ID to `place_order`. [Tool schemas and error codes](specs/mcp-commerce-integration/SPEC.md)

## What works

| Feature | What you can try |
| --- | --- |
| Food discovery | Search by dish, cuisine, taste or product category. Try “kuch thanda peena hai” to see Genie explain missing beverage coverage and ask before switching to food. |
| Voice | Record a request, review the transcript in the composer and send it. Enable spoken replies if you want them. Microphone capture requires localhost or HTTPS. |
| Preferences and restrictions | Save favourites across chats and rebuild your dietary, allergy and budget settings from the bag. Listed allergens are checked. The catalogue has no cross-contact data. |
| Group meals and bags | Search for one dish that meets a group’s combined restrictions. Keep separate bags for different restaurants and check out one bag at a time. |
| Checkout and tracking | Review the price, items and address, then explicitly approve. Orders above ₹2,000 require a second approval. Payments and delivery are simulated. |

## Run locally

Use **Python 3.11 or 3.12**, **Node.js 24** and **Docker with Compose** or an existing PostgreSQL database. Obtain the authorized catalogue files from the challenge organizers and place them in the ignored `data/twiggy_genie_v1/` directory before seeding. [Dataset instructions](data/README.md)

### 1. Prepare the backend

From the repository root:

```sh
python -m venv .venv311
```

Activate the virtual environment with `source .venv311/bin/activate` on macOS/Linux or `.\.venv311\Scripts\Activate.ps1` in Windows PowerShell. Then install dependencies:

```sh
python -m pip install -r backend/requirements.txt
```

Copy `backend/.env.example` to `backend/.env` on a fresh setup. Set `POSTGRES_PASSWORD` in your shell and use the same password in `DATABASE_URL` for the local Compose database. Preserve that password for the life of the volume. If you already have a PostgreSQL database, use its URL and skip Compose.

| Setting | Local configuration |
| --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://postgres:REPLACE@localhost:5432/twiggy` for Compose. Replace `REPLACE` with the database password. |
| `JWT_SECRET`, `CONFIRMATION_ENCRYPTION_KEY` | Generate each value separately with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Persist both across restarts. |
| `LLM_API_KEY` | Add an AI Credits key for live chat. The example sets the gateway and model. |
| `SARVAM_API_KEY` | Add a Sarvam key for translation and speech. Set `SARVAM_ENABLED=false` and `VOICE_ENABLED=false` if running without Sarvam. |
| `EVAL_MODE` | Leave `false` for normal use. Enable locally only to mint an isolated evaluation token. |

Keep provider keys and signing secrets in the private backend environment. [Backend environment example](backend/.env.example)

Start PostgreSQL and wait for it to accept connections. Then migrate, seed and serve the API:

```sh
docker compose up -d db
cd backend
python -m alembic upgrade head
python -m scripts.seed
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

### 2. Start the storefront

In a second terminal, copy `frontend/.env.example` to `frontend/.env.local` on a fresh setup. Its defaults target the local API and storefront.

```sh
cd frontend
npm ci
npm run dev -- --hostname 127.0.0.1
```

[Open Twiggy Genie](http://127.0.0.1:3000) · [FastAPI docs](http://127.0.0.1:8000/docs) · [API readiness](http://127.0.0.1:8000/ready) · [Frontend environment example](frontend/.env.example)

## Try the demo

1. Register a fresh test account with a unique synthetic email, such as `genie-demo@example.com`, and a password of your choice with at least 10 characters. Complete onboarding with a test address in Bengaluru. Log back in with the same credentials when needed.
2. Ask “mujhe kuch meetha khana h” or use the microphone. Review the transcript before sending.
3. Add a recommendation, open **Review order**, then confirm the simulated order and follow its status.

For isolated API evaluation, enable `EVAL_MODE=true` on your local backend and restart it. `POST /api/eval/token` accepts a body such as `{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":800}`. For a regular MCP connection, use your registered account. [Exact endpoints and tools](ARCHITECTURE.md#required-endpoint-and-tool-names)

## Tests and AI usage log

| Check | Commands |
| --- | --- |
| Backend | From `backend/` run `python -m pytest -q`, `ruff check .` and `ruff format --check .`. |
| Frontend | From `frontend/` run `npm run lint`, `npm run typecheck`, `npm test` and `npm run build`. |
| Browser | With the backend Python environment active and a production frontend build available, run `npm run test:e2e` from `frontend/`. Windows uses installed Chrome. On Linux, install Chromium with `npx playwright install --with-deps chromium`. |

The latest documented semantic-discovery verification passed **204 backend tests**, **12 frontend tests**, **18 Playwright tests** and **26 controlled semantic scenarios**. The full catalogue suites require the authorized inputs. [Verification report](specs/semantic-food-discovery/VERIFICATION.md)

| Live evaluation | AI Credits requests | Sarvam translations | Read-only MCP calls | Reported tokens | Median backend latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original semantic discovery | 11 | 5 | 30 | 41,262 | 5.67 s |
| Targeted category verification | 4 | 2 | 9 | 17,997 | 3.92 s |

The gateway returned usage totals without a billed cost. The targeted sample covered four turns. [Original live trace](specs/semantic-food-discovery/LIVE_VERIFICATION.json) · [Targeted live trace](specs/semantic-food-discovery/CATEGORY_LIVE_VERIFICATION.json) · [Voice evaluation](evals/VOICE.md) · [Phase 5.1 results](evals/PHASE51.md)

## Deploy on Render

Create a Docker Web Service with the root `Dockerfile`, leave Docker Command empty and use `/ready` for health checks. Configure the backend environment with a migrated, seeded PostgreSQL database. Render’s HTTPS URL supplies the default app origin. Set `APP_ORIGIN` to the exact HTTPS origin if you use a custom domain. [Architecture and deployment boundaries](ARCHITECTURE.md)
