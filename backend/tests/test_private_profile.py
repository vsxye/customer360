"""Private records have a dedicated release path. Only fictitious fixtures belong here."""

import io
import json
from datetime import UTC, datetime
from secrets import token_hex

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db import session, staff
from app.db.models import DashboardAuditLog
from app.db.staff_models import LoginThrottle, Staff, StaffSession
from app.main import create_app
from app.services import banking_metrics, customer_repository, private_profile

CIF = "TEST-728896"
TARGET = f"/api/customers/{CIF}"
REVEAL = TARGET + "/private-profile"
BODY = {"as_of_date": "2025-12-31", "purpose": "customer_service"}
SECRET = {
    "cust_name": "Scarlet Sample",
    "per_e_mail": "scarlet@example.invalid",
    "per_mobile_number": "000-555-0001",
    "hometelephone": "000-555-0002",
    "per_dt_of_birth": "1982-03-04",
    "per_national_id": "TEST-ID-739389",
    "per_passport_no": "TEST-PASSPORT-137",
    "ppt_exp_date": "2030-01-13",
    "per_sex": "Synthetic-marker",
}
RECORD = {
    **SECRET,
    "cust_no": CIF,
    "credit_rating": 627,
    "kyc_details": "Confidential KYC notes",
    "unrelated": "Internal notes",
}
USERNAME = "staff-" + token_hex(4)
PASSWORD = token_hex(24)


@pytest.fixture
def app_db(monkeypatch):
    engine = create_engine("sqlite://")
    for model in (Staff, StaffSession, LoginThrottle, DashboardAuditLog):
        model.__table__.create(engine)
    factory = sessionmaker(engine)
    monkeypatch.setattr(session, "get_session_factory", lambda: factory)
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "demo_only", False)
    monkeypatch.setattr(settings, "demo_enabled", False)
    monkeypatch.setattr(settings, "reporting_backend", "oracle")
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))
    staff.main(["create", USERNAME, "--role", "private_profile", "--cif", CIF, "--password-stdin"])
    monkeypatch.setattr(customer_repository, "is_reporting_configured", lambda: True)
    monkeypatch.setattr(customer_repository, "execute_approved_query", lambda *_: [dict(RECORD)])
    monkeypatch.setattr(customer_repository, "cache_get_json", lambda *_: pytest.fail("Redis read"))
    monkeypatch.setattr(
        customer_repository, "cache_set_json", lambda *a, **k: pytest.fail("Redis write")
    )
    try:
        yield create_app().test_client(), factory
    finally:
        engine.dispose()


def login(client):
    response = client.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
    assert response.status_code == 200 and "private_profile" in response.json["user"]["roles"]


def test_explicit_reveal_records_metadata_without_identity_and_never_changes_normal_views(
    app_db, monkeypatch
):
    client, db = app_db
    assert client.post(REVEAL, json=BODY).status_code == 401
    login(client)
    assert client.get(REVEAL).status_code in {404, 405}
    for purpose in private_profile.PURPOSES:
        response = client.post(REVEAL, json={**BODY, "purpose": purpose})
        assert response.status_code == 200, response.json
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json["profile"] == SECRET
        with db() as conn:
            record = conn.scalars(
                select(DashboardAuditLog).order_by(DashboardAuditLog.id.desc())
            ).first()
            meta = json.loads(record.prompt)
            assert meta["ref"] == response.json["audit_ref"] == record.thread_id
            assert (
                meta["purpose"] == purpose
                and meta["staff_id"]
                and meta["mode"] == "private_profile"
            )
            assert record.cif != CIF and len(record.cif) == 64
            assert CIF not in record.prompt and not any(v in record.prompt for v in SECRET.values())

    monkeypatch.setattr("app.main.resolve_context", lambda *_a, **_kw: {"cust_no": CIF})
    profile = client.get(TARGET + "/profile")
    lookup = client.post("/api/search/resolve", json={"identifier": CIF})
    for raw, projected in ((profile, profile.json["rows"][0]), (lookup, lookup.json["profile"])):
        assert raw.status_code == 200
        assert projected["credit_rating"] == 627 and projected["has_passport"]
        assert projected["has_email"] and projected["has_mobile"]
        assert not (set(SECRET) & set(projected))
        assert "kyc_details" not in projected and "unrelated" not in projected
        assert not any(value in raw.get_data(as_text=True) for value in SECRET.values())


def test_reveal_requires_role_and_scope_and_never_demo_or_bypass(app_db, monkeypatch):
    client, db = app_db
    login(client)
    monkeypatch.setattr(
        customer_repository, "fetch_profile_source", lambda *_: pytest.fail("No read")
    )
    assert client.post(REVEAL.replace(CIF, "TEST-2"), json=BODY).status_code == 404
    assert client.post(REVEAL.replace(CIF, "DEMO-CIF-001"), json=BODY).status_code == 403
    assert client.post(REVEAL + "?demo=true", json=BODY).status_code == 403
    assert client.post(REVEAL, json={**BODY, "demo": True}).status_code == 403
    assert (
        client.post(REVEAL, json=BODY, headers={"Origin": "https://other.invalid"}).status_code
        == 403
    )
    for bad in (
        {},
        [],
        {**BODY, "purpose": "other"},
        {**BODY, "purpose": ["compliance"]},
        {**BODY, "as_of_date": ""},
        {**BODY, "as_of_date": "not a date"},
        {**BODY, "cif": "TEST-2"},
    ):
        assert client.post(REVEAL, json=bad).status_code == 400
    with db.begin() as conn:
        person = conn.scalar(select(Staff))
        person.roles = ["admin", "customer_360_all", "bank_reporting"]
    assert client.post(REVEAL, json=BODY).status_code == 403
    monkeypatch.setattr(settings, "auth_enabled", False)
    assert client.post(REVEAL, json=BODY).status_code == 403
    monkeypatch.setattr(settings, "demo_only", True)
    assert client.post(REVEAL, json=BODY).status_code == 403
    with db() as conn:
        assert conn.scalar(select(DashboardAuditLog)) is None


def test_release_fails_closed_on_source_mismatch_or_uncommitted_audit(app_db, monkeypatch):
    client, db = app_db
    login(client)
    original = customer_repository.fetch_profile_source(CIF, BODY["as_of_date"])
    for changes in (
        {"source": "demo-reporting"},
        {"source": "postgres-snapshot"},
        {"tool": "ACCOUNT_SUMMARY"},
        {"rows": [{**RECORD, "cust_no": "TEST-1"}]},
        {"rows": [RECORD, RECORD]},
    ):
        monkeypatch.setattr(
            customer_repository,
            "fetch_profile_source",
            lambda *_, altered=changes: {**original, **altered},
        )
        response = client.post(REVEAL, json=BODY)
        assert response.status_code == 503
        assert "profile" not in response.json and SECRET["cust_name"] not in response.get_data(
            as_text=True
        )
    with db() as conn:
        assert conn.scalar(select(DashboardAuditLog)) is None
    monkeypatch.setattr(customer_repository, "fetch_profile_source", lambda *_: original)
    # Force an actual insert failure at commit.
    DashboardAuditLog.__table__.drop(db.kw["bind"])
    response = client.post(REVEAL, json=BODY)
    assert response.status_code == 503 and response.headers["Cache-Control"] == "no-store"
    assert not any(value in response.get_data(as_text=True) for value in SECRET.values())


@pytest.mark.parametrize("backend", ["postgres", "oracle"])
def test_private_source_and_fallback_skip_cache_and_report_drops_contact_fields(
    monkeypatch, backend
):
    calls = []

    def read(tool, params):
        calls.append(tool)
        return [] if tool == "CUSTOMER_PROFILE" else [dict(RECORD)]

    monkeypatch.setattr(settings, "reporting_backend", backend)
    monkeypatch.setattr(customer_repository, "is_reporting_configured", lambda: True)
    monkeypatch.setattr(customer_repository, "execute_approved_query", read)
    monkeypatch.setattr(customer_repository, "cache_get_json", lambda *_: pytest.fail("Redis read"))
    monkeypatch.setattr(
        customer_repository, "cache_set_json", lambda *a, **k: pytest.fail("Redis write")
    )
    now = datetime.now(UTC)
    snapshot = (
        {"run_id": "v1", "source_snapshot_at": now, "imported_at": now}
        if backend == "postgres"
        else None
    )
    monkeypatch.setattr(customer_repository, "snapshot_info", lambda: snapshot)
    monkeypatch.setattr(banking_metrics, "selected_snapshot", lambda *_: snapshot)
    monkeypatch.setattr(banking_metrics, "is_reporting_configured", lambda: True)
    monkeypatch.setattr("app.services.customer_summary.lookup_nbs_risk_rating", lambda *_: None)
    raw = customer_repository.fetch_profile_source(CIF, BODY["as_of_date"])
    assert raw["rows"][0]["per_passport_no"] == SECRET["per_passport_no"]
    assert raw["cached"] is False
    data = banking_metrics.metric_results(["c360-profile"], CIF, BODY["as_of_date"], demo=False)
    row = data["c360-profile"]["rows"][0]
    assert calls == ["CUSTOMER_PROFILE", "CUSTOMER_PROFILE_FCUBS"] * 2
    assert row["age_years"] == 43 and row["has_national_id"]
    assert not (set(row) & set(SECRET))
    assert not any(value in json.dumps(data, default=str) for value in SECRET.values())


def test_summary_and_accounts_strip_sensitive_nested_fields(app_db, monkeypatch):
    client, _ = app_db
    login(client)
    row = {**RECORD, "email": "other@example.invalid", "account_no": "TEST-123456"}
    monkeypatch.setattr(
        "app.services.customer_summary.fetch_customer_summary",
        lambda *_: {"profile": row, "accounts": [row]},
    )
    monkeypatch.setattr(customer_repository, "fetch_customer_accounts", lambda *_: {"rows": [row]})
    for resource in ("summary", "accounts"):
        response = client.get(TARGET + "/" + resource)
        assert response.status_code == 200
        text = response.get_data(as_text=True)
        assert "other@example.invalid" not in text and "TEST-123456" not in text
        assert "456" in text and not any(value in text for value in SECRET.values())


def test_private_literals_are_removed_from_current_and_prior_model_prompts(monkeypatch):
    from app.services import conversation_service

    questions = []

    def capture(_system, content, **kwargs):
        questions.append(content)
        return "Duration is a measure of interest rate sensitivity."

    monkeypatch.setattr(conversation_service, "generate_with_qwen", capture)
    conversation_service.open_ended_banking_reply(
        "Explain duration risk for my customer. Name: Scarlet Sample",
        "customer-360",
        "2025-12-31",
        history=[
            {"role": "user", "content": "accounts whr name is Scarlet Sample"},
            {"role": "user", "content": "email scarlet@example.invalid passport: SECRET"},
            {"role": "user", "content": "show portfolio for 'Scarlet Sample'"},
            {"role": "assistant", "content": "Scarlet Sample"},
        ],
    )
    assert questions and "duration risk" in questions[0]
    assert not any(s in questions[0] for s in ("Scarlet", "scarlet@", "SECRET"))
