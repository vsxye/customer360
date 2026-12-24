from __future__ import annotations

import hashlib
import json
from typing import Any

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from app.config import settings

_client: redis.Redis | None = None


def _get_client() -> redis.Redis | None:
    global _client
    if not settings.redis_url:
        return None
    if _client is not None:
        return _client
    try:
        _client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=0.5, socket_timeout=1,
                                        retry=Retry(NoBackoff(), 0), decode_responses=True)
        return _client
    except Exception:
        return None


def make_cache_key(prefix: str, payload: dict[str, Any]) -> str:
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]
    return f"banking_ai:{prefix}:{digest}"


def cache_get_json(key: str) -> dict[str, Any] | None:
    client = _get_client()
    if not client:
        return None
    try:
        raw = client.get(key)
        return json.loads(raw) if raw else None
    except Exception:
        return None


def cache_set_json(key: str, value: dict[str, Any], ttl: int | None = None) -> None:
    client = _get_client()
    if not client:
        return
    try:
        client.setex(key, ttl or settings.cache_ttl_seconds, json.dumps(value))
    except Exception:
        return


def check_redis() -> str:
    client = _get_client()
    if not client:
        return "unavailable (cache bypassed)"
    try:
        client.ping()
        return "connected"
    except Exception:
        return "unavailable (cache bypassed)"
