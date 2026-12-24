"""Parse natural-language reporting dates and row-level date conditions safely."""

from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta

_MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
_MONTH_ALT = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DATE_COLS = (
    "exec_date", "calendar_date", "report_date", "month_start", "txn_date", "value_date", "trn_dt", "posting_date",
    "created_date", "transaction_date", "paid_date", "as_of_date", "date", "period_date",
)

_ISO_RE = re.compile(r"\b(20\d{2}|19\d{2})-(\d{2})-(\d{2})\b")
_DMY_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(20\d{2}|19\d{2})\b")
_DMY_DASH_RE = re.compile(r"\b(\d{1,2})-(\d{1,2})-(20\d{2}|19\d{2})\b")
_MONTH_DAY_YR_RE = re.compile(rf"\b({_MONTH_ALT})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d{{2}})\b", re.I)
_DAY_MONTH_YR_RE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_ALT})\.?,?\s+(20\d{{2}})\b", re.I)
_MONTH_YR_RE = re.compile(rf"\b({_MONTH_ALT})\.?\s+(20\d{{2}})\b", re.I)
_QUARTER_RE = re.compile(r"\bQ([1-4])\s*(20\d{2})\b|\b(20\d{2})\s*Q([1-4])\b", re.I)
_YEAR_RE = re.compile(r"\b(?:in|for|during|calendar year|year|fy)\s+(20\d{2})\b", re.I)


@dataclass(frozen=True)
class DateCondition:
    as_of_date: date
    start_date: date | None = None
    op: str | None = None  # "between" | "on" | "before" | "after"
    low: date | None = None
    high: date | None = None
    explicit: bool = False
    error: str | None = None


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _parse_slash_or_dash(a: int, b: int, y: int) -> date | None:
    # Prefer DD/MM/YYYY when a > 12 or ambiguous (banking default); fallback to MM/DD/YYYY when b > 12.
    if a > 12 and 1 <= b <= 12:
        return _safe_date(y, b, a)
    if b > 12 and 1 <= a <= 12:
        return _safe_date(y, a, b)
    return _safe_date(y, b, a)


def _extract_point_dates(prompt: str) -> list[tuple[int, date]]:
    found: list[tuple[int, date]] = []
    occupied: list[tuple[int, int]] = []

    def add(match: re.Match, dt: date | None):
        s, e = match.span()
        if dt is None or any(not (e <= os or s >= oe) for os, oe in occupied):
            return
        occupied.append((s, e))
        found.append((s, dt))

    for m in _ISO_RE.finditer(prompt):
        add(m, _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in _MONTH_DAY_YR_RE.finditer(prompt):
        add(m, _safe_date(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2))))
    for m in _DAY_MONTH_YR_RE.finditer(prompt):
        add(m, _safe_date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1))))
    for m in _DMY_RE.finditer(prompt):
        add(m, _parse_slash_or_dash(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in _DMY_DASH_RE.finditer(prompt):
        add(m, _parse_slash_or_dash(int(m.group(1)), int(m.group(2)), int(m.group(3))))

    found.sort(key=lambda item: item[0])
    return found


def parse_date_condition(prompt: str, fallback: date, *, has_previous: bool = False) -> DateCondition:
    """Extract reporting date, range, and optional row-filter condition from a natural prompt."""
    # Keep raw YYYY-MM-DD validation strict for malformed ISO literals like 2025-13-45.
    raw_iso = _ISO_RE.findall(prompt)
    if (len(re.findall(r"\b(?:19|20)\d{2}-\d{1,2}-\d{1,2}\b", prompt)) != len(raw_iso)
            or re.search(r"\b(?:q(?:0|[5-9]|\d{2,})\s*20\d{2}|20\d{2}\s*q(?:0|[5-9]|\d{2,}))\b", prompt, re.I)):
        return DateCondition(as_of_date=fallback, error="That reporting date or quarter is invalid.")
    for pattern in (_DMY_RE, _DMY_DASH_RE):
        for match in pattern.finditer(prompt):
            if not _parse_slash_or_dash(*map(int, match.groups())):
                return DateCondition(as_of_date=fallback, error="Use a valid reporting date.")
    for pattern, month, day in ((_DAY_MONTH_YR_RE, 2, 1), (_MONTH_DAY_YR_RE, 1, 2)):
        for match in pattern.finditer(prompt):
            if not _safe_date(int(match[3]), _MONTHS[match[month].lower()], int(match[day])):
                return DateCondition(as_of_date=fallback, error="Use a valid reporting date.")
    for y, mo, dy in raw_iso:
        if _safe_date(int(y), int(mo), int(dy)) is None:
            return DateCondition(as_of_date=fallback, error="That reporting date is invalid. Use YYYY-MM-DD.")

    points = _extract_point_dates(prompt)
    if points:
        dates = [dt for _, dt in points]
        if len(dates) == 2 and re.search(r"\b(?:between|from)\b", prompt, re.I):
            start_dt, end_dt = dates[0], dates[1]
            if not 0 <= (end_dt - start_dt).days <= 730:
                return DateCondition(as_of_date=fallback, error="Choose an ordered reporting range of up to two years.")
            return DateCondition(
                as_of_date=end_dt, start_date=start_dt,
                op="between", low=start_dt, high=end_dt, explicit=True,
            )
        if len(dates) > 1:
            return DateCondition(as_of_date=fallback, error="Use between or from and to for a date range.")
        target = dates[-1]
        prefix = prompt[:points[-1][0]].strip()
        if re.search(r"\b(?:since|after|starting(?:\s+from)?|from)$", prefix, re.I):
            if re.search(r"\bafter$", prefix, re.I) and not re.search(r"\bon or after$", prefix, re.I):
                target += timedelta(days=1)
            span_end = max(fallback, target)
            return DateCondition(
                as_of_date=span_end, start_date=target,
                op="after", low=target, high=span_end, explicit=True,
            )
        if re.search(r"\b(?:before|prior\s+to|earlier\s+than|up\s+to|until)$", prefix, re.I):
            if not re.search(r"\b(?:on or before|until|up to)$", prefix, re.I):
                target -= timedelta(days=1)
            return DateCondition(as_of_date=target, op="before", high=target, explicit=True)
        # Explicit "on <date>" or "as of <date>"
        op = "on" if re.search(r"\bon\s+(?:the\s+)?(?:\d|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", prompt, re.I) else None
        if op == "on":
            return DateCondition(as_of_date=target, start_date=target, op=op, low=target, high=target, explicit=True)
        return DateCondition(as_of_date=target, explicit=True)

    # Resolve named ranges before selecting the first isolated month or quarter.
    periods = []
    for match in _QUARTER_RE.finditer(prompt):
        q = int(match[1] or match[4])
        yr = int(match[2] or match[3])
        periods.append((match.start(), date(yr, q * 3 - 2, 1), date(yr, q * 3, monthrange(yr, q * 3)[1])))
    for match in _MONTH_YR_RE.finditer(prompt):
        mo = _MONTHS[match[1].lower()]
        yr = int(match[2])
        periods.append((match.start(), date(yr, mo, 1), date(yr, mo, monthrange(yr, mo)[1])))
    if periods:
        periods.sort()
        if len(periods) > 2 or (len(periods) == 2 and not re.search(r"\b(?:between|from|to|through)\b", prompt, re.I)):
            return DateCondition(as_of_date=fallback, error="Use between or from and to for a reporting range.")
        start, end = periods[0][1], periods[-1][2]
        if not 0 <= (end - start).days <= 730:
            return DateCondition(as_of_date=fallback, error="Choose an ordered reporting range of up to two years.")
        return DateCondition(as_of_date=end, start_date=start, op="between", low=start, high=end, explicit=True)

    # Relative ranges
    if last_days := re.search(r"\blast\s+(-?\d+)\s+days?\b", prompt, re.I):
        days = int(last_days[1])
        if not 1 <= days <= min(730, fallback.toordinal()):
            return DateCondition(as_of_date=fallback, error="Choose between 1 and 730 reporting days.")
        s_dt = fallback - timedelta(days=days - 1)
        return DateCondition(as_of_date=fallback, start_date=s_dt, op="between", low=s_dt, high=fallback, explicit=True)

    if re.search(r"\b(?:last|previous)\s+quarter\b", prompt, re.I):
        q_idx = (fallback.month - 1) // 3
        if q_idx == 0:
            if fallback.year == 1:
                return DateCondition(as_of_date=fallback, error="No earlier quarter is available.")
            yr, start_m = fallback.year - 1, 10
        else:
            yr, start_m = fallback.year, (q_idx - 1) * 3 + 1
        end_m = start_m + 2
        s_dt = date(yr, start_m, 1)
        e_dt = date(yr, end_m, monthrange(yr, end_m)[1])
        return DateCondition(as_of_date=e_dt, start_date=s_dt, op="between", low=s_dt, high=e_dt, explicit=True)

    if re.search(r"\b(?:ytd|year[\s-]to[\s-]date)\b", prompt, re.I):
        s_dt = date(fallback.year, 1, 1)
        return DateCondition(as_of_date=fallback, start_date=s_dt, op="between", low=s_dt, high=fallback, explicit=True)

    if re.search(r"\b(previous|last) month\b", prompt, re.I):
        if fallback.year > 1 or fallback.month > 1:
            e_dt = fallback.replace(day=1) - timedelta(days=1)
            s_dt = e_dt.replace(day=1)
            return DateCondition(as_of_date=e_dt, start_date=s_dt, op="between", low=s_dt, high=e_dt, explicit=True)

    yr_match = _YEAR_RE.search(prompt)
    if yr_match:
        yr = int(yr_match.group(1))
        s_dt, e_dt = date(yr, 1, 1), date(yr, 12, 31)
        return DateCondition(as_of_date=e_dt, start_date=s_dt, op="between", low=s_dt, high=e_dt, explicit=True)

    return DateCondition(as_of_date=fallback)


def _row_date_value(val: object) -> date | None:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, str):
        # Serialized PostgreSQL and Oracle timestamps may include a literal T,
        # so a word boundary after the day does not match them.
        try:
            return datetime.fromisoformat(val).date()
        except ValueError:
            return None
    return None


def month_bucket(row: dict, fallback_year: int | None = None) -> date | None:
    """Normalize Oracle numeric calendar fields, including serialized Decimal values."""
    year = row.get("cal_year", row.get("year", fallback_year))
    month = row.get("cal_month", row.get("month"))
    try:
        if float(year).is_integer() and float(month).is_integer():
            return _safe_date(int(float(year)), int(float(month)), 1)
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def _comparison_dates(tool, target):
    years = {"CEO_YOY_PNL": 1, "HOB_HNI_DEPOSIT_TREND": 2}.get(tool, 0)
    comparisons = set()
    for offset in range(1, years + 1):
        year = target.year - offset
        if year >= 1:
            comparisons.add(date(year, target.month, min(target.day, monthrange(year, target.month)[1])))
    return comparisons


def filter_datasets_by_date_condition(datasets: dict, cond: DateCondition) -> dict:
    """Keep requested rows and any explicit reference periods in a comparison report."""
    if not cond.op or not cond.explicit:
        return datasets
    out = {}
    for wid, data in datasets.items():
        rows = data.get("rows") or []
        if not rows or not isinstance(rows[0], dict):
            out[wid] = data
            continue
        date_col = next((col for col in _DATE_COLS if col in rows[0]), None)
        monthly = date_col == "month_start" or (
            not date_col and ("cal_month" in rows[0] or "month" in rows[0])
        )
        if not monthly and not date_col:
            out[wid] = data
            continue
        comparisons = _comparison_dates(data.get("tool"), cond.as_of_date)
        kept, references = [], set()
        for row in rows:
            dt = (_row_date_value(row.get(date_col)) if date_col else
                  month_bucket(row, cond.as_of_date.year))
            if dt is None:
                continue
            if dt in comparisons:
                references.add(dt.isoformat())
                kept.append(row)
                continue
            # Aggregated monthly data already has source-level event bounds.
            # A partial month is labelled by the first, even if the requested
            # period begins on the fifteenth.
            end = dt.replace(day=monthrange(dt.year, dt.month)[1]) if monthly else dt
            if (not cond.low or end >= cond.low) and (not cond.high or dt <= cond.high):
                kept.append(row)
        messages = []
        if len(kept) != len(rows):
            desc = (
                f"between {cond.low} and {cond.high}" if cond.op == "between"
                else f"on or after {cond.low}" if cond.op == "after"
                else f"on or before {cond.high}" if cond.op == "before"
                else f"on {cond.low}"
            )
            label = (date_col or "calendar month").replace("_", " ")
            messages.append(f"Filtered {label} {desc} ({len(kept)} of {len(rows)} returned rows).")
        if data.get("message"):
            messages.append(data["message"])
        result = {**data, "rows": kept}
        if references:
            note = "Includes comparison snapshots from " + ", ".join(sorted(references)) + "."
            result["scope_note"] = " ".join(filter(None, [data.get("scope_note"), note]))
        result["message"] = " ".join(messages) or None
        out[wid] = result
    return out
