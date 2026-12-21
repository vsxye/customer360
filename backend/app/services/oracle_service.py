from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from threading import Lock
from typing import Any

import oracledb

from app.config import settings
from app.services.query_registry import APPROVED_QUERY_REGISTRY

_pool: oracledb.ConnectionPool | None = None
_pool_lock = Lock()


def is_oracle_configured() -> bool:
    return bool(settings.oracle_user and settings.oracle_password and settings.oracle_dsn)


def get_thin_pool() -> oracledb.ConnectionPool:
    """Returns a lazy python-oracledb Thin-mode connection pool (no Instant Client needed)."""
    global _pool
    if _pool is not None:
        return _pool
    with _pool_lock:
        if _pool is None:
            _pool = oracledb.create_pool(
                user=settings.oracle_user,
                password=settings.oracle_password,
                dsn=settings.oracle_dsn,
                min=1,
                max=6,
                increment=1,
                tcp_connect_timeout=5.0,
                retry_count=0,
                getmode=oracledb.POOL_GETMODE_TIMEDWAIT,
                wait_timeout=4000,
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
        return f"not configured (DSN ready: {settings.oracle_dsn or 'unset'}, set ORACLE_USER/ORACLE_PASSWORD)"
    try:
        pool = get_thin_pool()
        with pool.acquire() as conn:
            conn.call_timeout = 3000
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM DUAL")
                cur.fetchone()
        return f"connected ({settings.oracle_dsn}, python-oracledb thin mode)"
    except Exception as exc:
        return f"unreachable ({type(exc).__name__}; safe fallback active)"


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
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            cols = [d[0].lower() for d in cur.description or []]
            rows = cur.fetchmany(max_rows)
            return [
                {col: _serialize_value(val) for col, val in zip(cols, row, strict=False)}
                for row in rows
            ]


def execute_approved_query(tool_name: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    """Executes a query strictly from APPROVED_QUERY_REGISTRY using bind parameters."""
    spec = APPROVED_QUERY_REGISTRY.get(tool_name)
    if spec is None:
        raise KeyError(f"Query tool '{tool_name}' is not in the approved registry.")
    missing = [p for p in spec.required_params if p not in params or params[p] in (None, "")]
    if missing:
        raise ValueError(f"Missing required parameter(s) for {tool_name}: {', '.join(missing)}")

    bound = {p: params[p] for p in spec.required_params}
    return execute_readonly_query(
        spec.sql,
        params=bound,
        timeout_ms=spec.timeout_seconds * 1000,
        max_rows=spec.max_rows,
        allow_catalog_cte=True,
    )
