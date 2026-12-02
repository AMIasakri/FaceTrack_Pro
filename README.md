# 🎯 FaceTrack Pro

> **AI-powered face recognition attendance system with liveness detection**

[![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![InsightFace](https://img.shields.io/badge/InsightFace-0.7.3-orange)](https://github.com/deepinsight/insightface)
[![MediaPipe](https://img.shields.io/badge/MediaPipe-0.10.14-4285F4?logo=google&logoColor=white)](https://mediapipe.dev/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)
[![Tests](https://img.shields.io/badge/Tests-90%20passed-brightgreen)](tests/)

---

## 📌 About

FaceTrack Pro records attendance by recognising faces in the browser. Everything that matters for
security happens **on the server**: liveness, recognition and the attendance record itself.

- 🎯 **Face recognition** — InsightFace (ArcFace, 512-dim embeddings used for matching)
- 🛡️ **Liveness challenge** — blink + a *random* head-turn direction + face sharpness, per connection
- 🔐 **Admin panel** — JWT login, dashboard, attendance history, user approval, CSV export
- 🖼️ **Registration photo** — admins can see the photo a user registered with (optional, deletable)
- 🧑‍💼 **Safe registration** — liveness → one-time server token → *pending* account → admin approves
- 🐳 **Docker ready**, ✅ **90 automated tests**

> ⚠️ The liveness check raises the bar against printed photos and simple replays, but it is
> software-only (no depth/IR sensor). Do not rely on it alone for high-security use.

## 🚀 Quick start

**Prerequisites:** Python **3.11**, a webcam. On Windows, `insightface` compiles a small extension, so
install the *Microsoft C++ Build Tools* first if `pip` complains.

```bash
git clone https://github.com/AMIasakri/FaceTrack-Pro.git
cd FaceTrack-Pro

python -m venv venv
venv\Scripts\activate            # Windows
# source venv/bin/activate       # Linux / macOS

pip install -r requirements.txt  # (use requirements-dev.txt to also get pytest/ruff/black/mypy)

copy .env.example .env           # Windows   (Linux/macOS: cp .env.example .env)
# edit .env: set ADMIN_PASSWORD (min 8 chars) and TIMEZONE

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

See [`.env.example`](.env.example) for every option. The important ones:

| Variable | Purpose |
|---|---|
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Admin login. Empty password = login disabled |
| `JWT_SECRET_KEY` | Token signing key. Empty = random per start |
| `TIMEZONE` | IANA zone for "today", daily stats, CSV (data is stored in UTC) |
| `AUTO_APPROVE_SIGNUPS` | `True` skips admin approval |
| `STORE_FACE_PHOTOS` | `False` = keep only the embedding, no photo is stored |
| `FACE_SIMILARITY_THRESHOLD` | Match strictness (default 0.5) |
| `LIVENESS_TEXTURE_MIN`, `LIVENESS_TURN_THRESHOLD` | Tune if your webcam fails the checklist |
| `DEBUG` | `False` in production: hides `/docs` and **refuses to start** with weak secrets |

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
| WS | `/ws/liveness`, `/ws/recognize?check_type=check_in\|check_out` | Camera sessions |

## 🧪 Tests & code quality

```bash
pip install -r requirements-dev.txt
pytest                      # 90 tests, no camera or model download needed
ruff check app tests
black --check app tests
mypy app --ignore-missing-imports
```

## 🐳 Docker

```bash
cp .env.example .env        # set ADMIN_PASSWORD and JWT_SECRET_KEY (DEBUG is forced to False)
cd docker
docker compose up --build   # http://localhost:8000
```

`data/` (database, models, logs) is a volume. Browsers need HTTPS for the camera on any
non-localhost address, so put a reverse proxy (Caddy / nginx) with TLS in front.

## 🛡️ Security notes & limitations

- Run **one** server process: enrollment tokens and the login limiter are in memory.
- Behind a reverse proxy, the login rate limiter sees the proxy's IP.
- Deleting a user permanently deletes their embedding, photo and attendance history.
- Registration photos (`data/faces/<id>.jpg`, max 480 px) are only served to admins and never as static files. Set `STORE_FACE_PHOTOS=False` to store no photos; users registered before this feature have none.
- Biometric data is personal data: get consent and follow your local regulations.
- SQLite is fine for small teams; migrate to PostgreSQL (and Alembic) before scaling.

## 📁 Project structure

```
app/
  api/        auth, signup, admin, ws_session (shared), liveness_ws, recognize_ws, deps
  core/       face_recognition, liveness, security, time_utils
  services/   matching, attendance, enrollment
  models/ schemas/ db/ config.py main.py
frontend/     index, login (check-in), signup, admin  + styles.css, common.js, liveness-client.js
tests/        90 tests      scripts/  CLI tools      docker/  Dockerfile + compose
```

## 📄 License

MIT — see [LICENSE](LICENSE).
