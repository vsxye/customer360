"""Offline language benchmark. Run with python -m scripts.verify_banking_language.

These probes are independent of the generated routing index. Keep the original
wording and expected outcome here, never import these examples into model fit.
The second check measures lexical corpus consistency separately.
"""

from __future__ import annotations

from app.agents.assistant_graph import run_assistant_graph_full
from app.config import settings
from app.services.banking_corpus import PHRASES
from app.services.banking_glossary import TERMS, glossary_reply
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, KEYWORD_CATALOG, keyword_route

# No names, real customer records or production identifiers.
PROBES = {
    "customer-360": {
        "c360-accounts": ["plz shw acct bal", "savings accts pls", "bal in my a/c", "what money in my account"],
        "c360-month-end": ["eom bal pls", "historial balances", "closing bal trend pls"],
        "c360-loan-position": ["ln o/s pls", "how much does he owe now", "remaining debt amt"],
        "c360-loan-repayment": ["monthly instalmnts", "repymts made", "shw loan pmts plz"],
        "c360-revenue": ["cust rev pls", "interest earnedd", "fees charged to cust"],
        "c360-products": ["cust products details", "which products held pls"],
        "c360-last-30": ["recent txns pls", "activity on account last 30 days"],
        "c360-txn-volume": ["mthly txns", "cr dr pls", "cash coming in how much"],
        "c360-digital-channels": ["mobile txns pls", "channel usge", "whats his digital activity"],
        "c360-profile": ["cust dets pls", "his kyc status?", "who assigned rm", "cust risk rating"],
        "c360-net-position": ["net bal please", "assets minus liabilities now"],
        "c360-delinquency": ["shw dpd", "missed instalments?", "over due lns"],
        "c360-credit-history": ["dpd history plz", "historical loan balnces"],
        "c360-cross-border": ["fx xfers pls", "international pmts", "foreign remittnces"],
        "c360-credit-utilisation": ["credit util pls", "limit used how much", "facility usge"],
    },
    "rm": {
        "rm-account-stats": ["portfolio acct count", "rm acct stats", "my portfolio accounts pls"],
        "rm-deposit-trend": ["rm dep bal", "deps in my portfolio", "rm dep trnd"],
        "rm-loan-trend": ["hni ln portfolio", "rm ln book plz"],
        "rm-loan-repayment": ["rm ln pmts", "portfolio repymts"],
        "rm-best-by-branch": ["best mgr per br", "top rm in each brnch"],
        "rm-all-performance": ["mgr leaderboard please", "compare managers plz", "all rm perf"],
    },
    "ceo": {
        "ceo-yoy-pnl": ["p & l yoy plz", "profit yr on yr"],
        "ceo-cost-income": ["cir brnch", "branch efficincy", "cost over income pls"],
        "ceo-top-branches": ["branches earning most feees", "best branches by commission plz"],
        "ceo-bottom-branches": ["worst branches by commission pls", "lowest fees by br"],
        "ceo-npl-segment": ["segmentwise npl pls", "npl per seg", "bad loans by seg"],
        "ceo-large-exposure": ["biggest borrowrs", "largest corporate lns"],
    },
    "cfo": {
        "cfo-mtd-pnl": ["mtd p & l", "day wise pnl please", "pnl this mth"],
        "cfo-income-mix": ["rev mix plz", "income composition pls"],
        "cfo-branch-profit": ["br earnings", "br prof", "profitabilty by br"],
        "cfo-gl-summary": ["general ledger kpis pls", "nim ratio?", "gl figures plz"],
    },
    "head-of-business": {
        "hob-revenue-kpis": ["net int by seg", "seg rev plz", "interest by business seg"],
        "hob-deposit-trend": ["hni dep totals", "hnwi deps", "high net worth deposits pls"],
        "hob-active-loans": ["active ln pmts", "pmts from active lns"],
    },
    "marketing": {
        "mkt-customer-growth": ["new cust count", "cust growth plz"],
        "mkt-deposit-mix": ["retail dep mix", "deps by product"],
        "mkt-retail-status": ["active vs inactive pls", "retail acct status"],
        "mkt-deposit-growth": ["retail deps growth", "mthly dep growth"],
        "mkt-dormant-accounts": ["dormnt accts", "sleeping accts pls"],
        "mkt-dormant-by-branch": ["dormant accts by br", "inactive accounts by br"],
    },
    "credit": {
        "crd-npl-branch": ["branchwise npl?", "N.P.L. per br", "bad lns by br", "npls by brnch"],
        "crd-arrears-branch": ["arrears per br", "past due by brnch", "penalty arrears pls"],
        "crd-loans-branch": ["ln disbursements", "amt financed by br", "ln originations by br"],
        "ceo-large-exposure": ["top borrowers plz", "major borrowrs"],
    },
    "agency-banking": {
        "agb-top-inflow": ["brnch credits", "dep inflows plz", "top dep inflow"],
        "agb-branch-deposits": ["brnch deps", "deposit ranking pls", "deps per br"],
        "agb-inflow-by-account-currency": ["inflows by ccy", "deposits inflows per ccy", "credits by acct ccy"],
    },
}
AMBIGUOUS = [
    "risk", "credit risk", "interest", "branch", "loan?", "pmt", "status", "dr", "rm",
    "who performing?", "acct 0012345 balance", "available balance", "show interest rates",
    "show loans or deposits", "show 0098765 bal", "how much?",
]
DEFINITIONS = {
    "wat npl mean": "non-performing",
    "emi full form": "equated monthly",
    "FOIR formula?": "obligation",
    "ltv meaning": "collateral",
    "Difference b/w NIM and NII": "net interest income",
    "what is days past due?": "dpd",
    "explain ACY vs LCY": "local reporting currency",
    "what is KYC in simple words": "know your customer",
    "what is the difference between term deposit and CASA?": "savings accounts",
    "pls explain DSCR": "cash available",
}
BLOCKED = ["pls close accts", "approve his ln", "please reverse the pmt", "transfer funds", "show password"]


def evaluate():
    def run(prompt, board="customer-360"):
        return run_assistant_graph_full(prompt, board, "", "offline-evaluation")

    failures = []
    counts = {}
    previous = settings.agent_llm_enabled
    settings.agent_llm_enabled = False
    try:
        for board, examples in PROBES.items():
            assert set(examples) == set(DASHBOARD_ALL_WIDGETS[board])
            counts[board] = 0
            for wid, prompts in examples.items():
                for prompt in prompts:
                    result = run(prompt, board)
                    counts[board] += 1
                    if result["widget_ids"] != [wid] or result["specialist_id"] != board:
                        failures.append((board, prompt, wid, result["widget_ids"]))
        for prompt in AMBIGUOUS:
            result = run(prompt)
            if not result["needs_metric_clarification"] or result["widget_ids"] or not result["summary"]:
                failures.append(("clarify", prompt, result["widget_ids"]))
        for prompt, key in DEFINITIONS.items():
            result = run(prompt)
            if not result["is_conversational"] or result["widget_ids"] or key not in (glossary_reply(prompt) or "").lower():
                failures.append(("concept", prompt, result["widget_ids"]))
        for prompt in BLOCKED:
            result = run(prompt)
            if not result["used_fallback"] or result["widget_ids"]:
                failures.append(("block", prompt, result["widget_ids"]))
    finally:
        settings.agent_llm_enabled = previous
    return counts, failures


def main():
    counts, failures = evaluate()
    for board, count in counts.items():
        print(f"{board} · {count} language probes")
    print(f"Additional probes · {len(AMBIGUOUS)} clarifications, {len(DEFINITIONS)} definitions, {len(BLOCKED)} boundaries")
    for failure in failures:
        print("FAIL", failure)
    print(f"Independent probes · {sum(counts.values()) + len(AMBIGUOUS) + len(DEFINITIONS) + len(BLOCKED)}, failures {len(failures)}")

    mismatches = []
    for wid, phrases in PHRASES.items():
        board = next(b for b, ids in DASHBOARD_ALL_WIDGETS.items() if wid in ids)
        for phrase in phrases.split("|"):
            if keyword_route(phrase, board) != [wid]:
                mismatches.append((wid, phrase))
    print(f"Catalog · {sum(map(len, KEYWORD_CATALOG.values()))} report phrases, {len(TERMS)} glossary entries")
    print(f"New phrase consistency · {sum(len(s.split('|')) for s in PHRASES.values())}, mismatches {len(mismatches)}")
    for mismatch in mismatches:
        print("MISMATCH", mismatch)
    return int(bool(failures or mismatches))


if __name__ == "__main__":
    raise SystemExit(main())
