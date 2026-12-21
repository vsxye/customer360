from __future__ import annotations

from math import isfinite

import httpx

from app.config import settings


def generate_with_qwen(
    system_prompt: str,
    user_prompt: str,
    *,
    model: str | None = None,
    max_tokens: int = 96,
    timeout: float = 25.0,
    json_mode: bool = True,
    temperature: float = 0.0,
    history: list[dict[str, str]] | None = None,
) -> str | None:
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
        "messages": messages,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    try:
        with httpx.Client(timeout=timeout) as client:
            result = client.post(
                f"{settings.llm_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json=payload,
            )
            result.raise_for_status()
            return result.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError, ValueError, KeyError, IndexError):
        return None


def embed_batch_with_bge(texts: list[str]) -> list[list[float]]:
    url = settings.embedding_base_url
    legacy = url.rstrip("/").endswith("/embeddings")
    with httpx.Client(timeout=60.0) as client:
        if legacy:
            vectors = []
            for text in texts:
                result = client.post(
                    url, json={"model": settings.embedding_model, "prompt": text, "keep_alive": 0}
                )
                result.raise_for_status()
                vectors.append(result.json()["embedding"])
        else:
            result = client.post(
                url, json={"model": settings.embedding_model, "input": texts, "keep_alive": "2m"}
            )
            result.raise_for_status()
            vectors = result.json()["embeddings"]
    if len(vectors) != len(texts) or any(
        len(vec) != settings.embedding_dim or not all(isfinite(v) for v in vec)
        for vec in vectors
    ):
        raise ValueError("Embedding service returned an unexpected shape or non-finite value.")
    return vectors


def embed_with_bge(text: str) -> list[float] | None:
    try:
        return embed_batch_with_bge([text])[0]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None


def check_llm_health() -> str:
    try:
        result = httpx.get(
            f"{settings.llm_base_url.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            timeout=2.0,
        )
        result.raise_for_status()
        ids = {model["id"] for model in result.json()["data"]}
        return f"online ({settings.llm_model})" if settings.llm_model in ids else "configured model not installed"
    except (httpx.HTTPError, ValueError, KeyError):
        return "offline"


def check_embedding_health() -> str:
    vector = embed_with_bge("healthcheck")
    return f"online ({settings.embedding_model}, dim={len(vector)})" if vector else "offline"
