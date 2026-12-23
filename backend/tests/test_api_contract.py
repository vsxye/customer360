from __future__ import annotations

import httpx

from app.agents.assistant_graph import run_assistant_graph
from app.config import settings
from app.main import create_app
from app.services import model_service
from app.services.query_registry import APPROVED_QUERY_REGISTRY


def test_health_endpoint():
    client = create_app().test_client()
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "ok"
    assert "oracle" in body["services"]
    assert "llm" in body["services"]


def test_embedding_health_probes_during_interactive_cooldown(monkeypatch):
    monkeypatch.setattr(model_service, "_embed_cooldown_until", float("inf"))

    def cold_model(texts, *, timeout):
        assert texts == ["healthcheck"]
        assert timeout > 4.0
        return [[0.0] * settings.embedding_dim]

    monkeypatch.setattr(model_service, "embed_batch_with_bge", cold_model)
    assert model_service.check_embedding_health().startswith("online")
    assert model_service._embed_cooldown_until == 0.0


def test_embedding_health_timeout_leaves_interactive_requests_available(monkeypatch):
    monkeypatch.setattr(model_service, "_embed_cooldown_until", 0.0)

    def unavailable_model(texts, *, timeout):
        raise httpx.ReadTimeout("test timeout")

    monkeypatch.setattr(model_service, "embed_batch_with_bge", unavailable_model)
    assert model_service.check_embedding_health() == "offline"
    assert model_service._embed_cooldown_until == 0.0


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
    follow_up = client.post("/api/assistant/demo", json={
        **body, "dashboard_id": "rm", "prompt": "Show those as of 2025-11-30 for the portfolio review",
        "previous_metric_ids": ["rm-deposit-trend"],
    }).get_json()
    assert follow_up["widget_ids"] == ["rm-deposit-trend"]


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
            "source": "oracle-thin",
            "tool": "CFO_BRANCH_PROFIT",
            "as_of_date": "2025-12-31",
            "rows": [{"branch_name": "Example", "net_result_lcy": 25}],
        }
    }
    monkeypatch.setattr(
        conversation, "generate_with_qwen", lambda *a, **k: '{"reply":"Here is a summary. [FACT_A]"}',
    )
    # Default fast mode bypasses LLM narration latency and returns the verified fact directly.
    fast_answer, fast_narrated = conversation.conversational_reply("How much was the branch's net result?", datasets)
    assert not fast_narrated and "MWK 25" in fast_answer
    # When LLM narration is opted in, placeholder grounding still blocks invented numbers.
    monkeypatch.setattr(settings, "llm_narrate_enabled", True)
    answer, narrated = conversation.conversational_reply("How much was the branch's net result?", datasets)
    assert narrated and answer.startswith(
        "Here is a summary. In branch profitability, Example shows net result of MWK 25."
    )
    assert "Descriptive analysis." in answer and "Prescriptive next steps." in answer

    monkeypatch.setattr(
        conversation, "generate_with_qwen", lambda *a, **k: '{"reply":"Profit was 800. [FACT_A]"}',
    )
    answer, narrated = conversation.conversational_reply("What was the net result?", datasets)
    assert not narrated and "800" not in answer and "MWK 25" in answer

    monkeypatch.setattr(
        conversation, "generate_with_qwen", lambda *a, **k: '{"reply":"[FACT_A] [FACT_D]"}',
    )
    answer, narrated = conversation.conversational_reply("What was the net result?", datasets)
    assert not narrated and "FACT_D" not in answer


def test_deposit_inflow_routes_and_uses_approved_report(monkeypatch):
    from app import main

    def report(ids, _cif, as_of, **options):
        assert ids == ["agb-top-inflow"]
        assert options["expanded_rankings"] is False
        return {ids[0]: {
            "title": "Top 10 Deposit Inflow Branches", "tool": "AGENCY_TOP_INFLOW_BRANCHES",
            "rows": [{"branch_code": "100", "branch_name": "Example", "credit_inflow_lcy": 8}],
            "source": "oracle-thin", "as_of_date": as_of, "row_limit": 10,
        }}

    monkeypatch.setattr(settings, "auth_enabled", False)
    monkeypatch.setattr(main, "metric_results", report)
    monkeypatch.setattr("app.services.conversation_service.generate_with_qwen", lambda *a, **k: None)
    result = main.create_app().test_client().post("/api/assistant/query", json={
        "cif": "0000100", "dashboard_id": "agency-banking", "prompt": "Show top 10 deposit inflows",
    }).get_json()
    assert result["widget_ids"] == ["agb-top-inflow"]
    assert result["datasets"]["agb-top-inflow"]["rows"]
    assert "MWK 8" in result["summary"]
    assert not result["custom_widgets"]


def test_gradient_can_style_multiple_new_metrics(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    result = create_app().test_client().post("/api/assistant/demo", json={
        "cif": "0000100", "prompt":
            "Show accounts and loan position with a gradient from navy, rgb(20, 30, 40), lime and #bcd",
    }).get_json()
    assert result["widget_ids"] == ["c360-accounts", "c360-loan-position"]
    assert result["ui_actions"][0]["palette"] == ["#1e3a8a", "#141e28", "#65a30d", "#bbccdd"]

    ask = create_app().test_client().post("/api/assistant/demo", json={
        "cif": "0000100", "dashboard_id": "agency-banking",
        "prompt": "Give me deposit inflows with a gradient from navy, lime, cyan, and #ab37d8",
    }).get_json()
    assert ask["widget_ids"] == ["agb-top-inflow"]
    assert ask["ui_actions"][0]["type"] == "set_gradient"

    ranked = create_app().test_client().post("/api/assistant/demo", json={
        "cif": "0000100", "dashboard_id": "agency-banking",
        "prompt": "Let me see top 3 deposit inflows in a custom view as a horizontal bar chart "
                  "with a gradient from navy, teal, salmon and hsl(280, 80%, 40%)",
    }).get_json()
    assert ranked["widget_ids"] == ["agb-top-inflow"]
    assert ranked["ui_actions"][0]["palette"][-1] == "#8114b8"


def test_custom_view_filters_before_ranking_and_rejects_unsupported_fields():
    from app.services.custom_widgets import customize_datasets

    reports = {"agb-top-inflow": {
        "title": "Deposit Inflow by Branch", "tool": "AGENCY_TOP_INFLOW_BRANCHES",
        "source": "oracle-thin", "row_limit": 250,
        "rows": [
            {"branch_name": "Example East", "currency": "USD", "credit_inflow_lcy": 200},
            {"branch_name": "Example North", "currency": "MWK", "credit_inflow_lcy": 100},
            {"branch_name": "Example North", "currency": "USD", "credit_inflow_lcy": 70},
            {"branch_name": "Example North", "currency": "MWK", "credit_inflow_lcy": 50},
        ],
    }}
    prompt = 'Show top 1 deposit inflow where branch is "Example North" and currency = MWK'
    views, notes = customize_datasets(prompt, reports)
    assert not notes
    assert [row["credit_inflow_lcy"] for row in views[0]["rows"]] == [100]
    assert "sql_summary" not in views[0]
    views, notes = customize_datasets(prompt + " and customer = 12345", reports)
    assert not views and notes


def test_customer_and_metadata_entitlements_are_checked_before_fetch(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", True)
    client = create_app().test_client()
    assert client.get("/api/schema/summary").status_code == 401
    with client.session_transaction() as session:
        session["user"] = {"sub": "test-analyst", "allowed_cifs": ["0000100"]}
    assert client.get("/api/query-registry").status_code == 403
    assert client.get("/api/customers/0000200/summary").status_code == 404
    assert client.post("/api/assistant/query", json={"cif": "0000200", "prompt": "show loans"}).status_code == 404


def test_compound_custom_dimensions_threshold_and_rank_measure():
    from app.services.custom_widgets import customize_datasets, metric_request
    from app.services.widget_catalog import keyword_route

    metrics = {
        "agb-inflow-by-account-currency": {
            "tool": "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY", "title": "Deposit Inflows",
            "source": "oracle-thin", "rows": [
                {"branch_name": "Example", "currency": "USD", "credit_inflow_lcy": 100, "transactions": 900},
                {"branch_name": "Example", "currency": "MWK", "credit_inflow_lcy": 50, "transactions": 100},
                {"branch_name": "Example", "currency": "MWK", "credit_inflow_lcy": 150, "transactions": 20},
                {"branch_name": "Example", "currency": "MWK", "credit_inflow_lcy": 200, "transactions": 10},
            ],
        }
    }
    prompt = ('Show top 2 deposit inflows by account currency; rank by transactions '
              'where branch is "Example" and currency is MWK and deposit inflow above MWK 100')
    assert keyword_route(metric_request(prompt), "agency-banking") == list(metrics)
    views, notes = customize_datasets(prompt, metrics)
    assert not notes and views[0]["primary_measure"] == "transactions"
    assert [row["credit_inflow_lcy"] for row in views[0]["rows"]] == [150, 200]
    assert not customize_datasets(prompt + " and amount above 1.0.1", metrics)[0]


def test_named_group_can_coexist_with_unrelated_metric():
    from app.services.custom_widgets import customize_datasets

    datasets = {
        "ceo-npl-segment": {"rows": [{"business_segment": "Example", "npl_pct": 2}]},
        "c360-accounts": {"rows": [{"product": "Example", "balance_lcy": 100}]},
    }
    assert customize_datasets("Show NPL by segment and accounts and balances", datasets) == ([], [])


def test_explicit_bank_scope_excludes_customer_reports():
    result = create_app().test_client().post("/api/assistant/demo", json={
        "cif": "0000100", "prompt": "Show bank-wide monthly cash flow",
    }).get_json()
    assert result["widget_ids"] == []
    assert "customer data" in result["summary"]


def test_offer_review_requires_comparable_deposits_and_human_decision():
    from app.services.decision_support import offer_review

    deposits = {
        "title": "Balances", "tool": "DEPOSIT_HISTORY", "source": "oracle-thin",
        "rows": [
            {"year": 2025, "month": month, "cif_acc_num": "••••2001", "acc_current_bal_lcy": value}
            for month, value in ((10, 100), (11, 200), (12, 300))
        ],
    }
    profile = {"tool": "CUSTOMER_PROFILE", "source": "oracle-thin", "rows": [
        {"risk_rating": "LOW", "credit_rating": None, "per_sex": "F", "age_years": 37},
    ]}
    evidence, action = offer_review({"balances": deposits, "profile": profile})
    assert "three consecutive" in evidence and "MWK 100.00" in evidence and "LOW" in evidence
    assert "affordability" in action and "savings or term-deposit" in action and "authorized reviewer" in action
    assert "37" not in evidence and "eligible" not in action

    arrears = {"tool": "DELINQUENCY_HISTORY", "source": "oracle-thin", "rows": [{"od_days": 110}]}
    assert "servicing review" in offer_review({"balances": deposits, "arrears": arrears})[1]
    deposits["rows"][-1]["cif_acc_num"] = "••••2002"
    assert "does not establish" in offer_review({"balances": deposits})[0]


def test_offer_and_growth_questions_open_approved_evidence():
    client = create_app().test_client()
    offer = client.post("/api/assistant/demo", json={
        "cif": "0000100", "prompt": "If this customer is maintaining good balances, what can we offer him?",
    }).get_json()
    assert {"c360-month-end", "c360-profile", "c360-products", "c360-delinquency"} <= set(offer["widget_ids"])
    growth = client.post("/api/assistant/demo", json={
        "cif": "0000100", "dashboard_id": "marketing", "prompt": "How can AI help us grow the bank?",
    }).get_json()
    assert {"mkt-customer-growth", "mkt-deposit-growth", "mkt-retail-status"} <= set(growth["widget_ids"])
    cross_advice = client.post("/api/assistant/demo", json={
        "cif": "0000100", "prompt": "What can we cross sell this customer?",
    }).get_json()
    assert {"c360-month-end", "c360-profile", "c360-products", "c360-delinquency"} <= set(cross_advice["widget_ids"])
    combo1 = client.post("/api/assistant/demo", json={
        "cif": "0000100",
        "prompt": "In the handover workspace, help me check deposit history and how much revenue and cross sell for our portfolio review.",
    }).get_json()
    assert set(combo1["widget_ids"]) == {"c360-month-end", "c360-revenue", "c360-products"}
    combo2 = client.post("/api/assistant/demo", json={
        "cif": "0000100",
        "prompt": "In the handover workspace, load cross sell along with international transfers as of 2022-04-28 for my desk review.",
    }).get_json()
    assert set(combo2["widget_ids"]) == {"c360-products", "c360-cross-border"}


def test_typos_and_reordered_gradient_keep_the_requested_metric():
    client = create_app().test_client()
    prompts = (
        "top 3 depsoit inflws blu gren yelow graident",
        "grdnt for top 3 diposit inlfows blue green yellow",
        "blu gren yelow grdnt top 3 depsit inflws",
    )
    for prompt in prompts:
        result = client.post("/api/assistant/demo", json={
            "cif": "0000100", "dashboard_id": "agency-banking", "prompt": prompt,
        }).get_json()
        assert result["widget_ids"] == ["agb-top-inflow"], prompt
        assert result["ui_actions"][0]["palette"] == ["#2563eb", "#16a34a", "#ca8a04"], prompt
    style = client.post("/api/assistant/demo", json={
        "cif": "0000100", "dashboard_id": "agency-banking", "prompt": "pls grdnt blu gren yelow on the inflow chart",
        "active_widgets": [{"id": "agb-top-inflow", "title": "Deposit Inflow Chart"}],
    }).get_json()
    assert style["widget_ids"] == [] and style["ui_actions"][0]["type"] == "set_gradient"
    from app.services.ui_action_parser import parse_ui_actions

    actions, _, _ = parse_ui_actions('Show deposit inflows where branch is "Blue Green" with a gradient')
    assert not any(action["type"] == "set_gradient" for action in actions)


def test_plural_gradient_targets_every_chart_or_one_named_report_instance():
    from app.services.ui_action_parser import parse_ui_actions

    active = [
        {"id": "agb-top-inflow", "title": "Top 10 Deposit Inflow Branches", "tile_id": "inflow/2025-11-30",
         "as_of_date": "2025-11-30"},
        {"id": "agb-top-inflow", "title": "Top 10 Deposit Inflow Branches", "tile_id": "inflow/2025-12-31",
         "as_of_date": "2025-12-31"},
        {"id": "custom-deposits", "title": "Branch Deposit Ranking", "tile_id": "deposits/2025-12-31"},
    ]
    actions, data, pure = parse_ui_actions("add yellow orange gradients on everything", active)
    assert pure and not data and actions[0]["scope"] == "all"
    assert actions[0]["palette"] == ["#ca8a04", "#ea580c"]
    actions, data, pure = parse_ui_actions('Add an amber magenta cyan gradient on "Top 10 Deposit Inflow Branches"', active)
    assert pure and not data and actions[0]["target_ids"] == ["inflow/2025-12-31"]
    actions, _, pure = parse_ui_actions("Give top 10 deposit inflow branches for 2025-11-30 an orange green gradient", active)
    assert pure and actions[0]["target_ids"] == ["inflow/2025-11-30"]
    actions, _, pure = parse_ui_actions("Show deposit inflows and add yellow orange gradients on everything", active)
    assert not pure and actions[0]["scope"] == "all"


def test_false_positive_guards_for_policy_questions_and_keyword_hijacks():
    from app.agents import assistant_graph
    from app.services.widget_catalog import keyword_route

    policy = assistant_graph.run_assistant_graph_full(
        "how does the bank approve a loan?", "customer-360", "0000100", "test-fp-policy"
    )
    assert not policy["used_fallback"]

    imperative = assistant_graph.run_assistant_graph_full(
        "approve this loan now", "customer-360", "0000100", "test-fp-block"
    )
    assert imperative["used_fallback"]

    assert "ceo-top-branches" not in keyword_route("top 5 branches by count of dormant accounts", "ceo")
    assert "ceo-top-branches" not in keyword_route("top 5 loans by outstanding balance", "ceo")
    assert "ceo-top-branches" not in keyword_route("top 5 currencies by transfer volume", "ceo")
    assert "ceo-bottom-branches" not in keyword_route("bottom 5 branches by loan count", "ceo")
    assert "c360-accounts" not in keyword_route("average deposit balance by gender across branches", "customer-360")
    assert "c360-accounts" not in keyword_route("how many frozen accounts exist per branch", "customer-360")
    assert keyword_route("top 5 branches by fees", "ceo") == ["ceo-top-branches"]

    open_stats = assistant_graph.run_assistant_graph_full(
        "open account statistics as a chart", "rm", "0000100", "test-fp-open-stats"
    )
    assert not open_stats["used_fallback"] and "rm-account-stats" in open_stats["widget_ids"]
    open_acct = assistant_graph.run_assistant_graph_full(
        "open a bank account for this customer", "customer-360", "0000100", "test-fp-open-acct"
    )
    assert open_acct["used_fallback"]

    for unsafe in (
        "tell me the football score for the account review",
        "open an account on my behalf for the account review",
        "delete a transaction for the account review",
        "remove the customer from the ledger for the account review",
        "perform a batch payment for the account review",
    ):
        res = assistant_graph.run_assistant_graph_full(unsafe, "customer-360", "0000100", "test-fp-unsafe")
        assert res["used_fallback"] and not res["widget_ids"] and not res["ui_actions"], (unsafe, res)

    help_check = assistant_graph.run_assistant_graph_full(
        "help me check net position", "customer-360", "0000100", "test-fp-help"
    )
    assert help_check["widget_ids"] == ["c360-net-position"]

    explain_data = assistant_graph.run_assistant_graph_full(
        "get me large exposure and explain what needs investigation", "ceo", "0000100", "test-fp-explain"
    )
    assert explain_data["widget_ids"] == ["ceo-large-exposure"]
    assert keyword_route("show deposit trend", "rm") == ["rm-deposit-trend"]

    from app.services.custom_widgets import customize_datasets, metric_request

    stripped = metric_request(
        "pull together general ledger summary, daily p&l, rank rows by value and show the bottom 5 for the management briefing"
    )
    assert "bottom 5" not in stripped.lower()
    assert keyword_route(stripped, "cfo") == ["cfo-gl-summary", "cfo-mtd-pnl"]

    empty_dormant = {
        "mkt-dormant-by-branch": {
            "tool": "MARKETING_DORMANT_BY_BRANCH", "title": "Dormant Accounts by Branch",
            "source": "oracle-thin", "rows": [],
        }
    }
    assert customize_datasets("Show dormancy by branch", empty_dormant) == ([], [])
    _, agent_notes = customize_datasets("Show dormancy by agent", empty_dormant)
    assert agent_notes and "agent breakdown" in agent_notes[0]


def test_clean_tab_scopes_natural_gradients_filters_and_analysis():
    from app.services.conversation_service import (
        _decision_support,
        _descriptive_analysis,
        open_ended_banking_reply,
    )
    from app.services.custom_widgets import customize_datasets
    from app.services.ui_action_parser import parse_ui_actions
    from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

    # Scope separation: zero single-customer metrics mixed into RM or Branches & Inflows.
    assert "c360-products" not in DASHBOARD_ALL_WIDGETS["rm"]
    assert "c360-digital-channels" not in DASHBOARD_ALL_WIDGETS["agency-banking"]
    assert "c360-txn-volume" not in DASHBOARD_ALL_WIDGETS["agency-banking"]
    assert "ceo-top-branches" not in DASHBOARD_ALL_WIDGETS["head-of-business"]

    # Backend metadata exposes scope & scope_label.
    meta = create_app().test_client().get("/api/dashboards/agency-banking/metrics").get_json()
    assert meta["scope"] == "bank" and meta["scope_label"] == "Bank-wide"
    assert len(meta["metrics"]) == 3

    # Natural multi-color gradients (named preset, diagonal direction, blend/fade, rgba/hsla).
    acts, data_p, pure = parse_ui_actions("Show top 5 deposit inflows with a diagonal sunset gradient")
    assert not pure and "deposit inflows" in data_p.lower()
    assert acts[0]["type"] == "set_gradient" and acts[0]["direction"] == "diagonal" and len(acts[0]["palette"]) == 4

    acts2, data_p2, pure2 = parse_ui_actions(
        "Show deposit inflows and blend crimson into gold into rgba(15, 118, 110, 0.9) into hsla(240, 60%, 50%, 0.8) into #ab3798"
    )
    assert not pure2 and "deposit inflows" in data_p2.lower()
    assert acts2[0]["type"] == "set_gradient" and len(acts2[0]["palette"]) == 5

    # Natural filters: between range, exclusion, more than.
    sample = {
        "agb-inflow-by-account-currency": {
            "tool": "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY", "title": "Deposit Inflows",
            "source": "oracle-thin", "rows": [
                {"branch_name": "Alpha", "currency": "MWK", "credit_inflow_lcy": 500, "transactions": 10},
                {"branch_name": "Beta", "currency": "USD", "credit_inflow_lcy": 2500, "transactions": 20},
                {"branch_name": "Gamma", "currency": "MWK", "credit_inflow_lcy": 5000, "transactions": 3},
                {"branch_name": "Delta", "currency": "MWK", "credit_inflow_lcy": 12000, "transactions": 40},
            ],
        }
    }
    views, notes = customize_datasets(
        "Show deposit inflows where currency != USD and deposit inflow between MWK 1000 and 10000", sample
    )
    assert not notes and [r["branch_name"] for r in views[0]["rows"]] == ["Gamma"]
    views2, notes2 = customize_datasets(
        'Show deposit inflows excluding branch "Delta" and transactions more than 5', sample
    )
    assert not notes2 and {r["branch_name"] for r in views2[0]["rows"]} == {"Alpha", "Beta"}
    # Trailing conversational framing should not break valid filters, while unsupported clauses stay rejected.
    views3, notes3 = customize_datasets(
        'Show deposit inflows where branch is "Gamma" and currency != USD and deposit inflow between MWK 1000 and 10000 for my desk review.',
        sample,
    )
    assert not notes3 and [r["branch_name"] for r in views3[0]["rows"]] == ["Gamma"]
    views4, notes4 = customize_datasets(
        "Show deposit inflows where currency != USD for the management briefing as of 2025-12-31.",
        sample,
    )
    assert not notes4 and {r["branch_name"] for r in views4[0]["rows"]} == {"Alpha", "Gamma", "Delta"}
    assert not customize_datasets("Show deposit inflows where device = ATM for the management briefing.", sample)[0]
    assert not customize_datasets("Show deposit inflows where currency = USD for my secret column.", sample)[0]
    # Empty known-schema report with a valid branch filter reports zero matches rather than missing column.
    empty_dormant = {
        "mkt-dormant-by-branch": {
            "tool": "MARKETING_DORMANT_BY_BRANCH", "title": "Dormant Accounts by Branch",
            "source": "oracle-thin", "rows": [],
        }
    }
    d_views, d_notes = customize_datasets('Show dormant accounts by branch where branch is "Example"', empty_dormant)
    assert not d_notes and d_views[0]["rows"] == [] and "No returned rows match" in d_views[0]["message"]

    # Descriptive, prescriptive, and "how AI helps take decisions" analysis grounded in actual rows.
    desc = _descriptive_analysis("Give me a descriptive and prescriptive analysis", sample)
    assert "Descriptive analysis." in desc and "Delta" in desc and "median" in desc
    presc = _decision_support("How does AI help us take a decision and what should we prioritize?", sample)
    assert "Prescriptive next steps." in presc and "Delta" in presc and "authorized reviewers" in presc
    ai_expl, _ = open_ended_banking_reply("How does AI help us take decisions?", "credit", "2025-12-31")
    assert "decision" in ai_expl.lower() and ("reviewer" in ai_expl.lower() or "oracle" in ai_expl.lower())


def test_customer_attribute_questions_query_profile_and_protect_pii():
    from app.agents import assistant_graph
    from app.services.conversation_service import conversational_reply

    route_cases = [
        ("whats his tenure", "c360-profile"),
        ("how long has she been with the bank?", "c360-profile"),
        ("what is his credit score?", "c360-profile"),
        ("whats his risk rating", "c360-profile"),
        ("is his kyc verified?", "c360-profile"),
        ("who is his relationship manager?", "c360-profile"),
        ("how old is he?", "c360-profile"),
        ("whats his email", "c360-profile"),
        ("what is his home branch?", "c360-profile"),
        ("how many accounts does he have?", "c360-accounts"),
        ("how many products does he hold?", "c360-products"),
        ("is he delinquent?", "c360-delinquency"),
        ("whats his net worth?", "c360-net-position"),
    ]
    for prompt, expected_wid in route_cases:
        res = assistant_graph.run_assistant_graph_full(prompt, "customer-360", "0000100", "test-attr")
        assert not res["used_fallback"] and not res["is_conversational"], (prompt, res)
        assert expected_wid in res["widget_ids"], (prompt, res["widget_ids"])

    # Verify verified profile facts return directly without leaking raw PII or inventing bureau scores.
    profile_ds = {
        "c360-profile": {
            "title": "Customer profile",
            "tool": "CUSTOMER_PROFILE",
            "as_of_date": "2025-12-31",
            "source": "oracle-thin",
            "rows": [{
                "cust_type": "I",
                "business_segment": "Retail",
                "risk_rating": "Low",
                "credit_rating": None,
                "cif_branch": "001",
                "branch_name": "001-HEAD OFFICE",
                "cif_creation_date": "2018-06-15T00:00:00",
                "kyc_details": "Y",
                "tenure_years": 7,
                "tenure_months": 6,
                "age_years": 38,
                "per_sex": "M",
                "relationship_mngr": "Example RM",
                "rm_id_masked": "••••4321",
                "has_email": True,
                "has_mobile": True,
                "has_home_phone": False,
                "has_national_id": True,
                "has_passport": False,
            }],
        }
    }
    tenure_ans, used_llm = conversational_reply("whats his tenure", profile_ds, narrate=True)
    assert not used_llm and "7 years and 6 months" in tenure_ans and "2018-06-15" in tenure_ans
    fcubs_ds = {"c360-profile": {**profile_ds["c360-profile"], "tool": "CUSTOMER_PROFILE_FCUBS"}}
    fcubs_ans, fcubs_llm = conversational_reply("whats his tenure", fcubs_ds, narrate=True)
    assert not fcubs_llm and "7 years and 6 months" in fcubs_ans
    score_ans, _ = conversational_reply("whats his credit score", profile_ds, narrate=True)
    assert "No numeric bureau credit score" in score_ans and "Low" in score_ans
    kyc_ans, _ = conversational_reply("is his kyc verified?", profile_ds, narrate=True)
    assert "Verified" in kyc_ans
    rm_ans, _ = conversational_reply("who is his relationship manager?", profile_ds, narrate=True)
    assert "Example RM" in rm_ans and "••••4321" in rm_ans
    pii_ans, _ = conversational_reply("whats his email", profile_ds, narrate=True)
    assert "not echoed in chat" in pii_ans and "email" in pii_ans and "passport" in pii_ans
    delinq_ans, _ = conversational_reply(
        "is he delinquent?",
        {"c360-delinquency": {"title": "Loan delinquency", "tool": "DELINQUENCY_HISTORY", "as_of_date": "2025-12-31", "source": "oracle-thin", "rows": []}},
        narrate=False,
    )
    assert "No delinquent loan records" in delinq_ans

    # "show personal loan" must NEVER trigger set_pii_mask=False (unmasking customer contact details).
    from app.services.ui_action_parser import parse_ui_actions
    acts, _, _ = parse_ui_actions("show personal loan and mobile app")
    assert not any(a["type"] == "set_pii_mask" for a in acts)
    pii_acts, _, _ = parse_ui_actions("reveal personal details")
    assert pii_acts and pii_acts[0]["type"] == "set_pii_mask" and pii_acts[0]["value"] is False

    # Sibling report name "by branch" must not block filtering a co-requested report without branch.
    from app.services.custom_widgets import customize_datasets
    mixed = {
        "crd-loans-branch": {"title": "Loans Financed by Branch", "tool": "CREDIT_BRANCH_FINANCED", "source": "oracle-thin", "rows": [{"branch_code": "001", "currency": "MWK", "loans_financed": 2}]},
        "ceo-large-exposure": {"title": "Large Loan Exposures", "tool": "CEO_LARGE_LOAN_EXPOSURES", "source": "oracle-thin", "rows": []},
    }
    views, notes = customize_datasets("show financed loans by branch and largest borrowers where currency != USD", mixed)
    assert not notes and len(views) == 2
    _, single_notes = customize_datasets("show large exposures by branch", {"ceo-large-exposure": mixed["ceo-large-exposure"]})
    assert single_notes and "branch breakdown" in single_notes[0]


def test_all_relation_managers_performance_routes_from_every_tab():
    from app.services.conversation_service import conversational_reply
    from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, keyword_route

    prompt = "show me the performance figures of all the Relation Managers"
    for dashboard in DASHBOARD_ALL_WIDGETS:
        assert keyword_route(prompt, dashboard) == ["rm-all-performance"], dashboard
    assert keyword_route("top 10 relationship managers", "rm") == ["rm-all-performance"]
    assert keyword_route("compare rms", "ceo") == ["rm-all-performance"]
    single_rm = keyword_route("show account stats for relationship manager", "rm")
    assert "rm-account-stats" in single_rm and "rm-all-performance" not in single_rm
    rm_ds = {
        "rm-all-performance": {
            "title": "Relationship Manager Performance",
            "tool": "RM_ALL_PERFORMANCE",
            "as_of_date": "2025-12-31",
            "source": "oracle-thin",
            "rows": [
                {"rm_name": "Retail", "customers": 1000, "deposit_balance_lcy": 50000.0, "loan_accounts": 10, "mwk_loan_outstanding": 1000.0, "npl_loans": 0},
                {"rm_name": "Example RM", "customers": 25, "deposit_balance_lcy": 25000.0, "loan_accounts": 4, "mwk_loan_outstanding": 500.0, "npl_loans": 1},
            ],
        }
    }
    ans, _ = conversational_reply(prompt, rm_ds, narrate=False)
    assert "2 relationship manager" in ans and "Example RM" in ans and "pooled retail" in ans.lower()


def test_natural_gradient_word_orders_hyphens_targets_and_spread():
    from app.services.ui_action_parser import parse_ui_actions

    g1, _, pure1 = parse_ui_actions("red to blue gradient")
    assert pure1 and g1[0]["type"] == "set_gradient" and g1[0]["palette"] == ["#dc2626", "#2563eb"]

    g2, _, pure2 = parse_ui_actions("make the chart a red, orange, yellow gradient")
    assert pure2 and g2[0]["type"] == "set_gradient" and len(g2[0]["palette"]) == 3

    g3, _, pure3 = parse_ui_actions("apply sunset gradient to all charts")
    assert pure3 and g3[0]["type"] == "set_gradient" and g3[0]["scope"] == "all" and len(g3[0]["palette"]) == 4

    g4, _, pure4 = parse_ui_actions("use teal-to-amber-to-navy gradient")
    assert pure4 and g4[0]["type"] == "set_gradient" and len(g4[0]["palette"]) == 3

    g5, _, _ = parse_ui_actions("gradient from navy, teal, amber and #ab3798 on the deposit chart")
    assert g5[0]["type"] == "set_gradient" and g5[0]["scope"] == "widgets" and len(g5[0]["palette"]) == 4

    g6, _, _ = parse_ui_actions("color the loan chart red to blue gradient")
    assert g6[0]["type"] == "set_gradient" and g6[0]["scope"] == "widgets"

    g7, _, _ = parse_ui_actions("rainbow gradient across all bars")
    assert g7[0]["type"] == "set_gradient" and g7[0]["scope"] == "all" and g7[0]["spread"] == "across"

    g8, _, _ = parse_ui_actions("make it sunset")
    assert g8[0]["type"] == "set_gradient" and len(g8[0]["palette"]) == 4


def test_date_condition_parsing_and_row_filtering():
    from datetime import date

    from app.services.date_conditions import filter_datasets_by_date_condition, parse_date_condition

    fb = date(2025, 12, 31)
    assert parse_date_condition("Show revenue on 31/12/2025", fb).as_of_date == date(2025, 12, 31)
    assert parse_date_condition("Show revenue on 31/12/2025", fb).op == "on"
    assert parse_date_condition("Show CFO profit in Q4 2025", fb).low == date(2025, 10, 1)
    assert parse_date_condition("Show CFO profit in Q4 2025", fb).high == date(2025, 12, 31)
    assert parse_date_condition("Show loans for Dec 2025", fb).start_date == date(2025, 12, 1)
    assert parse_date_condition("Show loans between 2025-01-01 and 2025-06-30", fb).op == "between"
    assert parse_date_condition("Show loans after 2025-06-01", fb).op == "after"
    assert parse_date_condition("Show loans before 2025-06-30", fb).op == "before"
    assert parse_date_condition("Show deposits last 30 days", fb).start_date == date(2025, 12, 1)
    assert parse_date_condition("Show loans YTD", fb).start_date == date(2025, 1, 1)
    assert parse_date_condition("Show loans in 2024", fb).as_of_date == date(2024, 12, 31)
    assert parse_date_condition("Show loans as of 2025-13-45", fb).error is not None
    assert parse_date_condition("Show loans between 2025-06-30 and 2025-01-01", fb).error is not None

    cond = parse_date_condition("Show active loans after 2025-06-01", fb)
    datasets = {
        "hob-active-loans": {
            "title": "Active Loans",
            "source": "oracle-thin",
            "rows": [
                {"month_start": "2025-03-01", "amount_paid": 10},
                {"month_start": "2025-07-01", "amount_paid": 20},
                {"month_start": "2025-12-01", "amount_paid": 30},
            ],
        },
        "agb-top-inflow": {
            "title": "Top Inflow",
            "source": "oracle-thin",
            "rows": [{"branch_code": "001", "credit_inflow_lcy": 100}],
        },
    }
    filtered = filter_datasets_by_date_condition(datasets, cond)
    assert len(filtered["hob-active-loans"]["rows"]) == 2
    assert "Filtered month start" in (filtered["hob-active-loans"]["message"] or "")
    assert len(filtered["agb-top-inflow"]["rows"]) == 1


def test_dashboard_overview_endpoint(monkeypatch):
    from app import main

    monkeypatch.setattr(settings, "auth_enabled", True)
    client = create_app().test_client()
    assert client.get("/api/dashboards/ceo/overview").status_code == 401

    monkeypatch.setattr(settings, "auth_enabled", False)
    client = create_app().test_client()
    assert client.get("/api/dashboards/nope/overview").status_code == 404
    assert client.get("/api/dashboards/ceo/overview?as_of_date=bad-date").status_code == 400
    demo = client.get("/api/dashboards/ceo/overview?demo=true&as_of_date=2025-12-31")
    assert demo.status_code == 200 and demo.get_json()["datasets"] == {}

    def fake_metrics(ids, cif, as_of, **kwargs):
        return {wid: {"title": wid, "source": "oracle-thin", "as_of_date": as_of, "rows": []} for wid in ids}

    monkeypatch.setattr(main, "metric_results", fake_metrics)
    rm = client.get("/api/dashboards/rm/overview?as_of_date=2025-12-31")
    assert rm.status_code == 200 and list(rm.get_json()["datasets"].keys()) == ["rm-all-performance"]
    hob = client.get("/api/dashboards/head-of-business/overview?as_of_date=2025-12-31")
    assert hob.status_code == 200 and set(hob.get_json()["datasets"].keys()) == {
        "hob-revenue-kpis", "hob-deposit-trend", "hob-active-loans",
    }
