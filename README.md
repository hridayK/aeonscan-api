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

Copy `.env.example` to `.env` for local testing. Use placeholder values only.

## Demo accounts

| Username | Role |
| --- | --- |
| demo_admin | Admin |
| demo_auditor | Auditor |
| demo_technician | Technician |

The passwords are not stored in this repository.

## Health check

`GET /health/` returns 200 without authentication.

## Evaluation

- `evaluation.json` sets the environment, the seed command, and the ready path.
- The readiness path is `/health/`.
