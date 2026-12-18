# PayFlow

PayFlow is a beginner-friendly, simulated payment platform API built with **FastAPI**, **SQLAlchemy**, **PostgreSQL**, **HTTPX**, and **Docker**. It is strictly for learning backend APIs, databases, webhooks, and future n8n/CRM integrations—no real payments or customer data are involved.

## Project Structure

```text
payflow/
├── app/
│   ├── main.py                  # FastAPI app, /health check, table startup
│   ├── config.py                # Environment variable settings
│   ├── database.py              # SQLAlchemy engine & per-request DB session
│   ├── models.py                # Merchant, Customer, and Payment ORM tables
│   ├── schemas.py               # Pydantic request/response validation
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── merchants.py         # POST /merchants, GET /merchants
│   │   ├── customers.py         # POST /customers, GET /customers
│   │   └── payments.py          # POST /payments, GET /payments, GET /payments/{id}
│   └── services/
│       ├── __init__.py
│       └── webhook_service.py   # Minimal optional n8n webhook sender
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── render.yaml
├── .env.example
└── .gitignore
```

## Running Locally with Docker

1. Optional: copy `.env.example` to `.env` if you want to customize database credentials or set `N8N_WEBHOOK_URL`:

   ```bash
   cp .env.example .env
   ```

2. Build and start the API and PostgreSQL:

   ```bash
   docker compose up --build
   ```

   *(If using Compose v1, run `docker-compose up --build`.)*

3. Stop the containers:

   ```bash
   docker compose down
   ```

4. Open the API and Swagger docs:
   - API base URL: `http://localhost:8000`
   - Health check: `http://localhost:8000/health`
   - Interactive Swagger UI: `http://localhost:8000/docs`

## Webhook Behavior & Current Limitations

When a payment is created (`POST /payments`), PayFlow saves it to PostgreSQL and, if `N8N_WEBHOOK_URL` is configured, sends a JSON `POST` event (`event_id`, `event_type`, `created_at`, and `data`) with an optional `X-PayFlow-Secret` header. If the webhook endpoint is down, the error is logged without crashing the API.

Intentional starter limitations (not yet implemented):
- Automatic retries or dead-letter handling
- Durable background/queue delivery
- Cryptographic HMAC signature verification
- Idempotency keys

## Preparing for Render Deployment

`render.yaml` defines a Docker web service (`payflow-api`) and a managed PostgreSQL database (`payflow-db`).

Required / optional environment variables on Render:
- `DATABASE_URL` (Required — automatically linked from `payflow-db` when using `render.yaml`, or set manually in the Render dashboard)
- `APP_NAME` (Optional — defaults to `PayFlow API`)
- `N8N_WEBHOOK_URL` (Optional — set when connecting n8n Cloud)
- `N8N_WEBHOOK_SECRET` (Optional — shared header secret for n8n)

**Why SQLite is unsuitable for production on Render:** Render's standard web service filesystem is ephemeral—every redeploy, restart, or scale event wipes local files, which would erase a local `payflow.db` SQLite file. Managed PostgreSQL stores data independently of the app container.
