from __future__ import annotations

import json
import re

from app.services.banking_corpus import PHRASES
from app.services.banking_language import routing_text
from app.services.dashboard_queries import DASHBOARD_METRICS

KEYWORD_CATALOG: dict[str, list[str]] = {
    "c360-accounts": [
        "account", "accounts", "balance", "balances", "savings", "saving", "fixed deposit",
        "deposit", "deposits", "money", "summary", "overview",
        "how many accounts", "active accounts", "account count",
    ],
    "c360-month-end": ["month-end", "month end", "closing balance", "monthly balance"],
    "c360-loan-position": [
        "loan", "loans", "new loan", "take a loan", "borrow", "eligible", "eligibility", "credit",
        "score", "loan position", "personal loan", "overdue", "outstanding", "debt",
        "how many loans", "active loans", "loan count",
    ],
    "c360-loan-repayment": ["repayment", "loan repayment", "instalment", "installment", "repay", "pay back", "emi", "monthly payment"],
    "c360-revenue": [
        "revenue contribution", "revenue", "interest earned", "interest paid", "fees",
        "total revenue", "how much revenue", "net interest",
    ],
    "c360-products": [
        "product", "products", "cross-sell", "product gap", "product gaps", "insurance", "credit card",
        "how many products", "products held", "what products",
    ],
    "c360-last-30": ["last 30", "30 days", "recent transaction", "transactions", "transaction", "spend", "spending"],
    "c360-txn-volume": ["transaction volume", "txn volume", "inflow", "outflow", "net flow", "cash flow", "cash"],
    "c360-digital-channels": ["digital", "channel", "ussd", "mobile app", "internet", "online", "digital transactions", "digital spend", "mobile banking"],
    "c360-profile": [
        "profile", "customer profile", "customer details", "customer identity", "kyc", "kyc status", "kyc verified",
        "kyc details", "risk profile", "risk rating", "risk tier", "risk level", "credit score", "credit rating",
        "bureau score", "fico", "his score", "her score", "tenure", "his tenure", "her tenure", "their tenure",
        "customer tenure", "account tenure", "relationship tenure", "how long", "been with the bank",
        "years with the bank", "customer since", "joined", "join date", "onboarding date", "creation date",
        "cif created", "home branch", "cif branch", "customer branch", "his branch", "her branch",
        "business segment", "customer segment", "customer type", "his segment", "her segment",
        "relationship manager", "his rm", "her rm", "their rm", "rm name", "rm id",
        "dob", "date of birth", "birthday", "how old", "his age", "her age", "gender", "his gender", "her gender",
        "who is he", "who is she", "who is this customer", "customer name", "his name", "her name",
        "contact details", "contact info", "email", "mobile", "telephone", "home phone", "phone number",
        "mobile number", "his email", "her email", "his mobile", "her mobile", "his phone", "her phone",
        "national id", "passport", "passport expiry", "passport number", "citizenship",
    ],
    "c360-net-position": [
        "net position", "total assets", "total deposits", "total liabilities", "deposit liabilities",
        "net worth", "his worth", "her worth", "how much does he have", "how much does she have",
    ],
    "c360-credit-history": ["credit history", "loan history", "historical arrears", "repayment history"],
    "c360-delinquency": [
        "delinquency", "days past due", "delinquent loans", "days overdue", "loan arrears",
        "is he delinquent", "is she delinquent", "any overdue", "any arrears", "missed payment", "missed payments",
    ],
    "c360-cross-border": ["cross border", "cross-border", "international transfers", "overseas transfers", "foreign remittances"],
    "c360-credit-utilisation": ["credit utilisation", "credit utilization", "facility limits", "utilised limit", "used limit", "credit facility"],
    "ceo-yoy-pnl": ["yoy", "profit", "loss", "p&l", "pnl"],
    "ceo-cost-income": ["cost to income", "cost income", "cost-to-income", "cir", "efficiency"],
    "ceo-top-branches": ["top 5", "top-5", "top branch", "top branches", "performing branch", "best branch", "performance"],
    "ceo-bottom-branches": ["bottom 5", "bottom-5", "bottom branch", "bottom branches", "worst branch", "watchlist"],
    "ceo-npl-segment": ["npl ratio", "npl by segment", "segment npl", "npl segment", "risk"],
    "ceo-large-exposure": ["large exposure", "exposure", "borrower"],
    "cfo-mtd-pnl": ["mtd", "daily movement", "cfo", "finance"],
    "cfo-income-mix": ["fee mix", "fee composition", "income mix"],
    "cfo-branch-profit": ["branch profit", "branch profitability"],
    "cfo-gl-summary": ["gl", "nim", "roe", "kpi summary", "figures", "kpi", "metrics", "ratios"],
    "rm-account-stats": ["account stat", "account stats", "account statistics", "dormant", "frozen", "attrition", "inactive", "rm", "relation manager", "relationship manager", "manager", "managers", "portfolio"],
    "rm-deposit-trend": ["deposit historical", "deposit trend", "rm deposit", "rm", "relation manager", "relationship manager", "manager", "managers", "performance"],
    "rm-loan-trend": ["loan trend", "hni loan", "rm", "relation manager", "relationship manager"],
    "rm-loan-repayment": ["rm repayment", "loan repayment", "cl module", "relation manager", "relationship manager"],
    "rm-best-by-branch": ["best performing rm by branch", "branchwise best rm", "top performing relationship manager per branch"],
    "rm-all-performance": [
        "all performance", "all relation managers", "all relationship managers", "all rms",
        "relation manager performance", "relationship manager performance",
        "performance of all relation managers", "performance of all relationship managers",
        "performance figures of all relation managers", "performance figures of all relationship managers",
        "performance figures of all the relation managers", "performance figures of all the relationship managers",
        "rm performance", "rm leaderboard", "rm ranking", "rm comparison",
        "compare rms", "compare relationship managers", "compare relation managers",
        "top rms", "top relationship managers", "top relation managers",
        "best performing rm", "best relationship manager", "top performing rm", "highest performing rm",
        "bottom rms", "bottom relationship managers", "bottom relation managers",
        "every rm", "every relationship manager", "every relation manager",
        "relation managers", "relationship managers",
    ],
    "hob-revenue-kpis": ["total revenue", "revenue kpis", "net interest", "hob"],
    "hob-deposit-trend": ["deposit trend", "hni deposit"],
    "hob-active-loans": ["active loan", "active loans", "loan payment"],
    "mkt-customer-growth": ["customer growth", "new customer", "onboarding"],
    "mkt-deposit-mix": ["deposit mix", "term deposit"],
    "mkt-retail-status": ["retail status", "active vs dormant"],
    "mkt-deposit-growth": ["deposit growth"],
    "mkt-dormant-accounts": ["dormant accounts", "dormant MWK accounts", "dormant USD accounts", "dormant deposit accounts"],
    "mkt-dormant-by-branch": ["dormant accounts by branch", "dormant by branch", "dormant account counts by branch",
                               "branches by dormant accounts", "dormancy by branch"],
    "crd-npl-branch": ["npl by branch", "npl branch", "npl ratio by branch", "npl"],
    "crd-arrears-branch": ["arrear", "arrears", "penalty"],
    "crd-loans-branch": ["loans financed", "loans by branch", "loans branch", "financed"],
    "agb-top-inflow": ["inflow hub", "top inflow", "deposit inflow", "deposit inflows", "deposit inflow branches",
                       "largest deposit inflows", "branches by credits", "highest credited branches"],
    "agb-branch-deposits": ["branch deposit", "branch deposits", "deposit ranking"],
    "agb-inflow-by-account-currency": ["deposit inflows by account currency", "inflow by account currency", "deposit inflow by account currency",
                                       "deposit inflows by branch and account currency", "credited account currency"],
}

for _wid, _phrases in {
    "c360-accounts": ["accounts and balances", "savings account", "savings accounts"],
    "c360-month-end": ["deposit history", "balance by month", "closing balances"],
    "c360-loan-repayment": ["monthly repayments", "monthly loan repayments", "loan repayments", "repayment trend", "payments on loans", "paid instalments"],
    "c360-revenue": ["customer revenue", "customer fees", "contribution from the relationship"],
    "c360-products": ["deposit and loan products held"],
    "c360-last-30": ["30-day cash flow"],
    "c360-txn-volume": ["cash came in", "credits and debits", "money in and out", "incoming and outgoing cash"],
    "c360-credit-utilisation": ["approved facility", "available credit limit", "facility usage", "facility utilisation", "credit line drawn", "limit usage", "share of limit used"],
    "c360-digital-channels": ["transaction channels"],
    "c360-delinquency": ["loan delinquency"],
    "ceo-yoy-pnl": ["last year profit", "year over year profit", "yearly p&l", "profit comparison", "profitability to last year"],
    "ceo-cost-income": ["cost per unit of income", "cost to income by branch"],
    "ceo-top-branches": ["highest commission branches", "best performing branches"],
    "ceo-bottom-branches": ["lowest commission branches", "underperforming branches"],
    "ceo-npl-segment": ["non performing loans by segment", "nonperforming loans by segment"],
    "ceo-large-exposure": ["large loan exposure", "large loan exposures", "largest borrowers", "borrower exposure", "largest exposures"],
    "cfo-mtd-pnl": ["mtd p&l", "mtd pnl", "mtd profit", "daily p&l", "month to date profit", "daily profit movement"],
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
    "agb-inflow-by-account-currency": ["inflows by account currency", "inflow by account currency"],
    "agb-branch-deposits": ["branch deposit balances", "deposit balance ranking"],
}.items():
    KEYWORD_CATALOG[_wid].extend(_phrases)

# Business terminology for common staff requests. Each phrase maps to a
# reviewed source. Do not infer a direction, a currency or a missing filter.
for _wid, _phrases in {
    "c360-loan-position": ["principal left", "principal remaining", "still owed", "amount owed", "debt outstanding", "does he owe", "does she owe", "does the client owe"],
    "c360-loan-repayment": ["instalments received", "payments collected", "monthly instalments", "repayments received"],
    "c360-accounts": ["savings balances", "cash in savings", "cash sitting in savings"],
    "c360-cross-border": ["overseas payments", "foreign transfers", "payments from abroad", "payments from overseas"],
    "c360-txn-volume": ["incoming vs outgoing", "incomings and outgoings", "monthly credits and debits"],
    "c360-delinquency": ["instalments missed", "instalments overdue", "payments missed", "missed payments"],
    "rm-all-performance": ["performance across all officers", "compare officers", "all managers performance"],
    "rm-best-by-branch": ["leading manager per branch", "manager leads at each branch", "top officer by branch"],
    "rm-account-stats": ["accounts under management", "status of managed accounts", "managed account health"],
    "rm-loan-repayment": ["portfolio collections", "repayments for the managed portfolio", "collections for the managed portfolio"],
    "rm-deposit-trend": ["portfolio deposit movement", "deposits in the managed book"],
    "hob-revenue-kpis": ["net interest income", "interest earned less interest paid", "interest income net of interest expense"],
    "ceo-cost-income": ["overheads to income", "overhead as a percentage of income", "overhead as a percent of earnings", "operating cost ratio"],
    "ceo-top-branches": ["highest commissions", "most commission", "largest fee earners"],
    "ceo-bottom-branches": ["lowest commissions", "least net fees", "lowest net fees"],
    "mkt-dormant-accounts": ["idle deposits", "dormant deposits", "inactive deposits"],
    "mkt-dormant-by-branch": ["idle deposits per branch", "inactive deposits per branch", "dormant deposits by branch"],
    "crd-loans-branch": ["financing disbursed by branch", "disbursements per branch", "amount disbursed per branch"],
    "agb-inflow-by-account-currency": ["receipts by account currency", "inflows in each currency"],
    "agb-top-inflow": ["credit receipts ranked", "highest credit inflows"],
}.items():
    KEYWORD_CATALOG[_wid].extend(_phrases)

if PHRASES.keys() != KEYWORD_CATALOG.keys():
    raise ValueError("The language corpus must cover exactly the approved reports")
for _wid, _examples in PHRASES.items():
    KEYWORD_CATALOG[_wid] = list(dict.fromkeys([*KEYWORD_CATALOG[_wid], *_examples.split("|")]))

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
        "c360-credit-history",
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
    "rm": ["rm-all-performance", "rm-best-by-branch", "rm-account-stats", "rm-deposit-trend", "rm-loan-trend", "rm-loan-repayment"],
    "head-of-business": ["hob-revenue-kpis", "hob-deposit-trend", "hob-active-loans"],
    "marketing": ["mkt-customer-growth", "mkt-deposit-mix", "mkt-retail-status", "mkt-deposit-growth",
                  "mkt-dormant-by-branch", "mkt-dormant-accounts"],
    "credit": ["crd-npl-branch", "crd-arrears-branch", "crd-loans-branch", "ceo-large-exposure"],
    "agency-banking": ["agb-top-inflow", "agb-branch-deposits", "agb-inflow-by-account-currency"],
}

DASHBOARD_SCOPES: dict[str, tuple[str, str]] = {
    "all-scope": ("all", "All Scope"),
    "customer-360": ("customer", "Customer"),
    "rm": ("relationship-manager", "RM Portfolio"),
    "ceo": ("bank", "Bank-wide"),
    "cfo": ("bank", "Bank-wide"),
    "head-of-business": ("bank", "Bank-wide"),
    "marketing": ("bank", "Bank-wide"),
    "credit": ("bank", "Bank-wide"),
    "agency-banking": ("bank", "Bank-wide"),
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


def router_input(dashboard: str, prompt: str, candidates: set[str] | None = None) -> str:
    reports = []
    for wid in DASHBOARD_ALL_WIDGETS[dashboard]:
        if candidates is not None and wid not in candidates:
            continue
        metric = DASHBOARD_METRICS.get(wid)
        description = f'{metric.title}: {metric.description}' if metric else ', '.join(KEYWORD_CATALOG[wid][:14])
        reports.append(f'{wid}: {description}')
    return f"Dashboard: {dashboard}\nApproved reports and their meaning:\n" + '\n'.join(reports) + f"\nRequest: {prompt}"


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
_NON_FEE_BRANCH_RANK_RE = re.compile(
    r"\b(?:top|bottom)\s+\d+\s+(?!(?:branch|branches|fee|fees|performing|best|worst|for|in|as|on|at|from|of|by|with|to|and|or|the|my|our|please|before|after|until|during|then|also|plus|along|excluding|except|where|without|filter|filtered)\b)[a-z]+"
    r"|\b(?:top|bottom)\s+\d+\s+branches?\s+by\s+(?!(?:net\s+)?(?:fee|fees|commission|performance|revenue)\b)[a-z]+"
)
_CROSS_BRANCH_ACCOUNT_RE = re.compile(
    r"\b(?:by\s+(?:gender|age|branch|branches)|per\s+branch|across\s+branches|frozen\s+accounts?)\b"
)
_PHRASE_INDEX: dict[str, list[tuple[str, str, int]]] = {}
for _wid, _names in _PHRASES_BY_ID.items():
    for _name in _names:
        _parts = _name.split()
        if _parts:
            _PHRASE_INDEX.setdefault(_parts[0], []).append((_wid, f" {_name} ", len(_parts) ** 2))


def rm_branch_leader_request(prompt: str) -> bool:
    return bool(re.search(r'\b(?:branchwise|branch[ -]wise|by branch|per branch|each branch|every branch)\b', prompt, re.I)
            and re.search(r'\b(?:rms?|relationship managers?|relation managers?)\b', prompt, re.I)
            and re.search(r'\b(?:best|highest|top performing|top rms?|top relationship managers?)\b', prompt, re.I))


def has_specific_match(prompt: str, ids: list[str]) -> bool:
    """Protect an explicit multiword catalog phrase from lexical reranking."""
    normalized = f" {normalize_query(routing_text(prompt))} "
    return any(
        " " in phrase and f" {phrase} " in normalized
        for wid in ids for phrase in _PHRASES_BY_ID.get(wid, ())
    )


def keyword_route(prompt: str, dashboard: str) -> list[str]:
    prompt = routing_text(prompt)
    if re.search(r'\b(?:credit history|repayment history|loan history)\b', prompt, re.I):
        return ['c360-credit-history', 'c360-loan-repayment']
    prompt = re.sub(r"\bfor (?:the |our )?(?:month|quarter|year)[ -]end (?:review|briefing|meeting|pack)\b", " ", prompt)
    prompt = re.sub(r"\b(by|per|each|every) (?:bank )?office\b", r"\1 branch", prompt)
    prompt = re.sub(r"\binterest (?:earned|income) (?:after subtracting|minus|less) interest (?:paid|expense)\b", "net interest income", prompt)
    selected = []
    local = set(DASHBOARD_ALL_WIDGETS[dashboard])
    prompt = re.sub(r"\bprofit\s+and\s+loss\b", "p&l", prompt.lower())
    for pattern, repl in _CONNECTED_NAMES:
        prompt = pattern.sub(repl, prompt)
    clauses = _CLAUSE_SPLIT_RE.split(prompt)
    # A second clause can inherit "loan" from the first and vice versa.
    # Keep the stock (amount owed) separate from the flow (amount paid).
    loan_breakdown = (
        dashboard == "customer-360" and len(clauses) > 1
        and re.search(r"\bloans?\b", prompt)
        and re.search(r"\b(?:positions?|exposures?|outstanding|loan balances?)\b", prompt)
        and not re.search(r"\b(?:not|without|exclude|ignore|except|portfolio|arrears|missed|scheduled|due)\b", prompt)
    )
    for clause in clauses:
        if (loan_breakdown and re.search(r"\b(?:repayments?|repaid|paid back)\b", clause)
                and not re.search(r"\b(?:deposits?|balances?|positions?|exposures?|outstanding)\b", clause)):
            selected.append("c360-loan-repayment")
            continue
        if rm_branch_leader_request(clause):
            selected.append("rm-best-by-branch")
            continue
        normalized = f" {normalize_query(clause)} "
        if re.search(r"\bdormant (?:[a-z]{3} )?accounts? (?:by|per) branch\b", normalized):
            normalized = " dormant accounts by branch "
        blocked: set[str] = set()
        if _NON_FEE_BRANCH_RANK_RE.search(normalized):
            blocked.update({"ceo-top-branches", "ceo-bottom-branches"})
        if _CROSS_BRANCH_ACCOUNT_RE.search(normalized):
            blocked.update({"c360-accounts", "c360-month-end"})
        # Visit only phrases starting with a word in this clause. Preserve
        # catalog order for ties and never include arbitrary model output.
        evidence: dict[str, int] = {}
        for token in set(normalized.split()):
            for wid, padded, weight in _PHRASE_INDEX.get(token, ()):
                if wid not in blocked and padded in normalized:
                    evidence[wid] = max(weight, evidence.get(wid, 0))
        scored = [(wid, evidence[wid]) for wid in KEYWORD_CATALOG if wid in evidence]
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
