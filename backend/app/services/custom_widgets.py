"""Compose filtered views of approved datasets without running another Oracle query."""

from __future__ import annotations

import hashlib
import operator
import re

from app.services.reporting_store import REPORT_SOURCES

DIMENSIONS = {
    "branch": ("branch_code", "branch_name"),
    "currency": ("currency", "ccy_code"),
    "segment": ("business_segment", "customer_segment"),
    "status": ("account_status", "status"),
    "channel": ("access_channel", "channel"),
    "product": ("product", "product_category"),
    "category": ("category", "metric"),
    "rm": ("rm_name",),
    "manager": ("rm_name",),
}
DIMENSION_PATTERN = "|".join(DIMENSIONS)
FILTER = re.compile(
    rf'\b({DIMENSION_PATTERN})\s*(?:=\s*|is\s+|equals?\s+|equal\s+to\s+)'
    r'(?:"([^"]{1,60})"|([\w-][\w .-]{0,59}?)(?=\s+(?:and|or|as|with|then|also|rank|sort|excluding|except|for|before|during|on)\b|[,;.!?)\n]|$))',
    re.I,
)
EXCLUDE_FILTER = re.compile(
    rf'\b(?:(?:exclud(?:e|ing)|except)\s+({DIMENSION_PATTERN})\s*(?:=\s*|is\s+)?'
    rf'|({DIMENSION_PATTERN})\s*(?:(?:!=|<>)\s*|(?:is\s+not|not\s+equal\s+to)\s+))'
    r'(?:"([^"]{1,60})"|([\w-][\w .-]{0,59}?)(?=\s+(?:and|or|as|with|then|also|rank|sort|excluding|except|for|before|during|on)\b|[,;.!?)\n]|$))',
    re.I,
)
CONTEXT_TAIL = re.compile(
    r"(?:\s*\b(?:for|before|during)\s+(?:the|our|my|this|next|today'?s)\s+"
    r"(?:[a-z-]+\s+){0,3}(?:review|handover|meeting|notes|pack|briefing|call|close|desk|session|update|deck|report|reporting|audit|check|summary|analysis)\b"
    r"|\s*\b(?:as\s+of|on)\s+\d{4}-\d{2}-\d{2}\b)[\s,.!?;]*$",
    re.I,
)
RANK = re.compile(r"\b(top|bottom)\s+(\d{1,3})\b", re.I)
CUSTOM = re.compile(
    r"\b(?:custom|new|separate)\s+(?:(?:horizontal|stacked|bar|line|pie|donut)\s+)*(?:widget|view|table|chart)\b",
    re.I,
)
GROUP = re.compile(
    rf"\b(?:by|per)\s+({DIMENSION_PATTERN}|branches|currencies|agents?|tellers?|devices?|regions?|"
    r"districts?|age|gender|countries|months?|days?|weeks?|years?)\b", re.I,
)
EXPLICIT_GROUP = re.compile(
    r"\b(?:group(?:ed)?|split|break\s+down)\s+by\s+"
    r"(account currency|customer segment|account status|transaction channel|product type|[\w-]+)\b",
    re.I,
)
WHERE = re.compile(r"\b(?:where|filter(?:ed)?\s+(?:to|by)|with\s+filters?(?:\s+for)?)\b", re.I)
GROUP_COLUMNS = {
    **DIMENSIONS, "branches": DIMENSIONS["branch"], "currencies": DIMENSIONS["currency"],
    "month": ("month", "month_start"), "year": ("year",),
    "day": ("exec_date", "transaction_date"),
}
GROUP_COLUMNS.update({word + "s": GROUP_COLUMNS[word] for word in ("month", "day", "year")})
GROUP_COLUMNS.update({
    "account currency": DIMENSIONS["currency"], "customer segment": DIMENSIONS["segment"],
    "account status": DIMENSIONS["status"], "transaction channel": DIMENSIONS["channel"],
    "product type": DIMENSIONS["product"],
})
RANK_KEYS = {
    "AGENCY_TOP_INFLOW_BRANCHES": "credit_inflow_lcy",
    "AGENCY_BRANCH_DEPOSIT_RANK": "deposit_balance_lcy",
    "ACCOUNT_SUMMARY": "acc_current_bal_lcy",
    "LOAN_SUMMARY": "total_outstanding",
    "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY": "credit_inflow_lcy",
    "MARKETING_DORMANT_BY_BRANCH": "account_count",
    "MARKETING_RETAIL_STATUS": "account_count",
    "MARKETING_RETAIL_DEPOSIT_MIX": "balance_lcy",
    "MARKETING_RETAIL_GROWTH": "new_customers",
    "CREDIT_BRANCH_ARREARS": "total_arrears",
    "CREDIT_BRANCH_FINANCED": "loans_financed",
    "CREDIT_NPL_BY_BRANCH": "npl_pct",
    "CEO_NPL_BY_SEGMENT": "npl_pct",
    "CEO_COST_TO_INCOME": "cost_to_income_pct",
    "CEO_TOP_FEE_BRANCHES": "net_fees_and_commission_lcy",
    "CEO_BOTTOM_FEE_BRANCHES": "net_fees_and_commission_lcy",
    "CFO_BRANCH_PROFIT": "net_result_lcy",
    "RM_ALL_PERFORMANCE": "deposit_balance_lcy",
}
MEASURES = {
    "amount": (),
    "deposit inflow": ("credit_inflow_lcy", "inflow_lcy"),
    "outflow": ("outflow_lcy",),
    "transactions": ("transactions", "transaction_count"),
    "account count": ("account_count",),
    "customers": ("customers",),
    "balance": ("deposit_balance_lcy", "balance_lcy", "acc_current_bal_lcy"),
    "net profit": ("net_result_lcy",),
    "loan count": ("loans_financed", "loan_accounts"),
    "arrears": ("total_arrears", "total_arr"),
    "npl ratio": ("npl_pct",),
}
MEASURE_PATTERN = "|".join(sorted(MEASURES, key=len, reverse=True))
NUM_TOKEN = r"(?:MWK\s*)?(-?(?:\d{1,3}(?:,\d{3}){1,5}|\d{1,18})(?:\.\d{1,6})?)(?![\d.,])(?:\s*(billion\b|million\b|thousand\b|[kKmMbB]\b|%))?"
QUANTITY = re.compile(
    rf"\b({MEASURE_PATTERN})\s*(>=|<=|!=|<>|>|<|=|at least\b|no less than\b|minimum\b|min\b|"
    rf"at most\b|no more than\b|maximum\b|max\b|up to\b|more than\b|greater than\b|higher than\b|"
    rf"exceeding\b|over\b|above\b|less than\b|fewer than\b|lower than\b|under\b|below\b|"
    rf"not equal to\b|equal to\b|equals\b)\s*{NUM_TOKEN}",
    re.I,
)
BETWEEN = re.compile(
    rf"\b({MEASURE_PATTERN})\s+between\s+{NUM_TOKEN}\s+and\s+{NUM_TOKEN}",
    re.I,
)
RANK_MEASURE = re.compile(
    rf"\b(?:rank(?:ed)?(?:\s+rows?)?\s+by|sort\s+by|rows?\s+by)\s+({MEASURE_PATTERN}|value)\b", re.I
)
RANK_MODIFIER = re.compile(
    r",?\s*\brank(?:ed)?\s+rows?\s+by\s+[a-z][a-z\s]{0,30}?"
    r"(?:\s*(?:,|and)\s*(?:show|keep|take)\s+(?:the\s+)?(?:first|top|bottom)\s+\d{1,3})?"
    r"(?=\s+(?:for|in|before|after|during|on|as\s+of|where|with)\b|[,;.!?]|$)",
    re.I,
)
TOOL_SCHEMA_COLUMNS: dict[str, set[str]] = {
    "AGENCY_TOP_INFLOW_BRANCHES": {"branch_code", "branch_name"},
    "AGENCY_BRANCH_DEPOSIT_RANK": {"branch_code", "branch_name"},
    "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY": {"branch_code", "branch_name", "currency"},
    "MARKETING_DORMANT_BY_BRANCH": {"branch_code", "branch_name"},
    "MARKETING_RETAIL_DEPOSIT_TREND": {"exec_date", "month"},
    "MARKETING_RETAIL_GROWTH": {"month_start"},
    "MARKETING_RETAIL_STATUS": {"account_status"},
    "MARKETING_RETAIL_DEPOSIT_MIX": {"product"},
    "DEPOSIT_HISTORY": {"year", "month"},
    "RM_DEPOSIT_HISTORY": {"exec_date", "month"},
    "RM_HNI_LOAN_HISTORY": {"exec_date", "month", "currency"},
    "CREDIT_NPL_BY_BRANCH": {"branch_code", "branch_name", "currency"},
    "CREDIT_BRANCH_ARREARS": {"branch_code", "branch_name", "currency"},
    "CREDIT_BRANCH_FINANCED": {"branch_code", "branch_name", "currency"},
    "CEO_NPL_BY_SEGMENT": {"business_segment", "currency"},
    "CEO_LARGE_LOAN_EXPOSURES": {"currency"},
    "CEO_COST_TO_INCOME": {"branch_code", "branch_name"},
    "CEO_TOP_FEE_BRANCHES": {"branch_code", "branch_name"},
    "CEO_BOTTOM_FEE_BRANCHES": {"branch_code", "branch_name"},
    "CFO_BRANCH_PROFIT": {"branch_code", "branch_name"},
    "RM_ACCOUNT_STATUS": {"account_status"},
    "RM_ALL_PERFORMANCE": {"rm_name"},
    "RM_BEST_BY_BRANCH": {"branch_code", "branch_name", "rm_name"},
    "RM_LOAN_REPAYMENT": {"month_start"},
    "CUSTOMER_LOAN_REPAYMENT": {"month_start", "currency"},
    "CUSTOMER_CREDIT_HISTORY": {"exec_date", "currency"},
    "HOB_NET_INTEREST": {"business_segment"},
    "HOB_ACTIVE_LOAN_REPAYMENTS": {"month_start", "currency"},
}
PRESET_RANK_PHRASE = re.compile(
    r"\b(?:top|bottom)\s+5\b(?!\s+(?:deposit|inflow|outflow|loan|account|balance|arrear|npl|transaction|row|rows)\b)",
    re.I,
)
COMPARE = {
    ">": operator.gt, "over": operator.gt, "above": operator.gt,
    "more than": operator.gt, "greater than": operator.gt, "higher than": operator.gt, "exceeding": operator.gt,
    "<": operator.lt, "under": operator.lt, "below": operator.lt,
    "less than": operator.lt, "fewer than": operator.lt, "lower than": operator.lt,
    ">=": operator.ge, "at least": operator.ge, "no less than": operator.ge, "minimum": operator.ge, "min": operator.ge,
    "<=": operator.le, "at most": operator.le, "no more than": operator.le, "maximum": operator.le, "max": operator.le, "up to": operator.le,
    "=": operator.eq, "equal to": operator.eq, "equals": operator.eq,
    "!=": operator.ne, "<>": operator.ne, "not equal to": operator.ne,
}


def _numeric_key(name: str, source: dict, columns: set[str]) -> str | None:
    default = RANK_KEYS.get(source.get("tool"))
    choices = (default,) if name == "amount" else MEASURES[name]
    return next((key for key in choices if key in columns), None)


def _scale_num(value_str: str, unit_str: str | None) -> float:
    multiplier = {
        "k": 1000, "thousand": 1000,
        "m": 1_000_000, "million": 1_000_000,
        "b": 1_000_000_000, "billion": 1_000_000_000,
    }
    return float(value_str.replace(",", "")) * multiplier.get((unit_str or "").lower(), 1)


def _threshold(match: re.Match[str]) -> float:
    return _scale_num(match[3], match[4])


def needs_full_ranking(prompt: str) -> bool:
    rank = RANK.search(prompt)
    return bool(FILTER.search(prompt) or EXCLUDE_FILTER.search(prompt) or QUANTITY.search(prompt) or BETWEEN.search(prompt)
                or CUSTOM.search(prompt) or RANK_MEASURE.search(prompt) or
                (rank and (rank[1].lower() != "top" or int(rank[2]) != 10)))


def requests_custom_view(prompt: str) -> bool:
    return bool(WHERE.search(prompt) or FILTER.search(prompt) or EXCLUDE_FILTER.search(prompt) or BETWEEN.search(prompt)
                or GROUP.search(prompt) or EXPLICIT_GROUP.search(prompt)
                or CUSTOM.search(prompt) or needs_full_ranking(prompt))


def metric_request(prompt: str) -> str:
    """Remove view modifiers before selecting the source report."""
    requested = WHERE.split(prompt, maxsplit=1)[0]
    requested = RANK_MODIFIER.sub("", requested)
    return RANK_MEASURE.sub("", requested).strip(" ,;")


def _effective_rank_match(prompt: str, filter_prompt: bool, explicit: re.Match[str] | None, rank_measure: re.Match[str] | None) -> re.Match[str] | None:
    """Ignore bare preset widget names like 'top 5' / 'bottom 5' unless paired with custom modifiers."""
    for match in RANK.finditer(prompt):
        if filter_prompt or explicit or rank_measure or int(match[2]) != 5:
            return match
        span = prompt[match.start():match.end() + 20]
        if not PRESET_RANK_PHRASE.match(span):
            return match
    return None


def customize_datasets(prompt: str, datasets: dict) -> tuple[list[dict], list[str]]:
    filters = [(match[1].lower(), (match[2] or match[3]).strip()) for match in FILTER.finditer(prompt)]
    excludes = [
        ((match[1] or match[2]).lower(), (match[3] or match[4]).strip())
        for match in EXCLUDE_FILTER.finditer(prompt)
    ]
    between_filters = list(BETWEEN.finditer(prompt))
    # Strip "between X and Y" before scanning single-threshold QUANTITY so bounds never double-match.
    prompt_no_between = BETWEEN.sub("", prompt)
    numeric_filters = list(QUANTITY.finditer(prompt_no_between))
    filter_prompt = bool(WHERE.search(prompt) or filters or excludes or between_filters or numeric_filters)
    rank_measure = RANK_MEASURE.search(prompt)
    explicit = CUSTOM.search(prompt)
    rank = _effective_rank_match(prompt, filter_prompt, explicit, rank_measure)
    groups = [match[1].lower() for match in GROUP.finditer(prompt)]
    groups = list(dict.fromkeys([*groups, *(match[1].lower() for match in EXPLICIT_GROUP.finditer(prompt))]))
    if re.search(r"\b(?:top|bottom)\s+\d+\s+agents?\b", prompt, re.I):
        groups.append("agent")
    if not (filter_prompt or rank or explicit or groups or rank_measure):
        return [], []
    if groups and not (filter_prompt or rank or explicit or rank_measure):
        # A native breakdown can appear alongside an unrelated report in one turn.
        columns = {key for data in datasets.values() for row in data.get("rows", []) for key in row}
        for data in datasets.values():
            columns.update(TOOL_SCHEMA_COLUMNS.get(data.get("tool", ""), set()))
        missing = [group for group in groups if not columns.intersection(GROUP_COLUMNS.get(group, ()))]
        return [], [f"The selected reports have no available {' or '.join(missing)} breakdown."] if missing else []
    if filter_prompt:
        # Reject unsupported conditions as a group so a partially applied filter never looks complete.
        predicate_text = WHERE.split(prompt, maxsplit=1)[-1]
        remainder = QUANTITY.sub("", BETWEEN.sub("", EXCLUDE_FILTER.sub("", FILTER.sub("", predicate_text))))
        if not (filters or excludes or between_filters or numeric_filters) or re.search(r'\bor\b', remainder, re.I):
            return [], ['Use filters like where currency is MWK and branch is "Head Office".']
        if re.search(r"\b(?:equals?|is|contains|above|below|greater|less|more than|fewer than|without|except|exclude|excluding|between)\b|[=<>]", remainder, re.I):
            return [], ["At least one filter is outside the approved view."]
        if WHERE.search(prompt):
            unmatched = re.split(r"\b(?:as\s+(?:a|an|the)|with\s+(?:a|the)|then\s+(?:rank|sort|color|style))\b",
                                 remainder, maxsplit=1, flags=re.I)[0]
            while True:
                trimmed = CONTEXT_TAIL.sub("", unmatched)
                if trimmed == unmatched:
                    break
                unmatched = trimmed
            unmatched = re.sub(r"\band\b|[\s,.!?;]+", "", unmatched, flags=re.I)
            if unmatched:
                return [], ["At least one filter is outside the approved view."]

    widgets, notes = [], []
    has_explicit_group = bool(EXPLICIT_GROUP.search(prompt))
    all_dataset_columns = {
        key
        for data in datasets.values()
        for key in (
            {col for row in data.get("rows", []) for col in row}
            | TOOL_SCHEMA_COLUMNS.get(data.get("tool", ""), set())
        )
    }
    for wid, source in datasets.items():
        rows = source.get("rows", [])
        if source.get("source") not in (REPORT_SOURCES | {"partial"}):
            continue
        columns = {key for row in rows for key in row}
        known_columns = columns or TOOL_SCHEMA_COLUMNS.get(source.get("tool", ""), set())
        # Ignore implicit "by <dim>" carried inside a sibling report's name (e.g. "loans by branch and largest borrowers").
        unsupported_groups = [
            group for group in groups
            if not known_columns.intersection(GROUP_COLUMNS.get(group, ()))
            and (has_explicit_group or len(datasets) == 1 or not all_dataset_columns.intersection(GROUP_COLUMNS.get(group, ())))
        ]
        if unsupported_groups:
            notes.append(f"{source['title']} has no available {' or '.join(unsupported_groups)} breakdown.")
            continue
        if not filter_prompt and not explicit and not rank_measure and (
            not rank or rank[1].lower() == "top" and source.get("row_limit") == int(rank[2])
        ):
            continue
        if not rows and not filter_prompt and not explicit:
            continue
        missing = [name for name, _ in [*filters, *excludes] if not known_columns.intersection(DIMENSIONS[name])]
        if missing:
            notes.append(f"{source['title']} has no available {', '.join(dict.fromkeys(missing))} field in this result.")
            continue
        selected = [
            row for row in rows
            if all(
                any(str(row.get(key, "")).strip().casefold() == value.casefold() for key in DIMENSIONS[name])
                for name, value in filters
            )
            and all(
                all(str(row.get(key, "")).strip().casefold() != value.casefold() for key in DIMENSIONS[name])
                for name, value in excludes
            )
        ]
        labels = [
            *(f"{name} = {value}" for name, value in filters),
            *(f"{name} != {value}" for name, value in excludes),
        ]
        between_keys = [_numeric_key(match[1].lower(), source, columns) for match in between_filters]
        numeric_keys = [_numeric_key(match[1].lower(), source, columns) for match in numeric_filters]
        if None in between_keys or None in numeric_keys:
            notes.append(f"{source['title']} has no measure for at least one threshold filter.")
            continue
        for match, key in zip(between_filters, between_keys, strict=True):
            low = _scale_num(match[2], match[3])
            high = _scale_num(match[4], match[5])
            if low > high:
                low, high = high, low
            selected = [row for row in selected if type(row.get(key)) in (float, int) and low <= row[key] <= high]
            labels.append(
                f"{match[1]} {low:,.2f}".removesuffix(".00") + "–" + f"{high:,.2f}".removesuffix(".00")
            )
        for match, key in zip(numeric_filters, numeric_keys, strict=True):
            compare = COMPARE[match[2].lower()]
            threshold = _threshold(match)
            selected = [row for row in selected if type(row.get(key)) in (float, int) and compare(row[key], threshold)]
            labels.append(f"{match[1]} {match[2]} {threshold:,.2f}".removesuffix(".00"))
        bounded = bool(source.get("row_limit") and len(rows) >= source["row_limit"])
        primary_measure = None
        if rank or rank_measure:
            direction, count = (rank[1].lower(), int(rank[2])) if rank else ("top", 50)
            measure_name = rank_measure[1].lower() if rank_measure else "amount"
            if measure_name == "value":
                measure_name = "amount"
            key = _numeric_key(measure_name, source, columns)
            if key not in columns:
                notes.append(f"I need a ranked measure for {source['title']} before I can select the {direction} rows.")
                continue
            else:
                if (not key.endswith(("_pct", "_lcy")) and key not in {"account_count", "loan_accounts", "transactions", "loans_financed", "new_customers"}
                        and len({row.get("currency") for row in selected if row.get("currency")}) > 1):
                    notes.append(f"Filter {source['title']} to one currency before ranking that amount.")
                    continue
                selected = sorted(
                    (row for row in selected if type(row.get(key)) in (int, float)),
                    key=lambda row: row[key], reverse=direction == "top",
                )[:min(50, max(1, count))]
                labels.append(f"{direction.title()} {min(50, max(1, count))}")
                primary_measure = key
        digest = hashlib.sha256(f"{wid}:{prompt.casefold()}".encode()).hexdigest()[:16]
        description = "Based on " + source["title"] + "."
        if bounded:
            description += f" Covers the first {len(rows)} rows returned by the source report."
        widgets.append({
            **source,
            "id": f"custom-{digest}",
            "base_metric_id": wid,
            "metric_id": wid,
            "title": f"{source['title']} · " + (", ".join(labels) if labels else "Custom view"),
            "description": description,
            "rows": selected,
            "message": None if selected else "No returned rows match this view for the selected date.",
            "row_limit": len(rows) or None,
            "view": "horizontal-bar" if primary_measure and selected else None,
            "primary_measure": primary_measure,
            "is_custom": True,
        })
    return widgets, list(dict.fromkeys(notes))
