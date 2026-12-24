"""Provision local inference for the isolated demo or an offline bank deployment."""

from __future__ import annotations

import argparse
import json
import math
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select

from app.agents.deploy import provision
from app.agents.specialists import AGENTS
from app.config import settings
from app.db.models import QueryCatalogEmbedding
from app.db.seed_catalog import seed
from app.db.session import SessionLocal
from app.services.model_service import embed_batch_with_bge
from app.services.widget_catalog import (
    DASHBOARD_ALL_WIDGETS,
    KEYWORD_CATALOG,
    ROUTER_SYSTEM,
    parse_route,
)


def ensure_bases(client: httpx.Client, offline: bool) -> None:
    # Lite shares one Qwen base for routing and concepts. Pull it only once.
    required = dict.fromkeys(
        (settings.llm_model, settings.llm_answer_model, settings.embedding_model)
    )
    installed = {
        model["name"] for model in client.get("/api/tags").raise_for_status().json()["models"]
    }
    missing = [name for name in required if name not in installed]
    if missing and offline:
        raise RuntimeError("Missing offline model weights: " + ", ".join(missing))
    for name in missing:
        print(f"Downloading {name} into the local model volume...", flush=True)
        with client.stream("POST", "/api/pull", json={"model": name, "stream": True}) as response:
            response.raise_for_status()
            last = {}
            for line in response.iter_lines():
                if not line:
                    continue
                last = json.loads(line)
                if last.get("error"):
                    raise RuntimeError(f"Download failed for {name}. Check Ollama logs.")
            if last.get("status") != "success":
                raise RuntimeError(f"Download did not finish for {name}.")


def probe(client: httpx.Client, model: str, system: str, prompt: str, *, structured: bool) -> str:
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 96,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    if structured:
        payload["response_format"] = {"type": "json_object"}
    data = client.post("/v1/chat/completions", json=payload).raise_for_status().json()
    result = data["choices"][0]["message"]["content"]
    if not isinstance(result, str) or not result.strip():
        raise RuntimeError(f"No usable response from {model}.")
    return result.strip()


def verify_catalog() -> None:
    # Refit only on approved public report descriptions. Check real nearest
    # neighbor retrieval in PG, including the same vector shape as the router.
    seed(force=True)
    vector = embed_batch_with_bge(["non-performing loans by branch"], timeout=180)[0]
    distance = QueryCatalogEmbedding.embedding.cosine_distance(vector)
    with SessionLocal() as db:
        matches = db.execute(
            select(QueryCatalogEmbedding.widget_id, distance)
            .where(QueryCatalogEmbedding.widget_id.in_(list(KEYWORD_CATALOG)))
            .order_by(distance)
        ).all()
    if {wid for wid, _ in matches} != set(KEYWORD_CATALOG) or any(
        value is None or not math.isfinite(value) for _, value in matches
    ):
        raise RuntimeError(
            "Incomplete or invalid pgvector catalog. Check the migration and BGE model."
        )
    print(f"Verified {len(matches)} BGE vectors and cosine lookup in PostgreSQL.", flush=True)


def bootstrap(client: httpx.Client, *, offline: bool) -> None:
    tags = {agent.llm for agent in AGENTS.values()}
    if len(tags) != len(AGENTS):
        raise RuntimeError("Duplicate specialist model tags.")
    if tags.intersection((settings.llm_model, settings.llm_answer_model, settings.embedding_model)):
        raise RuntimeError("Specialist tags cannot replace a base model.")
    print(
        f"Router base {settings.llm_model}, explanations {settings.llm_answer_model}, "
        f"embeddings {settings.embedding_model}. Refreshing {len(tags)} specialist profiles.",
        flush=True,
    )
    ensure_bases(client, offline)
    probe(
        client,
        settings.llm_answer_model,
        "Answer concisely.",
        "Define an account balance.",
        structured=False,
    )
    print("Verified the local explanation model.", flush=True)
    verify_catalog()
    for board, agent in AGENTS.items():
        # Refresh managed profiles from the installed base even if their
        # tag already exists. The same names work when switching Lite and Full.
        provision(client, agent, settings.llm_model, replace=True)
        tool = DASHBOARD_ALL_WIDGETS[board][0]
        phrase = KEYWORD_CATALOG[tool][0]
        result = probe(
            client,
            agent.llm,
            agent.instruction() + " " + ROUTER_SYSTEM,
            f"Request: Show {phrase}. Candidate IDs: {tool}. Select the matching ID.",
            structured=True,
        )
        if parse_route(result, board) != [tool]:
            raise RuntimeError(f"Routing check failed for {agent.llm}. Expected {tool}.")
        print(f"Verified {agent.llm} and local retriever {agent.version} with {tool}.", flush=True)


def allowed_mode(offline: bool) -> bool:
    if settings.demo_only and settings.demo_enabled:
        return True
    return (
        offline
        and settings.app_env == "production"
        and not settings.demo_enabled
        and not settings.demo_only
        and not any((settings.oracle_user, settings.oracle_password, settings.oracle_dsn))
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Use cached weights only")
    args = parser.parse_args()
    url = urlsplit(settings.llm_base_url)
    embed = urlsplit(settings.embedding_base_url)
    if not (
        allowed_mode(args.offline)
        and settings.auth_enabled
        and settings.agent_llm_enabled
        and settings.reporting_backend == "postgres"
        and url.scheme == "http"
        and url.hostname in {"localhost", "127.0.0.1", "ollama"}
        and (url.scheme, url.netloc) == (embed.scheme, embed.netloc)
        and url.path.rstrip("/") == "/v1"
        and embed.path == "/api/embed"
        and not settings.agent_llm_models
        and settings.embedding_dim == 1024
    ):
        parser.error(
            "Use isolated local Ollama endpoints with the demo or an offline production host."
        )
    with httpx.Client(
        base_url=f"{url.scheme}://{url.netloc}", timeout=300, trust_env=False
    ) as client:
        bootstrap(client, offline=args.offline)
    print("All specialist models passed local inference checks.", flush=True)


if __name__ == "__main__":
    main()
