"""
FaceTrack Pro - Admin authentication helpers (JWT + login rate limiting).
"""

import hmac
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import jwt

from app.config import settings


def authenticate_admin(email: str, password: str) -> bool:
    """Constant-time check of the admin credentials from the environment."""
    if not settings.ADMIN_PASSWORD:
        return False  # admin login disabled until ADMIN_PASSWORD is configured
    email_ok = hmac.compare_digest(
        email.strip().lower().encode(), settings.ADMIN_EMAIL.strip().lower().encode()
    )
    password_ok = hmac.compare_digest(password.encode(), settings.ADMIN_PASSWORD.encode())
    return email_ok and password_ok


def create_access_token(subject: str) -> str:
    expire = datetime.now(UTC) + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": subject, "role": "admin", "exp": expire}
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> str | None:
    """Return the admin subject if the token is valid, else None."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None
    if payload.get("role") != "admin":
        return None
    subject = payload.get("sub")
    return subject if isinstance(subject, str) else None


class LoginRateLimiter:
    """In-memory failed-login limiter (per client key, e.g. IP address)."""

    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        failures = self._failures[key]
        while failures and now - failures[0] > self.window:
            failures.popleft()
        return failures

    def is_blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._prune(key, time.monotonic())) >= self.max_attempts

    def register_failure(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._prune(key, now).append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


login_limiter = LoginRateLimiter(settings.LOGIN_MAX_ATTEMPTS, settings.LOGIN_WINDOW_SECONDS)
