# PETINO Backend — Phase 1

FastAPI + SQLAlchemy 2 async + PostgreSQL + Pydantic v2 + JWT.

## Requirements

- Python 3.11+ (the pinned SQLAlchemy release also accommodates the project's Python 3.14 environment)
- Docker Compose
- PostgreSQL 16 via Docker

## Run (Linux / WSL)

1. Start PostgreSQL: `docker compose up -d`
2. Create and activate a virtual environment:
   `python -m venv venv && source venv/bin/activate`
3. Install dependencies: `python -m pip install -r requirements.txt`
4. Apply migrations: `python -m alembic upgrade head`
5. Optional demo data: `python -m scripts.seed`
6. Start the API: `uvicorn app.main:app --reload --port 8000`
7. Open `http://localhost:8000/docs`

For Windows PowerShell, activate with `venv\Scripts\Activate.ps1`.

## Environment

Copy `.env.example` to `.env` and set a unique `JWT_SECRET`. Keep `.env` out of source control and ZIP uploads.

The default local PostgreSQL connection is configured in `.env.example`. If port 5432 is occupied, change the host mapping in `docker-compose.yml` and update `DATABASE_URL` in `.env`. Slot and hold comparisons use the API host's local clock, so configure its timezone for the center operating region.

## Authentication

Swagger uses HTTP Bearer authentication. First call `POST /api/v1/auth/login` with JSON:

```json
{
  "identifier": "admin",
  "password": "Admin@123"
}
```

Copy `access_token`, click **Authorize**, and paste the token. The API does not use OAuth2 form login.

The seed users and sample records are defined in `scripts/seed.py`. Existing users are not overwritten; if you already created `admin` with the earlier local seed, its existing password/email remain unchanged. Center phone/address fields are demo placeholders and should be replaced before using the sample centers.

## Mock payment

The frontend handles `/mock-gateway?reservation_id=X&token=Y` and calls `POST /api/v1/reservations/{id}/verify-payment`. In Phase 1 the mock token is intentionally not persisted or verified. A Payment row is created only after a successful callback (including a late callback that requires a refund).

## Tests and verification

Run the built-in tests with:

```bash
python -m unittest discover -s tests -v
```

The tests cover schema validation and pure reservation rules. Database concurrency and end-to-end flows still need to be run against PostgreSQL; SQLite is intentionally not used.
