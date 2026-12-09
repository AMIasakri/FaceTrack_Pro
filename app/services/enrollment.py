"""
FaceTrack Pro - Short-lived enrollment tokens.

The liveness WebSocket stores the embedding of the verified face on the *server* and
hands the browser only an opaque one-time token. The signup endpoint redeems the token,
so a client can never submit an arbitrary photo or embedding.

In-memory: run a single worker process (the default) or move this to Redis/DB for scaling.
"""

import base64
import secrets
import threading
import time
from dataclasses import dataclass
from typing import cast

import numpy as np
from redis.exceptions import RedisError

from app.config import settings
from app.core.redis_state import redis_client

MAX_PENDING = 1000


@dataclass
class _Pending:
    embedding: np.ndarray
    expires_at: float
    photo: bytes | None = None


class EnrollmentStore:
    def __init__(self, ttl_seconds: int) -> None:
        self.ttl = ttl_seconds
        self._items: dict[str, _Pending] = {}
        self._lock = threading.Lock()
        self.redis = redis_client()

    def _purge(self, now: float) -> None:
        for token in [t for t, p in self._items.items() if p.expires_at <= now]:
            del self._items[token]

    def create(self, embedding: np.ndarray, photo: bytes | None = None) -> str | None:
        """Store an embedding (+ optional photo); returns the token, or None if full."""
        if self.redis is not None:
            try:
                existing = sum(1 for _ in self.redis.scan_iter("facetrack:enrollment:*"))
                if existing >= MAX_PENDING:
                    return None
                token = secrets.token_urlsafe(32)
                mapping: dict[str, str] = {
                    "embedding": base64.b64encode(embedding.astype(np.float32).tobytes()).decode(
                        "ascii"
                    ),
                    "expires_at": str(time.time() + self.ttl),
                }
                if photo is not None:
                    mapping["photo"] = base64.b64encode(photo).decode("ascii")
                if not self.redis.hset(
                    f"facetrack:enrollment:{token}",
                    mapping=mapping,
                ):
                    return None
                self.redis.expire(f"facetrack:enrollment:{token}", self.ttl)
                return token
            except RedisError:
                return None
        with self._lock:
            now = time.monotonic()
            self._purge(now)
            if len(self._items) >= MAX_PENDING:
                return None
            token = secrets.token_urlsafe(32)
            self._items[token] = _Pending(embedding.astype(np.float32), now + self.ttl, photo)
            return token

    def get(self, token: str) -> np.ndarray | None:
        if self.redis is not None:
            try:
                data = cast(
                    dict[str, str],
                    self.redis.hgetall(f"facetrack:enrollment:{token}"),
                )
                if not data:
                    return None
                return np.frombuffer(
                    base64.b64decode(data["embedding"]),
                    dtype=np.float32,
                ).copy()
            except (RedisError, KeyError, ValueError):
                return None
        with self._lock:
            self._purge(time.monotonic())
            pending = self._items.get(token)
            return None if pending is None else pending.embedding

    def claim(self, token: str) -> _Pending | None:
        """Atomically remove a token so only one signup request can redeem it."""
        if self.redis is not None:
            try:
                key = f"facetrack:enrollment:{token}"
                script = """
                local data = redis.call('HGETALL', KEYS[1])
                redis.call('DEL', KEYS[1])
                return data
                """
                values = cast(list[str], self.redis.eval(script, 1, key))
                if not values:
                    return None
                data = {values[i]: values[i + 1] for i in range(0, len(values), 2)}
                embedding = np.frombuffer(
                    base64.b64decode(data["embedding"]),
                    dtype=np.float32,
                ).copy()
                return _Pending(
                    embedding=embedding,
                    expires_at=float(data["expires_at"]),
                    photo=(base64.b64decode(data["photo"]) if data.get("photo") else None),
                )
            except (RedisError, KeyError, ValueError):
                return None
        with self._lock:
            self._purge(time.monotonic())
            return self._items.pop(token, None)

    def restore(self, token: str, pending: _Pending) -> None:
        """Restore a claimed token when the signup transaction did not complete."""
        if self.redis is not None:
            remaining = pending.expires_at - time.time()
            if remaining <= 0:
                return
            try:
                key = f"facetrack:enrollment:{token}"
                mapping: dict[str, str] = {
                    "embedding": base64.b64encode(
                        pending.embedding.astype(np.float32).tobytes()
                    ).decode("ascii"),
                    "expires_at": str(pending.expires_at),
                }
                if pending.photo is not None:
                    mapping["photo"] = base64.b64encode(pending.photo).decode("ascii")
                self.redis.hset(key, mapping=mapping)
                self.redis.expire(key, max(1, int(remaining)))
            except RedisError:
                return
            return
        with self._lock:
            if pending.expires_at > time.monotonic() and len(self._items) < MAX_PENDING:
                self._items.setdefault(token, pending)

    def get_photo(self, token: str) -> bytes | None:
        if self.redis is not None:
            try:
                photo = cast(
                    str | None,
                    self.redis.hget(f"facetrack:enrollment:{token}", "photo"),
                )
                return None if photo is None else base64.b64decode(photo)
            except RedisError:
                return None
        with self._lock:
            self._purge(time.monotonic())
            pending = self._items.get(token)
            return None if pending is None else pending.photo

    def discard(self, token: str) -> None:
        if self.redis is not None:
            try:
                self.redis.delete(f"facetrack:enrollment:{token}")
            except RedisError:
                return
            return
        with self._lock:
            self._items.pop(token, None)


enrollment_store = EnrollmentStore(settings.ENROLLMENT_TOKEN_TTL_SECONDS)
