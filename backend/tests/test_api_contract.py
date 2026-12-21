from __future__ import annotations

from app.agents.assistant_graph import run_assistant_graph
from app.config import settings
from app.main import create_app
from app.services.query_registry import APPROVED_QUERY_REGISTRY


def test_health_endpoint():
    client = create_app().test_client()
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "ok"
    assert "oracle" in body["services"]
    assert "llm" in body["services"]


def test_query_registry_is_readonly():
    forbidden = ("INSERT ", "UPDATE ", "DELETE ", "ALTER ", "DROP ", "CREATE ", "TRUNCATE ")
    assert len(APPROVED_QUERY_REGISTRY) >= 10
    for name, spec in APPROVED_QUERY_REGISTRY.items():
        upper_sql = spec.sql.strip().upper()
        assert upper_sql.startswith(("SELECT", "WITH ")), f"{name} must be a read-only report"
        assert not any(tok in upper_sql for tok in forbidden), f"{name} has forbidden DDL/DML"


def test_safe_name_rejection(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    client = create_app().test_client()
    res = client.post("/api/search/resolve", json={"identifier": "Example Customer"})
    assert res.status_code == 400
    body = res.get_json()
    assert body["resolved"] is False
    assert "unique identifier" in body["message"].lower()


def test_numeric_cif_resolve_and_summary(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    monkeypatch.setattr(settings, "oracle_user", "")
    client = create_app().test_client()
    res = client.post("/api/search/resolve", json={"identifier": "1169518"})
    assert res.status_code == 200
    assert res.get_json()["resolved"] is True

    summary = client.get("/api/customers/1169518/summary?as_of_date=2025-12-31")
    assert summary.status_code == 200
    body = summary.get_json()
    assert body["cust_no"] == "1169518"
    assert "kpis" in body


def test_langgraph_routing_and_safe_fallback():
    ids, fallback, confidence, _summary, trace = run_assistant_graph(
        "show loan position and repayment trend",
        "customer-360",
        "1169518",
        "pytest-t1",
    )
    assert not fallback
    assert confidence > 0.5
    assert "c360-loan-position" in ids
    assert any(s.node == "intent_router" for s in trace)

    fb_ids, fb_flag, _fb_conf, _fb_sum, fb_trace = run_assistant_graph(
        "weather forecast on mars",
        "customer-360",
        "1169518",
        "pytest-t2",
    )
    assert fb_flag is True
    assert fb_ids == []
    assert any(s.node == "safe_recovery" for s in fb_trace)


def test_demo_chat_opens_multiple_metrics_and_keeps_conversation_scope(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    client = create_app().test_client()
    body = {"cif": "0000100", "prompt": "Show accounts and loan position"}
    assert client.post("/api/assistant/query", json=body).status_code == 401
    first = client.post("/api/assistant/demo", json=body).get_json()
    assert first["widget_ids"] == ["c360-accounts", "c360-loan-position"]
    assert first["datasets"] == {}

    second = client.post("/api/assistant/demo", json={
        **body,
        "prompt": "Show those as of 2025-11-30",
        "previous_metric_ids": [*first["widget_ids"], "unregistered-metric"],
    }).get_json()
    assert second["widget_ids"] == first["widget_ids"]
    assert second["as_of_date"] == "2025-11-30"
    assert second["datasets"] == {}
    assert any(step["node"] == "conversation" for step in second["trace"])


def test_all_dashboard_metrics_have_queries():
    from app.services.banking_metrics import metric_catalog
    from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

    catalog = metric_catalog()
    for ids in DASHBOARD_ALL_WIDGETS.values():
        assert set(ids) <= catalog.keys()
        for wid in ids:
            for tool in catalog[wid]["tool"].split(" + "):
                assert tool in APPROVED_QUERY_REGISTRY


def test_named_metric_can_open_from_a_different_dashboard():
    from app.services.widget_catalog import keyword_route

    assert keyword_route("show the credit arrears by branch as a chart", "customer-360") == [
        "crd-arrears-branch",
    ]


def test_conversation_never_emits_an_invented_number(monkeypatch):
    from app.services import conversation_service as conversation

    datasets = {
        "cfo-branch-profit": {
            "title": "Branch Profitability",
            "as_of_date": "2025-12-31",
            "rows": [{"branch_name": "Example", "net_result_lcy": 25}],
        }
    }
    monkeypatch.setattr(
        conversation, "generate_with_qwen", lambda *a, **k: '{"reply":"Here is a summary. [FACT_A]"}',
    )
    answer, narrated = conversation.conversational_reply("How much was the branch's net result?", datasets)
    assert narrated and answer == (
        "Here is a summary. In branch profitability, Example shows net result of MWK 25."
    )

    monkeypatch.setattr(
        conversation, "generate_with_qwen", lambda *a, **k: '{"reply":"Profit was 800. [FACT_A]"}',
    )
    answer, narrated = conversation.conversational_reply("What was the net result?", datasets)
    assert not narrated and "800" not in answer and "MWK 25" in answer
