# 🎯 FaceTrack Pro

> **AI-powered face recognition attendance system with liveness detection**

[![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![InsightFace](https://img.shields.io/badge/InsightFace-0.7.3-orange)](https://github.com/deepinsight/insightface)
[![MediaPipe](https://img.shields.io/badge/MediaPipe-0.10.18-4285F4?logo=google&logoColor=white)](https://mediapipe.dev/)
[![Tests](https://img.shields.io/badge/Tests-105%20passed-brightgreen)](tests/)

---

## 📌 About

FaceTrack Pro records attendance by recognising faces in the browser. Everything that matters for
security happens **on the server**: liveness, recognition and the attendance record itself.

- 🎯 **Face recognition** — InsightFace (ArcFace, 512-dim embeddings used for matching)
- 🛡️ **Liveness challenge** — blink + a *random* head-turn direction + face sharpness, per connection
- 🔐 **Admin panel** — individual Owner / HR / Auditor accounts, role checks, audit history
- 🖼️ **Registration photo** — admins can see the photo a user registered with (optional, deletable)
- 🧑‍💼 **Safe registration** — liveness → one-time server token → *pending* account → admin approves
- 🐳 **Docker ready**, ✅ **105 automated tests**

> ⚠️ The liveness check raises the bar against printed photos and simple replays, but it is
> software-only (no depth/IR sensor). Do not rely on it alone for high-security use.

## 🚀 Quick start

**Prerequisites:** Python **3.11**, a webcam. On Windows, `insightface` compiles a small extension, so
install the *Microsoft C++ Build Tools* first if `pip` complains.

```bash
git clone https://github.com/AMIasakri/FaceTrack_Pro.git
cd FaceTrack_Pro

python -m venv venv
venv\Scripts\activate            # Windows
# source venv/bin/activate       # Linux / macOS

pip install -r requirements.txt  # (use requirements-dev.txt to also get pytest/ruff/black/mypy)

copy .env.example .env           # Windows   (Linux/macOS: cp .env.example .env)
# edit .env: set ADMIN_PASSWORD (min 12 chars) and TIMEZONE

alembic upgrade head
python -m uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000** (the first start downloads the ~15 MB `buffalo_sc` model).

| Page | URL |
|---|---|
| Home | `/static/index.html` (also `/`) |
| Check in / out | `/static/login.html` |
| Register | `/static/signup.html` |
| Admin panel | `/static/admin.html` |
| API docs (DEBUG only) | `/docs` |

The browser only allows camera access on `http://localhost` / `127.0.0.1` or over **HTTPS**.

## 🔄 How it works

1. **Register** – the browser streams frames to `/ws/liveness`. After blink + head turn, the page
   asks the user to face the camera and hold still while the server captures a sharp profile photo.
   The server stores the verified face in memory and returns a one-time token. The form posts the
   token plus name/e-mail/ID to `POST /api/v1/signup`. The account is *pending* until an admin
   approves it.
2. **Check in / out** – the browser streams frames to `/ws/recognize`. After the liveness checklist
   the server checks that the same single face was present all along, matches it against active
   users and **records the attendance itself** (5-minute duplicate cooldown).
3. **Admin** – `/static/admin.html`: overview with a 7-day chart, filterable attendance table,
   user search / approve / disable / delete, and CSV export.

## ⚙️ Configuration (`.env`)

See [`.env.example`](.env.example) for every option. The bootstrap `ADMIN_EMAIL` and
`ADMIN_PASSWORD` create the first Owner once; after that, administrators are managed in the panel.
Use a unique password of at least 12 characters.

| Variable | Purpose |
|---|---|
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | First Owner bootstrap credentials; not used for later admin logins |
| `JWT_SECRET_KEY` | Token signing key. Empty = random per start |
| `DATABASE_URL`, `AUTO_CREATE_SCHEMA` | SQLite for local development; production Compose uses PostgreSQL and Alembic |
| `TIMEZONE` | IANA zone for "today", daily stats, CSV (data is stored in UTC) |
| `AUTO_APPROVE_SIGNUPS` | `True` skips admin approval |
| `STORE_FACE_PHOTOS` | `False` = keep only the embedding, no photo is stored |
| `FACE_SIMILARITY_THRESHOLD` | Match strictness (default 0.5) |
| `LIVENESS_TEXTURE_MIN`, `LIVENESS_TURN_THRESHOLD` | Tune if your webcam fails the checklist |
| `DEBUG` | `False` in production: hides `/docs` and refuses weak secrets |

### Administrator roles

| Role | Access |
|---|---|
| Owner | All HR and reporting actions, manage administrator accounts, inspect audit history |
| HR | Approve/manage users, view and export attendance, manage registration photos |
| Auditor | Read-only dashboard, users, attendance and reports; no profile-photo access |

Each administrator has an individual password. New administrators are created by an Owner and can
change their password from **My account**. Disabling an account takes effect immediately, and
changing its password invalidates existing tokens.

To recover an Owner account from a trusted machine, run
`python scripts/reset_admin_password.py owner@company.example` after configuring the production
`DATABASE_URL`; the command prompts for a new password and revokes existing sessions.

### Company calendar

Owners and HR staff can use the **Calendar** tab to enter approved leave date ranges for individual
active employees, maintain company holidays, and edit the weekly schedule. The default work week is
Saturday through Wednesday, 08:00–14:00 in the configured `TIMEZONE`. Leave records intentionally
do not collect a reason. The calendar records dates only; it does not yet calculate absences,
penalties, or automatic account archiving.

## 🔌 API (admin endpoints need `Authorization: Bearer <token>`)

| Method | Path | |
|---|---|---|
| POST | `/api/v1/auth/login` | Get an admin token (rate limited) |
| POST | `/api/v1/signup` | Redeem a liveness token, create a pending user |
| GET | `/api/v1/admin/stats` | Dashboard numbers |
| GET | `/api/v1/admin/users?status=&q=&page=` | Users (search, filter, pagination) |
| PATCH / DELETE | `/api/v1/admin/users/{id}` | Approve / disable / edit / delete |
| GET | `/api/v1/admin/attendance?date_from=&date_to=&user_id=&check_type=` | Attendance records |
| GET | `/api/v1/admin/attendance/export.csv` | CSV export |
| GET / DELETE | `/api/v1/admin/users/{id}/photo` | View / delete the registration photo (admin only) |
| DELETE | `/api/v1/admin/attendance/{id}` | Delete a record |
| GET / POST | `/api/v1/admin/admin-accounts` | Owner-only administrator account management |
| PATCH | `/api/v1/admin/admin-accounts/{id}` | Enable, disable or change an administrator role |
| GET | `/api/v1/admin/audit-logs` | Owner-only audit history |
| GET | `/api/v1/admin/calendar` | HR-only leave and holiday entries for a date range |
| PUT | `/api/v1/admin/calendar/settings` | Update company work days and hours |
| POST | `/api/v1/admin/calendar/leaves` | Add an HR-managed employee leave entry |
| DELETE | `/api/v1/admin/calendar/leaves/{id}` | Remove an employee leave entry |
| POST | `/api/v1/admin/calendar/holidays` | Add a company holiday |
| DELETE | `/api/v1/admin/calendar/holidays/{id}` | Remove a company holiday |
| POST | `/api/v1/auth/password` | Change password; invalidates previous tokens |
| WS | `/ws/liveness`, `/ws/recognize?check_type=check_in\|check_out` | Camera sessions |

## 🧪 Tests & code quality

```bash
pip install -r requirements-dev.txt
pytest                      # no camera or model download needed
ruff check app tests
black --check app tests
mypy app --ignore-missing-imports
```

## 🐳 Docker

```bash
cp .env.example .env        # set ADMIN_PASSWORD (12+ chars), JWT_SECRET_KEY and POSTGRES_PASSWORD
# Generate a URL-safe database password: python -c "import secrets; print(secrets.token_hex(32))"
python scripts/generate_production_secrets.py
cd docker
docker compose --env-file ../.env up --build
```

Production Compose uses PostgreSQL, runs Alembic migrations before starting the API, persists
PostgreSQL and application data in volumes, and keeps the API and database ports inside Docker.
Caddy terminates HTTPS; its ports bind to `PUBLISH_ADDRESS`, which defaults to `127.0.0.1`.
Local Python development continues to use SQLite.

### Company intranet

For staff or kiosks on the company network:

1. Set `DOMAIN` to the DNS name staff will use and set `PUBLISH_ADDRESS` to the server's fixed
   private LAN IP (for example `10.20.0.15`), not `0.0.0.0`. Keep the default loopback address for
   a single-computer installation.
2. Make the company DNS name resolve to that LAN IP. Configure Caddy with a certificate trusted by
   the staff browsers; public DNS names can use Caddy's automatic HTTPS when certificate validation
   is reachable, while private names need a company-trusted certificate authority.
3. Restrict inbound ports 80 and 443 to the company network using the server firewall. Do not expose
   the API, PostgreSQL, or Redis ports directly.
4. Start the stack and verify `https://<DOMAIN>/health` and `https://<DOMAIN>/ready` from a staff
   device. The browser camera requires HTTPS outside localhost.

The Compose file publishes only the proxy on the selected host address. This configuration still
needs validation on the company's server, including DNS, certificate trust, firewall rules, and
camera access from the actual kiosk browsers.

Production Compose defaults to two application workers, PostgreSQL/Redis-backed coordination,
bounded database pooling, per-IP HTTP limits, a 2 MB HTTP payload ceiling, and a configurable
WebSocket session ceiling. Keep `DEBUG=False`, set `UVICORN_WORKERS` according to tested CPU/memory
capacity, and enforce final proxy/TLS/firewall limits at the infrastructure boundary.

## 💾 Encrypted database and photo backups

Backups contain the PostgreSQL database and registration photos, encrypted together with
AES-256-GCM. The Compose backup service schedules a run at midnight in `TIMEZONE`, retains encrypted
archives for 90 days, and does not store the encryption key in the archive or repository.

Generate the key once and place it in a protected location outside the repository:

```bash
python scripts/create_backup_key.py /secure/facetrack/backup.key
install -d -m 700 secrets backups
install -m 600 /secure/facetrack/backup.key secrets/backup.key
```

The key is exactly 32 random bytes. Copy it to `secrets/backup.key` for Compose and restrict its file
permissions to its owner (`chmod 600` on Linux). Configure `BACKUP_UID` and `BACKUP_GID` in `.env`
to match the key and backup-directory owner when using Compose, and keep a protected offline copy.
**Losing the key makes every backup unrecoverable.** The application container does not receive the
key.

With Docker Compose, install the key at `secrets/backup.key`, then start the scheduler profile:

```bash
docker compose -f docker/docker-compose.yml --env-file .env --profile backup up -d --build
```

The backup service reads `data/faces` and writes encrypted archives to `backups/`. For a manual
backup outside Compose, provide a PostgreSQL `DATABASE_URL` and the key:

```bash
DATABASE_URL="postgresql+psycopg://user:DB_PASSWORD@db:5432/facetrack" \
  python scripts/backup_database.py --key-file /secure/facetrack/backup.key
```

Restore only after stopping application writes and taking a fresh backup. For a Compose restore,
keep the healthy database running, stop the application and scheduler, then run the one-off backup
image with read/write photo access:

```bash
docker compose -f docker/docker-compose.yml --env-file .env stop facetrack backup
docker compose -f docker/docker-compose.yml --env-file .env --profile restore run --rm \
  restore scripts/restore_database.py \
  /app/backups/facetrack-YYYYMMDD-HHMMSS-ffffff.ftbak \
  --key-file /run/secrets/backup_key --photos-dir /app/data/faces --confirm RESTORE
docker compose -f docker/docker-compose.yml --env-file .env start facetrack backup
```

The restore validates the encryption authentication tag and archive paths before it replaces the
database, and stages photos before swapping them into place. Store archives off-host as well, and
perform a real restore drill before relying on backups in production. Linux hosts must set
`BACKUP_UID` and `BACKUP_GID` to an account that can read the key and photos and write `backups/`.

## 🔄 SQLite to PostgreSQL migration

Take a fresh backup, stop writes, and dry-run the migration:

```bash
python scripts/migrate_sqlite_to_postgres.py \
  --source sqlite:///./data/facetrack.db \
  --target "postgresql+psycopg://facetrack:DB_PASSWORD@127.0.0.1:5432/facetrack" \
  --dry-run
```

Run the migration with explicit confirmation:

```bash
python scripts/migrate_sqlite_to_postgres.py \
  --source sqlite:///./data/facetrack.db \
  --target "postgresql+psycopg://facetrack:DB_PASSWORD@127.0.0.1:5432/facetrack" \
  --copy-photos \
  --confirm MIGRATE
```

The migration is idempotent and preserves source IDs where possible. It does not delete the SQLite
database or existing PostgreSQL data. Verify counts and sign in with the migrated admin accounts
before routing production kiosks to PostgreSQL.

## 🛡️ Security notes & limitations

- `/health` is a liveness check; `/ready` checks PostgreSQL/SQLite and configured Redis before
  sending traffic. Monitor `/ready` for service availability without exposing connection details.

- Use the included Redis service for shared enrollment, login and attendance coordination.
  Set `REDIS_PASSWORD` and keep Redis on the private Docker network. Local SQLite development
  uses the existing in-memory implementations and should remain single-process.
- Behind a reverse proxy, configure trusted client IP handling at the proxy/network layer; do not
  blindly trust forwarded IP headers from clients.
- Deleting a user permanently deletes their embedding, photo and attendance history.
- Archiving a user removes their embedding and registration photo but keeps their identity and
  attendance history. Archived users are excluded from recognition and cannot be reactivated from
  the user editor.
- Registration photos (`data/faces/<id>.jpg`, max 480 px) are only served to admins and never as static files. Set `STORE_FACE_PHOTOS=False` to store no photos; users registered before this feature have none.
- Biometric data is personal data: get consent and follow your local regulations.
- Liveness is software-only and is not certified anti-spoofing. Do not treat it as sole proof for
  high-stakes attendance without a separate approved PAD/hardware or human-verification control.
- Company use needs an approved biometric-data purpose, notice/consent process, retention schedule,
  access review and backup/restore procedure. These depend on local law and company policy.

## 📁 Project structure

```
app/
  api/        auth, signup, admin, ws_session (shared), liveness_ws, recognize_ws, deps
  core/       face_recognition, liveness, security, time_utils
  models/     users, attendance, admins, company calendar
  services/   matching, attendance, enrollment, admin accounts
  schemas/    API request and response schemas
  db/         database connection and sessions
  config.py   environment-based application settings
  main.py     FastAPI application
frontend/     index, login (check-in), signup, admin  + styles.css, common.js, liveness-client.js
migrations/   Alembic schema history
tests/        tests          scripts/  CLI tools      docker/  Dockerfile + compose
```

## 📄 License

This project is licensed under the MIT License. See [LICENSE](LICENSE).

## 🚀 Releases

Push a semantic version tag to publish a Docker image and GitHub Release:

```bash
git tag v0.3.0
git push origin v0.3.0
```

The release workflow validates Docker Compose, starts PostgreSQL/Redis/Caddy, checks `/health`,
publishes `ghcr.io/AMIasakri/FaceTrack_Pro`, and creates GitHub release notes. The workflow is
defined in [`.github/workflows/release.yml`](.github/workflows/release.yml).
