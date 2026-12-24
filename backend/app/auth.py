"""Staff sign-in. Cookies carry an opaque random token, never roles or customer entitlements."""

from __future__ import annotations

import hashlib
import math
import re
import secrets
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import wraps
from typing import Any
from urllib.parse import urlsplit

from flask import Flask, g, jsonify, request, session
from sqlalchemy import case, delete, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from werkzeug.security import check_password_hash, generate_password_hash

from app.config import settings
from app.db.session import SessionLocal
from app.db.staff import DESK_ROLES, USERNAME
from app.db.staff_models import LoginThrottle, Staff, StaffSession

SESSION_SECONDS = 3600
IDLE_SECONDS = 900
LOGIN_MAX_BYTES = 4096
LOGIN_WINDOW_SECONDS = 300
# Do the same password work for unknown and disabled accounts.
_DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32))


class StaffStoreUnavailable(Exception):
    pass


@contextmanager
def staff_transaction() -> Iterator[Session]:
    try:
        with SessionLocal.begin() as db:
            yield db
    except (SQLAlchemyError, RuntimeError) as exc:
        raise StaffStoreUnavailable from exc


def _dev_bypass() -> bool:
    return not settings.auth_enabled and settings.app_env == "development"


def _is_session_expired(user: dict[str, Any]) -> bool:
    exp = user.get("exp")
    return not isinstance(exp, (int, float)) or not math.isfinite(exp) or time.time() >= exp


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _identity(member: Staff, expiry: int) -> dict[str, Any]:
    return {
        "id": member.id,
        "name": member.name,
        "roles": member.roles,
        "allowed_cifs": member.allowed_cifs,
        "exp": expiry,
    }


def current_staff() -> dict[str, Any] | None:
    """Read current grants from the database once per request, including after role changes."""
    if "staff_identity" in g:
        return g.staff_identity
    token = session.get("staff_token")
    if not settings.auth_enabled or not isinstance(token, str):
        return None
    # The signature and the server-side token digest both bind the fixed deadline.
    # Old cookies without a deadline must sign in again after an upgrade.
    expiry, _, nonce = token.partition(".")
    if (
        not re.fullmatch(r"[0-9]{10,11}", expiry)
        or not nonce
        or _is_session_expired({"exp": int(expiry)})
    ):
        session.clear()
        return None
    absolute = int(expiry)
    digest = _token_digest(token)
    now = int(time.time())
    user = None
    with staff_transaction() as db:
        row = db.execute(
            select(Staff, StaffSession.expires_at)
            .join(StaffSession)
            .where(
                StaffSession.token_digest == digest,
                StaffSession.expires_at > now,
                Staff.enabled.is_(True),
            )
        ).one_or_none()
        if row:
            member, deadline = row
            target = min(now + IDLE_SECONDS, absolute)
            # Status probes and preflights must never keep an unattended session open.
            active = request.method not in {"OPTIONS", "HEAD"} and not request.path.startswith(
                ("/api/auth/", "/api/health")
            )
            if active and deadline < target:
                # Preserve a newer deadline in concurrent tabs. Never recreate a deleted session.
                deadline = db.scalar(
                    update(StaffSession)
                    .where(StaffSession.token_digest == digest, StaffSession.expires_at > now)
                    .values(
                        expires_at=case(
                            (StaffSession.expires_at < target, target),
                            else_=StaffSession.expires_at,
                        )
                    )
                    .returning(StaffSession.expires_at)
                )
            if deadline is not None and time.time() < min(deadline, absolute):
                user = _identity(member, absolute)
                g.staff_idle_until = min(deadline, absolute)
    if not user:
        session.clear()
    g.staff_identity = user
    return user


def require_auth(allowed_roles: tuple[str, ...] | None = None) -> Callable:
    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any):
            if _dev_bypass():
                return fn(*args, **kwargs)
            user = current_staff()
            if not user:
                return jsonify(error="authentication_required", message="Sign in to continue."), 401
            if allowed_roles and not set(allowed_roles).intersection(user["roles"]):
                return jsonify(
                    error="forbidden", message="Your role does not have access to this resource."
                ), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def can_access_customer(cif: str) -> bool:
    if _dev_bypass():
        return True
    user = current_staff()
    return bool(user and ("customer_360_all" in user["roles"] or cif in user["allowed_cifs"]))


def dashboard_ids(user: dict[str, Any]) -> list[str]:
    roles = set(user["roles"])
    boards = ["customer-360"] if user.get("allowed_cifs") or "customer_360_all" in roles else []
    boards += [
        key for key, role in DESK_ROLES.items() if role in roles or "bank_reporting" in roles
    ]
    return (["all-scope"] + boards) if boards else []


def can_open_dashboard(board: str) -> bool:
    if _dev_bypass():
        return True
    user = current_staff()
    return bool(user and board in dashboard_ids(user))


def can_access_report(scope: str, metric_id: str | None = None) -> bool:
    if _dev_bypass():
        return True
    user = current_staff()
    if not user:
        return False
    if scope == "customer":
        # The exact CIF must also pass can_access_customer before any customer retrieval.
        return "customer_360_all" in user["roles"] or bool(user["allowed_cifs"])
    if scope == "branch":
        return any(key in DESK_ROLES for key in dashboard_ids(user))
    if scope == "relationship-manager" and not metric_id:
        return "rm" in dashboard_ids(user)
    if scope not in {"bank", "relationship-manager"}:
        return False
    if "bank_reporting" in user["roles"]:
        return True
    if not metric_id:
        return False
    from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

    return any(
        metric_id in DASHBOARD_ALL_WIDGETS[key] for key in dashboard_ids(user) if key in DESK_ROLES
    )


_oracle_day_cache: tuple[float, str | None] = (0.0, None)


def _snapshot_day(user):
    global _oracle_day_cache
    if not user or settings.demo_only:
        return None
    if settings.reporting_backend == "postgres":
        from app.services.reporting_store import reporting_status

        info = reporting_status()
        return (info.get("latest_reporting_date") or info.get("snapshot_at") or "")[:10] or None
    now = time.monotonic()
    if now < _oracle_day_cache[0]:
        return _oracle_day_cache[1]
    day: str | None = None
    try:
        from app.services.oracle_service import execute_readonly_query, is_oracle_configured

        if is_oracle_configured():
            rows = execute_readonly_query(
                """
                SELECT MAX(exec_date) AS latest_day
                FROM (
                    SELECT exec_date FROM tvmas_cl_details
                    WHERE exec_date = TRUNC(exec_date)
                    GROUP BY exec_date
                    HAVING COUNT(*) > 100
                )
                """,
                timeout_ms=5000,
                max_rows=1,
            )
            raw = (rows[0] if rows else {}).get("latest_day")
            if raw:
                day = str(raw)[:10]
    except Exception:
        day = None
    _oracle_day_cache = (now + 300.0, day)
    return day


def _status(user: dict[str, Any] | None):
    if _dev_bypass():
        return jsonify(
            auth_enabled=False,
            authenticated=True,
            mode="dev-bypass",
            demo_enabled=settings.developer_fixtures,
            demo_only=settings.demo_only,
            user={"id": "dev", "name": "Development analyst", "roles": ["analyst"]},
        )
    return jsonify(
        auth_enabled=True,
        authenticated=bool(user),
        mode="staff",
        demo_enabled=settings.developer_fixtures,
        demo_only=settings.demo_only,
        reporting_date=_snapshot_day(user),
        user={
            "id": str(user["id"]),
            "name": user["name"],
            "roles": user["roles"],
            "dashboard_ids": dashboard_ids(user),
        }
        if user
        else None,
        expires_at=user["exp"] if user else None,
        idle_expires_at=g.get("staff_idle_until") if user else None,
    )


def _reserve_attempt(source: str, account: str, now: int) -> int:
    # Reserve before password verification. Atomic upserts coordinate all web workers.
    with staff_transaction() as db:
        for bucket, limit in ((source, 50), (account, 5)):
            attempts, expiry = db.execute(
                text("""
                INSERT INTO staff_login_throttle (bucket, attempts, expires_at)
                VALUES (:bucket, 1, :expiry)
                ON CONFLICT (bucket) DO UPDATE SET
                    attempts = CASE WHEN staff_login_throttle.expires_at <= :now THEN 1
                                    ELSE staff_login_throttle.attempts + 1 END,
                    expires_at = CASE WHEN staff_login_throttle.expires_at <= :now THEN :expiry
                                      ELSE staff_login_throttle.expires_at END
                RETURNING attempts, expires_at
            """),
                {"bucket": bucket, "expiry": now + LOGIN_WINDOW_SECONDS, "now": now},
            ).one()
            if attempts > limit:
                return expiry - now
    return 0


def _login():
    if _dev_bypass():
        return _status(None)
    request.max_content_length = LOGIN_MAX_BYTES
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(message="Provide a username and password."), 400
    username, password = body.get("username"), body.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify(message="Provide a username and password."), 400
    username = username.strip().lower()
    if (
        not USERNAME.fullmatch(username)
        or not 1 <= len(password) <= 256
        or not password.isprintable()
    ):
        return jsonify(message="Invalid staff username or password."), 401

    source, account = f"ip:{request.remote_addr}", f"user:{username}"
    now = int(time.time())
    retry = _reserve_attempt(source, account, now)
    if retry:
        return (
            jsonify(error="rate_limited", message="Too many sign-in attempts. Try again later."),
            429,
            {"Retry-After": str(retry)},
        )

    with staff_transaction() as db:
        member = db.scalar(select(Staff).where(Staff.username == username).with_for_update())
        encoded = member.password_hash if member and member.enabled else _DUMMY_HASH
        if not check_password_hash(encoded, password) or not member or not member.enabled:
            return jsonify(message="Invalid staff username or password."), 401

        db.execute(
            update(LoginThrottle)
            .where(LoginThrottle.bucket == source, LoginThrottle.attempts > 0)
            .values(attempts=LoginThrottle.attempts - 1)
        )
        db.execute(
            delete(LoginThrottle).where(
                (LoginThrottle.bucket == account) | (LoginThrottle.expires_at <= now)
            )
        )
        db.execute(
            delete(StaffSession).where(
                (StaffSession.expires_at <= now)
                | (StaffSession.token_digest == _token_digest(session.get("staff_token", "")))
            )
        )
        expiry = now + SESSION_SECONDS
        token = f"{expiry}.{secrets.token_urlsafe(32)}"
        g.staff_idle_until = min(expiry, now + IDLE_SECONDS)
        db.add(
            StaffSession(
                token_digest=_token_digest(token), staff_id=member.id, expires_at=g.staff_idle_until
            )
        )
        user = _identity(member, expiry)

    session.clear()
    session["staff_token"] = token
    return _status(user)


def browser_origins() -> set[str]:
    """Use the same literal browser origins for credentialed CORS and request validation."""
    allowed = set()
    for origin in (raw.strip() for raw in settings.cors_origins.split(",")):
        if not re.fullmatch(r"https?://(?:[a-zA-Z0-9.-]+|\[[0-9A-Fa-f:]+\])(?::[0-9]+)?", origin):
            continue
        try:
            url = urlsplit(origin)
            if url.scheme not in {"http", "https"} or not url.hostname or url.port == 0:
                continue
        except ValueError:
            continue
        if settings.app_env == "production" and url.scheme != "https":
            continue
        if settings.app_env == "workstation" and url.hostname not in {"localhost", "127.0.0.1"}:
            continue
        allowed.add(origin)
    return allowed


def init_staff_auth(app: Flask, origins: set[str]) -> None:
    from app.history import conversations

    fixtures_registered = settings.developer_fixtures
    if settings.demo_only:
        if not settings.auth_enabled or not fixtures_registered:
            raise RuntimeError("Demo-only mode requires staff authentication and demo data.")
        # Cookies are scoped to hosts, not ports. Never overwrite a local banking session.
        app.config["SESSION_COOKIE_NAME"] = "customer360_demo_session"

    if settings.app_env == "workstation":
        app.config["SESSION_COOKIE_NAME"] = "customer360_workstation"
        app.config["SESSION_COOKIE_SAMESITE"] = "Strict"

        @app.before_request
        def local_origin_only():
            # Defense in depth alongside the loopback-only Docker binding.
            if request.host.split(":", 1)[0] not in {"127.0.0.1", "localhost"}:
                return jsonify(message="Use the local workspace address."), 403

    app.register_blueprint(conversations)
    app.add_url_rule("/api/auth/login", "auth_login", _login, methods=["POST"])

    @app.before_request
    def check_origin():
        if not request.path.startswith("/api/"):
            return None
        origin = request.headers.get("Origin")
        if origin is not None:
            scheme = "https" if settings.app_env == "production" else request.scheme
            if origin != f"{scheme}://{request.host}" and origin not in origins:
                return jsonify(message="Request origin is not allowed."), 403
        elif request.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}:
            return jsonify(message="Request origin is not allowed."), 403
        return None

    @app.before_request
    def workspace_boundary():
        if not request.url_rule or request.method == "OPTIONS":
            return None
        if not fixtures_registered or not settings.developer_fixtures:
            # Reject stale or conflicting selectors before a snapshot is pinned.
            # The registered route set never expands after application startup.
            if any(value.lower() not in {"false", "no", "0"} for value in request.args.getlist("demo")):
                return jsonify(message="This data source is unavailable."), 403
            if request.endpoint in {"assistant_demo", "reset_demo"} or settings.demo_only:
                return jsonify(message="This data source is unavailable."), 403
            # History validates its own workspace selector and 4 MiB limit
            # before opening a record. Login has a smaller independent limit.
            if request.method == "POST" and request.blueprint != "conversations":
                if request.endpoint == "auth_login":
                    request.max_content_length = LOGIN_MAX_BYTES
                payload = request.get_json(silent=True)
                if isinstance(payload, dict) and payload.get("demo", False) is not False:
                    return jsonify(message="This data source is unavailable."), 403
            return None
        if not settings.demo_only:
            return None
        path = request.path
        if request.blueprint == "conversations" or path.startswith("/api/auth/"):
            return None
        if path in {"/api/health", "/api/agents", "/api/assistant/demo", "/api/demo/reset"}:
            return None
        if path == "/api/context/resolve":
            payload = request.get_json(silent=True)
            if isinstance(payload, dict) and payload.get("demo") is True:
                return None
        if request.endpoint == "dashboard_metrics" and request.args.get("demo") == "true":
            return None
        return jsonify(message="Only Synthetic Demo Data is available in this workspace."), 403

    @app.after_request
    def private_response(response):
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
            response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
            )
            if response.status_code < 400 and g.get("staff_idle_until"):
                response.headers["X-Session-Idle-Until"] = str(g.staff_idle_until)
        return response

    @app.errorhandler(StaffStoreUnavailable)
    def unavailable(_exc):
        return jsonify(message="Staff storage unavailable. Check the database and migrations."), 503

    @app.post("/api/auth/logout")
    def auth_logout():
        token = session.get("staff_token")
        if token:
            with staff_transaction() as db:
                db.execute(
                    delete(StaffSession).where(StaffSession.token_digest == _token_digest(token))
                )
        session.clear()
        return jsonify(logged_out=True, auth_enabled=settings.auth_enabled)

    @app.get("/api/auth/me")
    def auth_me():
        return _status(current_staff())
