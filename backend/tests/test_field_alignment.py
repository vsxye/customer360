"""A multi-field shortcut may only choose a single compatible, allowed report."""

import pytest

from app.agents.consensus import report_fields
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS


@pytest.mark.parametrize(
    ("desk", "question", "report"),
    [
        ("customer-360", "What was the total amount paid back on loans this month?", "c360-loan-repayment"),
        ("customer-360", "Show the customer's monthly loan repayments by loan currency", "c360-loan-repayment"),
        ("customer-360", "How many overdue loan instalments does this customer have?", "c360-delinquency"),
        ("customer-360", "Show this customer's recorded missed instalments and past due loan balances", "c360-credit-history"),
        ("customer-360", "What is the difference between deposits and outstanding loans?", "c360-net-position"),
        ("customer-360", "Show monthly CASA interest, fees and commissions for this customer", "c360-revenue"),
        ("customer-360", "How much of the approved limit is drawn, as a percentage?", "c360-credit-utilisation"),
        ("customer-360", "Show monthly transaction counts across digital channels for this customer", "c360-digital-channels"),
        ("customer-360", "Which deposit and loan products does this client use?", "c360-products"),
        ("customer-360", "How much money came in and went out each month?", "c360-txn-volume"),
        ("ceo", "Show the five largest corporate borrowers by loan currency", "ceo-large-exposure"),
        ("cfo", "Show branch profit and loss, including income and expenses", "cfo-branch-profit"),
        ("credit", "Can I see overdue principal, interest and penalties by branch?", "crd-arrears-branch"),
        ("credit", "Can I see total principal, interest and penalty arrears by branch and loan currency?", "crd-arrears-branch"),
        ("head-of-business", "How have HNI deposit balances changed over the last two years?", "hob-deposit-trend"),
        ("head-of-business", "Show net interest income by business segment please", "hob-revenue-kpis"),
        ("head-of-business", "Can I see active loan repayments by month and loan currency?", "hob-active-loans"),
        ("marketing", "How did our monthly retail deposit balances change?", "mkt-deposit-growth"),
        ("marketing", "Break down retail deposits into savings, current and term deposits", "mkt-deposit-mix"),
        ("marketing", "Show me how many dormant accounts there are per branch", "mkt-dormant-by-branch"),
        ("marketing", "List the masked dormant accounts with their balances", "mkt-dormant-accounts"),
        ("marketing", "How many retail accounts are active, dormant and frozen?", "mkt-retail-status"),
        ("marketing", "I need the list of dormant accounts and their account balances", "mkt-dormant-accounts"),
        ("rm", "Can I see monthly loan repayments for my portfolio?", "rm-loan-repayment"),
        ("rm", "How have deposit balances in my portfolio changed over time?", "rm-deposit-trend"),
        ("rm", "Show the outstanding HNI loan principal in my book by month", "rm-loan-trend"),
        ("rm", "Show deposits, loans and NPL counts for all managers", "rm-all-performance"),
        ("agency-banking", "Which branches took the most incoming deposits this month?", "agb-top-inflow"),
        ("agency-banking", "Which are the top five branches by deposit balances?", "agb-branch-deposits"),
        ("agency-banking", "Show incoming deposits by branch and account currency", "agb-inflow-by-account-currency"),
    ],
)
def test_compatible_fields_and_catalog_membership(desk, question, report):
    allowed = DASHBOARD_ALL_WIDGETS[desk]
    assert report_fields(desk, question, allowed) == report
    assert report_fields(desk, question, [wid for wid in allowed if wid != report]) == ""


@pytest.mark.parametrize(
    ("desk", "question"),
    [
        ("customer-360", "What were the customer's monthly overseas payments?"),
        ("customer-360", "Show this customer's monthly loan payments and account balances"),
        ("customer-360", "Please show the loan payments for all customers"),
        ("customer-360", "Show monthly loan payments and then the net position"),
        ("customer-360", "Show monthly loan payments without overdue instalments"),
        ("customer-360", "Can we approve a limit based on total loan repayments?"),
        ("customer-360", "Show the loan repayments and remaining principal on this account"),
        ("customer-360", "Show loan position and repayment trend"),
        ("customer-360", "Show repayments on this loan and the current credit exposure"),
        ("ceo", "Show the total corporate loan balance across the bank"),
        ("ceo", "How much is our total corporate payroll?"),
        ("ceo", "Show the top five corporate shareholders please"),
        ("cfo", "Show me branch profit and the general ledger summary"),
        ("cfo", "What was our branch profit by district last year?"),
        ("credit", "Show overdue principal and penalties by branch and NPL ratios"),
        ("head-of-business", "Please show this customer's payments on active loans"),
        ("head-of-business", "How much was repaid on active and closed loans?"),
        ("head-of-business", "Can we see active loan repayments by industry?"),
        ("head-of-business", "Show net interest and fees by business segment"),
        ("marketing", "Can we see dormant accounts and frozen accounts in a list by branch?"),
        ("marketing", "Show new retail customers and deposit balances by month"),
        ("marketing", "How many dormant accounts by branch and by age?"),
        ("rm", "Show loan repayments for all relationship managers by month"),
        ("agency-banking", "Show the highest branch deposit balances or incoming deposits"),
    ],
)
def test_preserve_multi_report_or_clarification_path(desk, question):
    assert report_fields(desk, question, DASHBOARD_ALL_WIDGETS[desk]) == ""


@pytest.mark.parametrize(
    ("tool", "dimension"),
    [
        ("RM_ACCOUNT_STATUS", "status"),
        ("MARKETING_RETAIL_STATUS", "account status"),
        ("CFO_BRANCH_PROFIT", "branch"),
    ],
)
def test_breakdown_present_in_the_source_is_not_aggregated_again(tool, dimension):
    from app.services.custom_widgets import customize_datasets

    data = {"report": {"title": "Breakdown", "tool": tool, "source": "postgres-snapshot", "rows": []}}
    assert customize_datasets(f"Show the report broken down by {dimension}", data) == ([], [])


@pytest.mark.parametrize("currency", ["MWK", "USD", "INR"])
def test_branch_profit_does_not_convert_currencies(monkeypatch, currency):
    from app.services import banking_metrics as metrics

    fetched = []

    def fetch(_, __, ___, tool, params):
        fetched.append((tool, params))
        return {"tool": tool, "source": "postgres-snapshot", "rows": [{"net_result_lcy": 125}]}

    monkeypatch.setattr(metrics, "selected_snapshot", lambda demo: None)
    monkeypatch.setattr(metrics, "is_reporting_configured", lambda: True)
    monkeypatch.setattr(metrics, "_cached_oracle_fetch", fetch)
    monkeypatch.setattr(metrics, "source_label", lambda: "postgres-snapshot")
    assert "g.currency_code='MWK'" in metrics.DASHBOARD_METRICS["cfo-branch-profit"].sql
    output = metrics.metric_results(["cfo-branch-profit"], "", "2025-12-31", demo=False, currency=currency)
    report = output["cfo-branch-profit"]
    if currency == "MWK":
        assert len(fetched) == 1 and "selected_currency" not in fetched[0][1]
        assert report["rows"] == [{"net_result_lcy": 125}]
    else:
        assert not fetched and not report["rows"] and report["source"] == "unsupported"
        assert "MWK" in report["message"]


@pytest.mark.parametrize("question", [
    "Show loan position and repayment trend",
    "Both loan positions and past repayments",
    "Show repayments on this loan and the current credit exposure",
    "Show loan position and total repaid this month",
    "Loan repayments and outstanding principal",
    "Show loan repayments and loan balance",
])
def test_repayment_and_balance_need_separate_reports(question, monkeypatch):
    from app.agents.assistant_graph import run_assistant_graph_full
    from app.config import settings

    monkeypatch.setattr(settings, "agent_llm_enabled", False)
    plan = run_assistant_graph_full(question, "customer-360", "", "compound-test")
    assert set(plan["widget_ids"]) == {"c360-loan-repayment", "c360-loan-position"}
    assert not plan["needs_metric_clarification"]
