# AeonScan API

Backend for the Warehouse Management System (WMS).

## Stack

- Python 3.14
- Django 6.1.2
- Django REST Framework
- SimpleJWT (JWT authentication)
- SQLite (local) / relational database (hosted)

## Setup

1. Create a virtual environment:

   ```
   python -m venv venv
   venv\Scripts\Activate.ps1
   ```

2. Install the dependencies:

   ```
   pip install -r requirements.txt
   ```

3. Apply the migrations:

   ```
   python manage.py migrate --noinput
   ```

4. Seed the demo data:

   ```
   python manage.py seed_demo
   ```

5. Run the server:

   ```
   python manage.py runserver 127.0.0.1:8000 --noreload
   ```

## Environment variables

| Variable | Purpose |
| --- | --- |
| SQLITE_PATH | Database file path (default: db.sqlite3) |
| DJANGO_SECRET_KEY | Secret key (default: dev key) |
| DJANGO_DEBUG | True or False (default: True) |
| DJANGO_ALLOWED_HOSTS | Comma-separated allowed hosts |
| CORS_ALLOWED_ORIGINS | Comma-separated allowed origins |
| EVAL_ADMIN_USERNAME / EVAL_ADMIN_PASSWORD | Admin demo account |
| EVAL_AUDITOR_USERNAME / EVAL_AUDITOR_PASSWORD | Auditor demo account |
| EVAL_TECHNICIAN_USERNAME / EVAL_TECHNICIAN_PASSWORD | Technician demo account |
| WAREHOUSE_RESERVATION_TTL | Grid reservation lifetime in seconds (default: 60) |
| AUTH_COOKIE_SECURE | Send the refresh cookie over HTTPS only (default: on when DEBUG is off) |
| AUTH_COOKIE_SAMESITE | Refresh cookie SameSite value (default: Lax) |

Copy `.env.example` to `.env` for local testing. Use placeholder values only.

## Demo accounts

| Username | Role |
| --- | --- |
| demo_admin | Admin |
| demo_auditor | Auditor |
| demo_technician | Technician |

The passwords are not stored in this repository.

## Grid reservations (in-memory)

To stop two technicians working on the same cell at once:

| Endpoint | Role | Effect |
| --- | --- | --- |
| `POST /api/locations/{grid_id}/reserve/` | Admin / Technician | Hold a storage cell for 60 seconds (`WAREHOUSE_RESERVATION_TTL`). Same user re-reserving extends the lease; another user gets `409`. |
| `POST /api/locations/{grid_id}/release/` | Admin / Technician | Release early (only the holder can release; idempotent). |

`GET /api/locations/` includes `reserved_by` and `reserved_until` for each cell.
A load/unload by another user while a lease is active returns `409`; a successful
load/unload by the holder consumes the lease. Leases expire automatically even
if the client disappears.

Reservations use Django's default **local-memory cache**, so they live in the
backend process only. This is sufficient for the single-process
`runserver --noreload` setup used here. For multiple workers, point `CACHES` at
Redis/Memcached — no application code changes needed.

## Health check

`GET /health/` returns 200 without authentication.

## Authentication

`POST /api/auth/login/` returns the access token in JSON and sets the refresh
token as an HttpOnly cookie. `POST /api/auth/refresh/` rotates it and
blacklists the old token; `POST /api/auth/logout/` clears the cookie.

## Evaluation

- `evaluation.json` sets the environment, runs `migrate --noinput` then `seed_demo`, and defines the ready path.
- Placeholder `EVAL_*` credentials are supplied there so the demo accounts are created.
- The readiness path is `/health/`.
- Run the backend tests with `python manage.py test warehouse`.
