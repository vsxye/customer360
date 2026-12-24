"""Closed report vocabulary shared by the staff planner and the portable preview.

Each pattern denotes one already-approved report on the selected desk. The
generator expands the same phrase parts offline. The running application
retains only the phrase components. Neither a guessed operation nor a lookup
parameter can come from this matcher.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from itertools import product

# Requests for report names, not commands to mutate the dashboard. Prefixes
# and suffixes are matched as complete words at the edges of the request.
PREFIXES = (
    "",
    "show",
    "show me",
    "show us",
    "get",
    "get me",
    "find",
    "find me",
    "fetch",
    "fetch me",
    "pull",
    "pull up",
    "bring up",
    "display",
    "list",
    "let me see",
    "let us see",
    "look up",
    "open",
    "bring me",
    "give me",
    "i need",
    "i want to see",
    "i need to see",
    "i want to check",
    "i need to review",
    "i would like to see",
    "i'd like to see",
    "can i see",
    "can we see",
    "can you show",
    "can you show me",
    "can you pull",
    "can you bring up",
    "can you get me",
    "can you find",
    "can you display",
    "can you pull up",
    "could you pull",
    "could you show me",
    "could you show",
    "could i see",
    "could we see",
    "could you get",
    "would you show me",
    "would you pull up",
    "please show",
    "please get",
    "please show me",
    "please bring up",
    "please pull",
    "please display",
    "please find",
    "please list",
    "pls",
    "plz",
    "can i get",
    "can u pull up",
    "can u get me",
    "need",
    "need to see",
    "need to check",
    "want to see",
    "let's check",
    "let's look at",
    "shw",
    "shw me",
    "pls show",
    "pls get",
    "plz pull",
    "can u show",
    "can u show me",
    "can u get",
    "could u pull",
    "lemme see",
    "gimme",
)
SUFFIXES = (
    "",
    "as a table",
    "in a table",
    "in table format",
    "in tabular form",
    "in tabular format",
    "as a grid",
    "on the dashboard",
    "on my dashboard",
    "on the canvas",
    "in a widget",
    "in a report",
    "in one view",
    "for review",
    "for my review",
    "for the meeting",
    "for the briefing",
    "for our meeting",
    "for the team meeting",
    "for a quick check",
    "please",
    "pls",
    "plz",
)


# Alternatives occupy one grammatical slot. Keep accounting concepts apart:
# outstanding stock vs posted flows, past dues vs NPL, and retail vs HNI.
def _combine(*choices: str) -> set[str]:
    return {" ".join(group) for group in product(*(part.split("|") for part in choices))}


_CLIENT = (
    "for this customer|for this client|for the selected customer|for the selected client|"
    "for the current customer|for the current client|for this relationship"
)
_MONTHLY = "each month|by month|month by month|over time|across months|by reporting month"
_BRANCH = (
    "by branch|per branch|for each branch|at each branch|across branches|by office|"
    "per office|by location|by brnch|branch wise"
)
_SEGMENT = (
    "by segment|per segment|for each segment|by business segment|across segments|"
    "by customer segment|by business line|segment wise|by seg"
)
_RM = (
    "for this rm|for the selected rm|for this relationship manager|for the selected manager|"
    "in this rm book|in this portfolio|for the selected relationship manager"
)
_RETAIL = "retail|retail customer|personal banking|retail banking"
_HNI = "hni|hnwi|high net worth|high net worth customer|wealth segment"
_BAD_SHARE = (
    "npl ratio|npl ratios|bad loan share|share of bad loans|nonperforming loan ratio|"
    "non performing loan percentage|share of non performing loans|nonperforming loan share|"
    "non performing loans|npl|npl percentage|npl share|npls|nonperforming loans"
)
_FEES = "fees and commissions|fee income|fees|fee and commission income|net fees and commissions|fees and commission"
_INFLOW = "deposit inflows|incoming deposits|deposit receipts|inward credits|funds credited|deposit credits"
_PORTFOLIO = "portfolio|managed portfolio|rm portfolio|relationship manager portfolio"


# A shorthand request must identify one report within its desk even in the
# absence of a prefix, date or request verb. Avoid ambiguous terms like "loans".
_SHORT = {
    "c360-accounts": "acct balances|account balances|accts and bals|balances on deposit|balances by account|linked deposit accounts|acct bals",
    "c360-month-end": "monthly closing balances|month end balances|monthly balance history|month end deposit balances",
    "c360-loan-position": "remaining principal|loan position|loan outstanding|outstanding loan amount|unpaid loan principal|loan balance|ln bal",
    "c360-loan-repayment": "monthly loan repayments|loan repayments|monthly payments on loans|paid loan instalments|loan pmts",
    "c360-revenue": "revenue contribution|fees and commissions|relationship income|customer revenue|customer fee income",
    "c360-products": "product holdings|banking products held|bank products held|products held|product portfolio",
    "c360-last-30": "recent daily cash flow|recent credits and debits|daily inflows and outflows|recent daily activity",
    "c360-txn-volume": "monthly cash flow|monthly cashflow|monthly money in and out|transaction volume|monthly cash turnover",
    "c360-digital-channels": "payment channel mix|transactions by channel|digital channel usage|txns by channel|channels used",
    "c360-profile": "customer profile|kyc status|assigned rm|customer since|customer tenure|relationship tenure|risk rating",
    "c360-net-position": "net financial position|net position|deposits minus loans|assets minus liabilities|savings less debt",
    "c360-delinquency": "days past due|dpd|loan arrears|loan delinquency|days overdue|overdue loan balances",
    "c360-credit-history": "recorded loan history|historical loan positions|loan account history|dpd history|loan history",
    "c360-cross-border": "cross border payments|cross border transfers|international transfers|overseas remittances",
    "c360-credit-utilisation": "credit utilisation|credit utilization|credit used|facility usage|credit line usage|limit usage",
    "ceo-yoy-pnl": "pnl|p&l|profit and loss|yoy earnings|yoy profit|annual profit comparison|year over year profit comparison",
    "ceo-cost-income": "cir|cost income ratio|costs over income|cost to income by branch|expense to income ratio|operating efficiency ratio",
    "ceo-top-branches": "best fee earners by branch|top fee earning branches|highest fee branches|top commission branches",
    "ceo-bottom-branches": "weakest branches for fee income|lowest fee earning branches|lowest fee branches|bottom commission branches",
    "ceo-npl-segment": "segment npl|segment npls|npl split by segment|bad loans by segment|npl by customer type",
    "ceo-large-exposure": "largest borrowers|large loan exposure|large exposures|largest exposures|biggest corporate borrowers|largest loan exposures by ccy",
    "cfo-mtd-pnl": "profit and loss movement|pnl movement|p&l movement|daily gl movement in earnings|profit so far this month",
    "cfo-income-mix": "revenue and fee composition|sources of income|income composition|income by type|revenue by type",
    "cfo-branch-profit": "profitable branches|net profit for each branch|profit per location|branch p&l|branch pnl",
    "cfo-gl-summary": "general ledger overview|gl category totals|gl overview|gl kpi summary|nim|net interest margin and gl balances",
    "rm-account-stats": "rm account stats|rm account statistics|managed account counts|rm accounts by status|account status split",
    "rm-deposit-trend": "rm deposit trend|rm monthly deposit balances|deposit trend|monthly deposit history|monthly deposits",
    "rm-loan-trend": "rm hni loan trend|monthly hni loans|hni loan book trend|hni loan balances|hni loans by month",
    "rm-loan-repayment": "rm loan repayments|loan repayment trend|loan payments by month|monthly collections|loan collections",
    "rm-best-by-branch": "deposit leaders by branch|best deposit rm per branch|branch wise deposit leaders|top deposit rm in each branch",
    "rm-all-performance": "rm performance|relationship manager performance|compare rms|compare relationship managers|performance of all rms",
    "hob-revenue-kpis": "net interest|net interest revenue|total revenue and net interest|revenue kpis|segment interest income",
    "hob-deposit-trend": "yearly hni deposits|deposit trend for hnis|annual hnwi deposit growth|hni deposit comparison",
    "hob-active-loans": "collections against active loans|repayments against active loans|active loan collections|active loan repayments",
    "mkt-customer-growth": "retail customer growth|monthly retail signups|retail client growth|new retail customers|retail acquisition trend",
    "mkt-deposit-mix": "retail deposit composition|retail deposits by type|mix of retail deposits|retail product shares by deposit",
    "mkt-retail-status": "retail status counts|active vs dormant retail accounts|retail account activity status|status of retail accounts",
    "mkt-deposit-growth": "retail deposit growth trend|growth in retail balances|monthly retail deposits|trend in retail deposit balances",
    "mkt-dormant-by-branch": "dormancy by branch|branch dormancy counts|dormant accounts per location|dormant accounts branchwise",
    "mkt-dormant-accounts": "dormant accounts|dormant deposit accounts|list of dormant accounts|dormant account balances",
    "crd-npl-branch": "branch npl|branch npls|npl split by branch|bad loans by branch|npl branchwise",
    "crd-arrears-branch": "branch arrears summary|arrears summary by branch|branch arrears totals|arrears branchwise",
    "crd-loans-branch": "loans by branch|branch loan bookings|lending by branch|loan amounts by branch|loans financed branchwise",
    "agb-top-inflow": "top inflow branches|largest deposit inflow branches|leading branches by inflow|top branches by credits",
    "agb-branch-deposits": "branch deposits|branch deposit ranking|deposit ranking by branch|branch deposit balances|deposits by branch",
    "agb-inflow-by-account-currency": "inflow by ccy|credits by account currency|deposit inflow by currency|deposit inflow by account currency",
}


def _vocabulary() -> dict[str, set[str]]:
    """Compose reviewed metric phrases, keeping mixed or compound requests out."""
    return {
        "c360-accounts": _combine(
            "balances by account|linked deposit accounts|funds held in each account|"
            "deposit account balances|balances in linked accounts|accounts and balances|"
            "account balance breakdown|funds on deposit|acct balances|acct bals",
            _CLIENT,
        )
        | _combine(
            "this customer's|this client's|the customer's|the client's",
            "linked accounts|account balances|deposit accounts|savings balances|deposit balances",
        ),
        "c360-month-end": _combine(
            "month end balances|month end deposit balances|monthly closing balances|"
            "monthly deposit history|balances at month close|end of month account balances|"
            "monthly closing deposits|deposit balances at month end|month end acct bals|"
            "month end balance history",
            _CLIENT,
        )
        | _combine(
            "account balances|deposit balances|funds on deposit",
            "at each month end|at month close|by month",
        ),
        "c360-loan-position": _combine(
            "remaining loan balance|loan amount outstanding|unpaid loan principal|"
            "balance left to repay|loan position|remaining debt|outstanding loan balances|"
            "unpaid loan balances|outstanding borrowings|loan principal still owed|"
            "loan outstanding|loan balance|ln bal",
            _CLIENT,
        )
        | _combine(
            "remaining|outstanding|unpaid",
            "principal on loans|loan principal|loan debt|loan balance",
        ),
        "c360-loan-repayment": _combine(
            "posted loan payments|loan repayments made|amounts repaid on loans|"
            "paid instalments|loan repayment totals|payments against loans|"
            "money paid back on loans|loan instalments received|loan pmts|ln repymts",
            _MONTHLY,
        )
        | _combine("monthly loan payments|monthly repayments|posted loan instalments", _CLIENT),
        "c360-revenue": _combine(
            "fee and interest contribution|revenue contribution|fee income|fees and commissions|"
            "account revenue|interest contribution|revenue earned|interest and fees earned|"
            "booked and accrued interest|fee contribution|relationship income",
            _CLIENT,
        )
        | _combine(
            "income|revenue|fee income|interest and fees",
            "from this customer|from this client|from the selected customer",
        ),
        "c360-products": _combine(
            "deposit and loan products|products held|banking products|deposit and lending products|"
            "product holdings|product portfolio|banking product mix|products in use|"
            "accounts and loan products|bank products held",
            _CLIENT,
        )
        | _combine(
            "products held by|banking products used by",
            "this customer|this client|the selected client",
        ),
        "c360-last-30": _combine(
            "cash flow|cash movements|credits and debits|daily inflows|daily outflows|"
            "daily cash flow|money in and out|funds received and spent|net cash flow|"
            "daily account activity|cash coming in and going out",
            "for the last thirty days|over the last thirty days|for the past thirty days|"
            "over the past thirty days|in the last thirty days|in the past thirty days",
        )
        | _combine(
            "recent daily cash flow|daily inflows and outflows|recent credits and debits", _CLIENT
        ),
        "c360-txn-volume": _combine(
            "monthly cash flow|monthly inflows and outflows|monthly money in and out|"
            "monthly cash turnover|monthly cash movements|monthly credits and debits|"
            "monthly inflow totals|monthly outflow totals|monthly net cash flow|monthly cashflow",
            _CLIENT,
        )
        | _combine(
            "cash coming in and going out|money in and out|cash flow|credits and debits", _MONTHLY
        ),
        "c360-digital-channels": _combine(
            "transactions by channel|payment channel mix|digital banking usage|channels used|"
            "channel activity|transaction channel split|payment channels|transaction channels|"
            "channel usage|txns by channel|banking channel breakdown",
            _CLIENT,
        )
        | _combine(
            "payment channels used by|transaction channels used by", "this customer|this client"
        ),
        "c360-profile": _combine(
            "customer profile|assigned relationship manager|verification status|risk category|"
            "registered branch|customer classification|kyc status|banking relationship details|"
            "customer details|recorded risk rating|assigned rm|home branch",
            _CLIENT,
        )
        | _combine(
            "the client's|this customer's|the customer's",
            "profile|risk grade|kyc status|assigned manager",
        ),
        "c360-net-position": _combine(
            "net position|net financial position|assets and liabilities|assets less liabilities|"
            "deposits minus loans|deposits less outstanding loans|overall net balance|"
            "assets minus liabilities|net asset position|savings less debt|holdings and debt",
            _CLIENT,
        ),
        "c360-delinquency": _combine(
            "loan arrears|days past due|missed payments|overdue loan amounts|missed instalments|"
            "past due loans|late loan payments|days overdue|loan delinquency|unpaid instalments|"
            "dpd|late repayment count",
            _CLIENT,
        ),
        "c360-credit-history": _combine(
            "recorded loan history|historical loan balances|previous loan positions|"
            "historical loan snapshots|loan status history|loan arrears history|"
            "historical missed payments|loan performance history|historical overdue days|"
            "past borrowing records|loan account history|dpd history",
            _CLIENT,
        ),
        "c360-cross-border": _combine(
            "international transfers|international payments|foreign remittances|overseas payments|"
            "payments abroad|transfers abroad|foreign transfers|international remittances|"
            "cross border payments|cross border transfers|overseas remittances",
            _CLIENT,
        ),
        "c360-credit-utilisation": _combine(
            "credit utilisation|credit utilization|credit facility usage|credit limits used|"
            "limit usage|limits consumed|drawn credit|credit line utilisation|"
            "facility utilisation|credit used|unused credit limits|credit utilisation rate",
            _CLIENT,
        ),
        "ceo-yoy-pnl": _combine(
            "year on year|year over year|annual|yearly|yoy|year to year",
            "profit and loss comparison|profit vs loss|pnl comparison|p&l comparison|"
            "earnings comparison|income statement comparison|profit and loss|pnl|p&l",
        )
        | _combine(
            "earnings|profit and loss|income statement|pnl|p&l",
            "year over year|year on year|compared with last year|versus the previous year|yoy",
        ),
        "ceo-cost-income": _combine(
            "cost to income ratio|cost income ratio|costs as a share of income|"
            "operating cost to income ratio|expense to income ratio|costs relative to income|"
            "expenses as a percentage of income|cost over income|operating efficiency ratio|cir",
            _BRANCH,
        )
        | _combine(
            "branch|branch level|branch wise|operating",
            "cost to income|cost income ratio|efficiency ratio|expenses versus income",
        )
        | {
            "cost to income",
            "cost to income ratio",
            "expenses over income",
            "costs as a share of income",
        },
        "ceo-top-branches": _combine(
            "top branches by|top five branches by|leading branches by|best branches by|"
            "branches with the highest|branches earning the most|locations with the most|"
            "branches making the most|branches with the strongest|top branches ranked by",
            _FEES,
        )
        | _combine(
            "top|leading|highest earning",
            "fee branches|branches for fee income|branches for commission",
        ),
        "ceo-bottom-branches": _combine(
            "bottom branches by|bottom five branches by|lowest ranked branches by|worst branches by|"
            "branches with the lowest|branches earning the least|locations with the least|"
            "branches making the least|branches with the weakest|bottom branches ranked by",
            _FEES,
        )
        | _combine(
            "bottom|trailing|lowest earning",
            "fee branches|branches for fee income|branches for commission",
        ),
        "ceo-npl-segment": _combine(_BAD_SHARE, _SEGMENT)
        | _combine(
            "segment|business segment|segment wise",
            "npl ratio|bad loan share|non performing loans|npls",
        ),
        "ceo-large-exposure": _combine(
            "biggest|largest|top|highest|major|most significant|five largest|five biggest|biggest single",
            "corporate loan exposures|borrower exposures|cib borrower exposures|"
            "corporate lending exposures|cib loan exposures|corporate borrower exposures|"
            "loan exposures|credit exposures|commercial borrower exposures|"
            "corporate borrowing positions|loan exposures by currency|borrower exposures per currency",
        )
        | _combine(
            "corporate borrowers|clients|borrowers|cib clients|corporate clients",
            "with the most debt|with the biggest loans|with the largest outstanding loans|"
            "with the highest credit exposure|with the largest loan balances",
        )
        | {"large loan exposures", "big ticket corporate loans", "largest corporate borrowers"},
        "cfo-mtd-pnl": _combine(
            "month to date|mtd|daily|day by day|day wise|cumulative monthly",
            "pnl|p&l|profit and loss|pnl movement|profit and loss movement|earnings movement|"
            "income statement movement|change in earnings|profit movement|change in profit",
        )
        | _combine(
            "profit movement|earnings|profit and loss|p&l|pnl",
            "month to date|this month so far|mtd",
        ),
        "cfo-income-mix": _combine(
            "income|revenue|earnings|bank income|bank revenue|fee income|non funded income",
            "mix|breakdown|composition|split|by category|by source|distribution|by revenue stream",
        )
        | _combine(
            "share of|breakdown of|composition of|split of",
            "income sources|revenue streams|interest and fee income|fee and interest income",
        ),
        "cfo-branch-profit": _combine(
            "profitability|profit|profits|net earnings|net result|profit and loss|income and expenses|"
            "net profit|net income|earnings after expenses|pnl|p&l",
            _BRANCH,
        )
        | _combine(
            "branch|branch level|branch wise",
            "profits|profitability|net income|net profit|net result",
        ),
        "cfo-gl-summary": _combine(
            "ledger|gl|general ledger|general ledger category|gl category|bank ledger",
            "balances|indicators|kpis|reporting totals|summary|highlights|snapshot|"
            "key figures|key metrics|performance indicators|summary figures",
        )
        | {
            "net interest margin ratio",
            "net interest margin",
            "nim ratio",
            "gl category kpi summary",
        },
        "rm-account-stats": _combine(
            "account counts by status|account statistics|account status breakdown|account status counts|"
            "account activity breakdown|accounts by status|managed account counts|"
            "account status split|active and dormant account counts|account totals by status",
            _RM,
        )
        | _combine(
            _PORTFOLIO, "account stats|account counts|account status mix|account statistics"
        ),
        "rm-deposit-trend": _combine(
            "monthly deposit balances|deposit trend|month end balances|deposit history|"
            "monthly casa deposits|closing deposit balances|historical deposits|deposit balance trend|"
            "deposit book over time|monthly deposit totals|monthly deposits",
            _RM,
        )
        | _combine(_PORTFOLIO, "deposits by month|deposit trend|deposit history|monthly deposits"),
        "rm-loan-trend": _combine(
            "hni loan trend|hni loan portfolio history|hni loans outstanding|monthly hni balances on loans|"
            "hni loan principal trend|hni loan balances|monthly hni outstanding principal|"
            "high net worth loan trend|hni loan balance history|hnwi loan book trend",
            _RM,
        )
        | _combine(
            "rm|manager|relationship manager",
            "hni lending history|hni loans by month|hni loan trend",
        ),
        "rm-loan-repayment": _combine(
            "loan repayments|loan collections|posted loan payments|loan payment trend|"
            "monthly loan collections|loan account credits|loan credit activity|"
            "loan repayments received|loan payments by month|loan repayment trend|loan pmts",
            _RM,
        )
        | _combine(_PORTFOLIO, "loan payments|loan repayments|loan collections|loan credits"),
        "rm-best-by-branch": _combine(
            "top deposit rm|leading rm by deposits|rm with the largest deposit book|"
            "top rm by deposit balance|manager with the highest deposits|best rm by deposits|"
            "rm deposit leader|deposit leader among managers|relationship manager with the most deposits",
            _BRANCH,
        )
        | _combine("branch wise|branch level", "top rm by deposits|leading rm by deposit balance"),
        "rm-all-performance": _combine(
            "rm|relationship manager|bank wide rm|bank wide relationship manager",
            "scorecard|performance comparison|performance summary|performance overview|"
            "portfolio comparison|performance figures|performance table|portfolio performance|"
            "performance report|performance breakdown",
        )
        | _combine(
            "performance of|scorecards for|portfolio comparison for",
            "all managers|all rms|all relationship managers|our relationship managers",
        ),
        "hob-revenue-kpis": _combine(
            "interest contribution|interest earned|interest results|net interest|"
            "revenue and net interest|net interest and revenue|net interest earned|"
            "booked and accrued interest|interest income|interest components|net interest contribution",
            _SEGMENT,
        )
        | _combine(
            "segment|business segment",
            "net interest|interest figures|interest contribution|interest components",
        ),
        "hob-deposit-trend": _combine(
            _HNI,
            "deposit trend|deposit growth|deposit balances over time|deposit history|"
            "deposit comparison|historical deposit balances|annual deposits|"
            "annual deposit balances|casa balances over time|casa history|casa balance trend|"
            "deposit balances year over year|deposit balance movement|deposit balance history",
        )
        | _combine(
            "annual deposit trend|deposit history|deposit balances over time|casa balance trend",
            "for affluent customers|for high net worth clients|for hni customers|for the wealth segment",
        ),
        "hob-active-loans": _combine(
            "repayments|payments|actual payments|instalments paid|repayments received|"
            "collections|posted repayments|amounts paid|amounts repaid|payments received",
            "on active loans|for active loans|on open loans|on live loans|on loans still open|"
            "on active credit facilities|on active loan accounts|on loans still active",
        )
        | _combine(
            "active loan|open loan|live loan",
            "payments|repayments|collections|repayment totals|instalments received",
        ),
        "mkt-customer-growth": _combine(
            "new retail customers|retail signups|new retail clients|retail customers added|"
            "new customer registrations|retail client additions|new client registrations|"
            "new retail customer records|retail customers onboarded|new retail cifs",
            _MONTHLY,
        )
        | _combine(
            "retail|retail customer|retail client",
            "growth by month|monthly growth|acquisition trend|onboarding trend|additions over time",
        ),
        "mkt-deposit-mix": _combine(
            _RETAIL,
            "deposit mix|deposit breakdown by product|deposit product shares|deposit portfolio split|"
            "deposits by product|deposit composition|deposit mix by product|"
            "deposit shares by product|deposit split by account type|deposit split by product|"
            "deposit distribution|share by deposit type|deposit composition by product|"
            "savings versus current deposits|deposit product mix",
        )
        | _combine(
            "deposits split by product|current savings and term deposit shares",
            "for retail clients|for retail customers",
        ),
        "mkt-retail-status": _combine(
            _RETAIL,
            "accounts by status|account status split|account status counts|account status mix|"
            "accounts split by activity|account status summary|active versus dormant accounts|"
            "active and dormant accounts|account activity categories|account counts by status|"
            "account activity split|account status breakdown|active and inactive accounts|"
            "activity status by account count|account status distribution",
        )
        | _combine(
            "active versus dormant|active and dormant|active vs inactive",
            "retail accounts|retail account counts",
        ),
        "mkt-deposit-growth": _combine(
            _RETAIL,
            "deposit balances over time|deposit growth|deposit growth trend|deposit trends|"
            "deposit movement|deposit change by month|deposit balance movement|monthly balances|"
            "deposit balance history|monthly deposit totals|month end deposit trend|"
            "deposit changes|deposit growth by month|deposit trend|deposit balances by month",
        )
        | _combine(
            "monthly growth in|monthly change in|month end movement in",
            "retail deposits|retail balances|retail deposit balances",
        ),
        "mkt-dormant-by-branch": _combine(
            "dormant account counts|dormant accounts|accounts marked dormant|dormant deposit accounts|"
            "count of dormant accounts|dormant account totals|dormancy totals|"
            "dormant casa account counts|dormant deposits|number of dormant accounts",
            _BRANCH,
        )
        | _combine(
            "branch level|branch wise", "dormancy|dormant account counts|dormant account totals"
        ),
        "mkt-dormant-accounts": _combine(
            "list of|individual records for|details of|balances on|register of|details for|"
            "full list of|balance details for|account list for",
            "dormant accounts|dormant deposits|dormant deposit accounts|dormant casa accounts|"
            "accounts marked dormant|accounts that are dormant|accounts gone dormant",
        )
        | _combine(
            "dormant account|dormant deposit|dormant casa account",
            "listing|list|details|register|balances",
        ),
        "crd-npl-branch": _combine(_BAD_SHARE, _BRANCH)
        | _combine(
            "branch|branch level|branch wise",
            "npl ratio|bad loan share|non performing loans|npls",
        ),
        "crd-arrears-branch": _combine(
            "arrears|overdue balances|amounts past due|unpaid loan dues|past due balances|"
            "total arrears|principal arrears|penalty arrears|overdue principal|amounts in arrears|"
            "interest arrears|overdue amounts|loan arrears",
            _BRANCH,
        )
        | _combine(
            "branch|branch level|branch wise",
            "arrears|arrears totals|overdue amounts|overdue balances",
        ),
        "crd-loans-branch": _combine(
            "loan amounts financed|loans financed|loan volume|funded loan amounts|"
            "new lending|loan bookings|loan amounts funded|loans booked|"
            "lending totals|new loans booked|loans issued|financing totals|loan origination totals",
            _BRANCH,
        )
        | _combine(
            "branch|branch level|branch wise",
            "financing totals|loan amounts financed|loan totals|loan bookings",
        ),
        "agb-top-inflow": _combine(
            "top branches by|leading branches by|branches ranked by|top ten branches by|"
            "top branches for|branch ranking by|leading locations for|branches with the highest|"
            "branches with the most|branches ranked on|highest ranked branches for",
            _INFLOW,
        )
        | _combine(_INFLOW, "by branch|per branch|across branches|at each branch"),
        "agb-branch-deposits": _combine(
            "deposit balances|balances on deposit|deposits held|total deposit balances|"
            "deposit holdings|closing deposit balances|funds on deposit|deposit totals|"
            "balances held on deposit",
            _BRANCH,
        )
        | _combine(
            "branches ranked by|branch rankings by|branches ordered by|branch ranking by",
            "deposits|total deposits|deposit holdings|deposit balances|deposit size",
        ),
        "agb-inflow-by-account-currency": _combine(
            _INFLOW,
            "by branch and currency|by branch and account currency|by account currency|"
            "split by currency|by currency|for each account currency|by account ccy|"
            "per branch and currency|by currency and branch|by ccy|per currency|by denomination",
        )
        | _combine("currency breakdown of|account currency split of|currency wise", _INFLOW),
    }


def _canonical(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).lower().split()).rstrip("?!.").rstrip()


@lru_cache(maxsize=1)
def _index() -> dict[str, dict[str, str]]:
    from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

    vocabulary = _vocabulary()
    if set(vocabulary) != {label for ids in DASHBOARD_ALL_WIDGETS.values() for label in ids}:
        raise ValueError("Update the phrase vocabulary for the approved report registry.")
    result: dict[str, dict[str, str]] = {}
    for desk, ids in DASHBOARD_ALL_WIDGETS.items():
        entries: dict[str, str] = {}
        for label in ids:
            for phrase in sorted(vocabulary[label] | set(_SHORT[label].split("|"))):
                if not re.fullmatch("[a-z]+[a-z '&]*", phrase) or _canonical(phrase) != phrase:
                    raise ValueError(f"Noncanonical phrase in {label}: {phrase}")
                if entries.setdefault(phrase, label) != label:
                    raise ValueError(f"Ambiguous phrase on {desk}: {phrase}")
        result[desk] = entries
    return result


def preview_phrases() -> dict:
    """Copy only the public, compiled data. No customer examples or private state."""
    return {
        "prefixes": list(PREFIXES),
        "suffixes": list(SUFFIXES),
        "cores": {desk: dict(entries) for desk, entries in _index().items()},
    }


_PREFIX = frozenset(PREFIXES)
_SUFFIX = frozenset(SUFFIXES)
_HEAD = max(p.count(" ") + 1 for p in PREFIXES)
_TAIL = max(p.count(" ") + 1 for p in SUFFIXES)


def match_report_phrase(dashboard: str, text: str) -> str | None:
    """Exact, desk-local intent only. Never use the matched text as a parameter."""
    if len(text) > 240:
        return None
    entries = _index().get(dashboard)
    if not entries:
        return None
    words = _canonical(text).split()
    if not words:
        return None
    starts = [0] + [
        i for i in range(1, min(_HEAD + 1, len(words))) if " ".join(words[:i]) in _PREFIX
    ]
    ends = [len(words)] + [
        j for j in range(max(1, len(words) - _TAIL), len(words)) if " ".join(words[j:]) in _SUFFIX
    ]
    matches = {
        label
        for i in starts
        for j in ends
        if j > i and (label := entries.get(" ".join(words[i:j])))
    }
    return next(iter(matches)) if len(matches) == 1 else None
