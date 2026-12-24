"""Keep India-specific definitions separate from customer or regulatory data."""

import re

import pytest

from app.agents import assistant_graph
from app.services.banking_glossary import glossary_reply, source_limit
from app.services.banking_language import preview_language
from app.services.conversation_service import open_ended_banking_reply


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("These requests must resolve locally without model or vector calls")

    monkeypatch.setattr(assistant_graph, "_vector_matches", fail)
    monkeypatch.setattr(assistant_graph, "generate_with_qwen", fail)
    monkeypatch.setattr(assistant_graph, "classify_credit_intent", fail)
    monkeypatch.setattr("app.services.conversation_service.generate_with_qwen", fail)


def route(prompt, board="credit", **kwargs):
    return assistant_graph.run_assistant_graph_full(
        prompt, board, "", "glossary-tests", previous_metric_ids=["crd-npl-branch"], **kwargs
    )


@pytest.mark.parametrize(("prompt", "terms"), [
    ("What is UPI?", ["Unified Payments Interface"]),
    ("IFSC full form", ["Indian Financial System Code"]),
    ("NEFT vs IMPS", ["National Electronic Funds Transfer", "Immediate Payment Service"]),
    ("NPA vs NPL", ["non-performing asset", "non-performing loan"]),
    ("What is the difference between gross and net NPAs?", ["gross advances", "net advances"]),
    ("Compare GNPA and NNPA", ["gross advances", "net advances"]),
    ("What is SMA in banking?", ["Special Mention Account"]),
    ("Explain PCR", ["provisioning coverage ratio"]),
])
def test_definitions_are_locally_answerable(prompt, terms):
    plan = route(prompt)
    assert plan["is_conversational"] and not plan["widget_ids"]
    assert not plan["needs_metric_clarification"]
    reply, narrated = open_ended_banking_reply(prompt, "credit", "2025-12-31")
    assert reply == glossary_reply(prompt) and not narrated
    assert all(term in reply for term in terms)


@pytest.mark.parametrize("prompt", [
    "npa by branch pls",
    "Show GNPA ratios by customer segment",
    "How much is our net NPA?",
    "which branches have the highest NNPA?",
    "gross non-performing assets by branch",
    "N.P.A. by segment",
    "show ＧＮＰＡ by branch",
    "show gross_npa_ratio",
    "NPAs",
    "SMA-2 loans",
    "how many special mention accounts?",
    "sort those by SMA1",
    "provision coverage ratio by branch",
    "gross npa vs npl by branch",
    'rename this chart to "GNPA"',
    "show NPL as NPA",
    "NPA by segment as a red graph",
])
def test_unsupported_measures_never_inherit_npl_rows_or_labels(prompt):
    assert glossary_reply(prompt) is None
    plan = route(prompt, active_widgets=[{"id": "crd-npl-branch", "title": "NPL by branch"}])
    assert plan["needs_metric_clarification"] and plan["confidence"] == 0
    assert plan["widget_ids"] == [] and plan["ui_actions"] == []
    assert plan["credit_intent"] == "NONE"
    assert "cannot derive" in plan["summary"]
    assert {item["metric_id"] for item in plan["clarification_choices"]} == {
        "crd-npl-branch", "ceo-npl-segment"
    }


def test_explicit_selection_does_not_change_a_regulatory_request():
    plan = route("show gross NPA", requested_ids=["crd-npl-branch"])
    assert plan["needs_metric_clarification"] and not plan["widget_ids"]
    for alternative in plan["clarification_choices"]:
        selected = route(
            alternative["prompt"], alternative["dashboard_id"], requested_ids=[alternative["metric_id"]]
        )
        assert selected["widget_ids"] == [alternative["metric_id"]]


@pytest.mark.parametrize("prompt", ["my UPI id", "IFSC for this branch", "IMPS transfer status", "NEFT charges"])
def test_unavailable_payment_details_are_not_guessed(prompt):
    plan = route(prompt, "customer-360")
    assert plan["needs_metric_clarification"]
    assert plan["widget_ids"] == [] and plan["clarification_choices"] == []
    assert "cannot verify" in plan["summary"]


def test_protection_is_narrow_and_shared_with_preview():
    assert source_limit("show transaction channels where channel = 'UPI'") is None
    assert source_limit("smallest branches and unpaid loans") is None
    assert route("show NPL by branch")["widget_ids"] == ["crd-npl-branch"]
    assert route("NPL by segment", "ceo")["widget_ids"] == ["ceo-npl-segment"]
    language = preview_language()
    assert language["concepts"]["ifsc"] == glossary_reply("What is IFSC?")
    for prompt in ("GNPA", "IFSC", "45 days overdue", "NPL by outstanding balance"):
        message, choices = next(
            (question, ids) for rule, question, ids in language["sourceLimits"]
            if re.search(rule, prompt, re.I)
        )
        assert source_limit(prompt) == (message, tuple(choices))


def test_unavailable_denominators_and_scopes_are_never_substituted(monkeypatch):
    import json
    from pathlib import Path

    from app.agents import assistant_graph
    from app.config import settings

    cases = Path(__file__).parents[1] / "validation" / "production-unsupported.json"
    monkeypatch.setattr(settings, "agent_llm_enabled", False)
    monkeypatch.setattr(settings, "llm_narrate_enabled", False)
    examples = json.loads(cases.read_bytes())
    assert len({case["desk"] for case in examples}) == 8
    for case in examples:
        plan = assistant_graph.run_assistant_graph_full(case["prompt"], case["desk"], "", "boundary")
        assert plan["needs_metric_clarification"], case
        assert plan["summary"] and not plan["widget_ids"] and not plan["ui_actions"], case
        assert not any(step.node == "qwen_route" for step in plan["trace"])


@pytest.mark.parametrize("prompt", [
    "How many loans are 45 days late by branch?",
    "disbursements above 60 days past due per branch",
    "share of loans in each business segment over thirty days overdue",
    "NPL using a 60-day cutoff by branch",
    "NPL ratio using 60 days",
    "NPL for loans over 45 days",
    "NPL for loans more than 60 days delinquent",
    "NPL by branch with 60-day threshold",
    "DPD45 by branch",
    "branch NPL 90+",
    "NPL by segment on a 120 day cutoff",
    "loans overdue for 30 days",
    "at least 90 days overdue by branch",
    "show 90+ DPD by segment",
    "NPL by branch DPD >= 90",
    "NPL by segment DPD > 120",
    "NPL by branch DPD between 30 and 60",
    "show 30-60 DPD loans",
    "DPD buckets by segment",
    "DPD = 45",
    "portfolio loans 90 days in arrears",
    "NPL ratio using outstanding principal",
    "NPL based on total loan stock per branch",
    "NPL ratio using the outstanding balance instead of disbursement",
    "what percentage of outstanding principal is over 90 days past due?",
    "NPL as a share of gross advances by segment",
    "what share of loan accounts are non-performing by branch?",
    "non-performing loans by count",
    "number of NPLs by segment",
    "count of loans over 90 days late per branch",
    "how many borrowers have loans over ninety days overdue at each branch?",
    "count-weighted NPL ratio by segment",
])
def test_unsupported_dpd_cutoffs_and_npl_bases_never_reuse_a_report(prompt):
    plan = route(prompt, requested_ids=["crd-npl-branch"])
    assert plan["needs_metric_clarification"], prompt
    assert not plan["widget_ids"] and not plan["ui_actions"]
    assert "90 days" in plan["summary"]
    assert {c["metric_id"] for c in plan["clarification_choices"]} == {
        "ceo-npl-segment", "crd-npl-branch"
    }


@pytest.mark.parametrize("prompt", [
    "What proportion of disbursements at each branch is over 90 days late?",
    "Percentage of disbursed amounts more than ninety days overdue per segment",
    "Share of amounts disbursed >90 DPD by branch",
    "Show disbursements at DPD > 90 by branch",
    "NPL by segment where NPL ratio above 5%",
    "Show NPL by branch and outstanding loan balances",
    "how many days past due is this loan?",
    "loan history with outstanding principal and days overdue",
    "Which accounts have outstanding balances with high DPD?",
    "show missed payments and DPD",
    "Show the last 30 days of cash flow",
    "show all RM performance including the count of loans over 90 DPD",
    "NPL ratio by branch with total loan count",
    "NPL ratios by segment over 90 days past due",
    "NPL count per relationship manager",
    "how many branches have NPL ratio above 5%?",
    "Show monthly onboarding for the campaign review",
    "Branch profitability for our annual budget planning",
    "Which AI agent had handled that report?",
    "Show the branch totals for my staff meeting",
])
def test_approved_measures_and_descriptive_context_still_reach_planner(prompt):
    assert source_limit(prompt) is None
