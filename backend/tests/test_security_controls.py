"""Exercise the browser and server boundary on a private, in-memory staff store."""

from pathlib import Path
from secrets import token_hex
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from werkzeug.security import generate_password_hash

from app import auth
from app.config import Settings, settings
from app.db import session
from app.db.staff_models import LoginThrottle, Staff, StaffSession
from app.main import create_app
from app.services.context_resolver import ContextError, resolve_context

ORIGIN = "https://bank.example"
LOGIN = "/api/auth/login"
STATUS = "/api/auth/me"
AGENTS = "/api/agents"
LOGOUT = "/api/auth/logout"
IDLE = "X-Session-Idle-Until"
CREDENTIALS = {"username": "staff-" + token_hex(4), "password": token_hex(24)}
START = 1_800_000_000


@pytest.fixture
def production(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "flask_secret_key", token_hex(32))
    monkeypatch.setattr(settings, "demo_only", False)
    monkeypatch.setattr(settings, "demo_enabled", False)
    monkeypatch.setattr(settings, "agent_llm_enabled", False)
    monkeypatch.setattr(settings, "reporting_backend", "oracle")
    monkeypatch.setattr(
        settings,
        "cors_origins",
        "https://staff.example,https://*.example,http://localhost:5173,https://other.example/a,"
        "https://[::1]:444,https://invalid.example:99999,https://user@company.example",
    )
    return create_app()


@pytest.fixture
def signed_in(production, monkeypatch):
    engine = create_engine("sqlite://")
    for table in (Staff, StaffSession, LoginThrottle):
        table.__table__.create(engine)
    db = sessionmaker(engine, autoflush=False)
    monkeypatch.setattr(session, "get_session_factory", lambda: db)
    with db.begin() as store:
        store.add(
            Staff(
                username=CREDENTIALS["username"],
                name="Casey",
                roles=["rm_reporting"],
                allowed_cifs=[],
                password_hash=generate_password_hash(CREDENTIALS["password"]),
            )
        )
    clock = SimpleNamespace(now=START)
    monkeypatch.setattr(auth, "time", SimpleNamespace(time=lambda: clock.now))
    client = production.test_client()
    login = client.post(LOGIN, json=CREDENTIALS, base_url=ORIGIN)
    assert login.status_code == 200
    yield client, db, clock, login
    engine.dispose()


def test_idle_timeout_and_cookie_flags(signed_in):
    client, db, clock, login = signed_in
    cookie = login.headers["Set-Cookie"]
    assert all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=Lax"))
    assert login.json["expires_at"] == START + 3600
    assert login.json["idle_expires_at"] == START + 900 == int(login.headers[IDLE])
    clock.now += 899
    assert client.get(STATUS, base_url=ORIGIN).json == login.json
    assert client.head(AGENTS, base_url=ORIGIN).status_code == 200
    with db() as store:
        assert store.scalar(select(StaffSession.expires_at)) == START + 900
    clock.now += 1
    expired = client.get(AGENTS, base_url=ORIGIN)
    assert expired.status_code == 401 and IDLE not in expired.headers
    assert client.get_cookie("session", domain="bank.example") is None


def test_active_session_cannot_exceed_absolute_deadline(signed_in):
    client, db, clock, login = signed_in
    for elapsed in (600, 1200, 1800, 2400, 3000, 3599):
        clock.now = START + elapsed
        response = client.get(AGENTS, base_url=ORIGIN)
        assert response.status_code == 200
        deadline = min(START + 3600, clock.now + 900)
        assert int(response.headers[IDLE]) == deadline
        with db() as store:
            assert store.scalar(select(StaffSession.expires_at)) == deadline
        assert client.get(STATUS, base_url=ORIGIN).json["expires_at"] == login.json["expires_at"]
    clock.now += 1
    assert client.get(AGENTS, base_url=ORIGIN).status_code == 401


def test_cross_origin_and_fetch_metadata(production):
    assert auth.browser_origins() == {"https://staff.example", "https://[::1]:444"}
    client = production.test_client()
    for origin in ("https://staff.example", "https://[::1]:444"):
        response = client.options(
            LOGIN,
            base_url=ORIGIN,
            headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
        )
        assert response.headers["Access-Control-Allow-Origin"] == origin
        assert response.headers["Access-Control-Allow-Credentials"] == "true"
    for headers in (
        {"Origin": "null"},
        {"Origin": "https://staffXexample"},
        {"Origin": "http://localhost:5173"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ):
        response = client.post(LOGOUT, base_url=ORIGIN, headers=headers)
        assert response.status_code == 403
        assert "Access-Control-Allow-Origin" not in response.headers
        assert client.get(STATUS, base_url=ORIGIN, headers=headers).status_code == 403
    assert client.post(LOGOUT, base_url=ORIGIN, headers={"Origin": ORIGIN}).status_code == 200
    assert client.post(LOGOUT, base_url=ORIGIN).status_code == 200


def test_login_bound_and_error_headers(production):
    client = production.test_client()
    large = client.post(LOGIN, json={**CREDENTIALS, "extra": "x" * auth.LOGIN_MAX_BYTES})
    assert large.status_code == 413 and large.is_json
    missing = client.get("/api/unknown")
    assert missing.status_code == 404
    for response in (large, missing, client.get(AGENTS), client.get(STATUS)):
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert response.headers["Cross-Origin-Resource-Policy"] == "same-origin"
        assert "camera=()" in response.headers["Permissions-Policy"]
        assert "form-action 'none'" in response.headers["Content-Security-Policy"]


def test_unhandled_error_keeps_private_values_out_of_response_and_log(production, caplog):
    @production.get("/api/fixture/<value>")
    def broken(value):
        raise RuntimeError("synthetic diagnostic " + value)

    response = production.test_client().get("/api/fixture/synthetic-identifier")
    assert response.status_code == 500 and response.is_json
    assert "broken" in caplog.text
    for secret in ("synthetic diagnostic", "synthetic-identifier"):
        assert secret not in caplog.text and secret not in response.text


def test_deployment_guardrails(production, monkeypatch):
    with pytest.raises(ValidationError):
        Settings(app_env="prodution")
    assert auth._is_session_expired({"exp": float("inf")})
    monkeypatch.setattr(settings, "app_env", "workstation")
    monkeypatch.setattr(settings, "cors_origins", "http://127.0.0.1:3300,https://other.example")
    assert auth.browser_origins() == {"http://127.0.0.1:3300"}
    assert create_app().test_client().get(STATUS, base_url=ORIGIN).status_code == 403
    monkeypatch.setattr(settings, "auth_enabled", False)
    with pytest.raises(RuntimeError):
        create_app()


@pytest.mark.parametrize("environment", ["workstation", "production"])
@pytest.mark.parametrize(
    "override",
    [
        {"auth_enabled": False},
        {"demo_only": True},
        {"demo_enabled": True},
        {"demo_enabled": True, "demo_only": True},
    ],
)
def test_staff_deployments_reject_unsafe_modes(production, monkeypatch, environment, override):
    monkeypatch.setattr(settings, "app_env", environment)
    for key, value in override.items():
        monkeypatch.setattr(settings, key, value)
    with pytest.raises(RuntimeError, match="Staff deployments"):
        create_app()


@pytest.mark.parametrize("environment", ["development", "workstation", "production"])
def test_no_fixture_routes_by_default(production, monkeypatch, environment):
    assert Settings.model_fields["demo_enabled"].default is False
    assert Settings.model_fields["demo_only"].default is False
    monkeypatch.setattr(settings, "app_env", environment)
    monkeypatch.setattr(settings, "reporting_backend", "postgres")
    monkeypatch.setattr("app.main.selected_snapshot", lambda *_: pytest.fail("Unexpected snapshot"))
    app = create_app()
    disabled = {"/api/demo/reset", "/api/assistant/demo"}
    assert not disabled.intersection(rule.rule for rule in app.url_map.iter_rules())
    client = app.test_client()
    for path in disabled:
        assert client.post(path, json={}).status_code == 404
        assert client.options(path).status_code == 404
    assert client.post("/api/assistant/query", json={"prompt": "hello"}).status_code == 401
    assert client.get("/api/dashboards/ceo/metrics").status_code == 401


def test_staff_rejects_legacy_selectors_before_reporting(signed_in, monkeypatch):
    client, _, _, login = signed_in
    assert login.json["mode"] == "staff" and login.json["authenticated"]
    assert not login.json["demo_enabled"] and not login.json["demo_only"]
    monkeypatch.setattr(settings, "reporting_backend", "postgres")

    def no_read(*args, **kwargs):
        pytest.fail("A refused request reached the reporting source")

    monkeypatch.setattr("app.main.selected_snapshot", no_read)
    monkeypatch.setattr("app.main.metric_results", no_read)
    monkeypatch.setattr("app.services.context_resolver.selected_snapshot", no_read)
    for path in (
        "/api/dashboards/ceo/overview?demo=yes",
        "/api/dashboards/ceo/metrics?demo=true",
        "/api/dashboards/ceo/overview?demo=false&demo=1",
        "/api/conversations?demo=true",
        "/api/agents?demo=TRUE",
    ):
        assert client.get(path, base_url=ORIGIN).status_code == 403
    for path in (
        "/api/context/resolve",
        "/api/search/resolve",
        "/api/assistant/query",
        "/api/conversations",
        LOGIN,
    ):
        assert client.post(path, base_url=ORIGIN, json={"demo": True}).status_code == 403
    for selector in ("yes", "true", 1):
        response = client.post(
            "/api/assistant/query", base_url=ORIGIN, json={"prompt": "CEO", "demo": selector}
        )
        assert response.status_code == 403
    with pytest.raises(ContextError) as error:
        resolve_context("cif", "100", demo=True)
    assert error.value.status_code == 403


def test_web_proxy_restricts_its_origin_and_streams_private_requests():
    nginx = (Path(__file__).resolve().parents[2] / "frontend/nginx.conf").read_text()
    assert 'Cross-Origin-Resource-Policy "same-origin" always;' in nginx
    assert 'Cross-Origin-Opener-Policy "same-origin" always;' in nginx
    api = nginx.split("location /api/ {", 1)[1].split("}", 1)[0]
    for directive in ("proxy_request_buffering off;", "proxy_buffering off;", "proxy_cache off;"):
        assert directive in api
