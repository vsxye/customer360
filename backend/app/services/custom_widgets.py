"""Compose filtered views of approved datasets without running another Oracle query."""

from __future__ import annotations

import hashlib
import operator
import re
from decimal import Decimal
from math import isfinite

from app.services.reporting_store import REPORT_SOURCES
from app.services.ui_action_parser import parse_ui_actions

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
    rf'\b({DIMENSION_PATTERN})\s*(?:=\s*|is\s+(?!(?:over|above|more than|below|under|less than)\s+\d+\s+days?\b)|equals?\s+|equal\s+to\s+)'
    r'(?:"([^"]{1,60})"|([\w-][\w .-]{0,59}?)(?=\s+(?:and|or|as|with|then|also|rank|sort|order|group|grouped|split|break|excluding|except|for|before|during|on)\b|[,;.!?)\n]|$))',
    re.I,
)
EXCLUDE_FILTER = re.compile(
    rf'\b(?:(?:exclud(?:e|ing)|except)\s+({DIMENSION_PATTERN})\s*(?:=\s*|is\s+)?'
    rf'|({DIMENSION_PATTERN})\s*(?:(?:!=|<>)\s*|(?:is\s+not|not\s+equal\s+to)\s+))'
    r'(?:"([^"]{1,60})"|([\w-][\w .-]{0,59}?)(?=\s+(?:and|or|as|with|then|also|rank|sort|order|group|grouped|split|break|excluding|except|for|before|during|on)\b|[,;.!?)\n]|$))',
    re.I,
)
CONTEXT_TAIL = re.compile(
    r"(?:\s*\b(?:for|before|during)\s+(?:the|our|my|this|next|today'?s)\s+"
    r"(?:[a-z-]+\s+){0,3}(?:review|handover|meeting|notes|pack|briefing|call|close|desk|session|update|deck|report|reporting|audit|check|summary|analysis)\b"
    r"|\s*\b(?:as\s+of|on)\s+\d{4}-\d{2}-\d{2}\b)[\s,.!?;]*$",
    re.I,
)
RANK = re.compile(r"\b(top|bottom)\s+(\d+)\b", re.I)
CUSTOM = re.compile(
    r"\b(?:custom|new|separate)\s+(?:(?:horizontal|stacked|bar|line|pie|donut)\s+)*(?:widget|view|table|chart)\b",
    re.I,
)
GROUP = re.compile(
    rf"\b(?:by|per)\s+({DIMENSION_PATTERN}|branches|currencies|agents?|tellers?|devices?|regions?|"
    r"districts?|age|gender|countries|months?|days?|weeks?|years?)\b", re.I,
)
_CURRENCY_FIELD = (
    r"(?:currenc(?:y|ies) of (?:the |each )?(?:(?:receiving |credited )?account|loan)|"
    r"(?:(?:loan|account|credited account|receiving account) )?(?:currency|ccy|currencies))"
)
_PRIMARY_FIELD = r"(?:(?:originating |transaction )?branch(?:es)?|(?:customer |business )?segments?|months?)"
EXPLICIT_GROUP = re.compile(
    r"\b(?:group(?:ed)?|split|(?:break|broken)\s+down)\s+by\s+(?:the\s+)?"
    rf"({_PRIMARY_FIELD} and (?:the )?{_CURRENCY_FIELD}|{_CURRENCY_FIELD}|{_PRIMARY_FIELD}|"
    r"account status|transaction channel|product type|[\w-]+)\b",
    re.I,
)
WHERE = re.compile(r"\b(?:where(?!['’]s\b|\s+(?:can|is|are|do|does|did|have|has|were|was)\b|\s+(?:our |the )?[^;=<>]{1,75}\b(?:comes?|came|coming) from\b)|filter(?:ed)?\s+(?:to|by)|with\s+filters?(?:\s+for)?)\b", re.I)
GROUP_COLUMNS = {
    **DIMENSIONS, "branches": DIMENSIONS["branch"], "currencies": DIMENSIONS["currency"],
    "month": ("month", "month_start", "cal_month"), "year": ("year", "cal_year"),
    "day": ("exec_date", "transaction_date"),
}
GROUP_COLUMNS.update({word + "s": GROUP_COLUMNS[word] for word in ("month", "day", "year")})
GROUP_COLUMNS.update({
    "loan currency": DIMENSIONS["currency"],
    "account currency": DIMENSIONS["currency"], "customer segment": DIMENSIONS["segment"],
    "account status": DIMENSIONS["status"], "transaction channel": DIMENSIONS["channel"],
    "product type": ("product_category",),
})
RANK_KEYS = {
    "AGENCY_TOP_INFLOW_BRANCHES": "credit_inflow_lcy",
    "AGENCY_BRANCH_DEPOSIT_RANK": "deposit_balance_lcy",
    "ACCOUNT_SUMMARY": "acc_current_bal_lcy",
    "LOAN_SUMMARY": "total_outstanding",
    "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY": "credit_inflow_lcy",
    "MARKETING_DORMANT_ACCOUNTS": "balance_lcy",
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
    "outstanding": ("total_outstanding", "outstanding_amount", "principal_outstanding"),
    "local balance": ("deposit_balance_lcy", "balance_lcy", "acc_current_bal_lcy"),
    "balance": ("deposit_balance_lcy", "balance_lcy", "acc_current_bal_lcy"),
    "net profit": ("net_result_lcy",),
    "loan count": ("loans_financed", "loan_accounts"),
    "arrears": ("total_arrears", "total_arr"),
    "npl ratio": ("npl_pct",),
}
MEASURE_PATTERN = "|".join(sorted(MEASURES, key=len, reverse=True))
SORT_REQUEST = re.compile(r"\b(?:sort(?:ed)?|order(?:ed)?)\s+by\b", re.I)
RANK_REQUEST = re.compile(r"\brank(?:ed)?(?:\s+rows?)?\s+by\b", re.I)
SORT = re.compile(
    rf"{SORT_REQUEST.pattern}\s+({MEASURE_PATTERN}|value|{DIMENSION_PATTERN})\b"
    r"(?:\s+(asc(?:ending)?|desc(?:ending)?))?"
    r"(?=\s*(?:$|[,;.!?]|\b(?:and|where|group|as|for|then|with|on|in)\b))",
    re.I,
)
RAW_PREDICATE = re.compile(r"[=<>]")
_SCALE = r"(?:billion|million|thousand|lakhs?|lacs?|crores?|[kmb])"
_WORD_COMPARE = (
    r"at least|no less than|minimum|min|at most|no more than|maximum|max|up to|"
    r"more than|greater than|higher than|exceeding|over|above|less than|fewer than|"
    r"lower than|under|below|not equal to|equal to|equals"
)
# A complete number can have either western or Indian digit grouping. Do not
# accept a leading fragment of an unknown unit, malformed grouping or exponent.
NUM_TOKEN = (
    r"(?:MWK\s*)?(-?(?:\d{1,3}(?:,\d{3}){1,5}|\d{1,2}(?:,\d{2}){1,6},\d{3}|\d{1,18})(?:\.\d{1,6})?)"
    rf"(?:\s*({_SCALE}\b|%))?"
    r"(?=\s*(?:[.,;!?)]?$|(?:[,;]\s*)?\b(?:and|or|then|where|sort|rank|order|group|"
    r"split|as|for|with|during|before|on|by|please|pls|plz)\b))"
)
QUANTITY = re.compile(
    rf"\b({MEASURE_PATTERN})\s*(>=|<=|!=|<>|>|<|=|(?:{_WORD_COMPARE})\b)\s*{NUM_TOKEN}", re.I
)
BETWEEN = re.compile(
    rf"\b({MEASURE_PATTERN})\s+between\s+{NUM_TOKEN}\s+and\s+{NUM_TOKEN}",
    re.I,
)
# Detect unsuccessful parsing even without "where" or a symbolic comparison.
# A phrase like "balance over time" is a trend request, not a threshold.
_THRESHOLD_REQUEST = re.compile(
    rf"\b(?:{MEASURE_PATTERN})\s+(?:{_WORD_COMPARE}|between)\b\s*"
    r"(?!\d{4}-\d{2}-\d{2}\b)(?=[+−.₹£€$0-9,-]|[a-z]{1,10}[. ]*\d|(?:inr|usd|mwk|rs|rupees?)\b)"
    rf"|\b(?:{_WORD_COMPARE}|between)\b\s*(?:[₹£€$]|(?:inr|usd|mwk|rs|rupees?)\b|\d+,\d+|"
    r"(?:[a-z]+\s+){1,3}(?:lakhs?|lacs?|crores?|thousand|million|billion)\b|"
    rf"[-\d,.]+\s*(?:{_SCALE}\b|[₹£€$]|(?:inr|usd|mwk|rs|rupees?)\b))", re.I
)
_THRESHOLD_ERROR = (
    "Use a complete numeric threshold, such as balance above 10 lakh. "
    "Specify a scale for each bound. Currency conversion is unavailable."
)


def follows_threshold(prefix: str) -> bool:
    """Keep a trailing unit attached to a comparison, never to account scope."""
    return bool(RAW_PREDICATE.search(prefix) or _THRESHOLD_REQUEST.search(prefix))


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
    "INFLOW_OUTFLOW": {"cal_month", "cal_year"},
    "CUSTOMER_REVENUE": {"month_start"},
    "TRANSACTION_CHANNELS": {"cal_month", "cal_year", "currency", "access_channel"},
    "ACCOUNT_SUMMARY": {"currency", "product", "product_category", "account_status", "acc_current_bal_lcy"},
    "LOAN_SUMMARY": {"currency", "product", "product_category", "account_status", "total_outstanding"},
    "AGENCY_TOP_INFLOW_BRANCHES": {"branch_code", "branch_name"},
    "AGENCY_BRANCH_DEPOSIT_RANK": {"branch_code", "branch_name"},
    "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY": {"branch_code", "branch_name", "currency"},
    "MARKETING_DORMANT_ACCOUNTS": {"branch_code", "branch_name", "currency", "account_status"},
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
    default = source.get("primary_measure") or RANK_KEYS.get(source.get("tool"))
    choices = (default,) if name == "amount" else MEASURES[name]
    return next((key for key in choices if key in columns), None)


def _scale_num(value_str: str, unit_str: str | None) -> float:
    multiplier = {
        "k": 1000, "thousand": 1000,
        "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000,
        "crore": 10_000_000, "crores": 10_000_000,
        "m": 1_000_000, "million": 1_000_000,
        "b": 1_000_000_000, "billion": 1_000_000_000,
    }
    # Apply the decimal scale before converting, so 0.29 lakh equals 29,000 exactly.
    value = Decimal(value_str.replace(",", "")) * multiplier.get((unit_str or "").lower(), 1)
    return int(value) if value == value.to_integral_value() else float(value)


def _threshold(match: re.Match[str]) -> float:
    return _scale_num(match[3], match[4])


# Normalize only explicit operators and field references. Free text, exact IDs,
# quoted values, dates, thresholds and directions are preserved. The original
# prompt remains authoritative for lookup, authorization and time scope.
_VIEW_OPERATORS = {
    "whr": "where", "wher": "where", "flt by": "filter by", "filterby": "filter by",
    "groupby": "group by", "grpby": "group by", "grp by": "group by", "grup by": "group by",
    "sortby": "sort by", "srt by": "sort by", "srtby": "sort by", "orderby": "order by",
    "rankby": "rank by", "splitby": "split by",
}
_VIEW_FIELDS = {
    "ccy": "currency", "ccys": "currencies", "acct ccy": "account currency",
    "acc ccy": "account currency", "account ccy": "account currency",
    "brnch": "branch", "br": "branch", "brnchs": "branches", "seg": "segment",
    "segs": "segments", "bal": "balance", "lcy bal": "local balance",
    "txn": "transactions", "txns": "transactions", "amt": "amount",
    "ln cnt": "loan count", "acct cnt": "account count", "custs": "customers",
    "outstd": "outstanding", "dep inflow": "deposit inflow",
    "acct status": "account status", "cust seg": "customer segment",
}
_ALIAS_OP = re.compile(r"\b(" + "|".join(_VIEW_OPERATORS) + r")\b(?=\s+[a-z])", re.I)
_ALIAS_FIELD = "|".join(sorted(_VIEW_FIELDS, key=len, reverse=True))
_ALIAS_NAME = re.compile(
    r"\b(?P<operator>(?:where|filter by|group(?:ed)? by|split by|order by|sort by|rank by|exclude|excluding|except)\s+)"
    rf"(?P<field>{_ALIAS_FIELD})\b", re.I,
)
_ALIAS_TEST = re.compile(
    rf"\b({_ALIAS_FIELD})\b(?=\s*(?:[<>=!]|(?:is|equal|equals|over|above|below|under|between|at least|at most|more than|less than)\b))",
    re.I,
)
_LITERAL = re.compile(r'("[^"]*(?:"|$))')


def view_syntax(prompt: str) -> str:
    if not re.search(r"\b(?:whr|wher|(?:flt|grp|grup|srt) by|\w+by|ccys?|bal|acct|brnch|br|brnchs|segs?|txns?|amt|ln|custs|outstd|dep|cust)\b", prompt, re.I):
        return prompt

    def rewrite(segment: str) -> str:
        # A bare literal immediately following '=' must retain its exact value.
        def operator_name(match: re.Match) -> str:
            if re.search(r"(?:[=<>]|\b(?:is|equals?|equal to))\s*$", segment[:match.start()], re.I):
                return match[0]
            return _VIEW_OPERATORS[match[0].lower()]

        segment = _ALIAS_OP.sub(operator_name, segment)
        segment = _ALIAS_NAME.sub(
            lambda m: m["operator"] + _VIEW_FIELDS[m["field"].lower()], segment
        )
        return _ALIAS_TEST.sub(lambda m: _VIEW_FIELDS[m[0].lower()], segment)

    return "".join(part if pos % 2 else rewrite(part) for pos, part in enumerate(_LITERAL.split(prompt)))


def needs_full_ranking(prompt: str) -> bool:
    prompt = view_syntax(prompt)
    rank = RANK.search(prompt)
    return bool(FILTER.search(prompt) or EXCLUDE_FILTER.search(prompt) or QUANTITY.search(prompt) or BETWEEN.search(prompt)
                or CUSTOM.search(prompt) or SORT_REQUEST.search(prompt) or EXPLICIT_GROUP.search(prompt)
                or RANK_MEASURE.search(prompt) or RAW_PREDICATE.search(prompt) or RANK_REQUEST.search(prompt) or
                (rank and (rank[1].lower() != "top" or int(rank[2]) != 10)))


def requests_custom_view(prompt: str) -> bool:
    prompt = view_syntax(prompt)
    return bool(_THRESHOLD_REQUEST.search(prompt) or WHERE.search(prompt) or FILTER.search(prompt) or EXCLUDE_FILTER.search(prompt) or BETWEEN.search(prompt)
                or GROUP.search(prompt) or EXPLICIT_GROUP.search(prompt)
                or CUSTOM.search(prompt) or needs_full_ranking(prompt))


def _group_fields(match: re.Match | None) -> tuple[str, ...]:
    if not match:
        return ()
    fields = []
    for field in match[1].lower().split(" and "):
        field = field.removeprefix("the ")
        if re.fullmatch(_CURRENCY_FIELD, field):
            field = ("loan " if "loan" in field else "account " if "account" in field else "") + "currency"
        elif re.fullmatch(_PRIMARY_FIELD, field):
            field = "branch" if "branch" in field else "segment" if "segment" in field else "month"
        fields.append(field)
    return tuple(fields)


def _mask_literals(prompt: str) -> str:
    # Preserve offsets so we can remove the matched modifier from the original
    # without deleting text such as branch = "Split by Currency".
    return _LITERAL.sub(lambda m: "\0" * len(m[0]), prompt)


def metric_request(prompt: str) -> str:
    """Remove view modifiers before selecting the source report."""
    prompt = view_syntax(prompt)
    requested = WHERE.split(prompt, maxsplit=1)[0]
    group = EXPLICIT_GROUP.search(_mask_literals(prompt))
    if group and group.end() <= len(requested):
        requested = requested[:group.start()] + requested[group.end():]
    requested = RANK_MODIFIER.sub("", SORT.sub("", requested))
    if {"currency", "account currency"}.intersection(_group_fields(group)):
        # The branch aggregate lacks account currency. Choose the approved
        # detailed inflow report before applying this requested grouping.
        requested = re.sub(r"\b(?:dep|deps|deposits?) inflows?\b(?!\s+by account currency)",
                           "deposit inflows by account currency", requested, flags=re.I)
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


# These queries return one observation per account or disjoint pre-aggregated
# groups at the same date. Trends, ratios, ranks and customer profiles are
# deliberately absent: summing their numeric columns would be misleading.
# Each entry names the count field, whether to count rows, and an additive value.
ADDITIVE_REPORTS = {
    "ACCOUNT_SUMMARY": ("account_count", True, "acc_current_bal_lcy"),
    "LOAN_SUMMARY": ("loan_accounts", True, "total_outstanding"),
    "MARKETING_DORMANT_ACCOUNTS": ("account_count", True, "balance_lcy"),
    "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY": ("transactions", False, "credit_inflow_lcy"),
    "AGENCY_TOP_INFLOW_BRANCHES": ("transactions", False, "credit_inflow_lcy"),
    "CREDIT_BRANCH_FINANCED": ("loans_financed", False, "financed_amount"),
}
COUNT_KEYS = {"account_count", "loan_accounts", "transactions", "transaction_count",
              "loans_financed", "new_customers", "customers"}


def _number(value):
    return type(value) in (float, int) and isfinite(value)


def _sum_field(rows, field):
    if not all(_number(row.get(field)) for row in rows):
        raise ValueError("A required value is missing. A reliable group total is unavailable.")
    total = sum(Decimal(str(row[field])) for row in rows)
    if not isfinite(float(total)):
        raise ValueError("The group total exceeds the supported numeric range.")
    return int(total) if field in COUNT_KEYS else float(total)


def _group_rows(source, selected, dimension, columns):
    spec = ADDITIVE_REPORTS.get(source.get("tool"))
    if not spec:
        raise ValueError("This report has no approved additive grouping. Choose its original breakdown.")
    at_limit = source.get("row_limit") and len(source["rows"]) >= source["row_limit"]
    if source.get("source") not in REPORT_SOURCES or source.get("possibly_truncated") or at_limit:
        raise ValueError("Grouping needs a complete report. Narrow the source selection first.")
    key = next((key for key in GROUP_COLUMNS[dimension] if key in columns), None)
    if not key or any(row.get(key) in (None, "") for row in selected):
        raise ValueError(f"The requested {dimension} field is incomplete.")
    groups = {}
    for row in selected:
        groups.setdefault(row[key], []).append(row)
    count, count_rows, measure = spec
    if source["tool"] == "ACCOUNT_SUMMARY" and measure not in columns and "balance_lcy" in columns:
        measure = "balance_lcy"
    output = []
    for identity, rows in groups.items():
        group = {key: identity, count: len(rows) if count_rows else _sum_field(rows, count)}
        if not measure.endswith("_lcy"):
            currencies = {r.get("currency") or r.get("ccy_code") for r in rows}
            if len(currencies) != 1 or not all(currencies):
                raise ValueError("Group by currency or filter to one currency before adding those amounts.")
            group["currency"] = currencies.pop()
        group[measure] = _sum_field(rows, measure)
        if key in ("currency", "ccy_code"):
            for field in ("acc_current_bal_acy", "balance_acy"):
                if field in columns:
                    group[field] = _sum_field(rows, field)
        output.append(group)
    return output, measure, key


def _units_compatible(key, rows, condition=""):
    percentage = key.endswith(("_pct", "_percent"))
    local = key.endswith("_lcy")
    if percentage and re.search(rf"\d\s*{_SCALE}\b", condition, re.I):
        return False
    if "%" in condition and not percentage:
        return False
    mwk = bool(re.search(r"\bMWK", condition, re.I))
    if key in COUNT_KEYS or percentage:
        return not mwk
    if local:
        return True
    units = {row.get("currency") or row.get("ccy_code") for row in rows}
    return not rows or (len(units) == 1 and all(units) and (not mwk or units == {"MWK"}))


def _display_tail(leftover: str) -> bool:
    """Allow a recognized visual suffix only after validating every predicate."""
    command = re.sub(
        r"^(?:[\s,;]+|(?:and|then|with|using|a|an)\b)+", "", leftover, flags=re.I
    )
    if not command or re.search(
        r"[<>=!]|\b(?:sort|rank|order|filter|where|include|exclude|only|except|without|over|under|equal|top|bottom)\b",
        command, re.I,
    ):
        return False
    actions, data, pure = parse_ui_actions(command)
    return bool(actions and pure and not data and all(
        action["type"] in {"set_gradient", "set_widget_color", "set_chart_type", "set_chart_option"}
        for action in actions
    ))


def custom_view_type(prompt: str) -> str:
    """Custom numerical reports are tabular unless a visualization is requested."""
    text = re.sub(r"[-_\s]+", " ", re.sub(r'"[^"]*"', " ", prompt).casefold())
    text = re.sub(r"\b(?:chrt|chrat)\b", "chart", text)
    for expression, kind in (
        (r"table|tabular|grid|spreadsheet|no chart|without (?:a )?(?:chart|graph)", "table"),
        (r"(?:horizontal|horizonal|horzontal) bars?", "horizontal-bar"),
        (r"stacked bars?", "stacked-bar"),
        (r"combo|combination|bar and line", "combo"),
        (r"(?:line|trend) (?:chart|plot|graph)", "line"),
        (r"pie|donut|doughnut", "donut"),
        (r"charts?|graphs?|plots?|as (?:a )?bars?|graphical(?:ly)?|visuali[sz](?:e|ation)", "bar"),
    ):
        if re.search(rf"\b(?:{expression})\b", text):
            return kind
    return "table"


# These reports already separate observations at the requested grain. Returning
# their original rows keeps currencies, denominators and snapshot dates intact.
_BRANCH_LOANS = {"CREDIT_BRANCH_FINANCED", "CREDIT_NPL_BY_BRANCH", "CREDIT_BRANCH_ARREARS"}
_MONTHLY_LOANS = {"CUSTOMER_LOAN_REPAYMENT", "RM_HNI_LOAN_HISTORY", "HOB_ACTIVE_LOAN_REPAYMENTS"}
_MONTHLY_CLOSE = {"RM_HNI_LOAN_HISTORY", "RM_DEPOSIT_HISTORY", "MARKETING_RETAIL_DEPOSIT_TREND"}
_MONTHLY = _MONTHLY_CLOSE | _MONTHLY_LOANS | {
    "INFLOW_OUTFLOW", "MARKETING_RETAIL_GROWTH", "RM_LOAN_REPAYMENT", "CUSTOMER_REVENUE",
}


def _native_breakdown(tool: str, fields: tuple[str, ...], context: str) -> bool:
    if re.search(r"\bby (?:the )?originating branch", context, re.I) and tool != "CREDIT_BRANCH_FINANCED":
        return False
    if re.search(r"\bby (?:the )?transaction branch", context, re.I) and tool != "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY":
        return False
    if fields == ("month",):
        return tool in _MONTHLY
    if fields == ("segment",):
        return tool == "CEO_NPL_BY_SEGMENT"
    if fields in {("status",), ("account status",)}:
        return tool in {"RM_ACCOUNT_STATUS", "MARKETING_RETAIL_STATUS"}
    if fields == ("branch",):
        return tool in {"CREDIT_NPL_BY_BRANCH", "CFO_BRANCH_PROFIT"}
    if fields[-1] not in {"currency", "account currency", "loan currency"}:
        return False
    if tool == "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY":
        key = "branch"
        if fields[-1] == "loan currency":
            return False
        if fields == ("account currency",) and re.search(
            r"\b(?:split|broken down|break down) by (?:the )?(?:currency of (?:the |each )?)?"
            r"(?:receiving|credited) account\b", context, re.I,
        ):
            return True
    elif fields[-1] == "account currency":
        return False
    elif tool in _BRANCH_LOANS:
        key = "branch"
    elif tool == "CEO_NPL_BY_SEGMENT":
        key = "segment"
    elif tool in _MONTHLY_LOANS:
        key = "month"
        if fields == ("loan currency",):
            return True
    else:
        return False
    if len(fields) == 2:
        return fields[0] == key
    # "For each branch, split by currency" preserves both keys. "Group by
    # currency" alone still needs the normal additive and completeness checks.
    qualifier = {
        "branch": r"\b(?:(?:each|every|by|per) (?:transaction |originating )?branch(?:es)?|branch[ -]?(?:wise|level))\b",
        "segment": r"\b(?:(?:each|every|by|per) (?:business |customer )?segments?|segment[ -]?(?:wise|level))\b",
        "month": r"\b(?:(?:each|every|by|per) months?|monthly)\b",
    }[key]
    return bool(re.search(qualifier, context, re.I))


def _group_columns(tool: str, columns: set[str]) -> set[str]:
    # These snapshots use exec_date for a monthly close. A transaction or
    # unrelated daily record with exec_date does not acquire a month grouping.
    if tool in _MONTHLY_CLOSE and "exec_date" in columns:
        return columns | {"month"}
    return columns


def customize_datasets(prompt: str, datasets: dict) -> tuple[list[dict], list[str]]:
    prompt = view_syntax(prompt)
    sort = SORT.search(prompt)
    if SORT_REQUEST.search(SORT.sub("", prompt)) or RANK_REQUEST.search(RANK_MEASURE.sub("", prompt)):
        return [], ["Choose an available sorting field, such as balance or transactions."]
    if len(SORT.findall(prompt)) > 1 or (sort and RANK_REQUEST.search(prompt)):
        return [], ["Choose one sort order for this view."]
    syntax = _mask_literals(prompt)
    modifier = EXPLICIT_GROUP.search(syntax)
    fields = _group_fields(modifier)
    grouping = None
    if modifier:
        tail = prompt[modifier.end():]
        if len(EXPLICIT_GROUP.findall(syntax)) > 1 or re.match(
            r"\s*(?:,|and\b)\s*(?!(?:sort|rank|order|show|make|display|color|where|then|as|with)\b)\w+",
            tail, re.I,
        ):
            return [], ["Choose one grouping field for this view."]
        if not re.fullmatch(r"\s*(?:please|pls|plz|thanks|thank you)[?.! ]*", tail, re.I) and not re.match(r"\s*(?:$|[,;.!?]|\b(?:and|where|sort|rank|order|in|on|for|as|then|with)\b)", tail, re.I):
            return [], ["Choose a supported grouping field such as currency or product."]
        tool = next(iter(datasets.values())).get("tool", "") if len(datasets) == 1 else ""
        context = WHERE.split(syntax, maxsplit=1)[0]
        if not _native_breakdown(tool, fields, context):
            if len(fields) > 1:
                return [], ["The selected report does not provide this combination of fields."]
            if (fields[0] == "account currency" and tool in _BRANCH_LOANS) or (
                fields[0] == "loan currency" and tool not in _BRANCH_LOANS
            ):
                return [], ["Choose the currency field supplied by this report."]
            grouping = fields[0]
    # Delete only the grouping span, preserving filter literals before and after it.
    ungrouped = prompt[:modifier.start()] + prompt[modifier.end():] if modifier else prompt
    modifiers_removed = SORT.sub("", ungrouped)
    rank_measure = RANK_MEASURE.search(modifiers_removed)
    predicate_prompt = RANK_MEASURE.sub("", modifiers_removed)
    filters = [(match[1].lower(), (match[2] or match[3]).strip()) for match in FILTER.finditer(EXCLUDE_FILTER.sub("", predicate_prompt))]
    excludes = [
        ((match[1] or match[2]).lower(), (match[3] or match[4]).strip())
        for match in EXCLUDE_FILTER.finditer(predicate_prompt)
    ]
    threshold_text = _LITERAL.sub(" ", predicate_prompt)
    between_filters = list(BETWEEN.finditer(threshold_text))
    for match in between_filters:
        # "between 1 and 2 lakh" leaves the first bound ambiguous.
        if bool(match[3] and match[3] != "%") != bool(match[5] and match[5] != "%"):
            return [], [_THRESHOLD_ERROR]
    # Strip "between X and Y" before scanning single-threshold QUANTITY so bounds never double-match.
    prompt_no_between = BETWEEN.sub(" ", threshold_text)
    numeric_filters = list(QUANTITY.finditer(prompt_no_between))
    unmatched_thresholds = QUANTITY.sub(" ", prompt_no_between)
    if _THRESHOLD_REQUEST.search(FILTER.sub(" ", EXCLUDE_FILTER.sub(" ", unmatched_thresholds))):
        return [], [_THRESHOLD_ERROR]
    filter_prompt = bool(WHERE.search(prompt) or filters or excludes or between_filters or numeric_filters or RAW_PREDICATE.search(prompt))
    explicit = CUSTOM.search(prompt)
    rank = _effective_rank_match(prompt, filter_prompt, explicit, rank_measure or sort)
    groups = [match[1].lower() for match in GROUP.finditer(_mask_literals(modifiers_removed))]
    groups = list(dict.fromkeys([*groups, *fields]))
    if re.search(r"\b(?:top|bottom)\s+\d+\s+agents?\b", prompt, re.I):
        groups.append("agent")
    if not (filter_prompt or rank or explicit or groups or rank_measure or sort):
        return [], []
    if groups and not (filter_prompt or rank or explicit or rank_measure or grouping or sort):
        # A native breakdown can appear alongside an unrelated report in one turn.
        columns = set()
        for data in datasets.values():
            tool = data.get("tool", "")
            supplied = {key for row in data.get("rows", []) for key in row}
            columns.update(_group_columns(tool, supplied or TOOL_SCHEMA_COLUMNS.get(tool, set())))
        missing = [group for group in groups if not columns.intersection(GROUP_COLUMNS.get(group, ()))]
        return [], [f"The selected reports have no available {' or '.join(missing)} breakdown."] if missing else []
    if filter_prompt:
        # Reject unsupported conditions as a group so a partially applied filter never looks complete.
        predicate_text = WHERE.split(predicate_prompt, maxsplit=1)[-1]
        remainder = QUANTITY.sub("", BETWEEN.sub("", FILTER.sub("", EXCLUDE_FILTER.sub("", predicate_text))))
        if not (filters or excludes or between_filters or numeric_filters) or re.search(r'\bor\b', remainder, re.I):
            return [], ['Use filters like where currency is MWK and branch is "Head Office".']
        if re.search(r"\b(?:equals?|is|contains|above|below|greater|less|more than|fewer than|without|except|exclude|excluding|between)\b|[=<>]", remainder, re.I):
            return [], ["At least one filter is outside the approved view."]
        if WHERE.search(prompt):
            unmatched = re.split(r"\b(?:as\s+(?:a|an|the)|with\s+(?:a|the)|then\s+(?:color|style))\b",
                                 remainder, maxsplit=1, flags=re.I)[0]
            while True:
                trimmed = CONTEXT_TAIL.sub("", unmatched)
                if trimmed == unmatched:
                    break
                unmatched = trimmed
            if re.sub(r"\b(?:and|then)\b|[\s,.!?;]+", "", unmatched, flags=re.I) and not _display_tail(unmatched):
                return [], ["At least one filter is outside the approved view."]

    widgets, notes = [], []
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
        group_columns = _group_columns(source.get("tool", ""), known_columns)
        unsupported_groups = [
            group for group in groups
            if not group_columns.intersection(GROUP_COLUMNS.get(group, ()))
            and (grouping or len(datasets) == 1 or not all_dataset_columns.intersection(GROUP_COLUMNS.get(group, ())))
        ]
        if unsupported_groups:
            notes.append(f"{source['title']} has no available {' or '.join(unsupported_groups)} breakdown.")
            continue
        if not filter_prompt and not explicit and not rank_measure and not sort and not grouping and (
            not rank or rank[1].lower() == "top" and source.get("row_limit") == int(rank[2])
        ):
            continue
        if not rows and not filter_prompt and not explicit and not grouping and not sort:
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
        between_keys = [_numeric_key(match[1].lower(), source, known_columns) for match in between_filters]
        numeric_keys = [_numeric_key(match[1].lower(), source, known_columns) for match in numeric_filters]
        if None in between_keys or None in numeric_keys:
            notes.append(f"{source['title']} has no measure for at least one threshold filter.")
            continue
        if any(not _units_compatible(key, selected, match[0]) for match, key in zip(
            [*between_filters, *numeric_filters], [*between_keys, *numeric_keys], strict=True
        )):
            notes.append("Use matching units and filter to one currency before comparing amounts.")
            continue
        for match, key in zip(between_filters, between_keys, strict=True):
            low = _scale_num(match[2], match[3])
            high = _scale_num(match[4], match[5])
            if low > high:
                low, high = high, low
            selected = [row for row in selected if _number(row.get(key)) and low <= row[key] <= high]
            labels.append(
                f"{match[1]} {low:,.2f}".removesuffix(".00") + "–" + f"{high:,.2f}".removesuffix(".00")
            )
        for match, key in zip(numeric_filters, numeric_keys, strict=True):
            compare = COMPARE[match[2].lower()]
            threshold = _threshold(match)
            selected = [row for row in selected if _number(row.get(key)) and compare(row[key], threshold)]
            labels.append(f"{match[1]} {match[2]} {threshold:,.2f}".removesuffix(".00"))
        bounded = bool(source.get("row_limit") and len(rows) >= source["row_limit"])
        primary_measure = None
        if grouping:
            dimension = grouping
            try:
                selected, primary_measure, group_key = _group_rows(source, selected, dimension, known_columns)
            except ValueError as exc:
                notes.append(f"{source['title']}. {exc}")
                continue
            labels.append(f"Grouped by {dimension}")
            known_columns = {key for row in selected for key in row} or {primary_measure, *GROUP_COLUMNS[dimension]}
        if rank or rank_measure or sort:
            if rank and not 1 <= int(rank[2]) <= 50:
                notes.append("Choose a ranking limit between 1 and 50.")
                continue
            if sort and sort[1].lower() in DIMENSIONS:
                field = sort[1].lower()
                key = next((k for k in DIMENSIONS[field] if k in known_columns), None)
                if rank or not key:
                    notes.append(f"Choose an available text field to sort {source['title']} without ranking.")
                    continue
                descending = (sort[2] or "").lower().startswith("desc")
                selected = sorted(selected, key=lambda row: str(row.get(key, "")).casefold(), reverse=descending)
                labels.append(f"{field.title()} {'descending' if descending else 'ascending'}")
            else:
                measure_name = (sort or rank_measure)[1].lower() if sort or rank_measure else "amount"
                if measure_name == "value":
                    measure_name = "amount"
                key = (primary_measure if primary_measure and measure_name == "amount"
                       else _numeric_key(measure_name, source, known_columns))
                if key not in known_columns:
                    notes.append(f"Choose an available measure to sort {source['title']}.")
                    continue
                if not _units_compatible(key, selected):
                    notes.append(f"Filter {source['title']} to one currency before ranking that amount.")
                    continue
                descending = not (sort and (sort[2] or "").lower().startswith("asc"))
                if rank:
                    direction = rank[1].lower()
                    if sort and sort[2] and descending != (direction == "top"):
                        notes.append("The sort order conflicts with the requested ranking.")
                        continue
                    descending = direction == "top"
                valid = sorted((r for r in selected if _number(r.get(key))), key=lambda r: r[key], reverse=descending)
                if rank:
                    selected = valid[:int(rank[2])]
                    labels.append(f"{direction.title()} {int(rank[2])}")
                else:
                    selected = valid + [r for r in selected if not _number(r.get(key))]
                    labels.append(f"{measure_name.title()} {'descending' if descending else 'ascending'}")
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
            "message": source.get("message") if selected else "No returned rows match this view for the selected date.",
            "row_limit": len(rows) or None,
            "view": custom_view_type(prompt),
            **({"grouped_by": group_key} if grouping else {}),
            "primary_measure": primary_measure,
            "is_custom": True,
        })
    return widgets, list(dict.fromkeys(notes))
