"""Save core Oracle metadata locally without fetching customer records."""

from __future__ import annotations

import sys

from app.services.oracle_service import execute_readonly_query, get_thin_pool, is_oracle_configured
from scripts.schema_output import save_inventory

CORE_PREFIXES = (
    "DTMAS_",
    "TVMAS_",
    "FTMAS_",
    "CLTB_",
    "STVW_",
    "VW_",
    "SIASTM_",
    "NIM_",
    "STTM_",
    "ACTB_",
    "GLTB_",
    "ICTM_",
    "MITB_",
    "CSTB_",
    "DETB_",
    "CYTM_",
)


def main() -> int:
    if not is_oracle_configured():
        print("Oracle is not configured.")
        return 1

    schema_row = execute_readonly_query(
        "SELECT SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') AS current_schema FROM DUAL",
        max_rows=1,
    )
    owner = str(schema_row[0]["current_schema"]).upper()

    all_tables = execute_readonly_query(
        """
        SELECT table_name, num_rows, last_analyzed
        FROM all_tables
        WHERE owner = :owner
          AND table_name NOT LIKE 'BIN$%'
          AND table_name NOT LIKE '#%'
        ORDER BY table_name
        """,
        params={"owner": owner},
        timeout_ms=15000,
        max_rows=4000,
    )
    all_views = execute_readonly_query(
        """
        SELECT view_name AS table_name
        FROM all_views
        WHERE owner = :owner
        ORDER BY view_name
        """,
        params={"owner": owner},
        timeout_ms=15000,
        max_rows=2000,
    )

    core_tables = [
        row
        for row in all_tables
        if str(row["table_name"]).upper().startswith(CORE_PREFIXES)
        or (row.get("num_rows") or 0) > 0
    ]
    print(f"Total tables: {len(all_tables)} | Core/populated tables: {len(core_tables)} | Views: {len(all_views)}")

    core_names = {str(r["table_name"]).upper() for r in core_tables} | {
        str(r["table_name"]).upper() for r in all_views
    }

    # Fetch columns for core banking tables/views in batches
    prefix_tables = sorted(
        name for name in core_names if name.startswith(CORE_PREFIXES)
    )
    print(f"Prefix-matched core banking objects: {len(prefix_tables)}")

    columns: dict[str, list[dict[str, str]]] = {}
    pool = get_thin_pool()
    with pool.acquire() as conn:
        conn.call_timeout = 20000
        with conn.cursor() as cur:
            for i in range(0, len(prefix_tables), 150):
                chunk = prefix_tables[i : i + 150]
                placeholders = ", ".join(f":t{j}" for j in range(len(chunk)))
                binds = {"owner": owner, **{f"t{j}": name for j, name in enumerate(chunk)}}
                cur.execute(
                    f"""
                    SELECT table_name, column_name, data_type
                    FROM all_tab_columns
                    WHERE owner = :owner AND table_name IN ({placeholders})
                    ORDER BY table_name, column_id
                    """,
                    binds,
                )
                for tbl, col, dtype in cur.fetchall():
                    columns.setdefault(str(tbl).upper(), []).append(
                        {"name": str(col).upper(), "type": str(dtype).upper()}
                    )

    # Also capture populated non-prefix tables (top 150 by row count)
    top_other = sorted(
        (r for r in core_tables if not str(r["table_name"]).upper().startswith(CORE_PREFIXES) and (r.get("num_rows") or 0) > 0),
        key=lambda r: r.get("num_rows") or 0,
        reverse=True,
    )[:150]
    other_names = [str(r["table_name"]).upper() for r in top_other]
    if other_names:
        with pool.acquire() as conn:
            conn.call_timeout = 15000
            with conn.cursor() as cur:
                placeholders = ", ".join(f":o{j}" for j in range(len(other_names)))
                binds = {"owner": owner, **{f"o{j}": name for j, name in enumerate(other_names)}}
                cur.execute(
                    f"""
                    SELECT table_name, column_name, data_type
                    FROM all_tab_columns
                    WHERE owner = :owner AND table_name IN ({placeholders})
                    ORDER BY table_name, column_id
                    """,
                    binds,
                )
                for tbl, col, dtype in cur.fetchall():
                    columns.setdefault(str(tbl).upper(), []).append(
                        {"name": str(col).upper(), "type": str(dtype).upper()}
                    )

    snapshot = {
        "schema": owner,
        "table_count": len(all_tables),
        "view_count": len(all_views),
        "tables": [
            {"table_name": str(r["table_name"]).upper(), "num_rows": r.get("num_rows")}
            for r in core_tables
        ],
        "views": [{"view_name": str(r["table_name"]).upper()} for r in all_views],
        "columns": columns,
    }
    destination = save_inventory(snapshot, core=True)
    print(f"Saved snapshot with {len(columns)} detailed objects -> {destination}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
