"""Interpretable decision support over approved snapshots."""

from __future__ import annotations

import re
from collections import defaultdict
from math import isfinite

from app.services.reporting_store import REPORT_SOURCES

OFFER_REQUEST = re.compile(
    r"\b(?:offers?|upsell\w*|suitable products?|what products? (?:could|should|can)|"
    r"(?:can|could|should|might)\s+we\s+(?:offer|cross[ -]?sell)\b|"
    r"(?:suggest|recommend|propose|identify|pitch)\b[^.?!,;]{0,24}\bcross[ -]?sell\w*|"
    r"cross[ -]?sell\s+(?:opportunit\w*|ideas?|offers?|recommend\w*|strateg\w*|plan|candidate\w*|review))\b",
    re.I,
)
GROWTH_REQUEST = re.compile(
    r"\b(?:growth|grow(?:ing)?|retention|reactivation|acquisition)\b", re.I,
)
DECISION_REQUEST = re.compile(
    r"\b(?:strategy|opportunit\w*|improv\w*|recommen\w*|decisions?|prioriti\w*|"
    r"how (?:can|does|will|should)|next steps?|help\w*)\b", re.I,
)
OFFER_REPORTS = (
    "c360-month-end", "c360-accounts", "c360-profile", "c360-products", "c360-delinquency", "c360-txn-volume",
)
GROWTH_REPORTS = ("mkt-customer-growth", "mkt-deposit-growth", "mkt-retail-status", "cfo-branch-profit")


def verified_rows(datasets: dict, *tools: str, complete: bool = False) -> list[dict]:
    return next((
        data.get("rows", []) for data in datasets.values()
        if data.get("tool") in tools and data.get("source") in REPORT_SOURCES and not data.get("is_custom")
        and (not complete or not data.get("row_limit") or len(data.get("rows", [])) < data["row_limit"])
    ), [])


def _month_balances(rows: list[dict]) -> list[tuple[tuple[int, int], float]]:
    periods: dict[tuple[int, int], dict[str, float]] = defaultdict(dict)
    incomplete: set[tuple[int, int]] = set()
    for row in rows:
        year, month = row.get("year"), row.get("month")
        if type(year) not in (int, float) or type(month) not in (int, float) or not (1 <= year <= 9999 and 1 <= month <= 12):
            continue
        key = int(year), int(month)
        account = row.get("cif_acc_num") or row.get("account_no")
        amount = row.get("acc_current_bal_lcy")
        if not account or account in periods[key] or type(amount) not in (int, float) or not isfinite(amount):
            incomplete.add(key)
            continue
        periods[key][account] = amount
    chosen = sorted(periods.keys() | incomplete)[-3:]
    if len(chosen) < 3 or any(key in incomplete for key in chosen):
        return []
    indices = [year * 12 + month for year, month in chosen]
    if indices[-1] - indices[0] != 2 or len({frozenset(periods[key]) for key in chosen}) != 1:
        return []
    return [(key, sum(periods[key].values())) for key in chosen]


def offer_review(datasets: dict) -> tuple[str, str]:
    """State verifiable offer signals and a banker-reviewed next action."""
    balances = _month_balances(verified_rows(datasets, "DEPOSIT_HISTORY", complete=True))
    evidence = []
    if balances:
        (year, month), latest = balances[-1]
        lowest = min(amount for _, amount in balances)
        evidence.append(
            f"Across three consecutive snapshots for the same accounts covered by the deposit history, the lowest recorded balance "
            f"was MWK {lowest:,.2f}. The {year:04d}-{month:02d} snapshot was MWK {latest:,.2f}."
        )
    else:
        evidence.append("The available history does not establish three comparable monthly closing balances.")
    accounts = verified_rows(datasets, "ACCOUNT_SUMMARY", complete=True)
    current = [row.get("acc_current_bal_lcy") for row in accounts]
    if current and all(type(value) in (int, float) and isfinite(value) for value in current):
        evidence.append(f"The current account snapshot reports MWK {sum(current):,.2f} across {len(current)} account records.")
    profile = verified_rows(datasets, "CUSTOMER_PROFILE", "CUSTOMER_PROFILE_FCUBS")
    risk = str((profile[0].get("risk_rating") or profile[0].get("risk_profile") or "") if profile else "").strip()
    if risk:
        evidence.append(f"Oracle records an internal risk classification of {risk}.")
    products = [
        str(row["product"]) for row in verified_rows(datasets, "ACCOUNT_SUMMARY + LOAN_SUMMARY") if row.get("product")
    ]
    if products:
        evidence.append(f"The returned holdings include {', '.join(dict.fromkeys(products[:5]))}.")
    delinquency = verified_rows(datasets, "DELINQUENCY_HISTORY")
    if delinquency:
        evidence.append("The approved delinquency report returned records that need review.")
        return " ".join(evidence), (
            "Start with a servicing review. Confirm the arrears position and discuss repayment support before "
            "considering new borrowing. Use the existing holdings to avoid duplicate product offers."
        )
    if balances and all(amount > 0 for _, amount in balances):
        next_step = (
            "Ask what portion of the balance the customer needs to keep accessible. If they have a separate "
            "savings goal, compare an appropriate savings or term-deposit product from the approved catalog "
            "with their current holdings. Confirm preferences, suitability, consent and terms before outreach."
        )
    else:
        next_step = "Confirm the customer's goals, liquidity needs and balance history before shortlisting a product."
    if risk.casefold() in {"low", "low risk", "minimal risk"}:
        next_step += " If the customer requests credit, the recorded rating can inform an underwriting review."
    next_step += " A credit offer requires an affordability assessment, verified obligations and applicable policy checks by an authorized reviewer."
    return " ".join(evidence), next_step
