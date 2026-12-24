from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from threading import Lock
from typing import Any

import oracledb

from app.config import settings
from app.services.query_registry import APPROVED_QUERY_REGISTRY, focused_query
from app.services.reporting_store import uses_postgres

_pool: oracledb.ConnectionPool | None = None
_pool_lock = Lock()


def _clean_credential(raw: str) -> str:
    val = (raw or "").strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
        val = val[1:-1]
    return val


def _clean_dsn(raw: str) -> str:
    val = _clean_credential(raw)
    lower = val.lower()
    for prefix in ("jdbc:oracle:thin:@//", "jdbc:oracle:thin:@", "//"):
        if lower.startswith(prefix):
            val = val[len(prefix):]
            break
    return val.strip()


def is_oracle_configured() -> bool:
    return bool(_clean_credential(settings.oracle_user) and _clean_credential(settings.oracle_password) and _clean_dsn(settings.oracle_dsn))


def is_reporting_configured() -> bool:
    return bool(settings.postgres_dsn) if uses_postgres() else is_oracle_configured()


def get_thin_pool() -> oracledb.ConnectionPool:
    """Returns a lazy python-oracledb Thin-mode connection pool (no Instant Client needed)."""
    global _pool
    if _pool is not None:
        return _pool
    with _pool_lock:
        if _pool is None:
            _pool = oracledb.create_pool(
                user=_clean_credential(settings.oracle_user),
                password=settings.oracle_password,
                dsn=_clean_dsn(settings.oracle_dsn),
                min=2,
                max=10,
                increment=2,
                tcp_connect_timeout=5.0,
                retry_count=0,
                getmode=oracledb.POOL_GETMODE_TIMEDWAIT,
                wait_timeout=5000,
            )
    return _pool


def _serialize_value(val: Any) -> Any:
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return float(val)
    return val


def check_oracle() -> str:
    if not is_oracle_configured():
        return "not configured"
    try:
        pool = get_thin_pool()
        with pool.acquire() as conn:
            conn.call_timeout = 3000
            try:
                with conn.cursor() as cur:
                    cur.execute("SET TRANSACTION READ ONLY")
                    cur.execute("SELECT 1 FROM DUAL")
                    cur.fetchone()
            finally:
                try:
                    conn.rollback()
                except Exception:
                    pass
        return "connected (python-oracledb thin mode)"
    except Exception as exc:
        import re
        msg = str(exc)
        code = re.search(r"\b(?:ORA|DPY)-\d{4,5}\b", msg)
        hint = f"{type(exc).__name__} {code.group(0)}" if code else type(exc).__name__
        return f"unreachable ({hint}; safe fallback active)"


def execute_readonly_query(
    sql: str,
    params: dict[str, Any] | None = None,
    timeout_ms: int = 8000,
    max_rows: int = 200,
    *,
    allow_catalog_cte: bool = False,
) -> list[dict[str, Any]]:
    """Executes a read-only SELECT with bind variables, timeout, and row cap."""
    normalized = sql.strip().upper()
    if not normalized.startswith("SELECT") and not (allow_catalog_cte and normalized.startswith("WITH ")):
        raise ValueError("Only read-only SELECT queries are permitted.")
    forbidden = ("INSERT ", "UPDATE ", "DELETE ", "ALTER ", "DROP ", "CREATE ", "TRUNCATE ")
    if any(tok in normalized for tok in forbidden):
        raise ValueError("Mutating SQL statements are blocked.")

    pool = get_thin_pool()
    with pool.acquire() as conn:
        conn.call_timeout = timeout_ms
        try:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                if settings.oracle_schema:
                    import re
                    schema = settings.oracle_schema.strip().upper()
                    if re.fullmatch(r"[A-Z][A-Z0-9_$#]{0,127}", schema):
                        cur.execute(f'ALTER SESSION SET CURRENT_SCHEMA = "{schema}"')
                cur.execute(sql, params or {})
                cols = [d[0].lower() for d in cur.description or []]
                rows = cur.fetchmany(max_rows)
                return [
                    {col: _serialize_value(val) for col, val in zip(cols, row, strict=False)}
                    for row in rows
                ]
        finally:
            try:
                conn.rollback()
            except Exception:
                pass


def execute_approved_query(tool_name: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    """Executes a query strictly from APPROVED_QUERY_REGISTRY using bind parameters."""
    spec = APPROVED_QUERY_REGISTRY.get(tool_name)
    if spec is None:
        raise KeyError(f"Query tool '{tool_name}' is not in the approved registry.")
    missing = [p for p in spec.required_params if p not in params or params[p] in (None, "")]
    if missing:
        raise ValueError(f"Missing required parameter(s) for {tool_name}: {', '.join(missing)}")

    sql, bound = focused_query(spec, params)
    if uses_postgres():
        from app.services.reporting_store import execute_snapshot_query
        rows = execute_snapshot_query(sql, bound, spec.timeout_seconds * 1000, spec.max_rows)
        return [{key: _serialize_value(value) for key, value in row.items()} for row in rows]
    return execute_readonly_query(
        sql,
        params=bound,
        timeout_ms=spec.timeout_seconds * 1000,
        max_rows=spec.max_rows,
        allow_catalog_cte=True,
    )
