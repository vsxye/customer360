"""Discovers all accessible tables, views, columns, and sample data from live Oracle."""

from __future__ import annotations

import json
from pathlib import Path

from app.db.session import check_postgres
from app.services.model_service import check_embedding_health, check_llm_health
from app.services.oracle_service import execute_readonly_query
from app.services.redis_cache import check_redis


def discover() -> dict:
    print("PG:", check_postgres())
    print("REDIS:", check_redis())
    print("LLM:", check_llm_health())
    print("EMB:", check_embedding_health())

    schema_name = execute_readonly_query(
        "SELECT SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') AS s FROM DUAL"
    )[0]["s"]
    print("ORACLE CURRENT_SCHEMA:", schema_name)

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

    print(f"\nTABLES ({len(tables)}):")
    for t in tables:
        print(f"  {t['table_name']} (est_rows={t['num_rows']})")

    print(f"\nVIEWS ({len(views)}):")
    for v in views:
        print(f"  {v['view_name']}")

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

    # Find actual CIFs that exist in dtmas_cif_details / dtmas_cif_details_fcubs
    for tbl in ["DTMAS_CIF_DETAILS", "DTMAS_CIF_DETAILS_FCUBS", "TVMAS_CIF_DETAILS"]:
        if tbl in cols_map:
            try:
                cnt = execute_readonly_query(f"SELECT COUNT(*) AS c FROM {tbl}")[0]["c"]
                sample = execute_readonly_query(
                    f"SELECT CUST_NO, CUST_NAME FROM {tbl} WHERE CUST_NO = '1169518' FETCH FIRST 1 ROWS ONLY"
                )
                print(f"\n{tbl}: count={cnt}, has_1169518={sample}")
                if not sample:
                    any_rows = execute_readonly_query(
                        f"SELECT CUST_NO, CUST_NAME FROM {tbl} WHERE ROWNUM <= 3"
                    )
                    print(f"  sample_rows={any_rows}")
            except Exception as e:
                print(f"\n{tbl}: err={type(e).__name__}: {e}")

    # Check if 1169518 exists anywhere in CAS / CL
    for tbl, col in [("TVMAS_CAS_DETAILS", "CIF_NO"), ("TVMAS_CL_DETAILS", "CIF_ID")]:
        if tbl in cols_map:
            try:
                r = execute_readonly_query(
                    f"SELECT COUNT(*) AS c, MAX(EXEC_DATE) AS max_dt, MIN(EXEC_DATE) AS min_dt FROM {tbl} WHERE {col} = '1169518'"
                )
                print(f"\n{tbl} (1169518): {r}")
            except Exception as e:
                print(f"\n{tbl} err: {e}")

    out_path = Path("app/data/oracle_schema_snapshot.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    snapshot = {
        "schema": schema_name,
        "tables": tables,
        "views": views,
        "columns": cols_map,
    }
    out_path.write_text(json.dumps(snapshot, indent=2, default=str), encoding="utf-8")
    print(f"\nSaved schema snapshot -> {out_path} ({len(cols_map)} objects)")
    return snapshot


if __name__ == "__main__":
    discover()
