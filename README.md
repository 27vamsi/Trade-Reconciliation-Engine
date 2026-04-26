# Multi-Exchange Trade Reconciliation Engine

Async Python reconciliation system that ingests internal trade intents and exchange fills, matches them in near-real-time, and exposes positions plus discrepancy alerts for operational risk control.

## Architecture

- FastAPI + SQLAlchemy async backend on Python 3.12.
- PostgreSQL event log (`intent_events`, `exchange_events`) + reconciliation and alert state.
- Matcher service aggregates fills by intent and classifies as matched/partial/unmatched/flagged.
- Next.js dashboard visualizes positions, reconciliations, and alerts.
- Exchange supervisor polls adapters with retry, token-bucket rate limiting, and circuit-breaker guards.
- SSE stream (`/stream/overview`) pushes live ingestion and exchange error events.

## Key design decisions

- Postgres-as-event-log over Kafka for lower operational overhead at this scale.
- Decimal precision (`NUMERIC(36,18)`) for financial safety.
- DB-level idempotency via unique keys (`intent_id`, `(exchange, exchange_event_id)`).
- Raw payload persistence for replay/audit and parser evolution safety.
- Asymmetric matching window for clock skew and delayed exchange reporting.

## Run locally

```bash
docker compose up --build
```

Backend API: `http://localhost:8000/docs`  
Frontend: run separately from `frontend` with:

```bash
npm install
npm run dev
```

To use live Binance testnet fills:

```bash
cp .env.example .env
# fill BINANCE_API_KEY and BINANCE_API_SECRET
```

## API surface

- `GET /health/live`, `GET /health/ready`, `GET /metrics`
- `POST /intents`
- `POST /reconcile/run`
- `GET /positions`, `GET /positions/consolidated`
- `GET /reconciliations`, `GET /reconciliations/{id}`
- `GET /alerts`, `GET /alerts/{id}`
- `GET /exchanges/status`
- `GET /stream/overview`

## Testing

```bash
pip install -r requirements.txt
pytest
```

Live smoke check against a running backend:

```bash
python live_smoke_test.py --base-url http://127.0.0.1:8000 --api-key <READONLY_API_KEY>
```

Targeted integration tests:

```bash
pytest -q tests/test_integration_flow.py
```

Matcher latency benchmark (for resume metrics):

```bash
python benchmark_reconcile.py --intents 500 --runs 10
```

You can quote outputs as:
- reconciliation latency p50/p95 in ms
- intents processed per run
- duplicate fill idempotency verified by unique constraint test

## Deploy on Render

This repo includes a Render blueprint at `render.yaml`.

Recommended production-style flow:

1. Create services from `render.yaml` (web + Postgres).
2. Set secret env vars in Render dashboard:
   - `OPERATOR_API_KEY`
   - `READONLY_API_KEY`
   - `BINANCE_API_KEY`
   - `BINANCE_API_SECRET`
3. Keep startup migrations disabled:
   - `RUN_MIGRATIONS_ON_STARTUP=false`
4. Run migrations as an explicit release step:

```bash
python -m alembic upgrade head
```

5. Validate:
   - `GET /health/live` should return 200
   - `GET /health/ready` should return 200 when exchanges and scheduler are healthy

Notes:
- Render Postgres requires SSL; use `DB_REQUIRE_SSL=true`.
- Set `CORS_ALLOWED_ORIGINS` to your frontend domain (comma-separated if multiple).

## Scope notes

- Binance, Coinbase, and Kraken private trade ingestion are live-capable when API credentials are set.
- If exchange credentials are missing, adapters automatically fall back to simulated mode.

## What you need to provide

- Binance Spot Testnet API key and secret with read permissions for account/trade history.
- Coinbase Exchange sandbox key/secret/passphrase (base64 secret expected).
- Kraken API key/secret (base64 secret expected).
- Symbols you want polled in `.env` (`POLL_SYMBOLS`, normalized as `BASE-QUOTE`).
