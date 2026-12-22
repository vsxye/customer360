"""Parse natural-language reporting dates and row-level date conditions safely."""

from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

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
    "exec_date", "month_start", "txn_date", "value_date", "trn_dt", "posting_date",
    "created_date", "cif_creation_date", "as_of_date", "date", "period_date",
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
    for y, mo, dy in raw_iso:
        if _safe_date(int(y), int(mo), int(dy)) is None:
            return DateCondition(as_of_date=fallback, error="That reporting date is invalid. Use YYYY-MM-DD.")

    points = _extract_point_dates(prompt)
    if points:
        dates = [dt for _, dt in points]
        if len(dates) >= 2 and re.search(r"\b(?:between|from)\b", prompt, re.I):
            start_dt, end_dt = dates[0], dates[1]
            if not 0 <= (end_dt - start_dt).days <= 730:
                return DateCondition(as_of_date=fallback, error="Choose an ordered reporting range of up to two years.")
            return DateCondition(
                as_of_date=end_dt, start_date=start_dt,
                op="between", low=start_dt, high=end_dt, explicit=True,
            )
        target = dates[-1]
        if re.search(r"\b(?:since|after|starting(?:\s+from)?|from)\b", prompt, re.I):
            span_end = max(fallback, target)
            return DateCondition(
                as_of_date=span_end, start_date=target,
                op="after", low=target, high=span_end, explicit=True,
            )
        if re.search(r"\b(?:before|prior\s+to|earlier\s+than|up\s+to|until)\b", prompt, re.I):
            return DateCondition(as_of_date=target, op="before", high=target, explicit=True)
        # Explicit "on <date>" or "as of <date>"
        op = "on" if re.search(r"\bon\s+(?:the\s+)?(?:\d|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", prompt, re.I) else None
        return DateCondition(as_of_date=target, op=op, low=target if op == "on" else None, high=target if op == "on" else None, explicit=True)

    # Quarter match: Q1..Q4 YYYY
    q_match = _QUARTER_RE.search(prompt)
    if q_match:
        q = int(q_match.group(1) or q_match.group(4))
        yr = int(q_match.group(2) or q_match.group(3))
        start_m = (q - 1) * 3 + 1
        end_m = start_m + 2
        s_dt = date(yr, start_m, 1)
        e_dt = date(yr, end_m, monthrange(yr, end_m)[1])
        return DateCondition(as_of_date=e_dt, start_date=s_dt, op="between", low=s_dt, high=e_dt, explicit=True)

    # Month + Year match: "in December 2025", "for Nov 2025", "end of June 2025"
    my_match = _MONTH_YR_RE.search(prompt)
    if my_match:
        mo = _MONTHS[my_match.group(1).lower()]
        yr = int(my_match.group(2))
        s_dt = date(yr, mo, 1)
        e_dt = date(yr, mo, monthrange(yr, mo)[1])
        return DateCondition(as_of_date=e_dt, start_date=s_dt, op="between", low=s_dt, high=e_dt, explicit=True)

    # Relative ranges
    if re.search(r"\blast\s+(\d{1,3})\s+days\b", prompt, re.I):
        days = max(1, min(730, int(re.search(r"\blast\s+(\d{1,3})\s+days\b", prompt, re.I).group(1))))
        s_dt = fallback - timedelta(days=days)
        return DateCondition(as_of_date=fallback, start_date=s_dt, op="between", low=s_dt, high=fallback, explicit=True)

    if re.search(r"\b(?:last|previous)\s+quarter\b", prompt, re.I):
        q_idx = (fallback.month - 1) // 3
        if q_idx == 0:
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

    if re.search(r"\b(previous|last) month\b", prompt, re.I) and (has_previous or re.search(r"\b(?:in|for|during|of)\s+(?:previous|last)\s+month\b", prompt, re.I)):
        if fallback.year > 1:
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
    if isinstance(val, date):
        return val
    if isinstance(val, str):
        m = _ISO_RE.search(val)
        if m:
            return _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return None


def filter_datasets_by_date_condition(datasets: dict, cond: DateCondition) -> dict:
    """Apply explicit row-level date conditions only to datasets that contain a date column."""
    if not cond.op or not cond.explicit:
        return datasets
    out = {}
    for wid, data in datasets.items():
        rows = data.get("rows") or []
        if not rows or not isinstance(rows[0], dict):
            out[wid] = data
            continue
        date_col = next((col for col in _DATE_COLS if col in rows[0]), None)
        if not date_col:
            out[wid] = data
            continue
        kept = []
        for row in rows:
            dt = _row_date_value(row.get(date_col))
            if dt is None:
                kept.append(row)
                continue
            if cond.op == "between" and cond.low and cond.high and cond.low <= dt <= cond.high:
                kept.append(row)
            elif cond.op == "after" and cond.low and dt >= cond.low:
                kept.append(row)
            elif cond.op == "before" and cond.high and dt <= cond.high:
                kept.append(row)
            elif cond.op == "on" and cond.low and dt == cond.low:
                kept.append(row)
        # Preserve single-snapshot datasets untouched if an explicit "on <date>" already matches as_of_date via SQL bind.
        if len(rows) == 1 and not kept and cond.op == "on":
            out[wid] = data
            continue
        note = None
        if len(kept) != len(rows):
            desc = (
                f"between {cond.low} and {cond.high}" if cond.op == "between"
                else f"on or after {cond.low}" if cond.op == "after"
                else f"on or before {cond.high}" if cond.op == "before"
                else f"on {cond.low}"
            )
            note = f"Filtered {date_col.replace('_', ' ')} {desc} ({len(kept)} of {len(rows)} returned rows)."
        out[wid] = {
            **data,
            "rows": kept,
            "message": note or data.get("message") or (
                f"No returned rows match the requested date condition." if not kept else None
            ),
        }
    return out
