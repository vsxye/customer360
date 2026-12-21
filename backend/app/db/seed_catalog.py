"""Upsert the approved metric catalog with validated BGE-M3 embeddings."""

from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert

from app.db.models import QueryCatalogEmbedding
from app.db.session import SessionLocal
from app.services.model_service import embed_batch_with_bge
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, KEYWORD_CATALOG


def seed() -> None:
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
    print(f"Upserted {len(rows)} catalog rows with {len(vectors[0])}-dimensional BGE embeddings.")


if __name__ == "__main__":
    seed()
