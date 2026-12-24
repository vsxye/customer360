"""Save local Oracle metadata without fetching customer records."""

from __future__ import annotations

from app.services.oracle_service import execute_readonly_query
from scripts.schema_output import save_inventory


def discover() -> dict:
    schema_name = execute_readonly_query(
        "SELECT SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') AS s FROM DUAL"
    )[0]["s"]

    tables = execute_readonly_query(
        """
        SELECT owner, table_name, num_rows
        FROM all_tables
        WHERE owner = :s
        ORDER BY table_name
        """,
        {"s": schema_name},
        max_rows=500,
    )
    views = execute_readonly_query(
        """
        SELECT owner, view_name
        FROM all_views
        WHERE owner = :s
        ORDER BY view_name
        """,
        {"s": schema_name},
        max_rows=500,
    )

    # Inspect columns for all banking-relevant tables/views
    target_names = sorted({t["table_name"] for t in tables} | {v["view_name"] for v in views})
    cols_map: dict[str, list[dict]] = {}
    if target_names:
        all_cols = execute_readonly_query(
            """
            SELECT table_name, column_name, data_type, nullable, column_id
            FROM all_tab_columns
            WHERE owner = :s
            ORDER BY table_name, column_id
            """,
            {"s": schema_name},
            max_rows=5000,
        )
        for c in all_cols:
            tn = c["table_name"]
            cols_map.setdefault(tn, []).append(
                {
                    "name": c["column_name"],
                    "type": c["data_type"],
                    "nullable": c["nullable"],
                }
            )

    snapshot = {
        "schema": schema_name,
        "tables": tables,
        "views": views,
        "columns": cols_map,
    }
    out_path = save_inventory(snapshot)
    print(f"\nSaved schema snapshot -> {out_path} ({len(cols_map)} objects)")
    return snapshot


if __name__ == "__main__":
    discover()
