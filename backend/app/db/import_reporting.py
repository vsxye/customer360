"""Copy all rows needed by approved reports; publish only a validated full snapshot."""
import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal

import oracledb
import psycopg
from psycopg import sql
from sqlglot import exp, parse_one

from app.config import settings
from app.services.oracle_service import get_thin_pool
from app.services.query_registry import APPROVED_QUERY_REGISTRY
from app.services.reporting_store import SCHEMA, catalog_fingerprint

KEYS = {'cust_no', 'customer_no', 'customer_id', 'cif_no', 'cif_id', 'related_customer',
        'account_no', 'account_number', 'cif_acc_num', 'lon_acc_no', 'liab_no', 'gl_code', 'ac_no', 'branch_code'}
DATES = ('exec_date', 'paid_date', 'calendar_date', 'trn_dt')


def required_objects():
    tables, columns = set(), set()
    for spec in APPROVED_QUERY_REGISTRY.values():
        tree = parse_one(spec.sql, read='oracle')
        ctes = {cte.alias.upper() for cte in tree.find_all(exp.CTE)}
        tables.update(t.name.upper() for t in tree.find_all(exp.Table) if t.name.upper() not in ctes)
        columns.update(c.name.upper() for c in tree.find_all(exp.Column))
    return sorted(tables), columns


def pg_type(column):
    kind, precision, scale = column['data_type'], column['data_precision'], column['data_scale']
    if kind == 'NUMBER':
        return 'bigint' if scale == 0 and precision is not None and precision <= 18 else 'numeric'
    if kind in {'FLOAT', 'BINARY_FLOAT', 'BINARY_DOUBLE'}:
        return 'double precision'
    if kind == 'DATE' or kind.startswith('TIMESTAMP'):
        return 'timestamptz' if 'TIME ZONE' in kind else 'timestamp'
    if kind in {'CHAR', 'NCHAR', 'VARCHAR2', 'NVARCHAR2', 'CLOB', 'NCLOB', 'LONG'}:
        return 'text'
    if kind in {'RAW', 'LONG RAW', 'BLOB'}:
        return 'bytea'
    raise ValueError(f'Unsupported Oracle type {kind}; no snapshot was published')


def import_snapshot():
    run_id = uuid.uuid4().hex
    stage = 'reporting_data_' + run_id
    published = False
    started = datetime.now(UTC)
    tables, needed_columns = required_objects()
    manifest = {}
    with psycopg.connect(settings.postgres_dsn, autocommit=True) as target:
        if not target.execute('SELECT pg_try_advisory_lock(36020261223)').fetchone()[0]:
            raise RuntimeError('Another reporting import is already running')
        target.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(stage)))
        try:
            with get_thin_pool().acquire() as source:
                source.call_timeout = 120000
                source.cursor().execute('SET TRANSACTION READ ONLY')
                with source.cursor() as cursor:
                    cursor.execute("SELECT SYS_CONTEXT('USERENV','CURRENT_SCHEMA') FROM dual")
                    owner = cursor.fetchone()[0]
                    for table in tables:
                        cursor.execute('''SELECT column_name, data_type, data_precision, data_scale
                                          FROM all_tab_columns WHERE owner=:owner AND table_name=:name ORDER BY column_id''', {'owner': owner, 'name': table})
                        metadata = [dict(zip(('name', 'data_type', 'data_precision', 'data_scale'), row, strict=True)) for row in cursor.fetchall()]
                        columns = [col for col in metadata if col['name'] in needed_columns]
                        if not columns:
                            raise RuntimeError(f'No accessible reporting columns for {table}')
                        definitions = sql.SQL(', ').join(sql.SQL('{} {}').format(sql.Identifier(col['name'].lower()), sql.SQL(pg_type(col))) for col in columns)
                        target.execute(sql.SQL('CREATE TABLE {}.{} ({})').format(sql.Identifier(stage), sql.Identifier(table.lower()), definitions))
                        cursor.execute(f'SELECT COUNT(*) FROM "{owner}"."{table}"')
                        expected = cursor.fetchone()[0]
                        names = ', '.join('"' + col['name'] + '"' for col in columns)
                        cursor.arraysize = 5000
                        # NUMBER is fetched as decimal text so export does not lose money precision.
                        def numbers_as_decimal(cur, info):
                            if info.type_code == oracledb.DB_TYPE_NUMBER:
                                return cur.var(str, arraysize=cur.arraysize, outconverter=Decimal)
                        cursor.outputtypehandler = numbers_as_decimal
                        cursor.execute(f'SELECT {names} FROM "{owner}"."{table}"')
                        copied = 0
                        with target.transaction():
                            with target.cursor().copy(sql.SQL('COPY {}.{} FROM STDIN').format(sql.Identifier(stage), sql.Identifier(table.lower()))) as copy:
                                while batch := cursor.fetchmany():
                                    for row in batch:
                                        copy.write_row(tuple(value.read() if isinstance(value, oracledb.LOB) else value for value in row))
                                    copied += len(batch)
                        actual = target.execute(sql.SQL('SELECT COUNT(*) FROM {}.{}').format(sql.Identifier(stage), sql.Identifier(table.lower()))).fetchone()[0]
                        if copied != expected or actual != expected:
                            raise RuntimeError(f'Row count mismatch for {table}; previous snapshot preserved')
                        lower_names = {col['name'].lower() for col in columns}
                        date_col = next((name for name in DATES if name in lower_names), None)
                        index_columns = [(name,) + ((date_col,) if date_col else ()) for name in sorted(KEYS & lower_names)]
                        if date_col:
                            index_columns.append((date_col,))
                        for group in index_columns:
                            target.execute(sql.SQL('CREATE INDEX ON {}.{} ({})').format(sql.Identifier(stage), sql.Identifier(table.lower()), sql.SQL(',').join(map(sql.Identifier, group))))
                        target.execute(sql.SQL('ANALYZE {}.{}').format(sql.Identifier(stage), sql.Identifier(table.lower())))
                        manifest[table] = {'rows': copied, 'columns': [col['name'] for col in columns]}
                        print(f'{table}: {copied:,} / {expected:,} rows verified', flush=True)
                        cursor.outputtypehandler = None
                source.rollback()
            with target.transaction():
                target.execute(sql.SQL('CREATE SCHEMA IF NOT EXISTS {}').format(sql.Identifier(SCHEMA)))
                target.execute(sql.SQL('CREATE TABLE IF NOT EXISTS {}.__snapshot (run_id text PRIMARY KEY, source_snapshot_at timestamptz NOT NULL, imported_at timestamptz NOT NULL, manifest jsonb NOT NULL)').format(sql.Identifier(SCHEMA)))
                target.execute(sql.SQL("ALTER TABLE {}.__snapshot ADD COLUMN IF NOT EXISTS data_schema text NOT NULL DEFAULT 'oracle_reporting'").format(sql.Identifier(SCHEMA)))
                target.execute(sql.SQL('ALTER TABLE {}.__snapshot ADD COLUMN IF NOT EXISTS catalog_hash text').format(sql.Identifier(SCHEMA)))
                target.execute(sql.SQL('CREATE TABLE IF NOT EXISTS {}.__snapshot_history (LIKE {}.__snapshot INCLUDING ALL)').format(sql.Identifier(SCHEMA), sql.Identifier(SCHEMA)))
                target.execute(sql.SQL('INSERT INTO {}.__snapshot_history SELECT * FROM {}.__snapshot ON CONFLICT DO NOTHING').format(sql.Identifier(SCHEMA), sql.Identifier(SCHEMA)))
                target.execute(sql.SQL('DELETE FROM {}.__snapshot').format(sql.Identifier(SCHEMA)))
                target.execute(sql.SQL('INSERT INTO {}.__snapshot VALUES (%s,%s,%s,%s,%s,%s)').format(sql.Identifier(SCHEMA)), (run_id, started, datetime.now(UTC), json.dumps(manifest), stage, catalog_fingerprint()))
            published = True
            print(f'Published {len(manifest)} sources, {sum(row["rows"] for row in manifest.values()):,} rows. Previous snapshot retained when present.', flush=True)
        except BaseException:
            if not published:
                target.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(stage)))
            raise


if __name__ == '__main__':
    import_snapshot()
