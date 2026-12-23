from __future__ import annotations

from threading import Lock
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.config import settings

_lock = Lock()
_engine: Engine | None = None
_session_factory: sessionmaker | None = None
_init_error: str | None = None


def get_engine() -> Engine | None:
    """Lazily create the SQLAlchemy engine so OS-blocked psycopg DLLs never crash app startup."""
    global _engine, _session_factory, _init_error
    if _engine is not None:
        return _engine
    if _init_error is not None:
        return None
    with _lock:
        if _engine is not None:
            return _engine
        if _init_error is not None:
            return None
        try:
            _engine = create_engine(
                settings.postgres_url,
                pool_pre_ping=True,
                future=True,
                connect_args={'prepare_threshold': None},
            )
            _session_factory = sessionmaker(
                bind=_engine, autoflush=False, autocommit=False, future=True
            )
            return _engine
        except Exception as exc:
            _init_error = f"{type(exc).__name__}: {exc}"
            return None


def get_session_factory() -> sessionmaker:
    get_engine()
    if _session_factory is None:
        raise RuntimeError(_init_error or "Postgres engine is unavailable.")
    return _session_factory


class _LazySessionLocal:
    """Drop-in lazy wrapper for SQLAlchemy sessionmaker supporting `SessionLocal()` and `.begin()`."""

    def __call__(self, *args: Any, **kwargs: Any):
        return get_session_factory()(*args, **kwargs)

    def begin(self, *args: Any, **kwargs: Any):
        return get_session_factory().begin(*args, **kwargs)


SessionLocal = _LazySessionLocal()


def check_postgres() -> str:
    eng = get_engine()
    if eng is None:
        if _init_error and "Application Control" in _init_error:
            return "unavailable (psycopg blocked by Windows Application Control; use Docker backend)"
        if _init_error and "no pq wrapper" in _init_error:
            return "unavailable (psycopg libpq missing/blocked; use Docker backend)"
        return "unavailable (using safe fallback)"
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        return "connected (psycopg3 + pgvector)"
    except Exception:
        return "unavailable (using safe fallback)"
