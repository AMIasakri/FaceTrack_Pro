"""Best-effort in-process HTTP abuse and request-size limits."""

import asyncio
import time
from collections import defaultdict, deque
from collections.abc import Iterable, Mapping
from typing import cast

from redis.exceptions import RedisError

from app.config import settings
from app.core.redis_state import redis_client


class FixedWindowLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        if limit <= 0:
            return True
        now = time.monotonic()
        async with self._lock:
            events = self._events[key]
            cutoff = now - window_seconds
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                return False
            events.append(now)
            return True


limiter = FixedWindowLimiter()


def _redis_allow(key: str, limit: int, window_seconds: int) -> bool:
    client = redis_client()
    if client is None:
        return True
    redis_key = f"facetrack:http_limit:{key}"
    script = """
local count = redis.call('ZCARD', KEYS[1])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1])
count = redis.call('ZCARD', KEYS[1])
if count >= tonumber(ARGV[2]) then
    return 0
end
redis.call('ZADD', KEYS[1], ARGV[3], ARGV[4])
redis.call('EXPIRE', KEYS[1], ARGV[5])
return 1
"""
    try:
        now = time.time()
        cutoff = now - window_seconds
        allowed = client.eval(
            script,
            1,
            redis_key,
            str(cutoff),
            str(limit),
            str(now),
            str(time.time_ns()),
            str(window_seconds),
        )
        return bool(int(cast(str, allowed)))
    except RedisError:
        return False


def client_ip(scope: Mapping[str, object]) -> str:
    if settings.TRUST_PROXY_HEADERS:
        headers: dict[bytes, bytes] = {}
        raw_headers = scope.get("headers", [])
        if not isinstance(raw_headers, list | tuple):
            raw_headers = []
        for item in raw_headers:
            if len(item) == 2:
                headers[bytes(item[0]).lower()] = bytes(item[1])
        forwarded = headers.get(b"x-forwarded-for", b"").decode("latin-1").split(",")[0].strip()
        if forwarded:
            return forwarded
    client = scope.get("client")
    if isinstance(client, list | tuple) and client:
        return str(client[0])
    return "unknown"


def _json_response(status: int, detail: str) -> tuple[int, Iterable[tuple[bytes, bytes]], bytes]:
    body = ('{"detail":"' + detail.replace('"', '\\"') + '"}').encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    return status, headers, body


class RequestProtectionMiddleware:
    """Reject oversized requests and apply conservative per-IP limits outside DEBUG."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or settings.DEBUG or not settings.ENFORCE_RATE_LIMITS:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        ip = client_ip(scope)
        route_limit = (
            settings.LOGIN_REQUESTS_PER_WINDOW
            if path == "/api/v1/auth/login"
            else settings.HTTP_REQUESTS_PER_WINDOW
        )
        redis_allowed = await asyncio.to_thread(
            _redis_allow,
            f"{ip}:{path}",
            route_limit,
            settings.RATE_LIMIT_WINDOW_SECONDS,
        )
        in_process_allowed = await limiter.allow(
            f"{ip}:{path}", route_limit, settings.RATE_LIMIT_WINDOW_SECONDS
        )
        if not redis_allowed or not in_process_allowed:
            status, response_headers, body = _json_response(429, "Too many requests")
            await send(
                {"type": "http.response.start", "status": status, "headers": response_headers}
            )
            await send({"type": "http.response.body", "body": body})
            return

        request_headers: dict[bytes, bytes] = {}
        raw_headers = scope.get("headers", [])
        if not isinstance(raw_headers, list | tuple):
            raw_headers = []
        for item in raw_headers:
            if len(item) == 2:
                request_headers[bytes(item[0]).lower()] = bytes(item[1])
        content_length = request_headers.get(b"content-length")
        if content_length:
            try:
                if int(content_length) > settings.HTTP_MAX_REQUEST_BYTES:
                    await self._send_too_large(send)
                    return
            except ValueError:
                await self._send_too_large(send)
                return

        total = 0
        responded = False

        async def receive_limited():
            nonlocal total, responded
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > settings.HTTP_MAX_REQUEST_BYTES:
                    responded = True
                    await self._send_too_large(send)
                    return {"type": "http.disconnect"}
            return message

        async def send_limited(message):
            if not responded:
                await send(message)

        await self.app(scope, receive_limited, send_limited)

    async def _send_too_large(self, send) -> None:
        status, headers, body = _json_response(413, "Request payload too large")
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})
