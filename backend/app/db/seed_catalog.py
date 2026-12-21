"""Upsert the approved metric catalog with validated BGE-M3 embeddings."""

from __future__ import annotations

import sys

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.db.models import QueryCatalogEmbedding
from app.db.session import SessionLocal
from app.services.model_service import embed_batch_with_bge
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, KEYWORD_CATALOG


def seed(*, force: bool = False) -> None:
    expected = len(KEYWORD_CATALOG)
    if not force:
        try:
            with SessionLocal() as db:
                existing = db.execute(select(func.count()).select_from(QueryCatalogEmbedding)).scalar() or 0
        except Exception as exc:
            print(f"[WARN] Skipping catalog seed because Postgres is unavailable ({type(exc).__name__}).", flush=True)
            return
        if existing >= expected:
            print(f"Catalog already seeded ({existing}/{expected} rows). Skipping re-embedding (pass --force to refresh).", flush=True)
            return

    owners = {}
    for dashboard, ids in DASHBOARD_ALL_WIDGETS.items():
        for wid in ids:
            owners.setdefault(wid, dashboard)
    rows = []
    for widget_id, keywords in KEYWORD_CATALOG.items():
        title = widget_id.split("-", 1)[1].replace("-", " ").title()
        rows.append({
            "widget_id": widget_id, "dashboard_id": owners[widget_id], "title": title,
            "description": f"{title}. Related terms: {', '.join(keywords)}.",
            "sql_template": f"APPROVED_REGISTRY:{widget_id}",
        })
    print(f"Embedding {len(rows)} catalog rows with Ollama BGE-M3 (first load may take 20-40s)...", flush=True)
    vectors = embed_batch_with_bge([row["description"] for row in rows])
    for row, vector in zip(rows, vectors, strict=True):
        row["embedding"] = vector
    with SessionLocal.begin() as db:
        statement = insert(QueryCatalogEmbedding).values(rows)
        db.execute(statement.on_conflict_do_update(
            index_elements=[QueryCatalogEmbedding.widget_id],
            set_={
                field: getattr(statement.excluded, field)
                for field in ("dashboard_id", "title", "description", "sql_template", "embedding")
            },
        ))
    print(f"Upserted {len(rows)} catalog rows with {len(vectors[0])}-dimensional BGE embeddings.", flush=True)


if __name__ == "__main__":
    seed(force="--force" in sys.argv[1:])
