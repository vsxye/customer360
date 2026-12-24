"""Compare two already authorized and date-filtered result sets, without rollups."""

from __future__ import annotations

import re
from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal
from math import isfinite

from app.services import date_conditions as dates
from app.services.custom_widgets import RANK_KEYS
from app.services.reporting_store import REPORT_SOURCES

_COMPARE = re.compile(r"\b(?:compar(?:e|ing|ison)|versus|vs|against|difference|changed?)\b", re.I)
# Match full dates before their month/year substrings. Avoid the digits in IDs.
_PERIOD = re.compile(
    r"(?<![\w-])(?:"
    + "|".join((
        r"(?:19|20)\d\d-\d{1,2}-\d{1,2}",
        dates._DMY_RE.pattern, dates._DMY_DASH_RE.pattern,
        dates._DAY_MONTH_YR_RE.pattern, dates._MONTH_DAY_YR_RE.pattern,
        dates._MONTH_YR_RE.pattern, r"q\d+\s*20\d\d|20\d\d\s*q\d+",
        r"20\d\d",
    )) + r")(?![\w-])", re.I,
)
_INVALID = "Choose two distinct, non-overlapping dates, months, quarters or years of the same kind."


def comparison_periods(prompt: str, fallback: date) -> tuple[dates.DateCondition, dates.DateCondition] | None:
    """Return the two requested periods in chronological order for explicit comparisons."""
    if not _COMPARE.search(prompt):
        return None
    tokens = [m.group() for m in _PERIOD.finditer(prompt)]
    if len(tokens) < 2:
        return None
    if len(tokens) != 2:
        raise ValueError(_INVALID)
    periods = []
    kinds = set()
    for token in tokens:
        if token.isdigit():
            kind, expression = "year", "year " + token
        elif dates._MONTH_YR_RE.fullmatch(token):
            kind, expression = "month", token
        elif "q" in token.lower():
            kind, expression = "quarter", token
        else:
            kind, expression = "date", "on " + token
        period = dates.parse_date_condition(expression, fallback)
        if period.error or not period.explicit:
            raise ValueError(period.error or _INVALID)
        kinds.add(kind)
        periods.append(period)
    first, second = sorted(periods, key=lambda period: period.as_of_date)
    if len(kinds) != 1 or not second.start_date or first.as_of_date >= second.start_date:
        raise ValueError(_INVALID)
    return first, second


# Each observation represents a single approved measure. Never guess a measure
# from column order (which could select an ID, rank, or numeric date instead).
REPORT_MEASURES = {
    **RANK_KEYS,
    "DEPOSIT_HISTORY": "acc_current_bal_lcy",
    "TOTAL_ASSETS + TOTAL_LIABILITIES": "net_position",
    "INFLOW_OUTFLOW": "inflow",
    "RECENT_CASH_FLOW": "inflow",
    "TRANSACTION_CHANNELS": "transaction_count",
    "CREDIT_UTILISATION": "utilisation_percent",
    "CUSTOMER_CREDIT_HISTORY": "od_days",
    "CUSTOMER_LOAN_REPAYMENT": "amount_paid",
    "CUSTOMER_REVENUE": "fees_lcy",
    "CEO_YOY_PNL": "amount_lcy",
    "CEO_LARGE_LOAN_EXPOSURES": "outstanding_amount",
    "CFO_MTD_PNL": "movement_lcy",
    "CFO_INCOME_COMPOSITION": "amount_lcy",
    "CFO_GL_SUMMARY": "metric_value",
    "RM_ACCOUNT_STATUS": "account_count",
    "RM_DEPOSIT_HISTORY": "deposit_balance_lcy",
    "RM_HNI_LOAN_HISTORY": "principal_outstanding",
    "RM_LOAN_REPAYMENT": "repayments_lcy",
    "RM_BEST_BY_BRANCH": "deposit_balance_lcy",
    "HOB_HNI_DEPOSIT_TREND": "hni_balance_lcy",
    "HOB_ACTIVE_LOAN_REPAYMENTS": "amount_paid",
    "MARKETING_RETAIL_DEPOSIT_TREND": "balance_lcy",
}
_MASKS = ("account_no", "cif_acc_num", "account_ref", "debit_ac_no", "lon_acc_no", "borrower_ref")
_GROUPS = (
    "branch_code", "branch_name", "business_segment", "rm_name", "category", "metric",
    "product", "module", "access_channel", *_MASKS, "currency", "ccy_code", "unit",
)
_COUNTS = {"account_count", "loan_accounts", "transaction_count", "transactions",
           "loans_financed", "new_customers", "customers"}
_SCOPE = ("tool", "scope", "snapshot_id", "source", "demo", "cif", "account_id", "branch_code", "rm_id", "currency", "grouped_by")
_LABELS = {
    "npl_pct": "NPL ratio", "cost_to_income_pct": "cost to income ratio",
    "acc_current_bal_lcy": "local balance", "balance_lcy": "local balance",
    "od_days": "days overdue", "utilisation_percent": "utilisation rate",
}


def _label(measure):
    return _LABELS.get(measure, measure.replace("_lcy", "").replace("_", " "))


def _unit(measure, row):
    if measure in _COUNTS:
        return "count"
    if measure == "od_days":
        return "days"
    if measure.endswith(("_pct", "_percent")):
        return "%"
    if measure.endswith("_lcy") or measure in {"inflow", "outflow", "net_position"}:
        return "MWK"
    if row.get("unit") == "LCY":
        return "MWK"
    return row.get("unit") or row.get("currency") or row.get("ccy_code")


def _observations(report, measure):
    groups = defaultdict(list)
    fields = _GROUPS
    if report["tool"] in {"RM_ACCOUNT_STATUS", "MARKETING_RETAIL_STATUS"}:
        fields += ("account_status",)
    if report.get("grouped_by") and report["grouped_by"] not in fields:
        fields += (report["grouped_by"],)
    for row in report.get("rows", []):
        # A YoY report also includes its own prior-year reference rows.
        if report["tool"] in {"CEO_YOY_PNL", "HOB_HNI_DEPOSIT_TREND"}:
            if str(row.get("exec_date"))[:10] != str(report["as_of_date"]):
                continue
        unit = _unit(measure, row)
        key = tuple((name, row[name]) for name in fields if name in row and name != "unit")
        key += (("unit", unit),)
        value = row.get(measure)
        amount = value if type(value) in (int, float) and isfinite(value) else None
        observed = next((row.get(k) for k in ("calendar_date", "exec_date", "transaction_date", "month_start")
                         if row.get(k)), None) or dates.month_bucket(row)
        groups[key].append((amount, str(observed)[:10] if observed else None))
    return groups


def _period(report):
    end, start = str(report["as_of_date"]), report.get("start_date")
    if not start or str(start) == end:
        return end
    low, high = date.fromisoformat(str(start)), date.fromisoformat(end)
    if low.year == high.year and low.day == 1 and high.day == monthrange(high.year, high.month)[1]:
        if low.month == high.month:
            return low.strftime("%B %Y")
        if low.month == 1 and high.month == 12:
            return str(low.year)
        if high.month % 3 == 0 and low.month == high.month - 2:
            return f"Q{high.month // 3} {high.year}"
    return f"{start} – {end}"


def _compare(before, after):
    base = after or before
    report = {**base, "rows": [], "view": "table", "comparison": True,
              "primary_measure": "later_value", "title": base["title"] + " · Comparison"}
    if not before or not after or any(before.get(k) != after.get(k) for k in _SCOPE):
        return {**report, "source": "unavailable",
                "message": "Both periods must be available for the same report, source and scope."}
    if base.get("source") not in REPORT_SOURCES:
        return {**report, "message": base.get("message") or "Both periods need verified reporting data."}
    if not before.get("as_of_date") or str(before["as_of_date"]) >= str(after.get("as_of_date") or ""):
        return {**report, "source": "unavailable", "message": _INVALID}
    measure = base.get("primary_measure") or REPORT_MEASURES.get(base["tool"])
    if not measure or before.get("primary_measure") != after.get("primary_measure"):
        return {**report, "message": "No common approved measure is available for these periods."}

    a, b = _observations(before, measure), _observations(after, measure)
    labels = {"earlier_period": _period(before), "later_period": _period(after)}
    report.update(**labels, comparison_measure=measure)
    notes = []
    for label, data, groups in zip(labels.values(), (before, after), (a, b), strict=True):
        if not groups:
            notes.append(f"No observations were returned for {label}.")
        if data.get("message"):
            notes.append(f"{label} · {data['message']}")
    if before.get("possibly_truncated") or after.get("possibly_truncated"):
        report["possibly_truncated"] = True
        notes.append("Coverage may be incomplete. Only returned observations are shown.")

    for key in dict.fromkeys([*b, *a]):
        dimensions = dict(key)
        unit = dimensions["unit"]
        left, right = a[key], b[key]
        masked = any(name in dimensions for name in _MASKS) and base.get("scope") != "account"
        repeated = len(left) > 1 or len(right) > 1
        if masked:
            notes.append("Masked references cannot identify the same account over time.")
            if base.get("scope") == "customer":
                notes.append("Select one account to compare balances.")
        if repeated:
            notes.append("Repeated observations are shown separately. Narrow the period to compare them.")
        blank = (None, None)
        if masked or repeated:
            pairs = [(x, blank) for x in left] + [(blank, y) for y in right]
        else:
            pairs = [(left[0] if left else blank, right[0] if right else blank)]
        for (x, observed_left), (y, observed_right) in pairs:
            delta = None
            missing_currency = measure == "npl_pct" and not dimensions.get("currency")
            if missing_currency or not unit or any(value in (None, "") for value in dimensions.values()):
                notes.append("Incomplete grouping or unit information prevents a reliable change calculation.")
            elif x is not None and y is not None:
                delta = float(Decimal(str(y)) - Decimal(str(x)))
                if not isfinite(delta):
                    delta = None
                    notes.append("A change is outside the supported numeric range.")
            elif not masked and not repeated:
                notes.append("Some observations have no matching value in the other period. Missing values are left blank.")
            report["rows"].append({
                **dimensions, **labels, "earlier_value": x, "later_value": y,
                "delta": delta, "delta_unit": "percentage points" if unit == "%" else unit,
                **({"observed": observed_left or observed_right} if repeated else {}),
            })
    if any("observed" in row for row in report["rows"]):
        for row in report["rows"]:
            row.setdefault("observed", None)
    report["scope_note"] = " ".join(dict.fromkeys(filter(None, (
        before.get("scope_note"), after.get("scope_note"),
        f"Compares {_label(measure)}. Delta is the later value minus the earlier value.",
    ))))
    report["message"] = " ".join(dict.fromkeys(notes)) or None
    return report


def compare_reports(earlier: dict, later: dict) -> dict:
    """Match a report to its own prior result. Never combine different widgets."""
    return {wid: _compare(earlier.get(wid), later.get(wid)) for wid in dict.fromkeys([*later, *earlier])}


def comparison_fact(report: dict) -> str:
    """Narrate the actual matched observations, preserving their units."""
    note = report.get("message") or ""
    title = report["title"]
    if not report.get("rows"):
        return f"{title}. {note}".strip()
    pairs = [row for row in report["rows"] if row["delta"] is not None]
    measure = _label(report["comparison_measure"])
    facts = [f"{title} from {report['earlier_period']} to {report['later_period']} by {measure}."]
    for row in pairs[:3]:
        labels = [row.get(key) for key in (*_GROUPS, "account_status") if key not in ("unit", "branch_code")]
        group = " · ".join(str(item) for item in labels if item) or row.get("branch_code") or "Value"
        unit = row["unit"]
        before, after, delta = row["earlier_value"], row["later_value"], row["delta"]
        if unit == "%":
            facts.append(f"{group} went from {before:,.2f}% to {after:,.2f}% ({delta:+,.2f} percentage points).")
        elif unit == "count":
            facts.append(f"{group} went from {before:,} to {after:,} ({delta:+,.0f}).")
        else:
            facts.append(f"{group} went from {before:,.2f} to {after:,.2f} {unit} ({delta:+,.2f} {unit}).")
    if len(pairs) > 3:
        facts.append(f"The table shows all {len(pairs)} comparable pairs.")
    if not pairs:
        facts.append("No reliable change could be calculated.")
    return " ".join([*facts, note]).strip()
