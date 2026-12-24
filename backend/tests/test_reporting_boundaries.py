from datetime import date, datetime

import pytest

from app.config import settings
from app.main import create_app
from app.services.conversation_service import _fact
from app.services.custom_widgets import customize_datasets
from app.services.date_conditions import filter_datasets_by_date_condition, parse_date_condition
from app.services.model_service import generate_with_qwen


def test_unavailable_history_is_not_evidence_of_good_standing():
    result = _fact({"title": "Delinquency", "tool": "DELINQUENCY_HISTORY",
                    "rows": [], "source": "unavailable", "message": "Source offline"}, "")
    assert "offline" in result and "No delinquent" not in result


@pytest.mark.parametrize("prompt", [
    "on 31/02/2025", "as of Feb 29 2025", "on 2025-2-30", "in Q5 2025",
    "last 0 days", "last 800 days", "on 30 February 2025",
])
def test_invalid_dates_do_not_silently_fall_back(prompt):
    assert parse_date_condition(prompt, date(2025, 12, 31)).error


@pytest.mark.parametrize("value", ["2025-01-01", datetime(2025, 1, 1), None])
def test_single_row_on_wrong_date_is_removed(value):
    cond = parse_date_condition("on 2025-01-02", date(2025, 12, 31))
    result = filter_datasets_by_date_condition({"test": {"rows": [{"exec_date": value}]}}, cond)
    assert result["test"]["rows"] == []


def test_explicit_period_operators():
    end = date(2025, 12, 31)
    assert parse_date_condition("last 1 days", end).low == end
    assert parse_date_condition("before 2025-06-01", end).high == date(2025, 5, 31)
    assert parse_date_condition("after 2025-06-01", end).low == date(2025, 6, 2)
    assert parse_date_condition("since 2025-06-01", end).low == date(2025, 6, 1)


def test_exclusion_is_not_also_an_inclusion():
    data = {"accounts": {"title": "Accounts", "source": "oracle-thin",
                         "rows": [{"currency": "USD"}, {"currency": "MWK"}]}}
    widgets, notes = customize_datasets("accounts where currency is not USD", data)
    assert not notes and widgets[0]["rows"] == [{"currency": "MWK"}]


def test_bad_model_payload_falls_back(monkeypatch):
    class Dummy:
        def post(self, *args, **kwargs):
            return self

        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": None}

    monkeypatch.setattr("app.services.model_service._get_client", lambda: Dummy())
    assert generate_with_qwen("test", "test") is None


def test_bank_report_requires_no_cif(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    monkeypatch.setattr("app.main.metric_results", lambda *a, **kw: {})
    client = create_app().test_client()
    response = client.post("/api/assistant/query", json={"prompt": "Show NPL by branch", "dashboard_id": "credit"})
    assert response.status_code == 200
    assert response.json["widget_ids"] == ["crd-npl-branch"]
    assert "demo" not in response.json["summary"].lower()
