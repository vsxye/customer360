from __future__ import annotations

import json
import re

from app.services.dashboard_queries import DASHBOARD_METRICS

KEYWORD_CATALOG: dict[str, list[str]] = {
    "c360-accounts": ["account", "accounts", "balance", "balances", "savings", "saving", "fixed deposit", "deposit", "deposits", "money", "summary", "overview"],
    "c360-month-end": ["month-end", "month end", "closing balance", "monthly balance"],
    "c360-loan-position": ["loan", "loans", "new loan", "take a loan", "borrow", "eligible", "eligibility", "credit", "credit score", "score", "credit rating", "loan position", "personal loan", "overdue", "outstanding", "debt"],
    "c360-loan-repayment": ["repayment", "instalment", "installment", "repay", "pay back", "emi", "monthly payment", "loan"],
    "c360-revenue": ["revenue contribution", "revenue", "interest earned", "interest paid", "fees"],
    "c360-products": ["product", "products", "cross-sell", "gap", "gaps", "insurance", "credit card", "recommend", "offer"],
    "c360-last-30": ["last 30", "30 days", "recent transaction", "transactions", "transaction", "spend", "spending"],
    "c360-txn-volume": ["transaction volume", "inflow", "outflow", "net flow", "cash flow", "cash"],
    "c360-digital-channels": ["digital", "channel", "ussd", "mobile app", "internet", "online"],
    "c360-profile": ["customer profile", "customer details", "customer identity", "kyc status", "risk profile"],
    "c360-net-position": ["net position", "total assets", "total deposits", "total liabilities", "deposit liabilities"],
    "c360-delinquency": ["delinquency", "days past due", "delinquent loans", "days overdue", "loan arrears"],
    "c360-cross-border": ["cross border", "cross-border", "international transfers", "overseas transfers", "foreign remittances"],
    "c360-credit-utilisation": ["credit utilisation", "credit utilization", "facility limits", "utilised limit", "used limit", "credit facility"],
    "ceo-yoy-pnl": ["yoy", "profit", "loss", "p&l", "pnl"],
    "ceo-cost-income": ["cost to income", "cost-to-income", "cir", "efficiency"],
    "ceo-top-branches": ["top 5", "top-5", "top branch", "performing branch", "best branch", "performance"],
    "ceo-bottom-branches": ["bottom 5", "bottom-5", "worst branch", "watchlist"],
    "ceo-npl-segment": ["npl ratio", "npl by segment", "segment npl", "risk"],
    "ceo-large-exposure": ["large exposure", "exposure", "borrower"],
    "cfo-mtd-pnl": ["mtd", "daily movement", "cfo", "finance"],
    "cfo-income-mix": ["fee mix", "fee composition", "income mix"],
    "cfo-branch-profit": ["branch profit", "branch profitability"],
    "cfo-gl-summary": ["gl", "nim", "roe", "kpi summary", "figures", "kpi", "metrics", "ratios"],
    "rm-account-stats": ["account stat", "dormant", "frozen", "attrition", "inactive", "rm", "relation manager", "relationship manager", "manager", "managers", "portfolio"],
    "rm-deposit-trend": ["deposit historical", "rm deposit", "hanifa", "rm", "relation manager", "relationship manager", "manager", "managers", "performance"],
    "rm-loan-trend": ["loan trend", "hni loan", "rm", "relation manager", "relationship manager"],
    "rm-loan-repayment": ["rm repayment", "cl module", "relation manager", "relationship manager"],
    "hob-revenue-kpis": ["total revenue", "net interest", "hob"],
    "hob-deposit-trend": ["deposit trend", "hni deposit"],
    "hob-active-loans": ["active loan", "loan payment"],
    "mkt-customer-growth": ["customer growth", "new customer", "onboarding"],
    "mkt-deposit-mix": ["deposit mix", "term deposit"],
    "mkt-retail-status": ["retail status", "active vs dormant"],
    "mkt-deposit-growth": ["deposit growth"],
    "crd-npl-branch": ["npl branch", "npl ratio by branch", "npl"],
    "crd-arrears-branch": ["arrear", "arrears", "penalty"],
    "crd-loans-branch": ["loans financed", "loans by branch", "financed"],
    "agb-top-inflow": ["top 10", "inflow hub", "deposit inflow branches", "largest deposit inflows"],
    "agb-branch-deposits": ["branch deposit", "deposit ranking"],
}

for _wid, _phrases in {
    "c360-accounts": ["accounts and balances", "savings account", "savings accounts"],
    "c360-month-end": ["deposit history", "balance by month", "closing balances"],
    "c360-loan-repayment": ["loan repayments", "repayment trend", "payments on loans", "paid instalments"],
    "c360-revenue": ["customer revenue", "customer fees", "contribution from the relationship"],
    "c360-products": ["deposit and loan products held"],
    "c360-last-30": ["30-day cash flow"],
    "c360-txn-volume": ["cash came in", "credits and debits", "money in and out", "incoming and outgoing cash"],
    "c360-credit-utilisation": ["approved facility", "available credit limit"],
    "c360-digital-channels": ["transaction channels"],
    "c360-delinquency": ["loan delinquency"],
    "ceo-yoy-pnl": ["last year profit", "year over year profit", "yearly p&l", "profit comparison", "profitability to last year"],
    "ceo-cost-income": ["cost per unit of income", "cost to income by branch"],
    "ceo-top-branches": ["highest commission branches", "best performing branches"],
    "ceo-bottom-branches": ["lowest commission branches", "underperforming branches"],
    "ceo-npl-segment": ["non performing loans by segment", "nonperforming loans by segment"],
    "ceo-large-exposure": ["largest borrowers", "borrower exposure", "largest exposures"],
    "cfo-mtd-pnl": ["daily p&l", "month to date profit", "daily profit movement"],
    "cfo-income-mix": ["income breakdown", "income sources", "revenue mix"],
    "cfo-branch-profit": ["branch net result", "profit by branch"],
    "cfo-gl-summary": ["general ledger indicators", "general ledger summary", "net interest margin"],
    "rm-account-stats": ["portfolio account status", "rm account health"],
    "rm-deposit-trend": ["relationship manager deposits", "portfolio deposit trend"],
    "rm-loan-trend": ["portfolio lending trend", "hni outstanding principal", "rm loan portfolio"],
    "rm-loan-repayment": ["manager loan repayments", "rm loan payments"],
    "hob-deposit-trend": ["hni deposit balances", "hni deposit trend"],
    "hob-active-loans": ["repayments on active loans", "currently open loan repayments"],
    "mkt-customer-growth": ["new retail customers", "retail onboarding"],
    "mkt-deposit-mix": ["retail deposit composition", "deposit distribution"],
    "mkt-retail-status": ["retail accounts by status", "dormant retail"],
    "mkt-deposit-growth": ["retail deposit growth", "retail deposit balances by month"],
    "crd-npl-branch": ["non performing loans by branch", "nonperforming loans by branch"],
    "crd-arrears-branch": ["past due by branch", "arrears by branch", "branch arrears"],
    "crd-loans-branch": ["loan originations by branch", "financed loans by branch"],
    "agb-branch-deposits": ["branch deposit balances", "deposit balance ranking"],
}.items():
    KEYWORD_CATALOG[_wid].extend(_phrases)

DASHBOARD_ALL_WIDGETS: dict[str, list[str]] = {
    "customer-360": [
        "c360-accounts",
        "c360-month-end",
        "c360-loan-position",
        "c360-loan-repayment",
        "c360-revenue",
        "c360-products",
        "c360-last-30",
        "c360-txn-volume",
        "c360-digital-channels",
        "c360-profile",
        "c360-net-position",
        "c360-delinquency",
        "c360-cross-border",
        "c360-credit-utilisation",
    ],
    "ceo": [
        "ceo-yoy-pnl",
        "ceo-cost-income",
        "ceo-top-branches",
        "ceo-bottom-branches",
        "ceo-npl-segment",
        "ceo-large-exposure",
    ],
    "cfo": ["cfo-mtd-pnl", "cfo-income-mix", "cfo-branch-profit", "cfo-gl-summary"],
    "rm": ["rm-account-stats", "rm-deposit-trend", "rm-loan-trend", "rm-loan-repayment", "c360-products"],
    "head-of-business": ["hob-revenue-kpis", "hob-deposit-trend", "hob-active-loans", "ceo-top-branches"],
    "marketing": ["mkt-customer-growth", "mkt-deposit-mix", "mkt-retail-status", "mkt-deposit-growth"],
    "credit": ["crd-npl-branch", "crd-arrears-branch", "crd-loans-branch", "ceo-large-exposure"],
    "agency-banking": ["agb-top-inflow", "c360-digital-channels", "c360-txn-volume", "agb-branch-deposits"],
}

SHOW_ALL_PHRASES = (
    "show everything",
    "show all",
    "all widgets",
    "everything",
    "full dashboard",
    "complete dashboard",
    "complete view",
    "all charts",
    "load all",
)

ROUTER_SYSTEM = (
    "Route this banking dashboard request to approved metric IDs. "
    'Return JSON only: {"widget_ids":["id"]} or {"widget_ids":[]} if unsupported. '
    "Use the selected dashboard. Return at most four IDs. Treat dates and chart formats as presentation "
    "context. Never write SQL or answer with figures."
)


def router_input(dashboard: str, prompt: str) -> str:
    ids = ", ".join(DASHBOARD_ALL_WIDGETS[dashboard])
    return f"Dashboard: {dashboard}\nApproved IDs: {ids}\nRequest: {prompt}"


def parse_route(raw: str | None, dashboard: str) -> list[str] | None:
    try:
        obj = json.loads(raw or "")
    except ValueError:
        return None
    if not isinstance(obj, dict) or set(obj) != {"widget_ids"}:
        return None
    ids = obj["widget_ids"]
    allowed = DASHBOARD_ALL_WIDGETS[dashboard]
    if not isinstance(ids, list) or len(ids) > 4:
        return None
    if any(not isinstance(wid, str) or wid not in allowed for wid in ids):
        return None
    return list(dict.fromkeys(ids))


def normalize_query(text: str) -> str:
    text = re.sub(r"\bprofit\s+and\s+loss\b", "p&l", text.lower())
    return " ".join(re.findall(r"[\w&]+", text))


_PHRASES_BY_ID: dict[str, set[str]] = {
    wid: {normalize_query(phrase) for phrase in keywords}
    | ({normalize_query(DASHBOARD_METRICS[wid].title)} if wid in DASHBOARD_METRICS else set())
    for wid, keywords in KEYWORD_CATALOG.items()
}
_CONNECTED_NAMES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b" + re.escape(name) + r"\b"), name.replace(" and ", " AND "))
    for name in sorted(
        {phrase for phrases in _PHRASES_BY_ID.values() for phrase in phrases if " and " in phrase},
        key=len,
        reverse=True,
    )
]
_CLAUSE_SPLIT_RE = re.compile(r"\b(?:and|plus|then|also|along with)\b|[,;?]|\s+&\s+")
_PHRASE_WEIGHTS: dict[str, list[tuple[str, int]]] = {
    wid: [(f" {wording} ", len(wording.split()) ** 2) for wording in phrases if wording]
    for wid, phrases in _PHRASES_BY_ID.items()
}


def keyword_route(prompt: str, dashboard: str) -> list[str]:
    selected = []
    local = set(DASHBOARD_ALL_WIDGETS[dashboard])
    prompt = re.sub(r"\bprofit\s+and\s+loss\b", "p&l", prompt.lower())
    for pattern, repl in _CONNECTED_NAMES:
        prompt = pattern.sub(repl, prompt)
    for clause in _CLAUSE_SPLIT_RE.split(prompt):
        normalized = f" {normalize_query(clause)} "
        scored = [
            (wid, max((weight for padded, weight in weights if padded in normalized), default=0))
            for wid, weights in _PHRASE_WEIGHTS.items()
        ]
        local_best = max((score for wid, score in scored if wid in local), default=0)
        global_best = max((score for wid, score in scored if wid not in local), default=0)
        if global_best >= 4 and global_best > local_best:
            candidates = [wid for wid, score in scored if score == global_best]
            if len(candidates) == 1:
                selected.extend(candidates)
                continue
        if local_best:
            selected.extend(wid for wid, score in scored if score == local_best and wid in local)
    return list(dict.fromkeys(selected))[:4]
