# FaceTrack Pro

[![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

FaceTrack Pro is a server-side attendance platform based on face recognition and liveness checks.
It combines employee and administrator management, attendance reporting, an internal HR calendar,
encrypted backups, Docker deployment, audit logs, and role-based access control.

If FaceTrack Pro is useful to you, please consider giving the repository a star. Constructive
issues and pull requests are welcome.

---

# English

## Purpose

FaceTrack Pro is designed for internal organizational attendance. Camera frames are processed by
the server, and the server determines liveness, recognition and attendance outcomes. A browser
must not be the final security authority.

## Main features

- Liveness-assisted enrollment, pending accounts and administrator approval
- Face-based check-in and check-out
- Software liveness checks and single-face continuity
- Administrator dashboard, attendance filters and CSV export
- Owner, HR and Auditor roles
- Internal HR calendar, employee leave, company holidays and work schedules
- Audit history and archive/biometric-removal workflows
- PostgreSQL and Redis for Docker Compose deployment
- Encrypted database/photo backups with scheduled retention and restore tools
- Health and readiness endpoints
- CI and Docker workflows

## Technology stack

| Area | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, Pydantic, SQLAlchemy and Alembic |
| Databases | SQLite for local development; PostgreSQL in Compose |
| Face recognition | InsightFace and 512-dimensional ArcFace embeddings |
| Camera/liveness | MediaPipe and OpenCV |
| Coordination | Redis |
| Frontend | HTML, CSS and plain JavaScript |
| Proxy/deployment | Caddy and Docker Compose |
| Authentication | PBKDF2-SHA256, JWT and TOTP MFA for privileged accounts |
| Encryption | AES-256-GCM for backups; HTTPS for production |
| Quality | pytest, Ruff, Black, MyPy and GitHub Actions |

## Request flow

1. The browser starts a liveness session at `/ws/liveness`.
2. The server processes challenges, face continuity and the resulting embedding.
3. The server issues a short-lived, one-time enrollment token.
4. The signup API redeems the token and creates a pending user.
5. An administrator approves the user.
6. Check-in/check-out uses `/ws/recognize`.
7. The server performs matching and records attendance itself.
8. The duplicate cooldown and server-side authorization rules are applied.

## Run locally

### Prerequisites

- Python 3.11
- A supported webcam and browser
- InsightFace, MediaPipe and OpenCV dependencies
- Microsoft C++ Build Tools may be required on Windows
- Camera access outside localhost requires HTTPS

### Windows

```powershell
git clone https://github.com/AMIasakri/FaceTrack_Pro.git
cd FaceTrack_Pro

python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Set at least:

```dotenv
DEBUG=False
ADMIN_EMAIL=owner@example.com
ADMIN_PASSWORD=<12+ character password>
JWT_SECRET_KEY=<random key of at least 32 characters>
TIMEZONE=Asia/Tehran
```

`DEBUG=True` and SQLite are suitable for local development, but production must not use debug mode.

```powershell
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

| Page | URL |
|---|---|
| Home | `http://127.0.0.1:8000/static/index.html` |
| Signup | `http://127.0.0.1:8000/static/signup.html` |
| Kiosk | `http://127.0.0.1:8000/static/login.html` |
| Admin | `http://127.0.0.1:8000/static/admin.html` |
| Health | `http://127.0.0.1:8000/health` |
| Readiness | `http://127.0.0.1:8000/ready` |

API documentation is enabled only when `DEBUG=True`.

### Linux/macOS

```bash
git clone https://github.com/AMIasakri/FaceTrack_Pro.git
cd FaceTrack_Pro

python3.11 -m venv venv
source venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env

alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Run with Docker Compose

Configure `.env` and replace all example passwords and secrets with strong, unique values.

From the repository root:

```bash
cp .env.example .env
docker compose -f docker/docker-compose.yml --env-file .env up --build
```

Or:

```bash
cd docker
docker compose --env-file ../.env up --build
```

Compose includes PostgreSQL, Redis, Caddy, the application and an optional backup service. Do not
expose PostgreSQL or Redis directly to untrusted networks.

For an intranet deployment:

1. Set `DOMAIN` to the organization's internal DNS name.
2. Set `PUBLISH_ADDRESS` to an approved LAN address.
3. Restrict 80/443 with host firewall rules.
4. Configure organization-trusted TLS and browser certificate trust.
5. Verify `/health` and `/ready` from real staff devices.
6. Verify camera access and browser behavior on each kiosk.

## Backups and restore

Combined database/photo backups are encrypted with AES-256-GCM. Keep the key outside Git and retain
a protected offline copy. If the key is lost, existing backups are unrecoverable.

```bash
python scripts/create_backup_key.py /secure/facetrack/backup.key
install -d -m 700 secrets backups
install -m 600 /secure/facetrack/backup.key secrets/backup.key

docker compose -f docker/docker-compose.yml --env-file .env --profile backup up -d --build
```

Before a restore, stop application writes and preferably use a recovery copy or controlled restore
environment. After restore:

- verify database counts;
- verify photo files;
- test administrator sign-in;
- verify migrations;
- perform a real restore drill.

## Security

Implemented or supported controls include role-based access control, JWT, account/token invalidation,
TOTP MFA for privileged accounts, PBKDF2-SHA256 passwords, login/HTTP limits, payload limits,
WebSocket limits, Redis coordination, security headers, CORS/origin checks, audit logs and encrypted
backups.

Known limitations:

- Software liveness is not certified anti-spoofing and is not equivalent to depth/IR PAD hardware.
- Face recognition must not be treated as sole proof for high-stakes attendance.
- The application should run behind a trusted reverse proxy/firewall and should not be directly
  exposed to untrusted networks.
- Trusted proxy and forwarded-header handling must match the deployment topology.
- MFA recovery, session inventory/revocation and kiosk ticket binding require further hardening.
- Independent penetration testing, load testing, restore drills, DNS/TLS/firewall verification,
  camera/kiosk validation and monitoring are required for production assurance.
- Biometric data is sensitive personal data. Consent, notice, retention, access control and local
  legal/privacy obligations must be addressed.

## Tests and quality

```bash
python -m pip install -r requirements-dev.txt
pytest tests/ -q
ruff check app tests migrations
black --check app tests migrations
mypy app --ignore-missing-imports
alembic upgrade head
alembic check
```

GitHub Actions workflows are in `.github/workflows/`. Passing unit tests is not a substitute for
independent penetration testing or real environment validation.

## Project structure

```text
app/
  api/        authentication, signup, admin and WebSocket endpoints
  core/       face recognition, liveness, security, MFA and limits
  db/         database engine and sessions
  models/     users, attendance, administrators and calendar
  services/   attendance, matching, photos and admin accounts
  schemas/    API validation
frontend/     browser pages and scripts
migrations/   Alembic revisions
scripts/      backup, restore, migration and operations tools
tests/        automated tests
docker/       Docker, Compose and Caddy configuration
```

## Improvement suggestions

1. Complete MFA recovery, passkeys/WebAuthn and session inventory/revoke.
2. Add shared, load-aware WebSocket quotas and short-lived kiosk tickets.
3. Add independent penetration testing, SAST/SCA, container scanning and release gates.
4. Add monitoring, alerts, SIEM integration, audit retention and incident response.
5. Automate and routinely test off-host backup/restore drills.
6. Run real load tests and tune worker/pool/cache settings.
7. Use hardware-assisted liveness/PAD or human verification for high-risk use cases.
8. Implement consent/privacy, retention and export/delete workflows.
9. Add HA, DR redundancy and documented RTO/RPO.
10. Add signed release artifacts, SBOM/provenance and immutable CI dependencies.

If this project is useful to you, please give it a star. Constructive issues and pull requests are
welcome.

## License

Licensed under the MIT License. See [LICENSE](LICENSE).

## Releases

```bash
git tag v0.3.0
git push origin v0.3.0
```

Before publishing, review `.github/workflows/release.yml`.

---

# فارسی

## هدف

FaceTrack Pro برای حضور و غیاب سازمانی و داخلی طراحی شده است. فریم‌های دوربین توسط سرور پردازش
می‌شوند و سرور، liveness، تشخیص چهره و نتیجه‌ی حضور را تعیین می‌کند. مرورگر نباید مرجع نهایی امنیت
باشد.

## امکانات اصلی

- ثبت‌نام با liveness، حساب pending و تأیید ادمین
- ثبت ورود و خروج با چهره
- liveness نرم‌افزاری و continuity تک‌چهره در جلسه
- داشبورد ادمین، فیلتر حضور و خروج CSV
- نقش‌های Owner، HR و Auditor
- تقویم داخلی HR، مرخصی کارمند، تعطیلات شرکت و ساعت کاری
- تاریخچه‌ی audit و فرآیندهای آرشیو/حذف داده‌ی بیومتریک
- PostgreSQL و Redis برای Docker Compose
- بکاپ رمزگذاری‌شده‌ی دیتابیس و عکس، نگهداری زمان‌بندی‌شده و ابزار restore
- health و readiness endpoint
- CI و Docker workflow

## فناوری‌ها

| بخش | فناوری |
|---|---|
| Backend | Python 3.11، FastAPI، Pydantic، SQLAlchemy و Alembic |
| دیتابیس | SQLite برای development؛ PostgreSQL در Compose |
| تشخیص چهره | InsightFace و embeddingهای ArcFace 512 بعدی |
| دوربین/liveness | MediaPipe و OpenCV |
| هماهنگی | Redis |
| Frontend | HTML، CSS و JavaScript خالص |
| Proxy/استقرار | Caddy و Docker Compose |
| احراز هویت | PBKDF2-SHA256، JWT و TOTP MFA برای حساب‌های privileged |
| رمزگذاری | AES-256-GCM برای بکاپ؛ HTTPS برای production |
| کیفیت | pytest، Ruff، Black، MyPy و GitHub Actions |

## روند درخواست‌ها

1. مرورگر یک liveness session در `/ws/liveness` شروع می‌کند.
2. سرور چالش‌ها، continuity چهره و embedding حاصل را پردازش می‌کند.
3. سرور یک enrollment token کوتاه‌عمر و یکبارمصرف صادر می‌کند.
4. signup API این token را redeem می‌کند و یک کاربر pending ایجاد می‌کند.
5. ادمین کاربر را تأیید می‌کند.
6. check-in/check-out از `/ws/recognize` استفاده می‌کند.
7. سرور matching را انجام می‌دهد و رکورد حضور را ثبت می‌کند.
8. cooldown تکراری و authorization سمت سرور اعمال می‌شوند.

## اجرای local

### پیش‌نیازها

- Python 3.11
- دوربین و مرورگر پشتیبانی‌شده
- وابستگی‌های InsightFace، MediaPipe و OpenCV
- Microsoft C++ Build Tools در صورت نیاز روی Windows
- دسترسی دوربین خارج از localhost نیازمند HTTPS است

### Windows

```powershell
git clone https://github.com/AMIasakri/FaceTrack_Pro.git
cd FaceTrack_Pro

python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

حداقل تنظیمات:

```dotenv
DEBUG=False
ADMIN_EMAIL=owner@example.com
ADMIN_PASSWORD=<رمز حداقل ۱۲ کاراکتری>
JWT_SECRET_KEY=<کلید تصادفی حداقل ۳۲ کاراکتری>
TIMEZONE=Asia/Tehran
```

برای development می‌توان از `DEBUG=True` و SQLite استفاده کرد، اما production نباید debug باشد.

```powershell
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

| صفحه | آدرس |
|---|---|
| صفحه اصلی | `http://127.0.0.1:8000/static/index.html` |
| ثبت‌نام | `http://127.0.0.1:8000/static/signup.html` |
| کیوسک | `http://127.0.0.1:8000/static/login.html` |
| ادمین | `http://127.0.0.1:8000/static/admin.html` |
| Health | `http://127.0.0.1:8000/health` |
| Readiness | `http://127.0.0.1:8000/ready` |

API documentation فقط در حالت `DEBUG=True` فعال است.

### Linux/macOS

```bash
git clone https://github.com/AMIasakri/FaceTrack_Pro.git
cd FaceTrack_Pro

python3.11 -m venv venv
source venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env

alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## اجرای Docker Compose

فایل `.env` را تنظیم کنید و تمام passwordها و secretهای نمونه را با مقادیر تصادفی و قدرتمند جایگزین
کنید.

از root مخزن:

```bash
cp .env.example .env
docker compose -f docker/docker-compose.yml --env-file .env up --build
```

یا:

```bash
cd docker
docker compose --env-file ../.env up --build
```

Compose شامل PostgreSQL، Redis، Caddy، application و سرویس اختیاری backup است. PostgreSQL و Redis
نباید مستقیماً به شبکه‌های ناامن expose شوند.

برای استقرار intranet:

1. `DOMAIN` را روی DNS سازمان تنظیم کنید.
2. `PUBLISH_ADDRESS` را روی یک LAN address تأییدشده قرار دهید.
3. پورت‌های 80/443 را با firewall میزبان محدود کنید.
4. TLS مورد اعتماد سازمان و certificate trust مرورگرها را تنظیم کنید.
5. `/health` و `/ready` را از دستگاه‌های واقعی کارکنان تست کنید.
6. دسترسی دوربین و رفتار مرورگر را روی هر کیوسک بررسی کنید.

## بکاپ و restore

بکاپ ترکیبی دیتابیس و عکس‌ها با AES-256-GCM رمزگذاری می‌شود. کلید را خارج از Git نگهداری کنید و
یک copy آفلاین محافظت‌شده داشته باشید. در صورت از دست رفتن کلید، بکاپ‌های موجود قابل بازیابی نیستند.

```bash
python scripts/create_backup_key.py /secure/facetrack/backup.key
install -d -m 700 secrets backups
install -m 600 /secure/facetrack/backup.key secrets/backup.key

docker compose -f docker/docker-compose.yml --env-file .env --profile backup up -d --build
```

پیش از restore، writes application را متوقف کنید و ترجیحاً از copy بازیابی یا environment کنترل‌شده
استفاده کنید. پس از restore:

- تعداد رکوردهای دیتابیس را بررسی کنید؛
- فایل‌های عکس را بررسی کنید؛
- ورود ادمین را تست کنید؛
- migrationها را تأیید کنید؛
- یک restore drill واقعی انجام دهید.

## امنیت

کنترل‌های پیاده‌شده یا پشتیبانی‌شده شامل RBAC، JWT، invalidation حساب/token، TOTP MFA برای
حساب‌های privileged، PBKDF2-SHA256، login/HTTP limit، payload limit، WebSocket limit، هماهنگی
Redis، security header، CORS/origin check، audit log و بکاپ رمزگذاری‌شده است.

محدودیت‌های شناخته‌شده:

- liveness نرم‌افزاری معادل anti-spoofing certified یا hardware PAD نیست.
- تشخیص چهره نباید sole proof برای حضورهای حساس باشد.
- application باید پشت reverse proxy/firewall قابل اعتماد اجرا شود و نباید مستقیماً به شبکه‌های
  ناامن expose شود.
- trusted proxy و forwarded-headerها باید مطابق topology deployment تنظیم شوند.
- MFA recovery، session inventory/revoke و kiosk ticket binding نیاز به سخت‌گیری بیشتر دارند.
- penetration test مستقل، load test، restore drill، بررسی DNS/TLS/firewall، تست دوربین/کیوسک و
  monitoring برای production assurance الزامی است.
- داده‌ی بیومتریک داده‌ی personal حساس است؛ consent، notice، retention، access control و قوانین
  حریم خصوصی محل استفاده باید رعایت شوند.

## تست و کیفیت

```bash
python -m pip install -r requirements-dev.txt
pytest tests/ -q
ruff check app tests migrations
black --check app tests migrations
mypy app --ignore-missing-imports
alembic upgrade head
alembic check
```

GitHub Actions workflowها در `.github/workflows/` قرار دارند. پاس شدن unit test جای penetration
test یا validation محیط واقعی را نمی‌گیرد.

## ساختار پروژه

```text
app/
  api/        authentication, signup, admin و WebSocket
  core/       تشخیص چهره، liveness، امنیت، MFA و limit
  db/         database engine و session
  models/     users, attendance, administrators و calendar
  services/   attendance, matching, photos و admin accounts
  schemas/    اعتبارسنجی API
frontend/     صفحات و اسکریپت‌های مرورگر
migrations/   revisions Alembic
scripts/      backup, restore, migration و ابزار عملیات
tests/        تست‌های خودکار
docker/       Docker, Compose و Caddy
```

## پیشنهادهای بهبود

1. تکمیل MFA recovery، passkey/WebAuthn و session inventory/revoke.
2. shared و load-aware quota برای WebSocket و short-lived kiosk ticket.
3. penetration test مستقل، SAST/SCA، container scanning و release gate.
4. monitoring، alert، SIEM، audit retention و incident response.
5. restore drill اتوماتیک و بکاپ off-host.
6. load test واقعی و tune کردن worker/pool/cache.
7. hardware-assisted liveness/PAD یا human verification برای موارد حساس.
8. workflow consent/privacy، retention و export/delete.
9. HA، DR redundancy و RTO/RPO مستند.
10. signed release artifact، SBOM/provenance و immutable CI dependency.

اگر پروژه برایتان مفید است، لطفاً به مخزن ستاره بدهید. Issue و pull requestهای سازنده خوش‌آمد هستند.

## مجوز

این پروژه تحت مجوز MIT منتشر شده است. برای جزئیات به [LICENSE](LICENSE) مراجعه کنید.

## Releases

```bash
git tag v0.3.0
git push origin v0.3.0
```

پیش از publish، `.github/workflows/release.yml` را بررسی کنید.
