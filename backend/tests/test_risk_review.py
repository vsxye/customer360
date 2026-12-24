"""Repayment checks must be grounded in the selected customer and date."""

import pytest

from app.agents.assistant_graph import run_assistant_graph_full
from app.services.credit_intent import explicit_credit_intent
from app.services.credit_policy import assess_with_policy
from app.services.risk_review import risk_review


@pytest.mark.parametrize(
    "phrase",
    [
        "show risk assessment",
        "rsk assesment",
        "cust risky?",
        "review this customer risk",
        "check repayment risk",
    ],
)
def test_risk_routes(phrase):
    route = run_assistant_graph_full(phrase, "ceo", "", "risk-checks")
    assert route["specialist_id"] == "credit"
    assert route["credit_intent"] == "REPAYMENT_RISK"
    assert route["widget_ids"] == []


@pytest.mark.parametrize(
    "phrase",
    [
        "what is risk assessment?",
        "portfolio risk review",
        "show branch risk assessment",
        "what is credit assessment",
        "is credit risk different from market risk",
    ],
)
def test_not_a_borrower_request(phrase):
    assert explicit_credit_intent(phrase) == "NONE"


def test_unknown_never_counts_as_clear():
    assessment = {"as_of_date": "2025-12-31", "source_mode": "LOCAL_SNAPSHOT"}
    review = risk_review(assessment)
    assert len(review["checks"]) == 4
    assert all(item["state"] == "unknown" for item in review["checks"])
    assert review["human_review_required"] and review["loan_approval"] is None
    assessment["evidence"] = [
        {
            "source": "CREDIT_LOAN_EVIDENCE",
            "as_of_date": "2025-12-31",
            "observations": [{"od_days": 42}, {"od_days": None}, {"od_days": -3}],
        }
    ]
    result = risk_review(assessment)["checks"][2]
    assert result["state"] == "review" and "unknown for 2" in result["detail"]
    assessment["as_of_date"] = "2025-11-30"
    assert risk_review(assessment)["checks"][2]["state"] == "unknown"


def test_scenario_does_not_inherit_borrower_history():
    assessment = assess_with_policy(50000, 30000, 100000, 18, 24)
    assessment.update(
        as_of_date="2025-12-31",
        source_mode="HYPOTHETICAL",
        evidence=[
            {
                "source": "Demo schedules and payments",
                "as_of_date": "2025-12-31",
                "observations": [{"scheduled": 5, "unpaid": 1}],
            }
        ],
    )
    checks = risk_review(assessment)["checks"]
    assert [c["state"] for c in checks] == ["review", "review", "unknown", "unknown"]
    assessment["source_mode"] = "SYNTHETIC_DEMO"
    assert risk_review(assessment)["checks"][2]["state"] == "review"
