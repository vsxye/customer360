
import json
from decimal import Decimal
from pathlib import Path

POLICY_PATH = Path(__file__).with_name(
    "credit_policy.json"
)


def load_credit_policy():
    with POLICY_PATH.open(
        "r", encoding="utf-8"
    ) as file:
        policy = json.load(file)

    affordability = policy["affordability"]

    maximum = Decimal(
        str(affordability["maximum_foir"])
    )

    warning = Decimal(
        str(affordability["warning_foir"])
    )

    if not maximum.is_finite() or not warning.is_finite():
        raise ValueError("Invalid policy thresholds")

    if not 0 <= warning <= maximum <= 100:
        raise ValueError("Invalid FOIR policy")

    if maximum == 0:
        raise ValueError("Invalid maximum FOIR")

    if policy["policy_mode"] != "DEMONSTRATION":
        raise ValueError(
            "Production policy is not configured"
        )

    if policy["allow_automatic_approval"]:
        raise ValueError(
            "Automatic approval is prohibited"
        )

    return policy


def assess_with_policy(
    monthly_income,
    existing_obligations,
    loan_amount,
    annual_rate,
    tenure_months,
):
    from .credit_assessment import assess_affordability

    policy = load_credit_policy()

    result = assess_affordability(
        monthly_income=monthly_income,
        existing_obligations=existing_obligations,
        loan_amount=loan_amount,
        annual_rate=annual_rate,
        tenure_months=tenure_months,
        foir_limit=policy["affordability"]["maximum_foir"],
        warning_limit=policy["affordability"]["warning_foir"],
    )

    result["policy_id"] = policy["policy_id"]
    result["policy_version"] = policy["policy_version"]
    result["policy_mode"] = policy["policy_mode"]
    result["currency"] = policy["currency"]
    result["foir_limit"] = policy["affordability"]["maximum_foir"]
    result["warning_foir"] = policy["affordability"]["warning_foir"]
    result["human_review_required"] = True
    result["loan_approval"] = None

    return result

