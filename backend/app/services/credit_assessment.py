
from decimal import Decimal, InvalidOperation


def calculate_emi(principal, annual_rate, months):
    principal = Decimal(str(principal))
    annual_rate = Decimal(str(annual_rate))
    months = Decimal(str(months))

    if not all(x.is_finite() for x in (
        principal, annual_rate, months
    )):
        raise ValueError("Invalid loan parameters")

    if principal <= 0 or annual_rate < 0 or months <= 0:
        raise ValueError("Invalid loan parameters")

    if months != months.to_integral_value():
        raise ValueError("Tenure must be whole months")
    if months > 600 or annual_rate > 1000 or principal > Decimal('1e15'):
        raise ValueError("Loan parameters exceed supported bounds")

    rate = annual_rate / Decimal("1200")

    if rate == 0:
        return principal / months

    factor = (1 + rate) ** int(months)

    return principal * rate * factor / (factor - 1)


def assess_affordability(
    monthly_income,
    existing_obligations,
    loan_amount,
    annual_rate,
    tenure_months,
    foir_limit,
    warning_limit,
):
    inputs = {
        "monthly_income": monthly_income,
        "existing_obligations": existing_obligations,
        "loan_amount": loan_amount,
        "annual_rate": annual_rate,
        "tenure_months": tenure_months,
        "foir_limit": foir_limit,
        "warning_limit": warning_limit,
    }

    missing = [
        key for key, value in inputs.items()
        if value is None
    ]

    if missing:
        return {
            "status": "INSUFFICIENT_DATA",
            "missing_fields": missing,
            "human_review_required": True,
            "loan_approval": None,
        }

    try:
        income = Decimal(str(monthly_income))
        obligations = Decimal(str(existing_obligations))
        limit = Decimal(str(foir_limit))
        warning = Decimal(str(warning_limit))

        if not all(x.is_finite() for x in (
            income, obligations, limit, warning
        )):
            raise ValueError("Non-finite input")

        if income <= 0 or obligations < 0 or income > Decimal('1e15') or obligations > Decimal('1e15'):
            raise ValueError("Invalid financial data")

        if not 0 <= warning <= limit <= 100 or limit == 0:
            raise ValueError("Invalid policy thresholds")

        emi = calculate_emi(
            loan_amount,
            annual_rate,
            tenure_months,
        )

        current_foir = obligations / income * 100
        total = obligations + emi
        projected_foir = total / income * 100

        maximum_obligations = income * limit / 100

        additional_emi = max(
            Decimal("0"),
            maximum_obligations - obligations,
        )

        residual_income = income - total

        stress_foir = total / (
            income * Decimal("0.80")
        ) * 100

        flags = []

        if projected_foir > limit:
            status = "POLICY_BREACH"
            flags.append("FOIR_LIMIT_EXCEEDED")

        elif projected_foir > warning:
            status = "REVIEW_REQUIRED"
            flags.append("HIGH_DEBT_BURDEN")

        else:
            status = "AFFORDABILITY_CHECK_PASSED"

        if stress_foir > limit:
            flags.append("INCOME_STRESS_LIMIT_EXCEEDED")

            if status == "AFFORDABILITY_CHECK_PASSED":
                status = "REVIEW_REQUIRED"

        return {
            "status": status,
            "monthly_income": round(float(income), 2),
            "existing_obligations": round(float(obligations), 2),
            "proposed_emi": round(float(emi), 2),
            "current_foir": round(float(current_foir), 2),
            "projected_foir": round(float(projected_foir), 2),
            "foir_limit": float(limit),
            "warning_foir": float(warning),
            "maximum_affordable_principal": round(float(
                additional_emi / calculate_emi(1, annual_rate, tenure_months)
            ), 2),
            "maximum_additional_emi": round(
                float(additional_emi), 2
            ),
            "residual_income_before_living_costs": round(
                float(residual_income), 2
            ),
            "stress_foir_20_percent_income_drop": round(
                float(stress_foir), 2
            ),
            "flags": flags,
            "human_review_required": True,
            "loan_approval": None,
            "assessment_scope": "AFFORDABILITY_ONLY",
        }

    except (ValueError, InvalidOperation, ArithmeticError):
        return {
            "status": "INVALID_INPUT",
            "human_review_required": True,
            "loan_approval": None,
        }
