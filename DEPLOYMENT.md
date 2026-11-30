# PythonAnywhere Deployment

Deploy the WMS as a **single web app**: the built React SPA is served by
WhiteNoise from the **same origin** as the Django API, so no CORS is needed
and the refresh cookie works with `Secure=True, SameSite=Lax` over HTTPS.

## 1. Push both repos to GitHub (public)

The brief requires two public repositories. Push them, then clone on
PythonAnywhere.

## 2. Bash console — clone + build

```bash
cd ~
git clone https://github.com/<org>/aeonscan-api.git
git clone https://github.com/<org>/aeonscan-frontend.git

# Frontend build (install Node via nvm if not already present)
cd ~/aeonscan-frontend
npm install
npm run build          # .env.production sets a same-origin (empty) API base
```

## 3. Backend virtualenv + deps

```bash
cd ~/aeonscan-api
# Use the newest Python PythonAnywhere offers (3.12 or 3.13; Django 6.1 needs 3.12+)
mkvirtualenv --python=/usr/bin/python3.12 aeonscan
pip install -r requirements.txt
```

## 4. Backend `.env`

Create `~/aeonscan-api/.env` (do not commit real secrets):

```ini
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=hridaykeswani.pythonanywhere.com
DJANGO_SECRET_KEY=<long random secret>
CORS_ALLOWED_ORIGINS=https://hridaykeswani.pythonanywhere.com
AUTH_COOKIE_SECURE=True
AUTH_COOKIE_SAMESITE=Lax
SQLITE_PATH=/home/hridaykeswani/aeonscan-api/db.sqlite3
SPA_DIST_DIR=/home/hridaykeswani/aeonscan-frontend/dist
EVAL_ADMIN_USERNAME=demo_admin
EVAL_ADMIN_PASSWORD=<12-128 char password>
EVAL_AUDITOR_USERNAME=demo_auditor
EVAL_AUDITOR_PASSWORD=<12-128 char password>
EVAL_TECHNICIAN_USERNAME=demo_technician
EVAL_TECHNICIAN_PASSWORD=<12-128 char password>
```

## 5. Migrate + seed

```bash
cd ~/aeonscan-api
python manage.py migrate --noinput
python manage.py seed_demo
```

## 6. Web app (Web tab)

1. **Add a new web app** → **Manual configuration** → Python 3.12 (or 3.13).
2. Set the **virtualenv** path to the one from step 3.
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

4. **No static-files mapping is needed** — WhiteNoise serves the SPA.
5. Click **Reload**.

## 7. Verify

- `https://hridaykeswani.pythonanywhere.com/health/` → `{"status": "ok"}`
- `https://hridaykeswani.pythonanywhere.com/` → the SPA; log in with a demo
  account.

## Notes

- Python 3.14 is used locally; PythonAnywhere may top out at 3.12/3.13 — the
  code is compatible with 3.12+.
- SQLite lives on PythonAnywhere's persistent filesystem (not ephemeral).
- Free tier has one web app, so UI and API share one origin (as configured).
