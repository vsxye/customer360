from __future__ import annotations

import re
from math import isfinite
from threading import Lock
from time import monotonic

import httpx

from app.config import settings

_http_client: httpx.Client | None = None
_client_lock = Lock()
_llm_cooldown_until: dict[str, float] = {}
_embed_cooldown_until = 0.0


def _get_client() -> httpx.Client:
    global _http_client
    if _http_client is None:
        with _client_lock:
            if _http_client is None:
                _http_client = httpx.Client(
                    trust_env=False,
                    limits=httpx.Limits(max_keepalive_connections=8, max_connections=16),
                )
    return _http_client


def generate_with_qwen(
    system_prompt: str,
    user_prompt: str,
    *,
    model: str | None = None,
    max_tokens: int = 96,
    timeout: float | None = None,
    json_mode: bool = True,
    temperature: float = 0.0,
    history: list[dict[str, str]] | None = None,
) -> str | None:
    model_id = model or settings.llm_model
    if monotonic() < _llm_cooldown_until.get(model_id, 0):
        return None
    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if history:
        for turn in history[-10:]:
            role = turn.get("role")
            content = str(turn.get("content", "")).strip()
            if role in {"user", "assistant"} and content:
                messages.append({"role": role, "content": content[:1200]})
    messages.append({"role": "user", "content": user_prompt})

    payload: dict[str, object] = {
        "model": model or settings.llm_model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "keep_alive": "2m",
        "messages": messages,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    try:
        result = _get_client().post(
            f"{settings.llm_base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            json=payload,
            timeout=timeout if timeout is not None else settings.llm_timeout_seconds,
        )
        result.raise_for_status()
        _llm_cooldown_until.pop(model_id, None)
        choice = result.json()["choices"][0]
        content = choice["message"]["content"]
        if not isinstance(content, str):
            return None
        if choice.get("finish_reason") == "length":
            # No half-written recommendations or truncated routing payloads.
            if json_mode:
                return None
            sentences = list(re.finditer(r"[.!?](?=\s|$)", content))
            if not sentences:
                return None
            return content[: sentences[-1].end()] + " (Response shortened.)"
        return content
    except (httpx.TimeoutException, httpx.ConnectError):
        _llm_cooldown_until[model_id] = monotonic() + settings.llm_circuit_cooldown_seconds
        return None
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        return None


def embed_batch_with_bge(texts: list[str], *, timeout: float = 60.0) -> list[list[float]]:
    url = settings.embedding_base_url
    legacy = url.rstrip("/").endswith("/embeddings")
    client = _get_client()
    if legacy:
        vectors = []
        for text in texts:
            result = client.post(
                url,
                json={"model": settings.embedding_model, "prompt": text, "keep_alive": 0},
                timeout=timeout,
            )
            result.raise_for_status()
            vectors.append(result.json()["embedding"])
    else:
        result = client.post(
            url,
            json={"model": settings.embedding_model, "input": texts, "keep_alive": "2m"},
            timeout=timeout,
        )
        result.raise_for_status()
        vectors = result.json()["embeddings"]
    if len(vectors) != len(texts) or any(
        len(vec) != settings.embedding_dim
        or not all(type(v) in (float, int) and isfinite(v) for v in vec)
        or not any(vec)
        for vec in vectors
    ):
        raise ValueError("Embedding service returned an unexpected shape or non-finite value.")
    return vectors


def embed_with_bge(text: str, *, timeout: float = 4.0) -> list[float] | None:
    global _embed_cooldown_until
    if monotonic() < _embed_cooldown_until:
        return None
    try:
        vec = embed_batch_with_bge([text], timeout=timeout)[0]
        _embed_cooldown_until = 0.0
        return vec
    except (httpx.TimeoutException, httpx.ConnectError):
        _embed_cooldown_until = monotonic() + settings.llm_circuit_cooldown_seconds
        return None
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None


def check_llm_health() -> str:
    try:
        result = httpx.get(
            f"{settings.llm_base_url.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            trust_env=False,
            timeout=2.0,
        )
        result.raise_for_status()
        ids = {model["id"] for model in result.json()["data"]}
        return (
            f"online ({settings.llm_model})"
            if settings.llm_model in ids
            else "configured model not installed"
        )
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return "offline"


def check_embedding_health() -> str:
    global _embed_cooldown_until
    # A cold model load can exceed the interactive query timeout.
    try:
        vector = embed_batch_with_bge(["healthcheck"], timeout=12.0)[0]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return "offline"
    _embed_cooldown_until = 0.0
    return f"online ({settings.embedding_model}, dim={len(vector)})"
