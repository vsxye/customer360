"""Recognize complete measure/scope combinations before weak keyword matches.

These rules choose a catalog label only. Identifiers, time windows, permissions
and filters are resolved from the unmodified request by separate checks.
The same bounded token rules are exported to the portable demo.
"""

from __future__ import annotations

import re
import unicodedata

BRANCH = "branch branches office offices brnch outlet outlets"
RM = "rm rms manager managers mgr mgrs"
DEPOSITS = "deposit deposits casa savings"
REPAYMENT = "repayment repayments payment payments instalments installments collections"
BALANCE = "balances balance bal"
LEADER = "top leading leads lead best highest largest strongest biggest greatest most"
FEES = "fee fees feees commission commissions comms"
SEGMENT = "segment segments segmentwise seg segmnt"
LOW = "lowest bottom weakest smallest worst least fewest"
# Every group must have a hit. The last item excludes incompatible scopes.
RULES = [
    ("ceo-npl-segment", [SEGMENT, "loan loans lending", "bad nonperforming", "ratio share percent percentage proportion"], BRANCH),
    ("cfo-branch-profit", [BRANCH, "loss losses", "profit profitable earnings money"], "deposits customer"),
    ("cfo-mtd-pnl", ["pnl", "daily day movement moved", "month mtd"], BRANCH + " year"),
    ("hob-active-loans", ["loans loan", "active", "paid repaid collected repayments", "currency currencies month cutoff"], RM + " account client"),
    ("mkt-deposit-growth", ["retail", DEPOSITS, "month months monthly", "change changing changed changes movement difference"], BRANCH),
    ("crd-arrears-branch", [BRANCH, "principal", "interest", "overdue arrears past"], "npl penaltyfree"),
    ("agb-branch-deposits", [BRANCH, DEPOSITS, BALANCE, "combined total", LEADER], RM + " earnings hni inflow inflows"),

    ("c360-last-30", ["past last", "thirty 30", "days day", "into", "out"], RM + " loan loans"),
    ("c360-net-position", ["assets", "liability liabilities", "net minus deducting deduct subtracting subtract after"], RM + " bank branch"),
    ("c360-delinquency", ["loans loan", "overdue delinquent", "client customer borrower their his her"], BRANCH + " history portfolio principal amount"),
    ("c360-credit-history", ["history historical", "borrowing lending borrower", "outstanding instalments installments missed"], BRANCH + " portfolio"),
    ("c360-products", ["products holdings", DEPOSITS, "lending loans credit", "mix breakdown held own taken"], BRANCH + " retail"),
    ("c360-loan-repayment", ["pay paid paying repay repaid", "loan loans", "back", "month monthly time months"], RM + " portfolio clients customers borrowers"),
    ("ceo-yoy-pnl", ["income", "statement statements", "year annual yearly yoy", "ago previous last same earlier prior"], BRANCH + " revenue"),
    ("ceo-cost-income", [BRANCH, "spend spends spent costs cost", "earned earning earns income", "every each per"], RM + " customer loans loan"),
    ("cfo-mtd-pnl", ["income", "statement statements", "daily day movement moved", "month mtd"], BRANCH + " year"),
    ("cfo-income-mix", ["income revenue", "come comes coming", "from", "break split sources source breakdown down"], BRANCH + " client customer"),
    ("cfo-branch-profit", [BRANCH, "net", "result results profit", "income revenue", "expenses costs expense"], RM + " loans"),
    ("rm-all-performance", [RM, "all each every bankwide", "overview compare compares comparison bankwide"], BRANCH + " branchwise"),
    ("mkt-deposit-mix", ["retail", "mix breakdown down share percentages", "savings saving", "current", "term fixed"], BRANCH + " originations"),
    ("agb-top-inflow", [BRANCH, "money cash funds deposits", "incoming came coming received inflows inflow", LEADER], RM + " currency ccy"),
    ("agb-branch-deposits", [BRANCH, DEPOSITS, BALANCE + " total combined hold holds held", "order rank rankings ranking ranked"], RM + " credits inflow inflows dormant inactive"),
    ("c360-cross-border", ["cross across", "borders border", "funds money sent received payments transfers remittances"], BRANCH),
    ("c360-month-end", [BALANCE, "month monthly months", "closing close closed end ends"], RM + " branch branches retail portfolio"),
    ("ceo-cost-income", ["income", "spending spend spent costs expenses overhead overheads", "each every ratio share proportion percentage"], RM + " loan customer"),
    ("agb-inflow-by-account-currency", ["money cash funds deposit deposits", "incoming came coming received inflows inflow", "account accounts acct", "currency currencies ccy"], RM),
    ("agb-inflow-by-account-currency", ["inflow inflows", "ccy currency currencies", "account acct accounts"], RM + " customer"),
    ("agb-top-inflow", [BRANCH, DEPOSITS, "incoming inflows inflow coming", LEADER], RM + " account currency ccy"),
    ("rm-best-by-branch", ["relationship", "team", BRANCH, DEPOSITS, LEADER], "income revenue fees npl loan loans"),
    ("crd-arrears-branch", [BRANCH, "overdue arrears unpaid", "instalments installments repayments dues"], RM + " npl"),
    ("hob-revenue-kpis", [SEGMENT, "revenue", "kpi kpis measures metrics performance"], "customer rm branch"),
    ("cfo-income-mix", ["income revenue", FEES, "mix split sources source composition breakdown come comes"], "branch branches customer"),
    ("c360-products", ["products holdings offerings", DEPOSITS, "borrowed borrowing borrowings"], "rm manager branch"),

    (
        "rm-best-by-branch",
        [RM, BRANCH, LEADER, DEPOSITS],
        "profit losses loan loans npl arrears fees income",
    ),
    (
        "rm-account-stats",
        [RM, "account accounts acct accts", "status statuses state count counts many number"],
        "rank ranking dormant deposits",
    ),
    (
        "rm-all-performance",
        [RM, "team across performance", "scorecard scorecards"],
        "account loan deposits",
    ),
    ("rm-best-by-branch", ["manages managed", BRANCH, LEADER, DEPOSITS], RM),
    (
        "rm-loan-trend",
        [RM, "high", "worth", "loan loans", "growth growing trend"],
        "payments repayments",
    ),
    (
        "rm-deposit-trend",
        [RM, DEPOSITS, "trend history balances monthly"],
        "branch branches leading rank ranking borrowers",
    ),
    ("rm-loan-trend", [RM, "hni hnwi", "principal outstanding lending"], "payments repayments"),
    ("rm-loan-repayment", [RM, REPAYMENT, "loans loan lending"], "branch branches rank"),
    (
        "agb-branch-deposits",
        [BRANCH, DEPOSITS, BALANCE + " total combined", "rank ranking rankings ranked ranks"],
        RM + " credits inflow inflows dormant inactive",
    ),
    (
        "agb-inflow-by-account-currency",
        [
            "inflow inflows receipts credits",
            "currency currencies ccy",
            "account acct accounts",
            BRANCH,
        ],
        RM + " dormant",
    ),
    (
        "agb-inflow-by-account-currency",
        [
            BRANCH,
            DEPOSITS,
            "account accounts acct",
            "currency currencies ccy",
            "came received",
            "in into",
        ],
        RM + " credits receipts inflow inflows",
    ),
    (
        "agb-top-inflow",
        [BRANCH, DEPOSITS, "brought attracted received", "most highest top leading"],
        RM + " account currency",
    ),
    ("crd-npl-branch", [BRANCH, "nonperforming npl npls", "loan loans lending book"], SEGMENT),
    (
        "crd-arrears-branch",
        [BRANCH, "overdue late", "loan loans", REPAYMENT],
        RM + " penalties penalty",
    ),
    (
        "crd-loans-branch",
        [
            BRANCH,
            "loan loans financing lending",
            "originations originated booked disbursed financed funded",
        ],
        "overdue npl arrears deposits repayments",
    ),
    ("crd-arrears-branch", [BRANCH, "past overdue arrears", "penalties penalty"], "npl deposits"),
    (
        "ceo-large-exposure",
        ["exposures exposure", "cib corporate", "loan loans borrowers"],
        "branch branches",
    ),
    (
        "ceo-large-exposure",
        ["exposures exposure", LEADER + " biggest", "loan loans borrowers"],
        BRANCH + " cib corporate",
    ),
    ("ceo-npl-segment", ["npl npls nonperforming", SEGMENT], BRANCH),
    ("ceo-npl-segment", ["non", "performing", "loan loans", SEGMENT], BRANCH + " npl npls"),
    (
        "ceo-cost-income",
        [
            BRANCH,
            "expense expenses cost costs overhead",
            "income",
            "share percent ratio percentage",
        ],
        RM + " customer",
    ),
    (
        "hob-active-loans",
        [REPAYMENT, "loan loans", "active open", "received activity still"],
        RM + " customer client borrower",
    ),
    ("ceo-top-branches", [BRANCH, FEES, LEADER], RM + " " + LOW),
    (
        "ceo-bottom-branches",
        [BRANCH, FEES, LOW],
        RM + " " + LEADER,
    ),
    ("cfo-branch-profit", [BRANCH, "net", "profit profits"], "loss deposits"),
    ("cfo-branch-profit", [BRANCH, "profitability profitabilty profitable"], "deposits customer"),
    ("cfo-branch-profit", [BRANCH, "profit profits", "loss losses"], "segment year deposits"),
    (
        "cfo-mtd-pnl",
        ["month", "this current", "profit", "loss", "since start beginning"],
        "branch year",
    ),
    (
        "cfo-income-mix",
        [
            "income revenue",
            "composition components split",
            "ledger funded investment investments sources",
        ],
        "customer client",
    ),
    ("hob-revenue-kpis", [SEGMENT, "casa", "booked accrued", "interest"], "customer"),
    (
        "hob-deposit-trend",
        ["high", "net", "worth", DEPOSITS, "trend historical history"],
        RM + " retail",
    ),
    (
        "mkt-dormant-by-branch",
        ["dormant dormancy inactive", "account accounts acct accts deposits casa", BRANCH],
        "frozen individual names masked",
    ),
    (
        "mkt-retail-status",
        ["retail", "account accounts casa", "statuses status frozen dormant"],
        "branch branches",
    ),
    (
        "mkt-customer-growth",
        ["retail", "new newly created opened", "cifs cif clients customers"],
        "branch branches",
    ),
    (
        "mkt-customer-growth",
        [
            "retail",
            "customer customers cust cif cifs",
            "growth growing change",
            "base count number",
        ],
        BRANCH + " new created opened",
    ),
    (
        "mkt-deposit-growth",
        ["retail", DEPOSITS, "growth growing grown rose increased"],
        BRANCH + " customer mix",
    ),
    (
        "c360-products",
        ["products prods types", DEPOSITS, "loan loans lending credit", "held hold file"],
        RM + " offerings",
    ),
    (
        "c360-products",
        ["client customer borrower", DEPOSITS, "loan lending credit borrowing", "products offerings"],
        RM,
    ),
    (
        "c360-revenue",
        ["client customer borrower", "contribution contributed", "interest revenue fees fee"],
        RM,
    ),
    (
        "c360-loan-repayment",
        ["paying paid", "loans loan", "time trend monthly"],
        RM + " borrower posted received payments repayments",
    ),
    (
        "c360-net-position",
        [DEPOSITS, "loan loans debt liabilities", "subtract minus less"],
        RM + " branch",
    ),
    (
        "c360-delinquency",
        ["behind late", "loans loan", "payments instalments installments"],
        BRANCH + " history delinquency",
    ),
    (
        "c360-credit-history",
        ["loans loan", "past previously earlier", "taken borrowed held"],
        BRANCH + " payments overdue arrears",
    ),
    (
        "c360-credit-utilisation",
        ["credit facility", "used drawn", "limit available"],
        "branch exposure",
    ),
    ("c360-last-30", ["30d", "cash money txns transactions"], BRANCH),
    (
        "c360-loan-repayment",
        ["posted received paid", REPAYMENT, "loan loans borrower"],
        RM + " active",
    ),
    (
        "c360-delinquency",
        ["delinquency delinquent", "loan loans borrower"],
        "historical history branch branches",
    ),
    (
        "c360-cross-border",
        ["international overseas foreign intl", "transfer transfers remittances xfers"],
        "branch branches",
    ),
    (
        "c360-digital-channels",
        ["transaction transactions txn txns", "channel channels"],
        "branch branches",
    ),
    (
        "c360-last-30",
        ["past last", "30 thirty", "day days", "cash money transactions txns"],
        "loans lending",
    ),
    ("c360-loan-position", ["how", "much", "owe owes"], "arrears branch branches overdue"),
    (
        "c360-profile",
        ["customer cust client borrower", "risk rsk", "rating tier grade"],
        "assessment assess simulation",
    ),
]
# Treat coordinated categories as one subject, preserving true multi-report requests.
COORDINATED = (
    r"\b(?:fees? and commissions?|commissions? and fees?|principal and interest|"
    r"(?:sent or received|received or sent|send or receive|incoming and outgoing)|"
    r"(?:rising or falling|up or down|expanding or shrinking|growing or declining)|"
    r"(?:income|revenue) and fees?|and (?:what|how) (?:much|many) (?:is|are) overdue|"
    r"and (?:by )?(?:the )?(?:account )?currency|"
    r"overdue amounts and penalties|booked and accrued|casa and (?:time|term) deposit|"
    r"deposit and (?:lending|loan|credit|borrowing) products|branch and account currency|"
    r"loan currency and month|interest and fee|in and out|"
    r"active,? dormant and frozen|investment,? interest and non[- ]funded income|"
    r"deposits? (?:and|&) (?:loans?|lending|credit)|fees? (?:and|\+) comms|"
    r"profit and loss|profit and which [^,;]{0,28}loss|used vs available|transfers? both ways|"
    r"(?:casa and term deposits|income and costs|income and expenses|earnings and expenses)|"
    r"customers?,? deposits? and loans?|and what (?:came in|went out)|"
    r"active,? dormant,? frozen (?:and|or) inactive|"
    r"(?:savings,? current and term accounts|,? with percentages)|"
    r"outstanding balances? and missed instal+ments?|"
    r"p and l|casa and term|and which (?:made|ran|operated)|branch and ccy|"
    r"more or less|"
    r"(?:instalments|installments|payments),? and by how long)\b|"
    r",\s*(?=(?:including|for each|broken out by|(?:measured|expressed) in|what (?:share|percentage)|"
    r"split by|keep currenc(?:y|ies) separate|month by month|monthly|daily|how much was repaid|"
    r"(?:leave out|excluding) frozen accounts)\b)|"
    r"\bin vs out\b,?|\b(?:for|at|in) (?:each|every) branch,|\bbranch by branch,"
)
SPLIT = r"\b(?:along with|and|or|also|versus|vs|then|plus|excluding|except|without|not|ignore|instead|both)\b|[,;&+]"
# Drop only the trailing appearance command. A comma between two measures
# still blocks a singular shortcut. These expressions are shared with JS.
IGNORE = (
    r'"[^"]*"|\s+(?:where(?!\s+(?:our |the )?[^;=<>]{1,75}\b(?:come|came|comes|coming) from\b)|whr|filter by)\b.*$'
    r"|,\s*(?:(?:show|hide) (?:the )?(?:value labels|legend|grid|labels)"
    r"|use (?:an? )?[a-z]+ gradient)\s*[.!?]*$"
)
_INDEX = [
    (wid, [frozenset(x.split()) for x in groups], frozenset(exclude.split()))
    for wid, groups, exclude in RULES
]


def report_context(text: str) -> str:
    """Return a strong, singular match. On conflict use the standard planner."""
    clean = unicodedata.normalize("NFKC", text).casefold()
    clean = re.sub(IGNORE, " ", clean)
    # "In local currency" specifies the unit, not a request to split results by currency.
    clean = re.sub(r"\b(?:in|as|using) (?:the )?local currency(?: terms)?\b", "lcy", clean)
    clean = re.sub(r"\bp (?:and|&) l\b", "pnl", clean)
    clean = re.sub(r"\bmonth by month\b", "monthly", clean)
    clean = re.sub(r"\bday by day\b", "daily", clean)
    if re.search(r"\bdormant\b", clean):
        clean = re.sub(r",?\s+(?:leave out|excluding) frozen accounts?\b", "", clean)
    if re.search(SPLIT, re.sub(COORDINATED, " ", clean)):
        return ""
    # Only the registered ratio uses a strict >90 cutoff and disbursed value.
    # Do not reinterpret DPD counts or alternate classification thresholds.
    if (re.search(r"\b(?:share|proportion|ratio|percentage|percent)\b", clean)
            and re.search(r"\bdisburs(?:ed|ements?)\b", clean)
            and re.search(r"\b(?:over|more than|above)\s+(?:90|ninety)\s+days?\s+(?:past due|overdue|late)\b", clean)):
        branch = bool(re.search(r"\bbranch(?:es)?\b", clean))
        segment = bool(re.search(r"\bsegments?\b", clean))
        if branch != segment:
            return "crd-npl-branch" if branch else "ceo-npl-segment"
    words = set(re.findall(r"[a-z0-9]+", clean))
    candidate = ""
    for wid, required, excluded in _INDEX:
        if (
            not words.isdisjoint(required[0])
            and words.isdisjoint(excluded)
            and all(not words.isdisjoint(group) for group in required[1:])
        ):
            if candidate and candidate != wid:
                return ""
            candidate = wid
    return candidate


def desk_context(desk: str, question: str) -> str:
    """Use the active portfolio for an implied owner, not for an explicit customer."""
    text = re.sub(IGNORE, " ", question.casefold())
    # One introductory topic followed by a descriptive clause is common in speech.
    # Only absorb a comma after a known scope, never between arbitrary reports.
    text = re.sub(r"\b(?:my|our) own (book|portfolio)\b", r"my \1", text)
    text = re.sub(r"\b(book|portfolio|hni clients|high net worth clients),\s*", r"\1 ", text)
    text = re.sub(r"\b(casa balances|deposits),?\s+(?:this|current) year (?:vs|versus|against) (?:the )?(?:previous|prior|last) (?:two|2)\b", r"\1 trend", text)
    if re.search(SPLIT, re.sub(COORDINATED, " ", text)):
        return ""
    tokens = set(re.findall("[a-z]+", text))
    if tokens & {"branch", "branches", "customer", "borrower", "individual", "cif", "client"}:
        return ""
    if desk == "rm":
        owner = re.search(
            r"\b(?:(?:my|our|this) (?:book|portfolio|clients|customers|borrowers)|"
            r"(?:i|we) (?:have|manage|oversee|handle)|(?:my|our) (?:high net worth|hni))\b", text
        )
        if owner:
            if tokens & {"account", "accounts"} and tokens & {"status", "statuses"}:
                return "rm-account-stats"
            if tokens & {"deposits", "deposit", "casa"} and tokens & {"trend", "closing", "monthly", "history", "moved", "movement"}:
                return "rm-deposit-trend"
            if tokens & {"principal", "outstanding"} and tokens & {"hni", "worth", "hnwi"}:
                return "rm-loan-trend"
            if tokens & {"loan", "loans", "lending"} and (
                tokens & {"payments", "paymnts", "repaymnts"} or re.search(r"\b(?:pay|paying|paid) back\b", text)
            ):
                return "rm-loan-repayment"
    if desk == "rm" and tokens & {"loans", "loan", "lending"}:
        if tokens & {"repayment", "repayments", "instalments", "installments", "paybacks", "collections"}:
            if re.search(r"\b(?:my|our|this) (?:book|portfolio|clients|customers|borrowers)\b", text):
                return "rm-loan-repayment"
    if desk == "head-of-business" and not tokens.intersection({"rm", "rms", "manager", "marketing", "retail"}):
        if tokens & {"casa", "deposit", "deposits"} and tokens & {"trend", "months", "movement", "movements", "growing", "expanding", "shrinking", "declining"}:
            return "hob-deposit-trend"
    return ""


def preview_rules():
    return {"rules": RULES, "ignore": IGNORE, "coordinated": COORDINATED, "split": SPLIT}
