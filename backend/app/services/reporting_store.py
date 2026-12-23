"""Execute the same approved reports against an atomic local Oracle snapshot."""
import hashlib
import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

from sqlglot import ErrorLevel, exp, parse_one

from app.config import settings
from app.db.session import get_engine

SCHEMA = 'oracle_reporting'
REPORT_SOURCES = {'oracle-thin', 'postgres-snapshot'}
CURRENT_SNAPSHOT = ContextVar('reporting_snapshot', default=None)


@lru_cache(maxsize=1)
def catalog_fingerprint():
    from app.services.query_registry import APPROVED_QUERY_REGISTRY
    payload = {name: spec.sql for name, spec in sorted(APPROVED_QUERY_REGISTRY.items())}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


@contextmanager
def using_snapshot(info):
    token = CURRENT_SNAPSHOT.set(info)
    try:
        yield
    finally:
        CURRENT_SNAPSHOT.reset(token)


def source_label():
    return 'postgres-snapshot' if settings.reporting_backend == 'postgres' else 'oracle-thin'


def snapshot_info():
    if CURRENT_SNAPSHOT.get() is not None:
        return CURRENT_SNAPSHOT.get()
    engine = get_engine()
    if engine is None:
        raise RuntimeError('Local reporting database is unavailable')
    from sqlalchemy import text
    with engine.connect() as conn:
        row = conn.execute(text(f"SELECT run_id, source_snapshot_at, imported_at, manifest, COALESCE(to_jsonb(s)->>'data_schema', '{SCHEMA}') AS data_schema, to_jsonb(s)->>'catalog_hash' AS catalog_hash FROM {SCHEMA}.__snapshot s")).mappings().one()
    info = dict(row)
    if info.get('catalog_hash') and info['catalog_hash'] != catalog_fingerprint():
        raise RuntimeError('Reporting catalog changed; refresh the local snapshot')
    return info


def reporting_status():
    if settings.reporting_backend != 'postgres':
        return {'backend': 'oracle', 'available': False}
    try:
        info = snapshot_info()
        return {'backend': 'postgres', 'available': True, 'run_id': info['run_id'],
                'snapshot_at': info['source_snapshot_at'].isoformat(), 'imported_at': info['imported_at'].isoformat(),
                'tables': len(info['manifest']), 'rows': sum(t['rows'] for t in info['manifest'].values())}
    except Exception:
        return {'backend': 'postgres', 'available': False, 'message': 'Local reporting snapshot is not ready. Run the reporting import.'}


@lru_cache(maxsize=256)
def postgres_sql(sql, schema=SCHEMA):
    tree = parse_one(sql, read='oracle')
    ctes = {cte.alias.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if table.name.lower() not in ctes:
            table.set('db', exp.to_identifier(schema))
    for node in tree.find_all(exp.DateTrunc):
        unit = node.args['unit'].name.upper()
        node.set('unit', exp.Literal.string({'MM': 'MONTH', 'MON': 'MONTH', 'DD': 'DAY', 'YYYY': 'YEAR', 'YY': 'YEAR'}.get(unit, unit)))
        node.set('this', exp.Cast(this=node.this.copy(), to=exp.DataType.build('TIMESTAMP')))
    for node in tree.find_all(exp.Div):
        node.set('this', exp.Cast(this=node.this.copy(), to=exp.DataType.build('NUMERIC')))
    # Oracle TRIM of an all-space value is NULL, including in unique-RM mappings.
    tree = tree.transform(lambda node: exp.Nullif(this=node.copy(), expression=exp.Literal.string('')) if isinstance(node, exp.Trim) else node)
    query = tree.sql(dialect='postgres', unsupported_level=ErrorLevel.RAISE)
    return re.sub(r'%(?!\([A-Za-z_]\w*\)s)', '%%', query)


def execute_snapshot_query(sql, params, timeout_ms, max_rows):
    query = postgres_sql(sql, snapshot_info()['data_schema'])
    engine = get_engine()
    if engine is None:
        raise RuntimeError('Local reporting database is unavailable')
    with engine.connect() as conn:
        conn.exec_driver_sql('SET TRANSACTION READ ONLY')
        conn.exec_driver_sql("SELECT set_config('statement_timeout', %s, true)", (str(timeout_ms),))
        result = conn.exec_driver_sql(query, params)
        return [dict(row) for row in result.mappings().fetchmany(max_rows)]
