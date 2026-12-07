# QuickBasket Unified Backend

Single FastAPI service that combines the three existing backends:
- **Admin API** (sync SQLAlchemy / psycopg) — mounted at `/api/v1/admin/*`
- **Customer Mobile API** (sync SQLAlchemy / psycopg) — mounted at `/api/v1/mobile/*`
- **Customer Web API** (async SQLAlchemy / asyncpg, websockets/Socket.IO) — mounted at `/api/v1/web/*`

This keeps the original code running without behavior drift by mounting each surface under its own prefix while exposing one URL/port.

## Run

```bash
cd quickbasket-backend
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # edit DB URLs/secrets
uvicorn app.main:socket_app --host 0.0.0.0 --port 8000 --reload
```

> Use `app.main:socket_app` (not `app.main:app`) so Socket.IO/WebSocket tracking works.

## Endpoints

- Unified docs: `http://localhost:8000/docs`
- Health: `http://localhost:8000/health` and `http://localhost:8000/api/v1/health`
- Admin: `http://localhost:8000/api/v1/admin/...` (e.g. `/api/v1/admin/auth/login`)
- Mobile: `http://localhost:8000/api/v1/mobile/...` (e.g. `/api/v1/mobile/auth/otp/request`)
- Web: `http://localhost:8000/api/v1/web/...` (e.g. `/api/v1/web/auth/otp/request`)

## Structure

```
quickbasket-backend/
  app/
    main.py                  # single entrypoint (mounts all 3 surfaces)
    config.py                # unified settings
    core/                    # shared security/permissions/exceptions
    database/                # connection/base/seed wrappers
    api/v1/                  # router placeholders (mounting in main.py)
    modules/
      admin/                 # original admin_api/app (imports rewritten)
      mobile/                # original Customer_Mobile_API/app
      web/                   # original customer_web_api/app
    websocket/               # tracking (re-exports web socket managers)
    workers/                 # background worker placeholders
    utils/                   # shared helpers
  docs/database_schema/      # DB schema + table list
```

## Notes / integration choices

- The three original services use **different DB drivers and auth models** (admin JWT int subject, mobile/web customer JWTs, sync vs async). They are mounted side-by-side to avoid breaking contracts. A later refactor can converge them into shared `modules/*` domain packages.
- DB tables overlap across services (e.g. `orders`, `products`, `customers`, `addresses`). **Do not auto-drop/recreate** in production; use Alembic migrations against the canonical schema. See `docs/database_schema/SCHEMA.md`.
- Web realtime uses Socket.IO; run with `socket_app`.
