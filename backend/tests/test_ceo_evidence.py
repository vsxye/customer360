"""Executive summaries must be reproducible from the actual rows, in any order."""

import pytest

from app.services.conversation_service import conversational_reply
from app.services.dashboard_queries import DASHBOARD_METRICS


def report(key, rows, **changes):
    metric = DASHBOARD_METRICS[key]
    return {
        "title": metric.title,
        "tool": metric.tool,
        "source": "postgres-snapshot",
        "as_of_date": "2025-12-31",
        "rows": rows,
        "row_limit": metric.row_limit,
        **changes,
    }


def answer(*reports):
    text, generated = conversational_reply(
        "CEO overview",
        {str(i): data for i, data in enumerate(reports)},
        dashboard_id="ceo",
        narrate=False,
    )
    assert not generated and "Prescriptive next steps." in text
    return text


def ratio(branch, cost, income):
    return {
        "branch_name": branch,
        "cost_lcy": cost,
        "income_lcy": income,
        "cost_to_income_pct": 100 * cost / income if income else None,
    }


def pnl():
    return [
        {"category": "Fees", "exec_date": "2025-12-31T00:00:00", "amount_lcy": 120},
        {"category": "Expenses", "exec_date": "2024-12-31", "amount_lcy": -30},
        {"category": "Expenses", "exec_date": "2025-12-31", "amount_lcy": -40},
        {"category": "Fees", "exec_date": "2024-12-31", "amount_lcy": 100},
    ]


def test_overview_reports_weighted_costs_and_net_change_from_matching_categories():
    branches = [ratio("South", 10, 100), ratio("West", 60, 300), ratio("East", 60, 300)]
    text = answer(report("ceo-yoy-pnl", pnl()), report("ceo-cost-income", branches))
    assert "rose by LCY 10.00" in text
    assert "LCY 70.00 on 2024-12-31 to LCY 80.00 on 2025-12-31" in text
    assert "Fees (LCY +20.00)" in text
    assert "18.57%" in text and "16.67%" not in text
    assert "East and West tied" in text and "20.00%" in text
    assert "total costs of LCY 130.00" in text and "total income of LCY 700.00" in text
    assert "first row" not in text and "MWK" not in text and "median" not in text
    assert "ledger cutoff" in text and "mapping changes" in text


def test_mapped_pnl_never_infers_stability_from_a_flat_total():
    rows = pnl()
    rows[2]["amount_lcy"] = -50
    text = answer(report("ceo-yoy-pnl", rows))
    assert "unchanged at LCY 70.00" in text
    assert "Expenses (LCY -20.00)" in text and "Fees (LCY +20.00)" in text
    assert "Each mapped category had the same" not in text


@pytest.mark.parametrize("issue", ["duplicate", "missing", "nonfinite", "date", "stale", "partial"])
def test_pnl_prevents_false_comparisons(issue):
    rows = pnl()
    if issue == "duplicate":
        rows.append(rows[0].copy())
    if issue == "missing":
        rows.pop()
    if issue == "nonfinite":
        rows[0]["amount_lcy"] = float("nan")
    if issue == "date":
        rows[1]["exec_date"] = rows[3]["exec_date"] = "2024-11-30"
    if issue == "stale":
        rows[0]["exec_date"] = rows[2]["exec_date"] = "2024-12-31"
        rows[1]["exec_date"] = rows[3]["exec_date"] = "2023-12-31"
    text = answer(report("ceo-yoy-pnl", rows, possibly_truncated=issue == "partial"))
    assert "do not support a year-over-year change" in text
    assert all(phrase not in text for phrase in ("rose", "fell", "unchanged", "first row", "nan"))


@pytest.mark.parametrize(
    ("key", "direction"),
    [
        ("ceo-top-branches", "highest"),
        ("ceo-bottom-branches", "lowest"),
    ],
)
def test_branch_ranking_includes_ties_without_using_first_row_or_wrong_direction(key, direction):
    rows = [
        {"branch_name": name, "net_fees_and_commission_lcy": value}
        for name, value in [("Middle", 10), ("A", 95), ("B", -5), ("C", -5), ("D", 95)]
    ]
    text = answer(report(key, rows))
    assert text == answer(report(key, rows[::-1]))
    assert f"tied for the {direction}" in text
    assert ("A and D" if direction == "highest" else "B and C") in text
    assert "LCY -5.00" in text and "LCY 95.00" in text
    assert "Other branches may tie at the cutoff" in text and "Coverage may be incomplete" in text


def test_undefined_and_partial_ratios_never_become_zero_or_bank_wide_figures():
    rows = [ratio("West", 70, 0)]
    text = answer(report("ceo-cost-income", rows))
    assert "1 branch has no usable value" in text and "0.00%" not in text
    assert "Zero income" in text
    rows.append(ratio("East", 30, 100))
    text = answer(report("ceo-cost-income", rows, source="partial"))
    assert "30.00%" in text and "100.00%" not in text
    assert "Coverage may be incomplete" in text and "Obtain complete coverage" in text


def test_segment_npl_keeps_currencies_separate_reports_ties_and_validates_the_base():
    def npl(segment, currency, pct, amount, base):
        return {
            "business_segment": segment,
            "currency": currency,
            "npl_pct": pct,
            "nonperforming_amount": amount,
            "disbursed_amount": base,
        }

    rows = [
        npl("Retail", "USD", 5, 2, 40),
        npl("SME", "USD", 5, 1, 20),
        npl("Retail", "MWK", 25, 250, 1000),
        npl("Invalid", "MWK", 99, 1, 0),
        npl("Missing currency", None, 98, 98, 100),
    ]
    text = answer(report("ceo-npl-segment", rows))
    assert "Retail and SME tied" in text and "5.00%" in text and "25.00%" in text
    assert "MWK 250.00 of MWK 1,000.00" in text and "90 days" in text
    assert "99.00%" not in text and "98.00%" not in text and "2 rows were excluded" in text


def test_cib_exposures_never_merge_by_repeated_suffix_or_expose_identifiers():
    rows = [
        {
            "borrower_ref": "private",
            "currency": currency,
            "outstanding_amount": value,
            "exposure_rank": rank,
        }
        for currency, value, rank in [("USD", 12, 2), ("MWK", 400, 1), ("USD", 12, 1)]
    ]
    text = answer(report("ceo-large-exposure", rows))
    assert "2 CIB borrowers tied" in text and "USD 12.00 each" in text
    assert "MWK 400.00" in text and "private" not in text and "424" not in text
    assert "Masked references may repeat" in text


def test_unavailable_or_custom_reports_keep_their_scope():
    text = answer(report("ceo-cost-income", [ratio("Hidden", 90, 100)], source="unavailable"))
    assert "unavailable" in text and "Hidden" not in text and "90.00%" not in text
    text = answer(
        report("ceo-cost-income", [ratio("A", 90, 100), ratio("B", 3, 100)], is_custom=True)
    )
    assert "combined cost-to-income ratio" not in text


def test_repeated_branches_and_conflicting_units_cannot_drive_a_ranking():
    duplicate = [ratio("West", 10, 50), ratio("West", 20, 50)]
    text = answer(report("ceo-cost-income", duplicate))
    assert "repeated or ambiguous" in text and "30.00%" not in text
    mixed = [
        dict(ratio("East", 10, 50), currency="USD"),
        dict(ratio("West", 20, 50), currency="EUR"),
    ]
    text = answer(report("ceo-cost-income", mixed))
    assert "mixed or missing units" in text and "30.00%" not in text


def test_reported_ratios_are_checked_against_their_bases_at_report_precision():
    data = [
        dict(ratio("East", 1, 3), cost_to_income_pct=33.33),
        dict(ratio("West", 10, 100), cost_to_income_pct=99),
    ]
    text = answer(report("ceo-cost-income", data))
    assert "33.33%" in text and "99.00%" not in text and "1 branch has no usable" in text
    npl = [
        {
            "currency": "MWK",
            "business_segment": "Retail",
            "disbursed_amount": 300,
            "nonperforming_amount": 90,
            "npl_pct": 75,
        }
    ]
    text = answer(report("ceo-npl-segment", npl))
    assert "1 row was excluded" in text and "75.00%" not in text


def test_unchanged_returns_explain_tied_categories_without_inventing_a_movement():
    rows = pnl()
    rows[0]["amount_lcy"] = 100
    rows[2]["amount_lcy"] = -30
    text = answer(report("ceo-yoy-pnl", rows, source="demo-reporting"))
    assert "unchanged at MWK 70.00" in text
    assert "Each mapped category had the same" in text
    assert "largest" not in text
