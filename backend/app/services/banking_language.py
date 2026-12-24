"""Deterministic language layer for read-only report selection.

This text is only for understanding intent. The original request remains the
sole source for identity validation, permissions, time windows and predicates.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar

from app.services.banking_corpus import PHRASES
from app.services.report_tokens import ANCHORS, PARTS, split_joined

# Never infer short ambiguous words (e.g. OD, CR, DR, IR) on their own.
_ABBREVIATIONS = {
    "pls": "please", "plz": "please", "plse": "please", "pliz": "please",
    "shw": "show", "sho": "show", "gimme": "show", "lemme": "let me",
    "wat": "what", "wht": "what", "whats": "what is", "hw": "how", "wanna": "want to",
    "abt": "about", "btw": "between", "diff": "difference", "defn": "definition",
    "acct": "account", "acc": "account", "accts": "accounts", "accs": "accounts",
    "acnt": "account", "acnts": "accounts", "bal": "balance", "bals": "balances",
    "blnc": "balance", "cust": "customer", "custs": "customers", "clnt": "client",
    "custmr": "customer", "amt": "amount", "amts": "amounts", "amnt": "amount",
    "txn": "transaction", "txns": "transactions", "trxn": "transaction",
    "trxns": "transactions", "tx": "transaction", "trns": "transactions",
    "br": "branch", "brn": "branch", "brnch": "branch", "brchs": "branches",
    "brnchs": "branches", "brch": "branch", "ccy": "currency", "curr": "currency",
    "seg": "segment", "segs": "segments", "dep": "deposit", "deps": "deposits",
    "depo": "deposit", "depst": "deposit", "dorm": "dormant", "dormnt": "dormant",
    "ln": "loan", "lns": "loans", "pmt": "payment", "pmts": "payments",
    "pymt": "payment", "pymts": "payments", "repymt": "repayment", "repymts": "repayments",
    "pymnt": "payment", "outstd": "outstanding", "outst": "outstanding",
    "mth": "month", "mnth": "month", "mthly": "monthly", "yr": "year",
    "eom": "month end", "int": "interest", "exp": "expense", "rev": "revenue",
    "prof": "profit", "perf": "performance", "mgr": "manager", "mgmt": "management",
    "rel": "relationship", "hnwi": "hni", "npls": "npl",
    "util": "utilisation", "utilization": "utilisation", "installments": "instalments",
    "installment": "instalment", "emis": "instalments", "xfer": "transfer",
    "xfers": "transfers", "remit": "remittance",
    "usge": "usage", "stmt": "statement", "statmnt": "statement",
    "dets": "details", "dtls": "details", "yrly": "yearly",
    "branchwise": "branch wise", "segmentwise": "segment wise", "ccywise": "currency wise",
    "plss": "please", "plsss": "please", "shwo": "show", "shew": "show",
    "shwme": "show me", "wut": "what", "wats": "what is", "whr": "where",
    "gv": "give", "rpt": "report", "rpts": "reports",
    "acno": "account number", "acctsbal": "accounts balance", "actbal": "account balance",
    "acctbal": "account balance", "accbal": "account balance", "acbal": "account balance",
    "ccys": "currencies", "currs": "currencies",
    "dpst": "deposit", "dpsts": "deposits", "dormt": "dormant",
    "cstmrs": "customers", "cstmr": "customer", "clnts": "clients",
    "lons": "loans", "borwr": "borrower", "borwrs": "borrowers", "owng": "owing",
    "prncpal": "principal", "prin": "principal", "instlmnt": "instalment",
    "instlmnts": "instalments", "repmts": "repayments", "repmt": "repayment",
    "pymnts": "payments", "txnsumm": "transaction summary",
    "xfr": "transfer", "xfrs": "transfers", "trf": "transfer", "transferss": "transfers",
    "chgs": "charges", "chrg": "charge", "chrgd": "charged",
    "amtfin": "amount financed", "incm": "income",
    "prft": "profit", "prfts": "profits", "earngs": "earnings", "revs": "revenue",
    "wkly": "weekly", "mnthly": "monthly", "mths": "months", "yrs": "years",
    "mtdpnl": "mtd pnl", "yoypnl": "yoy pnl", "rsk": "risk", "assmnt": "assessment",
    "assmt": "assessment", "assessmnt": "assessment", "assessmt": "assessment",
    "expns": "expense", "expnss": "expenses", "disp": "display",
    "repyments": "repayments", "infows": "inflows", "profitabilty": "profitability",
}
_REPORT_ALIASES = {
    "profibility": "profitability", "profibilty": "profitability",
    "cn": "can", "u": "you", "plzshow": "please show", "plsshow": "please show",
    "shome": "show me", "brn": "branch", "brchs": "branches", "segmnt": "segment",
    "segmts": "segments", "cst": "cost", "incme": "income", "incm": "income",
    "cir": "cost to income ratio", "cti": "cost to income", "costincome": "cost to income",
    "ctiratio": "cost to income ratio", "costinc": "cost to income", "npas": "npa",
    "pnlstatement": "profit and loss statement", "yoypl": "yoy pnl", "mtdpl": "mtd pnl",
    "repymnts": "repayments", "repaymnts": "repayments", "repaymnt": "repayment",
    "brwise": "branch wise", "segwise": "segment wise", "actbal": "account balance",
    "txnamt": "transaction amount", "txnvol": "transaction volume", "acctstmt": "account statement",
    "inflowsbyccy": "inflows by currency", "intrest": "interest", "brnchwise": "branch wise",
    "custprof": "customer profile", "custprofile": "customer profile",
    "netpos": "net position", "networth": "net worth", "yronyear": "yoy",
    "curbal": "current balance", "currbal": "current balance", "avlbal": "available balance",
    "lnoutstd": "loan outstanding", "custgrowth": "customer growth", "rmperf": "rm performance",
}
_REPORT_COMPOUNDS = (
    (r"\bc\s*/\s*i\b", "cost to income ratio"),
    (r"\bc[. /-]t[. /-]i(?:[. /-]r)?\b", "cost to income ratio"),
    (r"\bc[. /-]i[. /-]r\b", "cost to income ratio"),
    (r"\bcost\s*[/:-]\s*income\b", "cost to income"),
    (r"\bn[./ -]+p[./ -]+l(?:s)?\b", "npl"),
    (r"\bp[. /-]+n[. /-]+l\b", "pnl"),
    (r"\b(?:y[. /-]+o[. /-]+y)\b", "yoy"),
)
_REPORT_COMPOUNDS = tuple((re.compile(pattern), word) for pattern, word in _REPORT_COMPOUNDS)
_COMPOUNDS = (
    (r"\ba\s*/\s*c(?:ct)?s?\b", "account"),
    (r"\bo\s*/\s*s\b", "outstanding"),
    (r"\bp\s*(?:&|and|/)\s*l\b", "p&l"),
    (r"\b(?:n[. ]p[. ]l|non[ -]?performing loans?)\b", "npl"),
    (r"\b(?:high net worth individuals?|high net worth clients?)\b", "hni"),
    (r"\b(?:y[ /-]o[ /-]y|year[- ]on[- ]year)\b", "yoy"),
    (r"\b(?:m[ /-]t[ /-]d|month[- ]to[- ]date)\b", "mtd"),
    (r"\bwhat['’]s\b", "what is"),
    (r"\b(?:br|branch|brnch)[ -]?wise\b", "branch wise"),
    (r"\b(?:seg|segment)[ -]?wise\b", "segment wise"),
    (r"\b(?:dr\s+(?:and\s+)?cr|cr\s+(?:and\s+)?dr)\b", "credits and debits"),
    (r"\b(?:loan|loans)\s+o\.?s\b", "loan outstanding"),
    (r"\bover\s+due\b", "overdue"),
    (r"\bdeposits\s+(?=inflows?\b)", "deposit "),
    (r"\bb\s*/\s*w\b", "between"),
    (r"\b(?:bal|balance)\s+(?:in|on|for)\s+(?:my\s+)?(?:acc|acct|account)\b", "account balance"),
)
_COMPOUNDS = tuple((re.compile(pattern), word) for pattern, word in _COMPOUNDS)

# Index only public dictionary terms. No cache of staff input, names or IDs.
_WORDS = set(re.findall(r"[a-z]+", " ".join(PHRASES.values()))) | {
    "available", "utilization", "transaction", "customer", "interest", "credit",
    "assessment", "repayments", "delinquency", "financing", "income",
    "approved", "stats", "saving", "arrear", "finance", "increase", "decrease", "overdraft", "creditor", "yearly", "deposit",
    "lending", "receipt", "company", "balance", "settlement", "planning", "depositing",
    "crediting", "debiting", "clients", "client", "accounts", "branch", "current",
    "transfer", "transactions", "change", "report", "reports", "charges",
    "definition", "efficiency", "officer", "billing", "insurance", "mortgage",
    "taxes", "fees", "penalty", "metrics", "currency", "performance",
    "calculate", "explain", "difference", "meaning", "between",
    "affordability", "capacity", "repayment", "approval", "approve",
    "service", "disbursement", "segment", "payment", "charge", "primary",
    "overdue", "minimum", "maximum", "borrow", "salary", "monthly", "status",
}
_DELETIONS: dict[str, set[str]] = defaultdict(set)
for _word in _WORDS:
    if len(_word) >= 6:
        for _index in range(len(_word)):
            _DELETIONS[_word[:_index] + _word[_index + 1:]].add(_word)


def _repair(match: re.Match) -> str:
    word = match[0]
    if word in _ABBREVIATIONS:
        return _ABBREVIATIONS[word]
    if word in _WORDS or not 5 <= len(word) <= 20:
        return word
    # Only a unique one-edit suggestion is eligible. Never use a nearest
    # dictionary word merely because it ranks ahead of a distant alternative.
    candidates = set(_DELETIONS.get(word, ()))
    for index in range(len(word)):
        shortened = word[:index] + word[index + 1:]
        if shortened in _WORDS and len(shortened) >= 6:
            candidates.add(shortened)
        for option in _DELETIONS.get(shortened, ()):
            if option[index:index+1] != word[index:index+1] and option[:index] + option[index+1:] == shortened:
                candidates.add(option)
        swapped = word[:index] + word[index:index+2][::-1] + word[index+2:]
        if swapped in _WORDS and len(swapped) >= 6:
            candidates.add(swapped)
    if len(candidates) == 1:
        candidate = candidates.pop()
        if candidate[0] == word[0]:
            return candidate
    return word



# Split only recognized concatenations. Unverified identifiers, quoted values
# and words containing digits are never repaired into a source parameter.
_JOINED = {
    "".join(parts): " ".join(parts)
    for variants in PHRASES.values() for phrase in variants.split("|")
    if 2 <= len(parts := phrase.split()) <= 5 and all(part.isalpha() for part in parts)
}
_JOINED.update({
    "nplbybrnch": "npl by branch", "nplbybr": "npl by branch", "nplbrnch": "npl branch",
    "nplbyseg": "npl by segment", "branchwisenpl": "branch wise npl",
    "acctbalance": "account balance", "acctbals": "account balances",
    "lnbal": "loan balance", "acbalance": "account balance", "loanrepayments": "loan repayments",
    "loanemi": "loan instalment", "rskassessment": "risk assessment",
    "riskassessment": "risk assessment", "creditassessment": "credit assessment",
    "acctsumm": "account summary", "rmperf": "rm performance", "acctstatus": "account status",
})
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_SIMPLE = re.compile(r"(?<![\w-])[A-Za-z_]{3,48}(?![\w-])")
_BOUNDARIES = re.compile(r"[_\s]+")
_KNOWN = _WORDS | set(_ABBREVIATIONS) | {
    "show", "please", "fetch", "find", "get", "by", "per", "vs", "what", "is",
    "approve", "sanction", "close", "open", "explain", "wise", "and", "or"
}


def _separate(match: re.Match, *, extended: bool = False) -> str:
    original = match[0]
    lower = original.lower()
    if lower in _JOINED and lower not in _ABBREVIATIONS:
        return _JOINED[lower]
    if extended and lower not in _WORDS and lower not in _ABBREVIATIONS:
        if lower in _REPORT_ALIASES:
            return _REPORT_ALIASES[lower]
        if separated := split_joined(lower):
            return separated
    if "_" not in original and (original.islower() or original.isupper()):
        return original
    parts = _BOUNDARIES.split(_CAMEL.sub(" ", original).lower())
    if 2 <= len(parts) <= 6 and all(word in _KNOWN or (extended and word in PARTS) for word in parts):
        return " ".join(parts)
    return original


# A single request passes the same phrase through several agents. Never keep
# a process-wide cache of staff text or use normalized text as source data.
_routes: ContextVar[dict[str, str] | None] = ContextVar("routes", default=None)


@contextmanager
def routing_scope():
    local = {}
    token = _routes.set(local)
    try:
        yield
    finally:
        local.clear()
        _routes.reset(token)


def routing_text(text: str) -> str:
    cache = _routes.get()
    if cache is None:
        return _interpret(text)
    if text not in cache:
        cache[text] = _interpret(text)
    return cache[text]


def training_text(text: str) -> str:
    """Keep the fitted v3 training transform stable as the query vocabulary evolves."""
    return _interpret(text, extended=False)


def _interpret(text: str, *, extended: bool = True) -> str:
    """A disposable interpretation. Never apply this to a lookup or query parameter."""
    original = unicodedata.normalize("NFKC", text)
    # Suppress quoted filter literals during routing. Keep the original request
    # intact for actual filtering by the approved reporting layer.
    value = re.sub(r'"[^"]*"|\S+@\S+', " ", original)
    if extended:
        value = re.sub(r"(?<!\w)'[^']*'", " ", value)
        value = _SIMPLE.sub(lambda m: _separate(m, extended=True), value).casefold()
        for pattern, replacement in _REPORT_COMPOUNDS:
            value = pattern.sub(replacement, value)
    else:
        value = _SIMPLE.sub(_separate, value).casefold()
    for pattern, replacement in _COMPOUNDS:
        value = pattern.sub(replacement, value)
    value = re.sub(r"(?<![\w-])[a-z]+(?![\w-])", _repair, value)
    if extended:
        value = re.sub(r"(?<![\w-])[a-z]+(?![\w-])", lambda m: _REPORT_ALIASES.get(m[0], m[0]), value)
    return " ".join(value.split())

# Short prompts where multiple interpretations would produce materially
# different answers. No amount, staff identity or time range is filled in.
_AMBIGUOUS = (
    (r"(?:risk|credit risk|risk report|risk analysis|risk review)",
     "Which risk view do you mean? For a customer assessment, ask for a risk assessment.",
     ("c360-profile", "c360-credit-history", "crd-npl-branch", "ceo-npl-segment")),
    (r"interest(?: income)?", "Which interest measure do you mean?",
     ("c360-revenue", "hob-revenue-kpis", "cfo-gl-summary")),
    (r"(?:branch|branches|branch performance)", "Which branch measure should I use?",
     ("cfo-branch-profit", "agb-branch-deposits", "agb-top-inflow", "crd-npl-branch")),
    (r"(?:income|profits?|profit loss|p&l|pnl|earnings)", "Which financial view should I use?",
     ("ceo-yoy-pnl", "cfo-mtd-pnl", "cfo-branch-profit", "cfo-income-mix")),
    (r"(?:loan|loan details please|loan info|loan data|something about loans?)",
     "Which part of the loan should I check?",
     ("c360-loan-position", "c360-loan-repayment", "c360-delinquency")),
    (r"(?:payment|payments|paid|dues|due)", "Do you mean repayments, arrears or cash movements?",
     ("c360-loan-repayment", "c360-delinquency", "c360-txn-volume")),
    (r"(?:rm|manager|rms|managers|portfolio|relationship manager|rm portfolio)",
     "Do you mean a selected RM’s portfolio or a comparison across managers?",
     ("rm-account-stats", "rm-deposit-trend", "rm-loan-repayment", "rm-all-performance")),
    (r"(?:status|details|customer status|his status|her status)", "Which status should I check?",
     ("c360-profile", "c360-accounts", "c360-loan-position")),
    (r"(?:performance|performance report|ranking|leaderboard)", "What should I rank or compare?",
     ("rm-all-performance", "cfo-branch-profit", "agb-branch-deposits")),
    (r"(?:npl|npl ratio|bad loans|non performing)", "Do you want NPL by branch or by business segment?",
     ("crd-npl-branch", "ceo-npl-segment")),
    (r"(?:od|dr|cr|credit|debit|limit|limits)", "Which banking measure should I check?",
     ("c360-credit-utilisation", "c360-txn-volume", "c360-loan-position")),
    (r"(?:how much|how many|amount|current|his|hers|that|it|same|more|need|check|tell|data)",
     "Which report should I use? Choose one or add the measure you want.", ()),
    (r"(?:trend|history|movement|growth|month wise|monthly|over time)",
     "Which measure should I track over time?", ()),
)
_AMBIGUOUS = tuple((re.compile(pattern), question, ids) for pattern, question, ids in _AMBIGUOUS)
_UNAVAILABLE = re.compile(
    r"\b(?:exchange rate|fx rate|forex rate|deposit rate|loan rate|interest rates?|"
    r"atm locations?|nearest (?:bank|branch)|branch address|opening hours|"
    r"card (?:number|pin|cvv|expiry)|bank statement|account statement|"
    r"available balance|withdrawable balance|credit card balance|credit card limit|"
    r"employment status|customer occupation|salary history|credit approval status|"
    r"merchant payout|card charges|card fees?|bank fees schedule|current exchange|"
    r"credit status|debit card limit|loan eligibility certificate|credit card statement|"
    r"bank routing number|loan payoff quote|future (?:balances?|deposits?)|"
    r"forecast (?:deposits?|revenue|profit|balances?))\b"
)


def ambiguity(prompt: str, dashboard: str, previous: list[str]) -> tuple[str, tuple[str, ...]] | None:
    text = routing_text(prompt).strip(" ?.,!")
    if re.search(r"\b(?:acct|acnt|acc|a/c|cust|customer id|customer no)\s*(?:no|number|id)?[. :#=]+(?=[\w-]*\d)", prompt, re.I):
        return "Please identify the record explicitly with CIF or account number and its complete ID.", ()
    if re.search(r"(?<![\w-])\d{5,}(?![\w-])", prompt) and not re.search(
        r"\b(?:amount|above|below|over|under|than|at least|at most|balance between|"
        r"cif|account|mwk|usd|loan amount|salary)\s*[:=#]?\s*\d|[<>]=?\s*\d", text
    ):
        return "Is that a customer or an account? Enter the full CIF or account number and the measure.", ()
    if re.search(r"\bw/o\s+", text):
        return "What should I exclude? Give the exact field, for example excluding currency USD.", ()
    if _UNAVAILABLE.search(text):
        return "I cannot verify that figure from the approved reports. Which available measure should I use?", ()
    fragment = re.sub(r"^(?:(?:please|show|tell|check|find|get|me|display|give|the|need|want|my)\s+)+", "", text)
    fragment = re.sub(r"\s+(?:please|chart|graph|table)$", "", fragment)
    if previous and fragment in {"it", "that", "same", "more"}:
        return None
    if dashboard == "credit" and fragment in {"npl", "npl ratio"}:
        return None
    if fragment in {"profit", "p&l", "pnl"} and dashboard in {"ceo", "cfo"}:
        return None
    if fragment == "loan" and fragment != text and dashboard == "customer-360":
        return None
    for pattern, question, ids in _AMBIGUOUS:
        if pattern.fullmatch(fragment):
            return question, ids
    return None


def preview_language() -> dict:
    """Export public vocabulary only. Staff conversations never enter the corpus."""
    from app.services.banking_glossary import preview_glossary

    return {
        "abbreviations": dict(_ABBREVIATIONS),
        "joined": dict(_JOINED),
        "reportAliases": _REPORT_ALIASES,
        "compounds": [[p.pattern, v] for p, v in (*_REPORT_COMPOUNDS, *_COMPOUNDS)],
        "wordList": sorted(_WORDS),
        "known": sorted(_KNOWN | PARTS),
        "parts": sorted(PARTS),
        "anchors": sorted(ANCHORS),
        **preview_glossary(),
        "clarifications": [[pattern.pattern, question, list(ids)] for pattern, question, ids in _AMBIGUOUS],
    }
