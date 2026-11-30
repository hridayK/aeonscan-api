# Warehouse Management System — Design and Specification

## 1. Overview

The warehouse is a 5x5 grid.
The columns are A to E.
The rows are 1 to 5.
A1 is the transfer point.
Pallets enter and leave the warehouse at A1.
The other 24 locations are storage locations.
Each storage location holds one pallet.
A shuttle moves pallets between A1 and the storage locations.
All operations complete immediately.
There is no hardware.

There are three roles:

- Admin
- Auditor (read-only)
- Technician (load and unload)

## 2. Architecture

The frontend is React and TypeScript (Vite).
The backend is a Django REST Framework API.
The database is SQLite for local use.
The database is a relational database when hosted.
The system uses JWT for authentication.

## 3. Data model

There are 6 tables.

| Table | Fields | Notes |
| --- | --- | --- |
| User | role (ADMIN/AUDITOR/TECHNICIAN) | Remove access sets is_active to False. |
| Location | grid_id (PK), is_transfer_point, row, col | row and col are stored. grid_id = col + row. |
| Pallet | pallet_number (unique), barcode (unique), item_name, quantity, location, loaded_by, created_at | location is OneToOne. One location holds one pallet. |
| Shuttle | id (=1), status, battery_percentage, updated_at | There is one shuttle. |
| PalletEvent | action, pallet_number, location_grid_id, performed_by, timestamp | This table records each load and unload. |
| OccupancyHistory | date (PK), occupied_count, free_count | This table feeds the 7-day chart. |

History:

- PalletEvent records each load and unload.
- OccupancyHistory stores one value per day.
- The value is the occupied count at the last event of that day.
- The past 6 days use sample data.
- Today updates on each load and unload.
- Capacity is 24 storage locations.
- free_count = 24 - occupied_count.

## 4. API contract

| Endpoint | Method | Role | Body -> Response |
| --- | --- | --- | --- |
| /api/auth/login/ | POST | Any | username, password -> access token in JSON + refresh token in HttpOnly cookie |
| /api/auth/refresh/ | POST | Any | refresh cookie -> rotated access token (old refresh is blacklisted) |
| /api/auth/logout/ | POST | Any | blacklists the refresh cookie and clears it |
| /api/locations/ | GET | Any (auth) | 25 locations with nested pallet and reservation state |
| /api/locations/{grid_id}/reserve/ | POST | Tech/Admin | hold a storage cell for 60s -> 200, or 409 if held by another user |
| /api/locations/{grid_id}/release/ | POST | Tech/Admin | release the caller's lease early -> 200 |
| /api/pallets/load/ | POST | Tech/Admin | pallet_number, barcode, item_name, quantity, destination_grid_id -> 201 |
| /api/pallets/unload/ | POST | Tech/Admin | location_grid_id -> 200 |
| /api/shuttle/ | GET | Any (auth) | id, status, battery_percentage |
| /api/stats/ | GET | Auditor/Admin | current_occupied, current_free, capacity, history[7] |
| /api/events/ | GET | Auditor/Admin | audit trail; filters: action, location (repeatable), search, user, date_from, date_to |
| /api/users/ | GET/POST | Admin | list or create users |
| /api/users/{id}/ | PATCH | Admin | set role, reset password |
| /api/users/{id}/deactivate/ | POST | Admin | remove access |
| /health/ | GET | none | 200 |

## 5. Authentication and RBAC

The system uses JWT access tokens and rotating refresh tokens stored in an
HttpOnly cookie. The access token contains the role, username and user_id.
Permissions read the live role from the database, so a role change takes effect
immediately on the API; the frontend's cached role claim can stay stale until
the access token expires.

The permission classes are:

- IsAdminOrTechnician: load and unload
- IsAdminOrAuditor: stats
- IsAdmin: user management

The frontend checks the role from the token.

## 6. Workflows

Map:

- The frontend fetches /api/locations/ when the component loads.
- It polls every 5 seconds.
- It shows 3 states: A1 transfer point, free, and occupied.
- It uses color and text or icons.

Load:

- The technician enters the pallet number, barcode, item name, quantity, and destination.
- The system sends POST /api/pallets/load/.
- The system returns 201.
- The frontend shows a message and refreshes the map.

Unload:

- The technician selects an occupied location.
- The system sends POST /api/pallets/unload/.
- The system returns 200.
- The frontend refreshes the map.

## 7. Concurrency

Double-book (load):

- Use transaction.atomic() and select_for_update() (a real row lock on relational DBs, a no-op on SQLite).
- The OneToOne UNIQUE constraint on Pallet.location is the backstop; catch IntegrityError and OperationalError (SQLite write lock) as 409.
- A per-cell in-process lock serializes reservations against loads/unloads in a single worker.

Ghost unload:

- Use filter().first() inside a transaction.
- If the pallet is gone, return 400 "Location is already empty".

Grid selection lease (in-memory):

- POST /api/locations/{grid_id}/reserve/ holds a cell for WAREHOUSE_RESERVATION_TTL seconds (default 60).
- Stored in Django's local-memory cache (single process); swapping CACHES to Redis needs no code changes.
- Another user reserving, loading, or unloading that cell gets 409 until the lease expires or is released.
- A successful load/unload by the holder consumes the lease; leases expire on their own.
- GET /api/locations/ exposes reserved_by and reserved_until so the UI can show the state.

Client sync:

- The frontend updates optimistically.
- On a concurrency error, it reverts the state and refreshes.

## 8. Validation and assumptions

- quantity must be more than 0.
- battery_percentage must be between 0 and 100.
- pallet_number and barcode must be unique.
- A1 is not a valid load destination.
- Unload removes the pallet from stock.

## 9. Evaluation and deployment contract

The API reads these environment variables:

- SQLITE_PATH
- DJANGO_ALLOWED_HOSTS
- CORS_ALLOWED_ORIGINS
- EVAL_ADMIN_USERNAME, EVAL_ADMIN_PASSWORD
- EVAL_AUDITOR_USERNAME, EVAL_AUDITOR_PASSWORD
- EVAL_TECHNICIAN_USERNAME, EVAL_TECHNICIAN_PASSWORD
- WAREHOUSE_RESERVATION_TTL (default 60)
- AUTH_COOKIE_SECURE, AUTH_COOKIE_SAMESITE

The demo accounts are:

- demo_admin
- demo_auditor
- demo_technician

The seed_demo command creates these accounts.
It reads the EVAL_* variables.
The repository does not contain real passwords.

Conventions:

- manage.py migrate --noinput must work. evaluation.json runs it before seed_demo.
- runserver 127.0.0.1:<port> --noreload must work.
- evaluation.json has setup_commands and ready_path.
- /health/ returns 200 without authentication.

## 10. Global features

- i18n: react-i18next and local JSON dictionaries.
- Theming: light and dark mode.
- Responsive: works on desktop, tablet, and mobile.
- Accessibility: color is not the only indicator. Use ARIA roles. Use keyboard navigation. Use focus traps. A hidden table mirrors the chart data.

## 11. Testing

Backend:

- `python manage.py test warehouse` covers reservations, validation, number generation and derived capacity.
- Do not embed credentials.

Frontend (separate repository):

- Use Playwright for end-to-end tests (`npm test`, Chromium, JSON reporter).
- Read EVAL_* and API_BASE_URL; do not embed credentials.

## 12. Trade-offs and deferred work

- History uses a daily snapshot and sample data.
- Shuttle status is read-only.
- No movement animation. No hardware.
- Grid reservations live in the local-memory cache (single process); multi-worker hosting needs CACHES switched to Redis/Memcached.
