"""
FaceTrack Pro - Admin authentication helpers (JWT + login rate limiting).
"""

import base64
import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import jwt
from redis.exceptions import RedisError

from app.config import settings
from app.core.redis_state import redis_client

PASSWORD_HASH_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    """Hash a password with a per-password random salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_HASH_ITERATIONS)
    return "$".join(
        (
            "pbkdf2_sha256",
            str(PASSWORD_HASH_ITERATIONS),
            base64.urlsafe_b64encode(salt).decode("ascii"),
            base64.urlsafe_b64encode(digest).decode("ascii"),
        )
    )


def verify_password(password: str, encoded: str) -> bool:
    """Constant-time verification for stored PBKDF2 hashes."""
    try:
        algorithm, rounds, salt_text, digest_text = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(rounds)
        if not 100_000 <= iterations <= PASSWORD_HASH_ITERATIONS:
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected = base64.urlsafe_b64decode(digest_text.encode("ascii"))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def create_access_token(admin_id: int, subject: str, role: str, token_version: int) -> str:
    expire = datetime.now(UTC) + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": subject,
        "admin_id": admin_id,
        "role": role,
        "token_version": token_version,
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    """Return validated identity claims, or None for an invalid token."""
    try:
        decoded: object = jwt.decode(
            token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
    except jwt.PyJWTError:
        return None
    if not isinstance(decoded, dict):
        return None
    payload: dict = decoded
    if (
        not isinstance(payload.get("sub"), str)
        or not isinstance(payload.get("admin_id"), int)
        or not isinstance(payload.get("token_version"), int)
        or payload.get("role") not in {"owner", "hr", "auditor"}
    ):
        return None
    return payload


class LoginRateLimiter:
    """In-memory or Redis failed-login limiter."""

    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self.redis = redis_client()

    def _prune(self, key: str, now: float) -> deque[float]:
        failures = self._failures[key]
        while failures and now - failures[0] > self.window:
            failures.popleft()
        return failures

    def is_blocked(self, key: str) -> bool:
        if self.redis is not None:
            try:
                redis_key = f"facetrack:login_failures:{key}"
                now = time.time()
                cutoff = now - self.window
                pipe = self.redis.pipeline(transaction=True)
                pipe.zremrangebyscore(redis_key, "-inf", cutoff)
                pipe.zcard(redis_key)
                pipe.expire(redis_key, self.window)
                _, count, _ = pipe.execute()
                return int(count) >= self.max_attempts
            except RedisError:
                return True
        with self._lock:
            return len(self._prune(key, time.monotonic())) >= self.max_attempts

    def register_failure(self, key: str) -> None:
        if self.redis is not None:
            try:
                redis_key = f"facetrack:login_failures:{key}"
                pipe = self.redis.pipeline(transaction=True)
                pipe.zadd(redis_key, {str(time.time_ns()): time.time()})
                pipe.zremrangebyscore(redis_key, "-inf", time.time() - self.window)
                pipe.expire(redis_key, self.window)
                pipe.execute()
            except RedisError:
                return
            return
        with self._lock:
            now = time.monotonic()
            self._prune(key, now).append(now)

    def reset(self, key: str) -> None:
        if self.redis is not None:
            try:
                self.redis.delete(f"facetrack:login_failures:{key}")
            except RedisError:
                return
            return
        with self._lock:
            self._failures.pop(key, None)

    def reset_all(self) -> None:
        if self.redis is not None:
            try:
                for key in self.redis.scan_iter("facetrack:login_failures:*"):
                    self.redis.delete(key)
            except RedisError:
                return
            return
        with self._lock:
            self._failures.clear()


login_limiter = LoginRateLimiter(settings.LOGIN_MAX_ATTEMPTS, settings.LOGIN_WINDOW_SECONDS)
