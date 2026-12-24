"""Publish approved reporting fields from a read-only PostgreSQL export."""

import argparse
import getpass
import hashlib
import json
import os
import re
import uuid
import warnings
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic

import psycopg
from psycopg import sql

from app.config import settings
from app.db.import_reporting import (
    IMPORT_LOCK,
    approved_columns,
    index_and_analyze,
    latest_day,
    publish,
    stage_copy,
)
from app.services.reporting_store import SCHEMA, catalog_fingerprint, validate_projection

# Accept exact numeric amounts and wall-clock dates. Reject implicit conversions
# of account identifiers, money or zoned timestamps at the source boundary.
TYPES = {
    "text": {"text", "varchar", "bpchar"},
    "numeric": {"numeric", "int2", "int4", "int8"},
    "timestamp": {"date", "timestamp"},
}
MARKER = "__snapshot"
BATCH_BYTES = 512 * 1024


class ExportError(Exception):
    """Operator-safe message. Never include a source value, DSN or raw SQL exception."""


@dataclass
class Relation:
    name: str
    source: sql.Identifier
    columns: dict[str, str]
    source_names: dict[str, str]
    rows: int = 0
    last_date: datetime | None = None


def _objects(source, names):
    schemas = defaultdict(dict)
    for schema, name, oid, readable in source.execute(
        """
        SELECT n.nspname, c.relname, c.oid, has_table_privilege(c.oid, 'SELECT')
        FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r', 'v', 'm', 'p') AND NOT starts_with(n.nspname, 'pg_')
          AND n.nspname <> 'information_schema' AND has_schema_privilege(n.oid, 'USAGE')
          AND upper(c.relname) = ANY(%s)
    """,
        ([*names, MARKER.upper()],),
    ):
        key = name.upper()
        if key in schemas[schema]:
            schemas[schema][key] = None
        else:
            schemas[schema][key] = name, oid, readable
    return schemas


def _marker(source, schema, objects):
    marker = objects.get(MARKER.upper())
    if not marker or not marker[2]:
        raise ExportError(
            "Cannot read a unique reporting marker. Check the export and its SELECT grants."
        )
    rows = source.execute(
        sql.SQL("SELECT to_jsonb(s) FROM {} s LIMIT 2").format(sql.Identifier(schema, marker[0]))
    ).fetchall()
    if len(rows) != 1 or not isinstance(rows[0][0], dict):
        raise ExportError("The reporting marker must identify exactly one active generation.")
    record = rows[0][0]
    if record.get("synthetic", False) is not False:
        raise ExportError("Synthetic data cannot be published in the banking workspace.")
    return record


def _resolve(source, requested, names):
    schemas = _objects(source, names)
    marker = {}
    chosen = requested
    if requested == "auto":
        if MARKER.upper() in schemas.get(SCHEMA, {}):
            chosen = SCHEMA
        else:
            candidates = [
                key
                for key, objects in schemas.items()
                if key.lower() != "demo_reporting"
                and not key.startswith("reporting_data_")
                and set(names) <= objects.keys()
            ]
            if len(candidates) != 1:
                raise ExportError(
                    "Select --source-schema explicitly. Auto-detection requires one complete source "
                    "schema or a published reporting marker."
                )
            chosen = candidates[0]
    if chosen.lower() == "demo_reporting":
        raise ExportError("The demo schema is reserved. Use the isolated demo launcher.")
    if MARKER.upper() in schemas.get(chosen, {}):
        marker = _marker(source, chosen, schemas[chosen])
        generation = marker.get("data_schema", chosen)
        if generation != chosen:
            if chosen != SCHEMA or generation != "reporting_data_" + str(marker.get("run_id")):
                raise ExportError(
                    "Unexpected snapshot generation. Check the active reporting marker."
                )
            chosen = generation
    if chosen not in schemas:
        raise ExportError("The selected schema is missing, incomplete or inaccessible.")
    return chosen, schemas[chosen], marker


def inspect_source(source, requested):
    schema = approved_columns()
    namespace, objects, marker = _resolve(source, requested, schema)
    relations = []
    failures = []
    for table, fields in schema.items():
        item = objects.get(table)
        if not item or not item[2]:
            failures.append(f"{table} missing, ambiguous or unreadable")
            continue
        original, oid, _ = item
        actual = {}
        for name, kind in source.execute(
            """
            SELECT a.attname, t.typname
            FROM pg_catalog.pg_attribute a JOIN pg_catalog.pg_type t ON t.oid = a.atttypid
            WHERE a.attrelid = %s AND a.attnum > 0 AND NOT a.attisdropped
              AND t.typnamespace = 'pg_catalog'::regnamespace
        """,
            (oid,),
        ):
            key = name.upper()
            if key in fields and key in actual:
                failures.append(f"{table}.{key} ambiguous casing")
            actual[key] = name, kind
        selected = {}
        for field, expected in fields.items():
            if field not in actual or actual[field][1] not in TYPES[expected]:
                failures.append(f"{table}.{field} requires {expected}")
            else:
                selected[field] = actual[field][0]
        relations.append(Relation(table, sql.Identifier(namespace, original), fields, selected))
    if failures:
        raise ExportError("Projection check failed. " + " | ".join(failures))
    return relations, marker


def preflight(source, requested, expected):
    relations, marker = inspect_source(source, requested)
    total = 0
    for table in relations:
        invalid = []
        for name, kind in table.columns.items():
            field = sql.Identifier(table.source_names[name])
            if kind == "timestamp":
                invalid.append(
                    sql.SQL(
                        "NOT isfinite({0}) OR EXTRACT(YEAR FROM {0}) NOT BETWEEN 1 AND 9999"
                    ).format(field)
                )
            if kind == "numeric":
                invalid.append(
                    sql.SQL("{}::numeric IN ('NaN','Infinity','-Infinity')").format(field)
                )
        day = next(
            (
                col
                for col in ("EXEC_DATE", "PAID_DATE", "REPORT_DATE", "TRN_DT")
                if col in table.columns
            ),
            None,
        )
        latest = (
            sql.SQL("MAX({})::timestamp").format(sql.Identifier(table.source_names[day]))
            if day
            else sql.SQL("NULL")
        )
        statement = sql.SQL("SELECT COUNT(*), COUNT(*) FILTER (WHERE {}), {} FROM {}").format(
            sql.SQL(" OR ").join(invalid) if invalid else sql.SQL("false"), latest, table.source
        )
        count, bad_rows, last = source.execute(statement).fetchone()
        if bad_rows:
            raise ExportError(
                f"{table.name} has {bad_rows:,} rows with unsupported dates or non-finite amounts."
            )
        if marker and marker.get("manifest", {}).get(table.name, {}).get("rows") != count:
            raise ExportError(f"{table.name} count does not match the source snapshot marker.")
        table.rows = count
        table.last_date = last
        total += count
        print(f"Preflight {table.name} · {count:,} rows", flush=True)
    if not total:
        raise ExportError("All source relations are empty. No snapshot was published.")
    if expected is not None and expected != total:
        raise ExportError(f"Expected {expected:,} rows across all sources, found {total:,}.")
    return relations, marker


def _create_tables(target, stage, tables):
    target.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(stage)))
    for table in tables:
        definition = sql.SQL(",").join(
            sql.SQL("{} {}").format(sql.Identifier(name.lower()), sql.SQL(kind))
            for name, kind in table.columns.items()
        )
        target.execute(
            sql.SQL("CREATE TABLE {} ({})").format(
                sql.Identifier(stage, table.name.lower()), definition
            )
        )
    validate_projection(target.execute, stage)


def _copy(source, target, stage, table):
    # Server-side casts normalize built-in types before PostgreSQL's text COPY.
    # No floats, untrusted headers, SELECT * or local customer files.
    columns = sql.SQL(",").join(
        sql.SQL("{}::{}").format(sql.Identifier(table.source_names[name]), sql.SQL(kind))
        for name, kind in table.columns.items()
    )
    query = sql.SQL("COPY (SELECT {} FROM {}) TO STDOUT").format(columns, table.source)
    relation = sql.Identifier(stage, table.name.lower())
    sink = stage_copy(relation)
    digest = hashlib.sha256()
    batch = bytearray()
    count = 0
    with source.cursor().copy(query) as reader, target.cursor().copy(sink) as writer:
        for data in reader:
            batch.extend(data)
            count += 1
            if len(batch) >= BATCH_BYTES:
                digest.update(batch)
                writer.write(bytes(batch))
                batch.clear()
            if count % 1_000_000 == 0:
                print(f"Copying {table.name} · {count:,} / {table.rows:,}", flush=True)
        if batch:
            digest.update(batch)
            writer.write(bytes(batch))
    stored = target.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(relation)).fetchone()[0]
    if count != table.rows or stored != table.rows:
        raise ExportError(
            f"Count mismatch during {table.name} transfer. The previous snapshot is unchanged."
        )
    print(f"Verified {table.name} · {stored:,} rows", flush=True)
    return {"rows": count, "columns": list(table.columns), "copy_sha256": digest.hexdigest()}


def _same_snapshot(target, manifest, stamp):
    exists = target.execute("SELECT to_regclass('oracle_reporting.__snapshot')").fetchone()[0]
    if not exists:
        return False
    entries = target.execute(
        "SELECT run_id, source_snapshot_at, manifest, to_jsonb(s)->>'data_schema', "
        "to_jsonb(s)->>'catalog_hash' FROM oracle_reporting.__snapshot s LIMIT 2"
    ).fetchall()
    if len(entries) != 1:
        return False
    run_id, prior_stamp, previous, stage, catalog = entries[0]
    if (
        not isinstance(run_id, str)
        or not re.fullmatch(r"[0-9a-f]{32}", run_id)
        or stage != "reporting_data_" + run_id
        or catalog != catalog_fingerprint()
        or stamp != prior_stamp
        or manifest != previous
    ):
        return False
    validate_projection(target.execute, stage)
    for table, data in manifest.items():
        relation = sql.Identifier(stage, table.lower())
        # Check the published table itself too. Row counts alone cannot detect a
        # local change to an amount, account assignment, or reporting date.
        columns = sql.SQL(",").join(sql.Identifier(field.lower()) for field in data["columns"])
        check = sql.SQL("COPY (SELECT {} FROM {}) TO STDOUT").format(columns, relation)
        digest = hashlib.sha256()
        count = 0
        with target.cursor().copy(check) as reader:
            for block in reader:
                count += 1
                digest.update(block)
        if count != data["rows"] or digest.hexdigest() != data["copy_sha256"]:
            return False
    return True


def as_of(value):
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return datetime.fromisoformat(value).replace(tzinfo=UTC)
        stamp = datetime.fromisoformat(value)
        if not stamp.tzinfo:
            raise ValueError
        return stamp.astimezone(UTC)
    except (ValueError, TypeError, OverflowError):
        raise ExportError(
            "Use --as-of YYYY-MM-DD or a timestamp with an explicit time zone."
        ) from None


def import_export(
    dsn, *, source_schema="auto", source_time=None, expected_rows=None, check_only=False
):
    if not check_only and (settings.demo_only or settings.reporting_backend != "postgres"):
        raise ExportError("Configure a banking PostgreSQL target before importing.")
    start = monotonic()
    with psycopg.connect(dsn, connect_timeout=15, client_encoding="UTF8") as source:
        source.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        # An RLS policy must not silently filter source rows. PostgreSQL will
        # reject reads that would apply such a policy to this account.
        source.execute("SET LOCAL row_security = off")
        source.execute("SET LOCAL search_path = pg_catalog")
        source.execute("SET LOCAL TimeZone = 'UTC'")
        source.execute("SET LOCAL DateStyle = 'ISO, YMD'")
        tables, marker = preflight(source, source_schema, expected_rows)
        total = sum(item.rows for item in tables)
        title = f"{len(tables)} sources · {total:,} rows"
        if check_only:
            print(f"Preflight passed · {title} · no target changes", flush=True)
            return
        stamp = source_time or (as_of(marker["source_snapshot_at"]) if marker else None)
        run_id = uuid.uuid4().hex
        stage = "reporting_data_" + run_id
        with psycopg.connect(
            settings.postgres_dsn, connect_timeout=15, client_encoding="UTF8"
        ) as target:
            if not target.execute(
                "SELECT pg_try_advisory_xact_lock(%s)", (IMPORT_LOCK,)
            ).fetchone()[0]:
                raise ExportError("Another reporting import is running. Retry later.")
            target.execute("SET LOCAL search_path = pg_catalog")
            target.execute("SET LOCAL TimeZone = 'UTC'")
            target.execute("SET LOCAL DateStyle = 'ISO, YMD'")
            _create_tables(target, stage, tables)
            manifest = {table.name: _copy(source, target, stage, table) for table in tables}
            # Release the source transaction before potentially long index builds.
            source.rollback()
            day = latest_day(target, stage)
            if stamp is None:
                stamp = max((item.last_date for item in tables if item.last_date), default=None)
                if stamp is None:
                    raise ExportError(
                        "No dated reporting observations. Provide an authorized --as-of date."
                    )
                stamp = stamp.replace(tzinfo=UTC)
                print("Using the latest dated observation as the source timestamp.", flush=True)
            reused = _same_snapshot(target, manifest, stamp)
            if reused:
                target.rollback()
            else:
                for table in tables:
                    print(f"Indexing {table.name}", flush=True)
                    index_and_analyze(
                        target, stage, table.name, {key.lower() for key in table.columns}
                    )
                publish(target, stage, run_id, stamp, manifest, day)
    action = "Unchanged snapshot" if reused else "Published snapshot"
    print(
        f"{action} · {title} · latest balance and loan date {day or 'unavailable'} · "
        f"{monotonic() - start:.1f}s",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--schema", action="store_true", help="Show the required source projection as JSON"
    )
    mode.add_argument(
        "--from-postgres",
        action="store_true",
        help="Read C360_SOURCE_DSN or use the private prompt",
    )
    parser.add_argument("--source-schema", default="auto")
    parser.add_argument("--as-of", help="Export date or timestamp with a zone")
    parser.add_argument(
        "--expected-rows", type=int, help="Exact total across the approved relations"
    )
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--prompt-source-dsn", action="store_true")
    args = parser.parse_args()
    try:
        if args.schema:
            print(json.dumps(approved_columns(), indent=2))
            return 0
        if args.prompt_source_dsn:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                dsn = getpass.getpass("Read-only PostgreSQL connection string: ")
        else:
            dsn = os.getenv("C360_SOURCE_DSN")
        if not dsn or not dsn.strip():
            raise ExportError(
                "Set C360_SOURCE_DSN in the temporary importer or use --prompt-source-dsn."
            )
        import_export(
            dsn,
            source_schema=args.source_schema,
            source_time=as_of(args.as_of) if args.as_of else None,
            expected_rows=args.expected_rows,
            check_only=args.check_only,
        )
        return 0
    except ExportError as exc:
        print(f"Export stopped. {exc}", flush=True)
    except Exception as exc:
        # SQL errors can contain raw values and libpq errors can contain connection data.
        code = (
            exc.sqlstate if isinstance(exc, psycopg.Error) and exc.sqlstate else type(exc).__name__
        )
        print(
            f"Export stopped ({code}). Check permissions, schema, source types, space and connections.",
            flush=True,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
