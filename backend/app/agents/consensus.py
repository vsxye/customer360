"""Use a desk classifier to resolve weak keyword hits, never to create tool calls.

Classifier scores are within-desk only. The original query is still required
for policy, account selection, grouping, calculation, and date validation.
"""

import re

from app.agents.intents import intent_terms, load_intents, rank_intents
from app.services.report_context import COORDINATED, SPLIT

# Do not collapse multi-report requests or infer an unsupported dimension.
EXCLUDE = (
    r"\b(?:where|except|without|compare|versus|exclude|excluding|instead|not|ignore|rather|"
    r"same|previous|those|them|filter|sort|group|instead|only|remove|hide|predict|forecast|"
    r"define|definition|meaning|explain|approve|disburse|afford|simulate|assessment|"
    r"eligible|hypothetical|why|suggest|recommend|transfer funds|tomorrow|next)\b"
    r"|[<>@=;\"]|\b\d{5,}\b"
)
# Restrict model-only resolution to supported detail, never a made-up dimension.
BREAKDOWN = r"\b(?:by|per|across|split into|broken down into)\s+(?:the |each |different |our |all )*([a-z]+)"
DIMS = {
    "branch": "branch branches office offices",
    "segment": "segment segments",
    "currency": "currency currencies ccy",
    "account": "account accounts",
    "product": "product products",
    "month": "month months",
    "channel": "channel channels",
    "rm": "manager managers rm rms",
    "status": "status",
}
DIM_TERMS = {alt: key for key, val in DIMS.items() for alt in val.split()}


def preview_consensus():
    return {"exclude": EXCLUDE, "breakdown": BREAKDOWN, "dims": DIM_TERMS}


def select_intent(desk: str, text: str, ranked: list[tuple[str, float]]) -> str:
    """Require positive, distinct word features with corroborating retrieval."""
    if not ranked or re.search(EXCLUDE, text) or re.search(SPLIT, re.sub(COORDINATED, " ", text)):
        return ""
    scores = rank_intents(desk, text)
    if not scores:
        return ""
    wid, score = scores[0]
    if score < 0.53 or (len(scores) > 1 and score - scores[1][1] < 0.22):
        return ""
    if ranked[0][0] != wid or ranked[0][1] < 0.4:
        return ""
    model = load_intents()
    board = model["boards"][desk]
    col = board["labels"].index(wid)

    def weight(word):
        value = board["coef"].get("w" + word)
        return value[col] / model["scale"] if value else 0

    terms = set(intent_terms(text))
    if len(terms) < 2 or len(terms) > 18:
        return ""
    for dimension in re.findall(BREAKDOWN, text):
        dim = DIM_TERMS.get(dimension)
        if not dim or max(weight(dim), weight(dimension)) <= 0:
            return ""
    positive = [weight(t) for t in terms if weight(t) > 0.15]
    if len(positive) < 2 and not (positive and positive[0] >= 3 and ranked[0][1] >= 0.55):
        return ""
    return wid


# A report can have several fields. "Principal, interest and penalties" is
# one arrears report. A second unrelated measure must not be discarded. Each
# entry lists the concepts the report MUST cover and the other concepts it
# MAY cover in the same question. The inference result is a catalog ID only.
_CONCEPTS = {
    "desk": r"rm|rms|managers?|(?:my|our|managed) (?:book|customers|portfolio|clients|borrowers)",
    "many": r"bankwide|bank wide|managers|rms|all managers",
    "branch": r"branches|branch|outlets?|offices?",
    "segment": r"segments?|segmentation",
    "inflow": r"receipts?|came in(?:to)?|coming in(?:to)?|incoming|inflows?|credits? posted|incoming credits?",
    "outflow": r"went out|going out|outgoing|outflows?",
    "deposit": r"deposits?|casa|savings",
    "mix": r"mix|composition|breakdown|current(?: accounts?)?(?:,| and) savings|fixed (?:accounts?|deposits?)|term (?:accounts?|deposits?)",
    "rank": r"top|rank(?:ing|ed)?|most|highest|five|ten|largest|greatest|biggest|leading",
    "history": r"historic(?:al)?|history|record(?:ed|s)?|previously|during the (?:review )?period|past records",
    "amount": r"amounts?|balances?|value|outstanding|principal|owe|owed|holding|hold|held|total",
    "loan": r"loans?|borrowings?|lending|mortgages?",
    "arrears": r"arrears|past due|delinquenc(?:y|ies)|missed|late|overdue|unpaid|behind",
    "installment": r"instal+ments?|emi|emis",
    "pay": r"repay(?:ment)?s?|repaid|paid back|pay back|paying back|collected|collect|payments?",
    "channel": r"channels?|digital|ussd|mobile banking",
    "product": r"products?|facilities|holdings?",
    "fee": r"fees?|commissions?",
    "interest": r"interest|accrued",
    "penalty": r"penalt(?:y|ies)",
    "profit": r"profit(?:s|ability)?|loss(?:es)?|pnl|p and l|p&l",
    "expense": r"costs?|expenses?",
    "income": r"income|revenues?|earnings?",
    "transaction": r"transactions?|transfer(?:s|red)?",
    "limit": r"limits?|utili[sz](?:ed|ation)|drawn",
    "period": r"months?|monthly|years?|yearly|prior|movement|changed|changing|growth|trend|over time",
    "share": r"percent(?:age)?|proportion|ratio|share|pct",
    "dormant": r"dormant|dormancy",
    "status": r"statuses|status|inactive|frozen|unfrozen|active|closed",
    "account_balance": r"account balances?",
    "rows": r"list|masked|details|(?:account|loan) numbers|individual",
    "count": r"how many|counts?|customer numbers|number of|quantity",
    "local": r"lcy|kwacha|local currency|mwk",
    "currency": r"currencies|ccy|currency",
    "hni": r"hni|hnwi|high net worth",
    "retail": r"retail",
    "cib": r"cib|corporate|large exposures?",
    "npl": r"npl|nonperforming|non performing",
    "unrelated": (
        r"overseas|remittances?|international|cross border|payroll|shareholders?|"
        r"gl|general ledger|gross margin|net margin|new (?:retail )?(?:customers?|borrowers?|clients?)|"
        r"account summary|by industry|industry wise"
    ),
    "risk": r"risk|default rates?|ratings?|grades?|scores?|affordability|assessments?",
    "profile": r"name|address|contact|phone|kyc|birth|profile|age|gender",
    "other": r"exchange rates?|forecasts?|interest rates?|budgets?|cards?|collateral|future|charges|refunds?",
}
_TOPIC_PATTERNS = {key: re.compile(rf"\b(?:{pattern})\b") for key, pattern in _CONCEPTS.items()}
# Requirements in one group (a/b) are alternatives. All groups must match.
_FIELDS = {
    "c360-loan-repayment": ("pay loan", "period amount"),
    "c360-delinquency": ("loan arrears", "amount installment count"),
    "c360-credit-history": ("history arrears installment/amount", "loan pay period count"),
    "c360-credit-utilisation": ("limit amount/share", "loan"),
    "c360-digital-channels": ("channel transaction", "period amount count"),
    "c360-revenue": ("interest fee", "deposit amount mix period income"),
    "c360-net-position": ("deposit loan amount", "status"),
    "c360-products": ("deposit loan product", "mix"),
    "c360-txn-volume": ("inflow outflow period", "transaction amount count"),
    "ceo-large-exposure": ("cib rank/amount", "loan"),
    "cfo-branch-profit": ("branch profit", "income expense amount period"),
    "crd-arrears-branch": ("branch arrears interest/penalty", "amount installment loan"),
    "hob-deposit-trend": ("deposit hni period", "mix amount"),
    "hob-active-loans": ("loan pay status", "amount period history"),
    "hob-revenue-kpis": ("segment interest", "income amount deposit mix"),
    "mkt-deposit-growth": ("retail period deposit", "amount"),
    "mkt-deposit-mix": ("retail deposit mix", "amount share"),
    "mkt-dormant-accounts": ("dormant rows", "branch deposit status amount account_balance"),
    "mkt-dormant-by-branch": ("dormant count branch", "status deposit mix"),
    "mkt-retail-status": ("status retail count", "dormant mix deposit"),
    "rm-deposit-trend": ("desk period deposit", "amount mix"),
    "rm-loan-trend": ("desk hni loan/amount", "period amount"),
    "rm-loan-repayment": ("desk pay loan", "inflow amount period"),
    "rm-all-performance": ("many deposit loan", "count amount arrears desk period npl"),
    "agb-branch-deposits": ("branch deposit rank", "amount mix"),
    "agb-top-inflow": ("branch inflow rank", "period amount deposit"),
    "agb-inflow-by-account-currency": ("inflow currency", "amount deposit branch period"),
}
_SIGNATURES = {}
for _report, (_requires, _allows) in _FIELDS.items():
    _groups = tuple(frozenset(g.split("/")) for g in _requires.split())
    _others = frozenset(_allows.split()) | {"local", "currency"}
    _SIGNATURES[_report] = (_groups, _others.union(*_groups))

_EXPLICIT_SPLIT = re.compile(
    r"\b(?:plus|also|separately|second report|and then|both reports|instead|not|without|"
    r"ignore|previous report|previous chart|last report|first one|those|same report|"
    r"excluding|except|filter|where|definition|meaning|define|explain|why|how to|"
    r"approval|approve|eligibility|if we|what if|simulate|should i|should we|"
    r"by (?:age|region|country|district|state|gender|device|city|employee|teller))\b"
    r"|[;<>=\"@]|\b\d{5,}\b"
)


def report_fields(board: str, question: str, allowed) -> str:
    """Disambiguate long single-report sentences by their compatible fields.

    No captured values or rewritten filters leave this function. Ambiguous
    candidates fall through to the standard multi-report and clarification path.
    """
    if len(question) < 29 or not re.search(r"\s", question):
        return ""
    text = re.sub(r"[-_]", " ", question.casefold())
    if _EXPLICIT_SPLIT.search(text) or re.search(r"\bor\b", text.replace("profit or loss", "")):
        return ""
    if len(text.split()) < 6:
        return ""
    if board == "customer-360":
        if re.search(
            r"\b(?:all|each|every|across|per) (?:our |the )?(?:customers?|clients?|borrowers?|cifs?)\b",
            text,
        ):
            return ""
    elif re.search(
        r"\b(?:(?:this|selected|single|one|specific) (?:client|customer|borrower|cif)|"
        r"(?:his|her) (?:loans?|accounts?)|their (?:loans?|accounts?(?! balances\b))|cif (?:id|no|number))\b",
        text,
    ):
        return ""
    terms = {key for key, pattern in _TOPIC_PATTERNS.items() if pattern.search(text)}
    if not terms or terms & {"risk", "profile", "other"}:
        return ""
    if "local" in terms and not re.search(
        r"\b(?:by|each|per|in|of|loan|account|receiving) (?:the )?(?:loan |account )?(?:currency|ccy)|currencies\b",
        text,
    ):
        terms.discard("currency")
    if board == "rm" and "many" in terms and "branch" not in terms:
        terms.add("desk")
    fits = []
    for wid in allowed:
        if wid not in _SIGNATURES:
            continue
        required, possible = _SIGNATURES[wid]
        if not terms <= possible or not all(terms & group for group in required):
            continue
        if wid == "c360-loan-repayment" and re.search(
            r"\b(?:remaining|outstanding|unpaid|principal|balances?|positions?|exposures?)\b", text
        ):
            continue
        if (
            wid.startswith("mkt-dormant-")
            and re.search(r"\bfrozen\b", text)
            and not re.search(
                r"\b(?:leave out|exclude|excluding|non) frozen\b|\bfrozen accounts? (?:are )?excluded\b",
                text,
            )
        ):
            continue
        if wid == "ceo-large-exposure" and "rank" not in terms and "exposure" not in text:
            continue
        if wid == "ceo-large-exposure" and not re.search(
            r"\b(?:borrowers?|exposures?|lending|loans?|obligors?|principal|outstanding)\b", text
        ):
            continue
        if wid == "c360-net-position" and not re.search(
            r"\b(?:net|compare|against|minus|less|difference|owe|owed|deducting|after)\b", text
        ):
            continue
        if wid == "hob-active-loans" and (
            not re.search(r"\bactive\b", text)
            or re.search(r"\b(?:closed|inactive|paid off|settled)\b", text)
        ):
            continue
        if wid == "c360-txn-volume" and re.search(r"\b(?:30|thirty) days?\b", text):
            continue
        fits.append(wid)
    return fits[0] if len(fits) == 1 else ""
