# PythonAnywhere Deployment (API only, cross-origin)

The **API** is hosted on PythonAnywhere at
`https://hridaykeswani.pythonanywhere.com`. The **frontend** runs separately —
locally (`npm run dev`) or on another host — and calls the API cross-origin.

## 1. Push both repos to GitHub (public)

The brief requires two public repositories. Push them, then clone the API on
PythonAnywhere.

## 2. Bash console — clone + virtualenv

```bash
cd ~
git clone https://github.com/<org>/aeonscan-api.git

cd ~/aeonscan-api
# Python 3.13 (Django 6.1 needs 3.12+)
mkvirtualenv --python=/usr/bin/python3.13 aeonscan
pip install -r requirements.txt
```

## 3. Backend `.env`

Create `~/aeonscan-api/.env` (do not commit real secrets):

```ini
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=hridaykeswani.pythonanywhere.com

# FRONTEND origin(s). Add your hosted frontend URL here when you deploy it.
CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

# Cross-site refresh cookie.
AUTH_COOKIE_SECURE=True
AUTH_COOKIE_SAMESITE=None

SQLITE_PATH=/home/hridaykeswani/aeonscan-api/db.sqlite3

DJANGO_SECRET_KEY=<long random secret>
EVAL_ADMIN_USERNAME=demo_admin
EVAL_ADMIN_PASSWORD=<12-128 char password>
EVAL_AUDITOR_USERNAME=demo_auditor
EVAL_AUDITOR_PASSWORD=<12-128 char password>
EVAL_TECHNICIAN_USERNAME=demo_technician
EVAL_TECHNICIAN_PASSWORD=<12-128 char password>
```

## 4. Migrate + seed

```bash
cd ~/aeonscan-api
python manage.py migrate --noinput
python manage.py seed_demo
```

## 5. Web app (Web tab)

1. **Add a new web app** → **Manual configuration** → Python 3.13.
2. Set the **virtualenv** path to the one from step 2.
3. Edit the **WSGI file** to:

```python
import os
import sys

path = '/home/hridaykeswani/aeonscan-api'
if path not in sys.path:
    sys.path.append(path)

os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```

4. Click **Reload**.

## 6. Frontend

Build (or run) the frontend pointing at the hosted API:

```bash
# local dev
cd ~/aeonscan-frontend
VITE_API_BASE_URL=https://hridaykeswani.pythonanywhere.com npm run dev

# production build (committed .env.production already sets it)
npm run build
```

## 7. Verify

- `https://hridaykeswani.pythonanywhere.com/health/` → `{"status": "ok"}`
- Log in from the frontend with a demo account.

## Notes

- **CORS**: `CORS_ALLOWED_ORIGINS` lists the frontend origin (specific origins,
  not `*`, because `CORS_ALLOW_CREDENTIALS=True`).
- **Cookie**: `AUTH_COOKIE_SAMESITE=None` + `AUTH_COOKIE_SECURE=True` so the
  HttpOnly refresh cookie is sent cross-site over HTTPS.
- SQLite lives on PythonAnywhere's persistent filesystem.
- The backend also contains WhiteNoise + a SPA catch-all (`SPA_DIST_DIR`), which
  are inert for API-only hosting and can be used later if the SPA is served
  from the same origin.
