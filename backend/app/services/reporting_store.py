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
DEMO_SCHEMA = 'demo_reporting'
DEMO_LABEL = 'Synthetic Demo Data'
REPORT_SOURCES = {'oracle-thin', 'postgres-snapshot', 'demo-reporting'}
CURRENT_SNAPSHOT = ContextVar('reporting_snapshot', default=None)


@lru_cache(maxsize=1)
def catalog_fingerprint():
    from app.services.query_registry import catalog_statements
    payload = {name: sql for name, sql, _ in catalog_statements()}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


@contextmanager
def using_snapshot(info):
    token = CURRENT_SNAPSHOT.set(info)
    try:
        yield
    finally:
        CURRENT_SNAPSHOT.reset(token)


def synthetic_snapshot() -> bool:
    return (CURRENT_SNAPSHOT.get() or {}).get('synthetic') is True


def uses_postgres() -> bool:
    return synthetic_snapshot() or settings.reporting_backend == 'postgres'


def source_label():
    if synthetic_snapshot():
        return 'demo-reporting'
    return 'postgres-snapshot' if settings.reporting_backend == 'postgres' else 'oracle-thin'


def selected_snapshot(demo: bool):
    """Choose the explicitly requested workspace. Never fall back across environments."""
    if demo:
        if not settings.developer_fixtures:
            raise RuntimeError('The demo workspace is disabled')
        return CURRENT_SNAPSHOT.get() if synthetic_snapshot() else _read_snapshot(DEMO_SCHEMA)
    if synthetic_snapshot() or settings.demo_only:
        raise RuntimeError('Banking access is unavailable from a synthetic request')
    return snapshot_info() if uses_postgres() else None


def snapshot_info():
    if CURRENT_SNAPSHOT.get() is not None:
        return CURRENT_SNAPSHOT.get()
    return _read_snapshot(SCHEMA)


def validate_projection(execute, schema):
    """Plan each statement with dummy binds to catch missing fields before publication."""
    from app.services.query_registry import catalog_statements

    for _, statement, binds in catalog_statements():
        execute("EXPLAIN " + postgres_sql(statement, schema), binds)


@lru_cache(maxsize=8)
def _validate_prior_generation(engine, schema, run_id):
    # The previous release already projected the columns required by the new
    # selectors. Verify the actual generation once instead of requiring Oracle.
    with engine.connect() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        conn.exec_driver_sql("SET LOCAL statement_timeout = '8s'")
        validate_projection(conn.exec_driver_sql, schema)


def _read_snapshot(schema: str):
    if schema not in (DEMO_SCHEMA, SCHEMA):
        raise ValueError('Unknown reporting workspace')
    engine = get_engine()
    if engine is None:
        raise RuntimeError('Local reporting database is unavailable')
    from sqlalchemy import text
    with engine.connect() as conn:
        row = conn.execute(text(f"SELECT run_id, source_snapshot_at, imported_at, manifest, COALESCE(to_jsonb(s)->>'data_schema', '{SCHEMA}') AS data_schema, to_jsonb(s)->>'catalog_hash' AS catalog_hash, to_jsonb(s)->>'latest_reporting_date' AS latest_reporting_date, COALESCE((to_jsonb(s)->>'synthetic')::boolean, false) AS synthetic FROM {schema}.__snapshot s")).mappings().one()
    info = dict(row)
    if schema == DEMO_SCHEMA:
        if not info['synthetic'] or info['data_schema'] != DEMO_SCHEMA:
            raise RuntimeError('Invalid synthetic workspace')
    elif info['synthetic'] or info['data_schema'] not in (SCHEMA, 'reporting_data_' + info['run_id']):
        raise RuntimeError('Unexpected banking snapshot generation')
    if info["catalog_hash"] != catalog_fingerprint():
        prior = {
            "8af28590859cf883a2004a5dfa8b16aaf341a2fa6cafa4c5bc69dc06705a8da9",
            "f99c1af9d018dd1c6cdb98d36a3b141219b89d7004fd419fb5596b0dd3d7f4a7",
            "95934abe750680e0de402f44d31e73c11dd2503765e234bd30f7834bd6a77168",
            "109b281a519f82f5320737e0eff3c987e837d12724dddc92a65ee63348e0cc99",
            None,
        }
        if info["catalog_hash"] not in prior:
            raise RuntimeError("Reporting catalog changed. Refresh the local snapshot.")
        _validate_prior_generation(engine, info["data_schema"], info["run_id"])
    return info


def reporting_status():
    if settings.reporting_backend != 'postgres':
        return {'backend': 'oracle', 'available': False}
    try:
        info = snapshot_info()
        return {'backend': 'postgres', 'available': True, 'run_id': info['run_id'],
                'snapshot_at': info['source_snapshot_at'].isoformat(), 'imported_at': info['imported_at'].isoformat(),
                'latest_reporting_date': info.get('latest_reporting_date'),
                'tables': len(info['manifest']), 'rows': sum(t['rows'] for t in info['manifest'].values())}
    except Exception:
        return {'backend': 'postgres', 'available': False, 'message': 'Local reporting snapshot is not ready. Run the reporting import.'}


@lru_cache(maxsize=256)
def postgres_sql(sql, schema=SCHEMA):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", schema):
        raise ValueError("Invalid reporting schema")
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


def bounded_postgres_sql(sql, schema, max_rows):
    # Psycopg's standard cursor otherwise receives all rows before fetchmany().
    # The catalog's internal ORDER BY and any stricter ranking limit stay intact.
    if type(max_rows) is not int or max_rows < 1:
        raise ValueError('Report row limit must be a positive catalog integer')
    statement = postgres_sql(sql, schema)
    return f'SELECT * FROM ({statement}) AS c360_rows LIMIT {max_rows}'


def execute_snapshot_query(sql, params, timeout_ms, max_rows):
    info = snapshot_info()
    query = bounded_postgres_sql(sql, info['data_schema'], max_rows)
    engine = get_engine()
    if engine is None:
        raise RuntimeError('Local reporting database is unavailable')
    with engine.connect() as conn:
        conn.exec_driver_sql('SET TRANSACTION READ ONLY')
        conn.exec_driver_sql("SELECT set_config('statement_timeout', %s, true)", (str(timeout_ms),))
        if info.get('synthetic'):
            # A reset obtains the matching exclusive advisory lock. A request
            # pinned before that reset must fail rather than mix generations.
            conn.exec_driver_sql("SELECT pg_advisory_xact_lock_shared(36020261224)")
            current = conn.exec_driver_sql("SELECT run_id FROM demo_reporting.__snapshot WHERE synthetic").scalar_one()
            if current != info['run_id']:
                raise RuntimeError('Synthetic records changed. Please retry.')
        result = conn.exec_driver_sql(query, params)
        return [dict(row) for row in result.mappings().fetchmany(max_rows)]
