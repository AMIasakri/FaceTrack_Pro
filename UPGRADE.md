# ارتقا به FaceTrack Pro 0.2.0

1. محتویات این zip را روی ریشه‌ی پروژه (کنار `app/`) کپی و Replace کن.
2. این‌ها را پاک کن (دیگر استفاده نمی‌شوند):
   - `app/api/attendance.py`
   - `app/admin/` (اگر وجود دارد)
   - `tests/test_attendance.py`
3. در `.env` حتماً بگذار: `ADMIN_PASSWORD=<حداقل ۸ کاراکتر>` و `TIMEZONE=...` (نمونه: `.env.example`).
4. `pip install -r requirements.txt` (numpy باید 1.26.4 بماند) و بعد:
   `python -m uvicorn app.main:app --reload`
5. تست: `pip install -r requirements-dev.txt` و `pytest`
