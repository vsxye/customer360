"""Copy all rows needed by approved reports; publish only a validated full snapshot."""

import json
import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import oracledb
import psycopg
from psycopg import sql
from sqlglot import exp, parse_one

from app.config import settings
from app.services.oracle_service import get_thin_pool
from app.services.query_registry import catalog_statements
from app.services.reporting_store import SCHEMA, catalog_fingerprint, validate_projection

KEYS = {
    "cust_no",
    "customer_no",
    "customer_id",
    "cif_no",
    "cif_id",
    "related_customer",
    "account_no",
    "account_number",
    "cif_acc_num",
    "lon_acc_no",
    "liab_no",
    "gl_code",
    "ac_no",
    "branch_code",
    "rm_id",
    "counterparty",
}
DATES = ("exec_date", "paid_date", "calendar_date", "trn_dt", "report_date", "open_date")
IMPORT_LOCK = 36020261223


def required_objects():
    tables, columns = set(), set()
    for _, statement, _ in catalog_statements():
        tree = parse_one(statement, read="oracle")
        ctes = {cte.alias.upper() for cte in tree.find_all(exp.CTE)}
        tables.update(
            t.name.upper() for t in tree.find_all(exp.Table) if t.name.upper() not in ctes
        )
        columns.update(c.name.upper() for c in tree.find_all(exp.Column))
    return sorted(tables), columns


def pg_type(column):
    kind, precision, scale = column["data_type"], column["data_precision"], column["data_scale"]
    if kind == "NUMBER":
        return "bigint" if scale == 0 and precision is not None and precision <= 18 else "numeric"
    if kind in {"FLOAT", "BINARY_FLOAT", "BINARY_DOUBLE"}:
        return "double precision"
    if kind == "DATE" or kind.startswith("TIMESTAMP"):
        return "timestamptz" if "TIME ZONE" in kind else "timestamp"
    if kind in {"CHAR", "NCHAR", "VARCHAR2", "NVARCHAR2", "CLOB", "NCLOB", "LONG"}:
        return "text"
    if kind in {"RAW", "LONG RAW", "BLOB"}:
        return "bytea"
    raise ValueError(f"Unsupported Oracle type {kind}; no snapshot was published")


def index_and_analyze(target, stage, table, names):
    """Cover customer and account history, snapshot reports and dated postings."""
    relation = sql.Identifier(stage, table.lower())
    date_col = next((name for name in DATES if name in names), None)
    groups = [(name,) + ((date_col,) if date_col else ()) for name in sorted(KEYS & names)]
    if date_col:
        groups.append((date_col,))
    if table.upper() == "CLTB_AMOUNT_PAID_FCUBS" and date_col != "paid_date":
        groups.append(("account_number", "paid_date"))
    for group in groups:
        target.execute(
            sql.SQL("CREATE INDEX ON {} ({})").format(
                relation, sql.SQL(",").join(map(sql.Identifier, group))
            )
        )
    if table.upper() == "FTMAS_ATN_BALANCE_FCUBS":
        # Both branch inflow reports read only customer credits. Include the
        # amount and reference so the aggregate can use an index-only scan.
        try:
            with target.transaction():
                target.execute(
                    sql.SQL("""
                    CREATE INDEX ON {} (exec_date, txn_branch, ac_ccy)
                    INCLUDE (trn_ref_no, lcy_amount)
                    WHERE cust_gl='A' AND drcr_ind='C' AND txn_branch IS NOT NULL
                """).format(relation)
                )
        except psycopg.errors.ProgramLimitExceeded:
            print(
                "Wide fields exceed the optional inflow index limit. Using the date index.",
                flush=True,
            )
    target.execute(sql.SQL("ANALYZE {}").format(relation))


def latest_day(target, stage):
    """Use the newest shared midnight snapshot when both balance and loan feeds exist."""
    balances = sql.Identifier(stage, "tvmas_cas_details")
    loans = sql.Identifier(stage, "tvmas_cl_details")
    maxima = target.execute(
        sql.SQL("""
        SELECT (SELECT MAX(exec_date) FROM {} WHERE exec_date = DATE_TRUNC('day', exec_date)),
               (SELECT MAX(exec_date) FROM {} WHERE exec_date = DATE_TRUNC('day', exec_date))
    """).format(balances, loans)
    ).fetchone()
    left, right = maxima
    if left is None or right is None or left == right:
        return (left or right).date() if left or right else None
    return target.execute(
        sql.SQL("""
        SELECT MAX(exec_date)::date FROM (
          SELECT exec_date FROM {} WHERE exec_date = DATE_TRUNC('day', exec_date)
          INTERSECT
          SELECT exec_date FROM {} WHERE exec_date = DATE_TRUNC('day', exec_date)
        ) shared
    """).format(balances, loans)
    ).fetchone()[0]


def publish(target, stage, run_id, source_time, manifest, day):
    """Call in the importer's transaction. Keep historical generations readable."""
    validate_projection(target.execute, stage)
    schema = sql.Identifier(SCHEMA)
    marker = sql.Identifier(SCHEMA, "__snapshot")
    history = sql.Identifier(SCHEMA, "__snapshot_history")
    target.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(schema))
    target.execute(
        sql.SQL("""
        CREATE TABLE IF NOT EXISTS {} (
            run_id text PRIMARY KEY, source_snapshot_at timestamptz NOT NULL,
            imported_at timestamptz NOT NULL, manifest jsonb NOT NULL)
    """).format(marker)
    )
    target.execute(
        sql.SQL("CREATE TABLE IF NOT EXISTS {} (LIKE {} INCLUDING ALL)").format(history, marker)
    )
    for table in (marker, history):
        target.execute(
            sql.SQL("""
            ALTER TABLE {}
              ADD COLUMN IF NOT EXISTS data_schema text NOT NULL DEFAULT 'oracle_reporting',
              ADD COLUMN IF NOT EXISTS catalog_hash text,
              ADD COLUMN IF NOT EXISTS latest_reporting_date date
        """).format(table)
        )
    fields = sql.SQL(
        "run_id, source_snapshot_at, imported_at, manifest, data_schema, catalog_hash, latest_reporting_date"
    )
    target.execute(
        sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {} ON CONFLICT DO NOTHING").format(
            history, fields, fields, marker
        )
    )
    target.execute(sql.SQL("DELETE FROM {}").format(marker))
    target.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES (%s,%s,%s,%s,%s,%s,%s)").format(marker, fields),
        (
            run_id,
            source_time,
            datetime.now(UTC),
            json.dumps(manifest),
            stage,
            catalog_fingerprint(),
            day,
        ),
    )


def oracle_owner(value: str) -> str:
    """Accept ordinary unquoted Oracle schema names, never a SQL fragment."""
    name = value.strip() if isinstance(value, str) else ""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_$#]{0,127}", name):
        raise ValueError("Use an unquoted Oracle schema name of 1 to 128 characters.")
    return name.upper()


def approved_columns():
    """Apply the reviewed per-table field allowlist to Oracle and PostgreSQL alike."""
    metadata = json.loads(
        (Path(__file__).parents[1] / "data/oracle_schema_snapshot.json").read_text(encoding="utf-8")
    )["columns"]
    names, fields = required_objects()
    return {
        name: {
            item["name"]: pg_type(
                dict(data_type=item["type"], data_precision=None, data_scale=None)
            )
            for item in metadata[name]
            if item["name"] in fields
        }
        for name in names
    }


def _oracle_plan(cursor, target, stage, owner, expected_rows):
    # Check all 24 projections and source totals before transferring the first row.
    manifest = {}
    for table, needed_columns in approved_columns().items():
        cursor.execute(
            """SELECT column_name, data_type, data_precision, data_scale
               FROM all_tab_columns WHERE owner=:owner AND table_name=:name ORDER BY column_id""",
            {"owner": owner, "name": table},
        )
        metadata = [
            dict(zip(("name", "data_type", "data_precision", "data_scale"), row, strict=True))
            for row in cursor.fetchall()
        ]
        columns = [col for col in metadata if col["name"] in needed_columns]
        if not columns:
            raise RuntimeError(f"No accessible reporting columns for {table}")
        definitions = sql.SQL(", ").join(
            sql.SQL("{} {}").format(sql.Identifier(col["name"].lower()), sql.SQL(pg_type(col)))
            for col in columns
        )
        target.execute(
            sql.SQL("CREATE TABLE {} ({})").format(
                sql.Identifier(stage, table.lower()), definitions
            )
        )
        cursor.execute(f'SELECT COUNT(*) FROM "{owner}"."{table}"')
        expected = cursor.fetchone()[0]
        manifest[table] = {
            "rows": expected,
            "columns": [col["name"] for col in columns],
            "lob": any(col["data_type"] in {"CLOB", "NCLOB", "BLOB"} for col in columns),
        }
        print(f"Preflight {table} · {expected:,} rows", flush=True)
    total = sum(item["rows"] for item in manifest.values())
    if not total or (expected_rows is not None and total != expected_rows):
        raise RuntimeError(f"Source count mismatch ({total:,} rows). Previous snapshot preserved.")
    validate_projection(target.execute, stage)
    return manifest


def _numbers_as_decimal(cursor, info):
    # Preserve monetary precision without converting NUMBER through a float.
    if info.type_code == oracledb.DB_TYPE_NUMBER:
        return cursor.var(str, arraysize=cursor.arraysize, outconverter=Decimal)


def stage_copy(relation):
    # FREEZE is safe only for a new relation created in this same transaction.
    # Private, unpublished generation schemas satisfy that condition. Existing
    # reporting tables are never modified or truncated by the importer.
    return sql.SQL("COPY {} FROM STDIN WITH (FREEZE TRUE)").format(relation)


def _copy_oracle_table(cursor, target, stage, owner, table, info):
    names = ", ".join('"' + col + '"' for col in info["columns"])
    relation = sql.Identifier(stage, table.lower())
    has_lob = info.pop("lob")
    cursor.arraysize = 256 if has_lob else 5000
    cursor.outputtypehandler = _numbers_as_decimal
    cursor.execute(f'SELECT {names} FROM "{owner}"."{table}"')
    copied = 0
    expected = info["rows"]
    with target.cursor().copy(stage_copy(relation)) as copy:
        while batch := cursor.fetchmany():
            for row in batch:
                if has_lob:
                    row = tuple(
                        value.read() if isinstance(value, oracledb.LOB) else value for value in row
                    )
                copy.write_row(row)
            copied += len(batch)
            if copied // 1_000_000 != (copied - len(batch)) // 1_000_000:
                print(f"Copying {table} · {copied:,} / {expected:,}", flush=True)
    cursor.outputtypehandler = None
    actual = target.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(relation)).fetchone()[0]
    if copied != expected or actual != expected:
        raise RuntimeError(f"Row count mismatch for {table}. Previous snapshot preserved.")
    print(f"Verified {table} · {actual:,} rows", flush=True)


def import_snapshot(owner=None, expected_rows=None, *, check_only=False):
    if owner is not None:
        owner = oracle_owner(owner)
    if expected_rows is not None and (type(expected_rows) is not int or expected_rows < 1):
        raise ValueError("Supply the positive exact total row count or leave it unset.")
    if settings.demo_only:
        raise RuntimeError("Company imports are disabled in the synthetic workspace.")
    run_id = uuid.uuid4().hex
    stage = "reporting_data_" + run_id
    # All PostgreSQL writes, including index builds and publication, belong to
    # one transaction. An interrupted client leaves no visible partial schema.
    with psycopg.connect(settings.postgres_dsn) as target:
        if not target.execute("SELECT pg_try_advisory_xact_lock(%s)", (IMPORT_LOCK,)).fetchone()[0]:
            raise RuntimeError("Another reporting import is already running")
        target.execute("SET LOCAL search_path = pg_catalog")
        target.execute("SET LOCAL TimeZone = 'UTC'")
        target.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(stage)))
        with get_thin_pool().acquire() as source:
            source.call_timeout = 120000
            started = datetime.now(UTC)
            try:
                with source.cursor() as cursor:
                    cursor.execute("SET TRANSACTION READ ONLY")
                    print("Oracle connection verified. Read-only session active.", flush=True)
                    if owner is None:
                        cursor.execute("SELECT SYS_CONTEXT('USERENV','CURRENT_SCHEMA') FROM dual")
                        original = cursor.fetchone()[0]
                        owner = oracle_owner(original)
                        if owner != original:
                            raise ValueError("Quoted Oracle schema names are unsupported.")
                    manifest = _oracle_plan(cursor, target, stage, owner, expected_rows)
                    total = sum(item["rows"] for item in manifest.values())
                    print(
                        f"Verified {len(manifest)} Oracle sources and {total:,} rows against the report projections.",
                        flush=True,
                    )
                    if check_only:
                        target.rollback()
                        print(
                            "Connection check complete. No customer rows copied or published.",
                            flush=True,
                        )
                        return
                    for table, info in manifest.items():
                        _copy_oracle_table(cursor, target, stage, owner, table, info)
            finally:
                source.rollback()
        for table, info in manifest.items():
            print(f"Indexing {table}", flush=True)
            index_and_analyze(target, stage, table, {name.lower() for name in info["columns"]})
        day = latest_day(target, stage)
        publish(target, stage, run_id, started, manifest, day)
    total = sum(item["rows"] for item in manifest.values())
    print(
        f"Published {len(manifest)} sources, {total:,} rows. Latest balance and loan date {day or 'unavailable'}. Previous snapshot retained when present.",
        flush=True,
    )


if __name__ == "__main__":
    try:
        import_snapshot()
    except (Exception, KeyboardInterrupt) as error:
        # Driver diagnostics can include DSNs, account values or service identifiers.
        raise SystemExit(
            f"Oracle import stopped ({type(error).__name__}). Check source access, projection, row counts and disk capacity."
        ) from None
