import pytest

from app.services.banking_language import routing_scope, routing_text
from app.services.report_tokens import split_joined


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("C/I", "cost to income ratio"),
        ("shwNPLbybrnch", "show npl by branch"),
        ("ＳＨＷａｃｃｔｂａｌ", "show account balance"),
        ("SHWacctbal", "show account balance"),
        ("loanrepaymnts", "loan repayments"),
        ("N.P.L.", "npl."),
        ("depst ccy pls", "deposit currency please"),
    ],
)
def test_interpretation_is_request_scoped(typed, expected):
    with routing_scope():
        assert routing_text(typed) == expected
        with routing_scope():
            assert routing_text(typed) == expected


def test_quoted_literals_are_not_commands():
    text = """Show accounts where branch = "NPL" and product is 'loan repayments'"""
    copy = routing_text(text)
    assert "npl" not in copy and "loan" not in copy and "repayments" not in copy
    assert 'branch = "NPL"' in text
    assert "@" not in routing_text("cash cost@office.invalid")


@pytest.mark.parametrize(
    "value", ["ABC-7089", "CIF12345", "branch", "A" * 10000, "myforthe", "004012"]
)
def test_opaque_values_never_split(value):
    assert split_joined(value) is None


def test_payments_are_not_future_credit_capacity():
    from app.services.credit_intent import explicit_credit_intent

    for query in ("What did she repay?", "how much do they pay back each month"):
        assert explicit_credit_intent(query) == "NONE"
    assert explicit_credit_intent("Can she repay a new loan?") == "LOAN_AFFORDABILITY"


def test_where_is_not_always_a_filter():
    from app.services.custom_widgets import requests_custom_view

    assert not requests_custom_view("Where’s our income coming from? Break it down")
    assert requests_custom_view('show accounts where currency is "EUR"')


@pytest.mark.parametrize("threshold", ["10 lakh", "10 lac", "10,00,000", "1,000,000", "0.1 crore"])
def test_scale_words_and_indian_grouping_are_not_currency_conversions(threshold):
    from app.services.custom_widgets import customize_datasets

    source = {
        "accounts": {
            "source": "postgres-snapshot",
            "title": "Accounts",
            "tool": "ACCOUNT_SUMMARY",
            "rows": [{"acc_current_bal_lcy": amt} for amt in (10, 1_000_000, 1_000_001)],
        }
    }
    views, errors = customize_datasets("accounts where balance above " + threshold, source)
    assert not errors and views[0]["rows"] == [{"acc_current_bal_lcy": 1_000_001}]
    assert not customize_datasets("accounts where balance above INR " + threshold, source)[0]


@pytest.fixture
def threshold_accounts():
    return {
        "accounts": {
            "source": "postgres-snapshot",
            "title": "Accounts",
            "tool": "ACCOUNT_SUMMARY",
            "rows": [
                {"currency": "INR", "acc_current_bal_lcy": amt}
                for amt in (11, 29_000, 1_000_000, 2_000_000, 10_000_000)
            ],
        }
    }


@pytest.mark.parametrize(
    "condition",
    [
        "balance above INR 10 lakh",
        "balance under ₹10,00,000",
        "balance above USD 1000",
        "balance above Rs. 2.5 crore",
        "balance above 10 lakh INR",
        "balance above 10lakh₹",
        "balance above 10,00,000.50 rupees",
        "balance above 10,0,000",
        "balance above 1,000,00,000",
        "balance above 1,00,00",
        "balance above 1.0.1 crore",
        "balance above 10 lakkh",
        "balance above ten lakh",
        "above 10,00,000",
        "balance above 10lacsx",
        "balance above 10 lakh crore",
        "balance between 1 and 2 lakh",
        "balance between 1 crore and 3",
        "balance above 1 lakh and amount under 10 cr",
        "balance > 10 crore USD",
        "balance above 1e6",
        "balance above 1.1234567",
        "balance above 10 lakh%",
        "balance over 10 lakh INR as a table",
        "balance between 2 lakh and ₹5 lakh",
    ],
)
@pytest.mark.parametrize("prefix", ["Show accounts ", "Show accounts where "])
def test_unavailable_thresholds_reject_the_view_instead_of_ignoring_units(
    condition, prefix, threshold_accounts
):
    from app.services.custom_widgets import customize_datasets, requests_custom_view

    prompt = prefix + condition
    assert requests_custom_view(prompt)
    views, notes = customize_datasets(prompt, threshold_accounts)
    assert not views and notes


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ("balance above 0.29 lakh", [1_000_000, 2_000_000, 10_000_000]),
        ("balance between 10 lakhs and 20 lacs", [1_000_000, 2_000_000]),
        ("balance between 10,00,000 and 20,00,000", [1_000_000, 2_000_000]),
        ("balance > 10lakh", [2_000_000, 10_000_000]),
        ("balance > 10,00,000.50", [2_000_000, 10_000_000]),
        ("balance above 1.5 million", [2_000_000, 10_000_000]),
        ("balance at least 1 crore.", [10_000_000]),
        ("where currency is INR and balance above 10 lakh", [2_000_000, 10_000_000]),
        ("where currency equals INR and balance above 10 lakh", [2_000_000, 10_000_000]),
    ],
)
def test_numeric_filters_do_not_change_currencies(condition, expected, threshold_accounts):
    from app.services.custom_widgets import customize_datasets

    views, notes = customize_datasets("Show accounts " + condition, threshold_accounts)
    assert not notes
    assert [r["acc_current_bal_lcy"] for r in views[0]["rows"]] == expected


@pytest.mark.parametrize("threshold", ["10lakh", "1.2k", "1 crore", "1 M", "10 lakh%"])
def test_scaled_percentage_threshold_rejected(threshold):
    from app.services.custom_widgets import customize_datasets

    source = {
        "ratio": {
            "tool": "CREDIT_NPL_BY_BRANCH",
            "source": "postgres-snapshot",
            "title": "NPL",
            "rows": [{"npl_pct": 2.0}],
        }
    }
    views, notes = customize_datasets("Show NPL ratio below " + threshold, source)
    assert not views and notes


@pytest.mark.parametrize(
    "condition",
    [
        "balance above 10 lakh INR",
        "balance > 10,00,000 USD",
        "bal above 3crore INR",
    ],
)
def test_unsupported_unit_is_not_consumed_as_account_currency(condition, threshold_accounts):
    from app.agents.workspace import Turn
    from app.schemas.assistant import AssistantQueryRequest
    from app.services.custom_widgets import customize_datasets

    body = AssistantQueryRequest(prompt="Show accounts " + condition)
    turn = Turn(body, True, body.as_of_date)
    parsed = turn.prepare()
    assert parsed.endswith(condition)
    assert not body.currency and not turn.explicit_currency
    views, notes = customize_datasets(parsed, threshold_accounts)
    assert not views and notes
    body = AssistantQueryRequest(prompt="Show top 10 INR accounts for CIF 123456")
    turn = Turn(body, True, body.as_of_date)
    turn.prepare()
    assert turn.refs["cif"] == "123456" and body.currency == "INR"


def test_loan_boundary_is_not_a_branch_name():
    from app.services.custom_widgets import FILTER
    from app.services.report_context import report_context

    prompt = "What proportion of disbursements at each branch is over 90 days late?"
    assert report_context(prompt) == "crd-npl-branch"
    assert not FILTER.search(prompt)
    assert FILTER.search('where branch is "Example East"')
    prompt = "What has the borrower paid back, month by month, split by loan currency?"
    assert report_context(prompt) == "c360-loan-repayment"


def test_native_split_is_preserved_without_adding_ratios_or_currencies():
    from app.services.custom_widgets import customize_datasets

    for tool, phrase in [
        ("CREDIT_BRANCH_FINANCED", "split by branch and ccy"),
        ("CREDIT_NPL_BY_BRANCH", "grouped by branch and currency"),
        ("CUSTOMER_LOAN_REPAYMENT", "split by loan currency"),
    ]:
        source = {
            "tool": tool,
            "source": "postgres-snapshot",
            "title": "Portfolio",
            "rows": [
                {"branch_name": "North", "currency": "USD", "value": 3},
                {"branch_name": "North", "currency": "EUR", "value": 5},
            ],
        }
        assert customize_datasets(phrase, {"card": source}) == ([], [])


@pytest.mark.parametrize(("tool", "prompt", "keys"), [
    ("AGENCY_INFLOW_BY_ACCOUNT_CURRENCY", "MTD inflows split by branch and account currency",
     {"branch_code": "A1", "currency": "EUR"}),
    ("AGENCY_INFLOW_BY_ACCOUNT_CURRENCY", "Split by the currency of the receiving account",
     {"branch_name": "North", "currency": "USD"}),
    ("AGENCY_INFLOW_BY_ACCOUNT_CURRENCY",
     "Credits at each branch split by the currency of the receiving account",
     {"branch_name": "North", "currency": "USD"}),
    ("CEO_NPL_BY_SEGMENT", "NPL for each customer segment, split by currency",
     {"business_segment": "Retail", "currency": "EUR"}),
    ("CEO_NPL_BY_SEGMENT", "NPL grouped by business segment and currency",
     {"business_segment": "Retail", "currency": "MWK"}),
    ("CREDIT_BRANCH_FINANCED", "YTD loans split by originating branch and loan currency",
     {"branch_name": "North", "currency": "USD"}),
    ("CREDIT_BRANCH_ARREARS", "Arrears grouped by branch and ccy",
     {"branch_code": "N", "currency": "MWK"}),
    ("CUSTOMER_LOAN_REPAYMENT", "Repayments month by month, broken down by loan currency",
     {"month_start": "2025-12-01", "currency": "USD"}),
    ("RM_HNI_LOAN_HISTORY", "HNI loan principal each month broken down by currency",
     {"exec_date": "2025-12-31", "currency": "EUR"}),
    ("RM_HNI_LOAN_HISTORY", "HNI loans split by month and currency where currency is EUR",
     {"exec_date": "2025-12-31", "currency": "EUR"}),
    ("HOB_ACTIVE_LOAN_REPAYMENTS", "Active loan payments split by month and loan currency",
     {"month_start": "2025-12-01", "currency": "MWK"}),
    ("INFLOW_OUTFLOW", "Cash movements split by month",
     {"cal_year": 2025, "cal_month": 12}),
    ("RM_DEPOSIT_HISTORY", "Closing deposit balance month by month",
     {"exec_date": "2025-12-31"}),
])
def test_native_dimensions_preserve_rows_without_resumming(tool, prompt, keys):
    from app.services.custom_widgets import customize_datasets

    rows = [dict(keys, value=0.3)]
    source = {"source": "postgres-snapshot", "title": "Portfolio", "tool": tool, "rows": rows}
    views, notes = customize_datasets(prompt, {"report": source})
    assert not notes
    if "where" in prompt:
        assert views[0]["rows"] == rows
        assert "grouped_by" not in views[0]
    else:
        assert views == []
    assert rows == [dict(keys, value=0.3)]


def test_account_currency_breakdown_honours_both_filters_and_quoted_names():
    from app.services.custom_widgets import customize_datasets

    rows = [
        {"branch_name": name, "currency": ccy, "transactions": 2, "credit_inflow_lcy": 41}
        for name in ("Split by Currency", "East")
        for ccy in ("USD", "MWK")
    ]
    source = {
        "source": "postgres-snapshot", "title": "Inflows",
        "tool": "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY", "rows": rows,
    }
    choose = 'where branch is "Split by Currency" and currency is USD'
    for prompt in (
        f"Show deposit inflows split by branch and account currency {choose}",
        f"Show deposit inflows {choose} split by branch and account currency",
    ):
        views, notes = customize_datasets(prompt, {"inflows": source})
        assert not notes
        assert views[0]["rows"] == [rows[0]]
        assert "grouped_by" not in views[0]
    assert len(rows) == 4


@pytest.mark.parametrize(("tool", "group"), [
    ("AGENCY_INFLOW_BY_ACCOUNT_CURRENCY", "branch and loan currency"),
    ("CREDIT_BRANCH_FINANCED", "branch and account currency"),
    ("CREDIT_NPL_BY_BRANCH", "branch and currency and product"),
    ("CEO_NPL_BY_SEGMENT", "branch and currency"),
    ("AGENCY_TOP_INFLOW_BRANCHES", "branch and account currency"),
    ("RM_LOAN_REPAYMENT", "month and loan currency"),
    ("CREDIT_BRANCH_FINANCED", "transaction branch and currency"),
])
def test_mismatched_breakdowns_are_not_substituted(tool, group):
    from app.services.custom_widgets import customize_datasets

    data = {"report": {
        "source": "postgres-snapshot", "title": "Test report", "tool": tool,
        "rows": [{"branch_code": "North", "currency": "EUR", "exec_date": "2025-12-31"}],
    }}
    views, notes = customize_datasets("Show report split by " + group, data)
    assert not views and notes
