"""Defensive production response checks, using synthetic records only."""

import json
import secrets

import pytest

from app import main
from app.config import settings


@pytest.fixture()
def production(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "flask_secret_key", secrets.token_urlsafe(32))
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "demo_only", False)
    monkeypatch.setattr(settings, "demo_enabled", False)
    monkeypatch.setattr(settings, "agent_llm_enabled", False)
    monkeypatch.setattr(settings, "cors_origins", "http://localhost:5173,https://staff.example")
    monkeypatch.setattr(settings, "reporting_backend", "oracle")
    monkeypatch.setattr(main, "is_reporting_configured", lambda: False)
    return main.create_app().test_client()


def test_public_liveness_no_model_or_storage_details(production):
    response = production.get("/api/health")
    assert set(response.json) == {"status", "release"}
    for name in ("model", "postgres", "oracle", "redis"):
        private = production.get("/api/health/" + name)
        assert private.status_code == 401
        assert private.headers["Cache-Control"] == "no-store"
        assert private.headers["X-Content-Type-Options"] == "nosniff"
    assert (
        production.post("/api/auth/logout", headers={"Origin": "http://localhost:5173"}).status_code
        == 403
    )
    assert (
        production.post("/api/auth/logout", headers={"Origin": "https://staff.example"}).status_code
        == 200
    )


def request_report(client, monkeypatch):
    user = dict(id=41, roles=["customer_360_all"], allowed_cifs=[])
    monkeypatch.setattr("app.auth.current_staff", lambda: user)
    monkeypatch.setattr(main, "current_staff", lambda: user)
    monkeypatch.setattr(
        main,
        "metric_results",
        lambda *a, **k: {
            "c360-accounts": {
                "scope": "customer",
                "source": "oracle-thin",
                "rows": [{"currency": "USD", "acc_current_bal_acy": 17001}],
                "title": "Accounts",
                "tool": "ACCOUNT_SUMMARY",
                "as_of_date": "2025-12-31",
            }
        },
    )
    return client.post(
        "/api/assistant/query",
        json={
            "prompt": "Show accounts and balances",
            "cif": "TEST-09531",
            "metric_ids": ["c360-accounts"],
            "thread_id": "private-session-name",
        },
    )


def test_protected_report_not_released_on_audit_failure(production, monkeypatch):
    def unavailable():
        raise RuntimeError("synthetic-error-detail")

    monkeypatch.setattr("app.db.session.get_session_factory", unavailable)
    result = request_report(production, monkeypatch)
    assert result.status_code == 503
    assert "datasets" not in result.json
    assert "synthetic-error-detail" not in result.text


def test_audit_ref_matches_metadata_only(production, monkeypatch):
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from app.db.models import DashboardAuditLog

    engine = create_engine("sqlite://")
    DashboardAuditLog.__table__.create(engine)
    factory = sessionmaker(engine)
    monkeypatch.setattr("app.db.session.get_session_factory", lambda: factory)
    result = request_report(production, monkeypatch)
    assert result.status_code == 200
    with factory() as db:
        record = db.scalar(select(DashboardAuditLog))
        evidence = json.loads(record.prompt)
        assert evidence["ref"] == result.json["audit_ref"]
        assert evidence["staff_id"] == 41
        assert ["evidence_review", "ok"] in evidence["steps"]
        assert record.matched_widgets == "c360-accounts"
        assert all(
            value not in repr(vars(record))
            for value in ("private-session-name", "TEST-09531", "Show accounts", "17001.00")
        )
        assert "rows" not in evidence and "prompt" not in evidence


def test_unverified_personalized_model_answer_is_withheld(monkeypatch):
    from app.services import conversation_service

    monkeypatch.setattr(
        conversation_service, "generate_with_qwen", lambda *args, **kwargs: "Your loan is approved."
    )
    result, generated = conversation_service.open_ended_banking_reply(
        "Discuss banking strategy in general", "ceo", "2025-12-31"
    )
    assert not generated
    assert "approved." not in result
    assert "cannot verify" in result
