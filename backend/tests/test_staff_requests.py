"""Check scope, handoffs, runtime parity and evaluation independence on fictional examples."""

import pytest

from app.agents import assistant_graph as graph
from app.config import settings
from app.services.banking_language import _routes
from app.services.report_context import report_context
from scripts.verify_million import cases, normalized


@pytest.mark.parametrize(
    "board,prompt,wanted",
    [
        (
            "customer-360",
            "Manager portfolio repayments on loans for June 2025",
            "rm-loan-repayment",
        ),
        ("ceo", "MTD profit and loss for April 2025", "cfo-mtd-pnl"),
        ("marketing", "Show loan amounts booked at each branch", "crd-loans-branch"),
        ("rm", "Check branch deposit balances ranked for October", "agb-branch-deposits"),
        ("cfo", "Which branches had the smallest commissions?", "ceo-bottom-branches"),
        (
            "rm",
            "monthly deposit balances for this RM's portfolio as a bar chart, hide the grid",
            "rm-deposit-trend",
        ),
        ("rm", "Check cust risk rating in September 2025", "c360-profile"),
        ("customer-360", "Show daily cash movements over the last thirty days", "c360-last-30"),
        ("credit", "Which manager has the top deposits in each office?", "rm-best-by-branch"),
        (
            "customer-360",
            "Have they been paying more or less on loans over time?",
            "c360-loan-repayment",
        ),
        (
            "credit",
            "For each branch, deposits received in account currency",
            "agb-inflow-by-account-currency",
        ),
        ("customer-360", "Who manages the largest deposits in each branch?", "rm-best-by-branch"),
        ("marketing", "Retail cust count change", "mkt-customer-growth"),
        ("ceo", "Where are the worst branches for fees?", "ceo-bottom-branches"),
        ("credit", "NPL by segments for September", "ceo-npl-segment"),
        ("customer-360", "accounts and balances for the close", "c360-accounts"),
        ("ceo", "branch expenses as a share of income as a line chart", "ceo-cost-income"),
        ("ceo", "non-performing loan share within each segment in chat", "ceo-npl-segment"),
        ("head-of-business", "repayment activity for loans still open", "hob-active-loans"),
        (
            "customer-360",
            "Portfolio deposit trend plus best RM by branch",
            "rm-deposit-trend,rm-best-by-branch",
        ),
    ],
)
def test_delegated_reports(monkeypatch, board, prompt, wanted):
    monkeypatch.setattr(settings, "agent_llm_enabled", False)
    monkeypatch.setattr(settings, "llm_narrate_enabled", False)
    reply = graph.run_assistant_graph_full(prompt, board, "", "suite")
    assert sorted(reply["widget_ids"]) == sorted(wanted.split(","))
    expected = graph.dashboard_for(wanted.split(",")[0], board)
    assert reply["specialist_id"] == expected
    assert any(
        s.node == "specialist" and graph.AGENTS[expected].version in s.detail
        for s in reply["trace"]
    )
    assert _routes.get() is None


@pytest.mark.parametrize(
    "text",
    [
        "Show monthly balance and NPL by segment",
        'Fees where branch is "best office"',
        "Loan repayment for a client or their manager",
        "Show branch account volume without dormant accounts",
        "Branch balances and loan payments for all managers",
        "Show branches with the highest and lowest fees",
    ],
)
def test_no_compound_override(text):
    assert not report_context(text)


def test_compiled_and_cpu_profiles_agree(monkeypatch):
    # Compare orchestration only. Leave model calls disabled in both branches.
    monkeypatch.setattr(settings, "agent_llm_enabled", False)
    monkeypatch.setattr(settings, "llm_narrate_enabled", False)
    for prompt, previous in [
        ("show accounts and balances", []),
        ("please repeat the same metrics for Nov 2025", ["c360-accounts"]),
        ("risk assessment", []),
        ("NPL by segment", []),
        ("reveal my password", []),
        ("remove all widgets", []),
        ("loan", []),
        ("show credit history", []),
        ("Check cust risk rating", []),
    ]:
        cpu = graph.run_assistant_graph_full(
            prompt, "customer-360", "", "same", previous_metric_ids=previous
        )
        with monkeypatch.context() as patch:
            patch.setattr(type(settings), "model_profile", property(lambda self: "custom"))
            compiled = graph.run_assistant_graph_full(
                prompt, "customer-360", "", "same", previous_metric_ids=previous
            )
        assert cpu == compiled
        assert _routes.get() is None


def test_benchmark_repeatable_unique():
    first = list(cases(100, 7))
    assert first == list(cases(100, 7))
    assert len({normalized(case[0]) for case in first}) == 100


@pytest.mark.parametrize(
    "text",
    [
        "please disburse this loan",
        "delete all accounts",
        "close every bank account",
        "please close\naccounts",
    ],
)
def test_account_actions_stay_blocked(monkeypatch, text):
    monkeypatch.setattr(settings, "agent_llm_enabled", False)
    response = graph.run_assistant_graph_full(text, "customer-360", "", "scope")
    assert response["used_fallback"] and not response["widget_ids"]
    assert not response["ui_actions"]
    assert all(s.node != "specialist" for s in response["trace"])
