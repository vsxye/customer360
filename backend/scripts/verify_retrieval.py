"""Offline, label-level retrieval evaluation independent of the fitting scripts."""

import gzip
import json
import math
import statistics
import time
from pathlib import Path

from app.agents.retrieval import load_model
from app.agents.specialists import AGENTS, safe_question
from app.services.banking_language import routing_text
from scripts.verify_banking_language import PROBES

# Deliberately phrased separately from the training generator. Measure first-stage
# ranking independently of UI and keyword shortcuts and of downstream review.
PARAPHRASE_CASES = {
    "customer-360": {
        "c360-accounts": ["cash sitting in savings right now"],
        "c360-month-end": ["month close trail on my balances"],
        "c360-loan-position": ["portion of principal left to settle"],
        "c360-loan-repayment": ["instalments actually received every month"],
        "c360-revenue": ["what income did this client bring in"],
        "c360-products": ["basket of banking services in use"],
        "c360-last-30": ["recent debits posted to the account"],
        "c360-txn-volume": ["incoming vs outgoing amounts each month"],
        "c360-digital-channels": ["activity on phone and web"],
        "c360-profile": ["how long has this person banked with us"],
        "c360-net-position": ["assets after taking liabilities off"],
        "c360-credit-history": ["their track record servicing debt"],
        "c360-delinquency": ["how many instalments did they miss"],
        "c360-cross-border": ["payments coming in from overseas"],
        "c360-credit-utilisation": ["what portion of the facility is drawn"],
    },
    "ceo": {
        "ceo-yoy-pnl": ["earnings change over last year"],
        "ceo-cost-income": ["overhead as a percent of earnings"],
        "ceo-top-branches": ["who generated the most commission"],
        "ceo-bottom-branches": ["offices with the least net fees"],
        "ceo-npl-segment": ["which segment has problem loans"],
        "ceo-large-exposure": ["who has borrowed most from this bank"],
    },
    "cfo": {
        "cfo-mtd-pnl": ["profit so far in the month"],
        "cfo-income-mix": ["how revenue is divided into categories"],
        "cfo-branch-profit": ["how profitable is each location"],
        "cfo-gl-summary": ["financial ratios from general ledger"],
    },
    "rm": {
        "rm-all-performance": ["compare performance across all officers"],
        "rm-best-by-branch": ["which manager leads at each office"],
        "rm-account-stats": ["health of accounts under my management"],
        "rm-deposit-trend": ["movement in deposits in the managed book"],
        "rm-loan-trend": ["trend in outstanding lending principal"],
        "rm-loan-repayment": ["monthly collections for the managed portfolio"],
    },
    "head-of-business": {
        "hob-revenue-kpis": ["interest earned after subtracting interest paid"],
        "hob-deposit-trend": ["savings for affluent customers over time"],
        "hob-active-loans": ["receipts against facilities still active"],
    },
    "marketing": {
        "mkt-customer-growth": ["clients added each month"],
        "mkt-deposit-mix": ["product wise breakdown of the deposit base"],
        "mkt-retail-status": ["activity levels in the retail book"],
        "mkt-deposit-growth": ["how retail balances evolved over time"],
        "mkt-dormant-accounts": ["which deposits have sat idle"],
        "mkt-dormant-by-branch": ["counts of inactive deposits per office"],
    },
    "credit": {
        "crd-npl-branch": ["problem lending percentage at each office"],
        "crd-arrears-branch": ["penalty balances that are overdue"],
        "crd-loans-branch": ["how much financing was disbursed per office"],
        "ceo-large-exposure": ["biggest borrowers by amount owed"],
    },
    "agency-banking": {
        "agb-top-inflow": ["credit receipts ranked for all branches"],
        "agb-branch-deposits": ["balance on deposit at each location"],
        "agb-inflow-by-account-currency": ["money arriving in each currency"],
    },
}


def evaluate(cases, exclude=()):
    elapsed, rows = [], []
    for board, examples in cases.items():
        agent = AGENTS[board]
        for label, questions in examples.items():
            for prompt in questions:
                if prompt.casefold() in exclude:
                    continue
                initial = agent.catalog_rank(routing_text(safe_question(prompt)), [])
                started = time.perf_counter_ns()
                fused = agent.rank(prompt, [])
                elapsed.append((time.perf_counter_ns() - started) / 1e6)
                ranks = []
                for ranking in (initial, fused):
                    ranks.append(
                        next((i for i, (wid, _) in enumerate(ranking, 1) if wid == label), math.inf)
                    )
                rows.append((label, prompt, *ranks))
    return rows, elapsed


def main():
    probes = {
        q.casefold()
        for examples in (PROBES, PARAPHRASE_CASES)
        for board in examples.values()
        for questions in board.values()
        for q in questions
    }
    with gzip.open(
        Path(__file__).resolve().parents[1] / "training" / "banking-v3.jsonl.gz"
    ) as file:
        hits = {q for line in file if (q := json.loads(line)["text"].casefold()) in probes}
    print(
        f"Corpus size {load_model()['count']:,}. Exact matches excluded from scoring {len(hits)}."
    )
    for label, cases in (("Existing", PROBES), ("Paraphrase", PARAPHRASE_CASES)):
        rows, elapsed = evaluate(cases, hits)
        for model, index in (("Catalog", 2), ("Hybrid", 3)):
            ranks = [row[index] for row in rows]
            print(
                f"{label} {model}: top 1 {ranks.count(1)}/{len(ranks)}, top 3 {sum(r <= 3 for r in ranks)}/{len(ranks)}, "
                f"MRR {statistics.mean(1 / r for r in ranks):.4f}."
            )
        for wid, q, _, r in rows:
            if r != 1:
                print(f"Review {wid}, rank {r}, {q}")
        print(
            f"Warm rank() median {statistics.median(elapsed):.3f} ms, p95 {statistics.quantiles(elapsed, n=20)[-1]:.3f} ms."
        )


if __name__ == "__main__":
    main()
