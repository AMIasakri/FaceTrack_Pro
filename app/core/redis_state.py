"""Shared Redis state for services that must coordinate across API workers."""

from typing import cast

from redis import Redis

from app.config import settings


def redis_client() -> Redis | None:
    if not settings.REDIS_URL:
        return None
    return cast(Redis, Redis.from_url(settings.REDIS_URL, decode_responses=True))
