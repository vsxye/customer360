"""Check the shared Redis boundary with in-memory synthetic report rows."""

import json
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest
from sqlglot import parse_one

from app.config import settings
from app.services import customer_repository as reports
from app.services import customer_summary, redis_cache
from app.services.query_registry import APPROVED_QUERY_REGISTRY
from app.services.reporting_store import using_snapshot

DAY = date(2025, 12, 31)
TOOL = "CFO_INCOME_COMPOSITION"
ROWS = [{"category": "Interest", "amount_lcy": 32}]


@pytest.fixture
def store(monkeypatch):
    cache, reads, writes, queries = {}, [], [], []

    def get(key):
        reads.append(key)
        return cache.get(key)

    def setex(key, ttl, value):
        cache[key] = value
        writes.append((key, ttl, json.loads(value)))

    def query(name, _params):
        queries.append(name)
        if name == TOOL:
            return ROWS
        if name == "BRANCH_NAME":
            return [{"branch_name": "Fixture branch"}]
        if name == "NBS_RISK_RATING":
            return [{"risk_rating": "Fixture rating"}]
        return [{"account_no": "TEST-123456", "cust_no": "TEST-5"}]

    monkeypatch.setattr(settings, "reporting_backend", "postgres")
    monkeypatch.setattr(redis_cache, "_get_client", lambda: SimpleNamespace(get=get, setex=setex))
    for service in (reports, customer_summary):
        monkeypatch.setattr(service, "is_reporting_configured", lambda: True)
        monkeypatch.setattr(service, "execute_approved_query", query)
    info = {"run_id": "fixture", "source_snapshot_at": datetime(2025, 12, 31, tzinfo=UTC)}
    with using_snapshot(info):
        yield SimpleNamespace(cache=cache, reads=reads, writes=writes, queries=queries, info=info)


def report(tool=TOOL, customer="bank", **params):
    return reports._cached_oracle_fetch(
        customer, str(DAY), "dashboard-metric:" + tool, tool, {"exec_date": DAY, **params}
    )


def test_reviewed_list_matches_registered_bank_projections():
    for tool, columns in reports.AGGREGATE_COLUMNS.items():
        spec = APPROVED_QUERY_REGISTRY[tool]
        assert spec.scope == "bank"
        assert set(spec.required_params) <= {
            "exec_date",
            "year_start",
            "start_date",
            "month_start",
            "prior_date",
            "prior_two_date",
        }
        statement = parse_one(spec.sql, read="oracle")
        assert set(statement.named_selects) == set(columns.split()), tool


def test_customer_and_individual_reports_bypass_shared_storage(store):
    for tool in (
        "CUSTOMER_PROFILE",
        "CUSTOMER_PROFILE_FCUBS",
        "ACCOUNT_SUMMARY",
        "LOAN_SUMMARY",
        "DEPOSIT_HISTORY",
        "CROSS_BORDER_TRANSACTIONS",
        "TRANSACTION_CHANNELS",
        "CUSTOMER_CREDIT_HISTORY",
        "CREDIT_LOAN_EVIDENCE",
        "RM_ACCOUNT_STATUS",
    ):
        assert not report(tool, "TEST-5", cust_no="TEST-5")["cached"]
    for tool in (
        "CEO_LARGE_LOAN_EXPOSURES",
        "MARKETING_DORMANT_ACCOUNTS",
        "RM_BEST_BY_BRANCH",
        "RM_ALL_PERFORMANCE",
        "UNREVIEWED_REPORT",
    ):
        assert not report(tool)["cached"]
    assert not report(customer="TEST-5")["cached"]
    assert not report(selected_account="TEST-123456")["cached"]
    assert customer_summary.lookup_nbs_risk_rating("TEST-5") == "Fixture rating"
    assert customer_summary.lookup_branch_name("XX") == "Fixture branch"
    assert not store.reads and not store.writes


def test_only_aggregate_rows_cached_by_snapshot_source_and_filters(store):
    first = report()
    assert not first["cached"] and first["rows"] == ROWS
    assert report() == {**first, "cached": True}
    assert store.queries == [TOOL]
    assert len(store.writes) == 1
    key, ttl, body = store.writes[0]
    assert key.startswith("banking_ai:aggregate-v1:postgres-snapshot:fixture:")
    assert ttl == 900 and body == {"rows": ROWS}
    assert not report(selected_branch="AA")["cached"]
    assert not report(selected_currency="MWK")["cached"]
    with using_snapshot({**store.info, "synthetic": True}):
        assert not report()["cached"]
    with using_snapshot({**store.info, "run_id": "new"}):
        assert not report()["cached"]
    assert len(set(store.reads)) == 5


def test_legacy_and_malformed_payloads_cannot_be_reused(store, monkeypatch):
    old = redis_cache.make_cache_key(
        f"postgres-snapshot:fixture:{DAY}:dashboard-metric:{TOOL}", {"exec_date": DAY}
    )
    store.cache[old] = json.dumps({"rows": [{"cust_no": "TEST-5"}]})
    assert report()["rows"] == ROWS
    assert old not in store.reads
    active = store.reads[-1]
    for malformed in (
        {"rows": ROWS, "cust_no": "TEST-5"},
        {"rows": [{**ROWS[0], "account_no": "TEST-123456"}]},
        {"rows": [{"category": {"cust_no": "TEST-5"}, "amount_lcy": 32}]},
    ):
        store.cache[active] = json.dumps(malformed)
        assert report()["cached"] is False
    store.cache.clear()
    store.writes.clear()
    monkeypatch.setattr(
        reports, "execute_approved_query", lambda *_: [{**ROWS[0], "name": "Casey"}]
    )
    assert not report()["cached"] and not store.writes


def test_live_oracle_and_errors_do_not_use_or_publish_private_cache_entries(store, monkeypatch):
    monkeypatch.setattr(settings, "reporting_backend", "oracle")
    assert not report()["cached"]
    assert not store.reads and not store.writes

    def unavailable(*_):
        raise ValueError("Fixture diagnostic with private information")

    monkeypatch.setattr(reports, "execute_approved_query", unavailable)
    error = report()
    assert not error["rows"] and error["source"] == "error-fallback"
    assert "private" not in error["message"] and "ValueError" not in error["message"]
