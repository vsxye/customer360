from __future__ import annotations

import time
from collections.abc import Callable
from functools import wraps
from typing import Any

from authlib.integrations.flask_client import OAuth
from flask import Flask, jsonify, redirect, session, url_for

from app.config import settings

oauth = OAuth()


def _extract_roles(user: dict[str, Any]) -> set[str]:
    roles: set[str] = set()
    realm_roles = (user.get("realm_access") or {}).get("roles") or []
    roles.update(str(r).lower() for r in realm_roles)
    client_roles = (
        ((user.get("resource_access") or {}).get(settings.keycloak_client_id) or {}).get("roles")
        or []
    )
    roles.update(str(r).lower() for r in client_roles)
    return roles


def _is_session_expired(user: dict[str, Any]) -> bool:
    exp = user.get("exp")
    if isinstance(exp, (int, float)):
        return time.time() >= float(exp)
    return False


def require_auth(allowed_roles: tuple[str, ...] | None = None) -> Callable:
    """Enforces Keycloak OIDC session & optional RBAC roles (bypasses cleanly when AUTH_ENABLED=false)."""

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any):
            if not settings.auth_enabled:
                return fn(*args, **kwargs)

            user = session.get("user")
            if not user:
                return (
                    jsonify(
                        {
                            "error": "authentication_required",
                            "message": "Please sign in with Keycloak SSO to access this resource.",
                            "login_url": "/api/auth/login",
                        }
                    ),
                    401,
                )

            if _is_session_expired(user):
                session.clear()
                return (
                    jsonify(
                        {
                            "error": "session_expired",
                            "message": "Your session has expired. Please sign in again.",
                            "login_url": "/api/auth/login",
                        }
                    ),
                    401,
                )

            if allowed_roles:
                user_roles = _extract_roles(user)
                required = {r.lower() for r in allowed_roles}
                if not user_roles.intersection(required):
                    return (
                        jsonify(
                            {
                                "error": "forbidden",
                                "message": "Your role does not have permission to access this endpoint.",
                            }
                        ),
                        403,
                    )

            return fn(*args, **kwargs)

        return wrapper

    return decorator


def can_access_customer(cif: str) -> bool:
    """Honor customer entitlements supplied by the signed Keycloak identity."""
    if not settings.auth_enabled:
        return settings.app_env == "development"
    user = session.get("user") or {}
    if "customer_360_all" in _extract_roles(user):
        return True
    entitlements = user.get("allowed_cifs")
    if isinstance(entitlements, list):
        return any(isinstance(item, str) and item == cif for item in entitlements)
    return settings.app_env == "development"


def can_access_report(scope: str) -> bool:
    if settings.app_env == "development" or scope not in {"bank", "relationship-manager"}:
        return True
    roles = _extract_roles(session.get("user") or {})
    return "bank_reporting" in roles


def init_keycloak_auth(app: Flask) -> None:
    """Registers Keycloak OIDC provider with Authlib and auth session routes."""
    oauth.init_app(app)
    if settings.keycloak_server_metadata_url:
        oauth.register(
            name="keycloak",
            client_id=settings.keycloak_client_id,
            client_secret=settings.keycloak_client_secret or None,
            server_metadata_url=settings.keycloak_server_metadata_url,
            client_kwargs={
                "scope": "openid profile email",
                "code_challenge_method": "S256",
                "token_endpoint_auth_method": "client_secret_basic"
                if settings.keycloak_client_secret else "none",
            },
        )

    @app.get("/api/auth/login")
    def auth_login():
        if not settings.auth_enabled:
            return jsonify(
                {
                    "auth_enabled": False,
                    "authenticated": True,
                    "mode": "dev-bypass",
                    "message": "Keycloak auth bypassed in local dev mode (set AUTH_ENABLED=true to enforce SSO).",
                }
            )
        try:
            redirect_uri = url_for("auth_callback", _external=True)
            return oauth.keycloak.authorize_redirect(redirect_uri)
        except Exception as exc:
            return (
                jsonify(
                    {
                        "error": "keycloak_unavailable",
                            "message": "The Keycloak sign-in service could not be reached.",
                        "detail": type(exc).__name__,
                    }
                ),
                503,
            )

    @app.get("/api/auth/callback")
    def auth_callback():
        token = oauth.keycloak.authorize_access_token()
        userinfo = dict(token.get("userinfo") or {})
        if "exp" in token and "exp" not in userinfo:
            userinfo["exp"] = token["exp"]
        userinfo["exp"] = min(float(userinfo.get("exp", time.time() + 3600)), time.time() + 3600)
        session["user"] = userinfo
        return redirect("/")

    @app.post("/api/auth/logout")
    def auth_logout():
        session.clear()
        return jsonify({"logged_out": True, "auth_enabled": settings.auth_enabled})

    @app.get("/api/auth/me")
    def auth_me():
        if not settings.auth_enabled:
            return jsonify(
                {
                    "auth_enabled": False,
                    "authenticated": True,
                    "mode": "dev-bypass",
                    "user": {"name": "Authorized Analyst", "roles": ["analyst", "customer_360"]},
                }
            )
        user = session.get("user")
        if not user or _is_session_expired(user):
            return jsonify({"auth_enabled": True, "authenticated": False, "user": None})
        return jsonify(
            {
                "auth_enabled": True,
                "authenticated": True,
                "mode": "keycloak-oidc",
                "user": {
                    "name": user.get("name") or user.get("preferred_username") or "User",
                    "email": user.get("email"),
                    "roles": sorted(_extract_roles(user)),
                },
            }
        )
