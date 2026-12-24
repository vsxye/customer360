"""Customer-wide review of repayment evidence. No eligibility or inferred risk scores."""

from math import isfinite


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def risk_review(assessment: dict) -> dict:
    """Use only this turn’s authorized evidence, never client history or LLM estimates."""
    checks = []
    mode = assessment.get("source_mode")
    demo = mode == "SYNTHETIC_DEMO"
    scenario = mode in {"HYPOTHETICAL", "SYNTHETIC_DEMO"}
    records = {
        item["source"]: item.get("observations") or []
        for item in assessment.get("evidence", [])
        if item.get("as_of_date") == assessment.get("as_of_date")
    }

    def add(label, detail, state="unknown"):
        checks.append(dict(label=label, detail=detail, state=state))

    projected = assessment.get("projected_foir")
    current_foir = assessment.get("current_foir")
    stress = assessment.get("stress_foir_20_percent_income_drop")
    limit = assessment.get("foir_limit")
    warning = assessment.get("warning_foir")
    flags = assessment.get("flags", [])
    if scenario and all(_number(v) for v in [projected, stress, limit]):
        add(
            "Debt burden",
            f"Projected obligations are {projected:g}% of income. The configured limit is {limit:g}%.",
            "review"
            if any(f in flags for f in ("FOIR_LIMIT_EXCEEDED", "HIGH_DEBT_BURDEN"))
            else "observed",
        )
        add(
            "Income stress",
            f"With income down 20%, obligations would be {stress:g}% of income.",
            "review" if "INCOME_STRESS_LIMIT_EXCEEDED" in flags else "observed",
        )
    elif mode in {"LIVE_EVIDENCE", "LOCAL_SNAPSHOT"} and all(_number(v) for v in [current_foir, stress, limit]):
        inc = assessment.get("monthly_income")
        obl = assessment.get("existing_obligations")
        currency = assessment.get("currency", "MWK")
        warn_text = f" (warning {warning:g}%)" if _number(warning) else ""
        add(
            "Debt burden",
            f"Active obligations are {current_foir:g}% of recorded income ({currency} {obl:,.2f} / {currency} {inc:,.2f}). "
            f"Configured limit is {limit:g}%{warn_text}. Verify external debts and income frequency.",
            "review"
            if any(f in flags for f in ("FOIR_LIMIT_EXCEEDED", "HIGH_DEBT_BURDEN"))
            else "observed",
        )
        add(
            "Income stress",
            f"With recorded income down 20%, active obligations would be {stress:g}% of income.",
            "review" if "INCOME_STRESS_LIMIT_EXCEEDED" in flags else "observed",
        )
    else:
        add(
            "Debt burden",
            "Recorded income or active loan obligations are missing in Oracle; confirm both plus any proposed loan terms.",
        )
        add("Income stress", "Confirm monthly income and obligations to run the 20% income shock.")

    schedules = records.get("Demo schedules and payments", [])
    loans = records.get("CREDIT_LOAN_EVIDENCE", [])
    if demo and schedules and schedules[0].get("scheduled"):
        row = schedules[0]
        unpaid = row.get("unpaid")
        if _number(unpaid) and 0 <= unpaid <= row["scheduled"]:
            add(
                "Payment record",
                f"{unpaid} of {row['scheduled']} scheduled instalments remain unpaid.",
                "review" if unpaid else "observed",
            )
        else:
            add("Payment record", "Reconcile scheduled instalments with payments.")
    elif mode in {"LIVE_EVIDENCE", "LOCAL_SNAPSHOT"} and loans:
        overdue = [
            row["od_days"] for row in loans if _number(row.get("od_days")) and row["od_days"] >= 0
        ]
        late = sum(days > 0 for days in overdue)
        arrears = sum(_number(row.get("total_arr")) and row["total_arr"] > 0 for row in loans)
        add(
            "Loan snapshot",
            f"{late} of {len(loans)} observations show overdue days, {arrears} show arrears. "
            f"Overdue days unknown for {len(loans) - len(overdue)}. Verify against actual schedules.",
            "review" if late or arrears else "unknown",
        )
    else:
        add("Payment record", "Verify scheduled and actual payments, arrears and external debts.")

    expenses = records.get("Demo scenario and monthly inputs", [])
    living = expenses[0].get("living_costs") if demo and expenses else assessment.get("recorded_living_costs")
    residual = assessment.get("residual_income_before_living_costs")
    currency = assessment.get("currency", "MWK")
    if _number(living) and living >= 0 and _number(residual):
        remaining = round(residual - living, 2)
        add(
            "Monthly buffer",
            f"After obligations and recorded living costs, {currency} {remaining:,.2f} remains.",
            "review" if remaining <= 0 else "observed",
        )
    elif _number(residual):
        add(
            "Monthly buffer",
            f"Before living costs, {currency} {residual:,.2f} remains monthly after recorded loan obligations. Verify household expenses.",
            "review" if residual <= 0 else "observed",
        )
    else:
        add("Monthly buffer", "Verify expenses and the amount left after all monthly repayments.")

    review = sum(check["state"] == "review" for check in checks)
    unknown = sum(check["state"] == "unknown" for check in checks)
    return {
        "checks": checks,
        "summary": (
            f"Repayment risk review for {assessment['as_of_date']}. "
            f"Checks flagged for review: {review}. Checks with insufficient evidence: {unknown}. "
            "Verify the evidence against the bank’s policy. A human reviewer must make any lending decision."
        ),
        "scope": "Hypothetical inputs only"
        if mode == "HYPOTHETICAL"
        else "Whole customer · all accounts",
        "source_mode": mode,
        "human_review_required": True,
        "loan_approval": None,
    }
