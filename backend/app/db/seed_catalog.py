"""Upsert the approved metric catalog with validated BGE-M3 embeddings."""

from __future__ import annotations

import sys

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.models import QueryCatalogEmbedding
from app.db.session import SessionLocal
from app.services.banking_metrics import metric_catalog
from app.services.model_service import embed_batch_with_bge
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, KEYWORD_CATALOG


def seed(*, force: bool = False) -> None:
    expected = len(KEYWORD_CATALOG)
    if not force:
        with SessionLocal() as db:
            existing = set(db.scalars(select(QueryCatalogEmbedding.widget_id)))
        if KEYWORD_CATALOG.keys() <= existing:
            print(
                f"Catalog already seeded ({expected} approved rows). Pass --force to refresh the embeddings.",
                flush=True,
            )
            return

    owners = {}
    for dashboard, ids in DASHBOARD_ALL_WIDGETS.items():
        for wid in ids:
            owners.setdefault(wid, dashboard)
    rows = []
    catalog = metric_catalog()
    for widget_id, keywords in KEYWORD_CATALOG.items():
        title = catalog[widget_id]["title"]
        rows.append(
            {
                "widget_id": widget_id,
                "dashboard_id": owners[widget_id],
                "title": title,
                "description": f"{title}. {catalog[widget_id].get('description') or ''} Related terms: {', '.join(keywords)}.",
                "sql_template": f"APPROVED_REGISTRY:{widget_id}",
            }
        )
    # Keep CPU-only installs within a per-request timeout as vocabulary grows.
    # Publish a single transaction only after every batch passes validation.
    print(f"Embedding {len(rows)} catalog rows with Ollama BGE-M3...", flush=True)
    vectors = []
    for index in range(0, len(rows), 8):
        batch = [row["description"] for row in rows[index : index + 8]]
        vectors.extend(embed_batch_with_bge(batch, timeout=180.0))
        print(f"Embedded {len(vectors)} of {len(rows)} reports.", flush=True)
    for row, vector in zip(rows, vectors, strict=True):
        row["embedding"] = vector
    with SessionLocal.begin() as db:
        statement = insert(QueryCatalogEmbedding).values(rows)
        db.execute(
            statement.on_conflict_do_update(
                index_elements=[QueryCatalogEmbedding.widget_id],
                set_={
                    field: getattr(statement.excluded, field)
                    for field in (
                        "dashboard_id",
                        "title",
                        "description",
                        "sql_template",
                        "embedding",
                    )
                },
            )
        )
    print(
        f"Upserted {len(rows)} catalog rows with {len(vectors[0])}-dimensional BGE embeddings.",
        flush=True,
    )


if __name__ == "__main__":
    seed(force="--force" in sys.argv[1:])
