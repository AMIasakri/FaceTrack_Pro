"""
FaceTrack Pro - Short-lived enrollment tokens.

The liveness WebSocket stores the embedding of the verified face on the *server* and
hands the browser only an opaque one-time token. The signup endpoint redeems the token,
so a client can never submit an arbitrary photo or embedding.

In-memory: run a single worker process (the default) or move this to Redis/DB for scaling.
"""

import secrets
import threading
import time
from dataclasses import dataclass

import numpy as np

from app.config import settings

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

    def _purge(self, now: float) -> None:
        for token in [t for t, p in self._items.items() if p.expires_at <= now]:
            del self._items[token]

    def create(self, embedding: np.ndarray, photo: bytes | None = None) -> str | None:
        """Store an embedding (+ optional photo); returns the token, or None if full."""
        with self._lock:
            now = time.monotonic()
            self._purge(now)
            if len(self._items) >= MAX_PENDING:
                return None
            token = secrets.token_urlsafe(32)
            self._items[token] = _Pending(embedding.astype(np.float32), now + self.ttl, photo)
            return token

    def get(self, token: str) -> np.ndarray | None:
        with self._lock:
            self._purge(time.monotonic())
            pending = self._items.get(token)
            return None if pending is None else pending.embedding

    def claim(self, token: str) -> _Pending | None:
        """Atomically remove a token so only one signup request can redeem it."""
        with self._lock:
            self._purge(time.monotonic())
            return self._items.pop(token, None)

    def restore(self, token: str, pending: _Pending) -> None:
        """Restore a claimed token when the signup transaction did not complete."""
        with self._lock:
            if pending.expires_at > time.monotonic() and len(self._items) < MAX_PENDING:
                self._items.setdefault(token, pending)

    def get_photo(self, token: str) -> bytes | None:
        with self._lock:
            self._purge(time.monotonic())
            pending = self._items.get(token)
            return None if pending is None else pending.photo

    def discard(self, token: str) -> None:
        with self._lock:
            self._items.pop(token, None)


enrollment_store = EnrollmentStore(settings.ENROLLMENT_TOKEN_TTL_SECONDS)
