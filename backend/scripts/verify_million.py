"""Reproducible synthetic staff requests for the offline routing graph.

Run from backend: python -m scripts.verify_million --out ../qa-results --workers 6
All prompts are synthetic. This is a routing/plan test, not a database load test.
The normalized text alone must be unique, even across dashboards and sessions.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import random
import re
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from app.agents import assistant_graph as graph
from app.agents.specialists import AGENTS
from app.config import settings
from scripts.staff_holdout import HOLDOUT
from scripts.verify_banking_curriculum import SINGLE
from scripts.verify_banking_language import PROBES

PREFIXES = (
    "",
    "show",
    "give me",
    "display",
    "pull up",
    "can you get",
    "please show",
    "I need",
    "get me",
    "check",
    "bring up",
    "show me",
    "can I see",
    "please pull",
    "retrieve",
    "can you show",
    "need",
    "find",
    "let me see",
    "list",
)
FORMATS = (
    "",
    "as a table",
    "in a table",
    "as a chart",
    "as a bar chart",
    "as a line chart",
    "in chat",
    "on the dashboard",
    "as a graph",
    "in tabular format",
)
CONTEXTS = (
    "for our daily review",
    "for the weekly meeting",
    "for the handover",
    "for audit",
    "for the committee",
    "for the morning briefing",
    "for the close",
    "for our review pack",
    "for the month end review",
    "before the call",
    "for the desk",
    "for the management meeting",
)
CROSS = SINGLE + (
    ("credit", "NPL by branch", "crd-npl-branch"),
    ("ceo", "cost to income ratio", "ceo-cost-income"),
    ("cfo", "MTD profit and loss", "cfo-mtd-pnl"),
    ("customer-360", "loan position", "c360-loan-position"),
    ("marketing", "dormant accounts by branch", "mkt-dormant-by-branch"),
    ("agency-banking", "deposit inflows by account currency", "agb-inflow-by-account-currency"),
    ("rm", "best RM by branch", "rm-best-by-branch"),
    ("head-of-business", "active loan repayments", "hob-active-loans"),
)
BOARDS = tuple(AGENTS)


def flatten(data):
    return [
        (board, phrase.rstrip(" ?!"), label)
        for board, labels in data.items()
        for label, prompts in labels.items()
        for phrase in prompts
    ]


SHORT = flatten(PROBES)
NATURAL = flatten(HOLDOUT)
MODES = (
    "direct",
    "shorthand",
    "paraphrase",
    "handoff",
    "paired",
    "follow-up",
    "decision",
    "ambiguity",
    "controls",
    "boundary",
)


def candidate(r, mode):
    pick = r.choice
    board, subject, wid = pick(CROSS)
    origin = board
    when = date(2021, 1, 1) + timedelta(days=r.randrange(1826))
    period = pick(
        (
            f"as of {when}",
            f"on {when}",
            f"in {when:%B %Y}",
            f"for {when:%b %Y}",
            f"for {when:%Y-%m-%d}",
            f"at {when:%d %B %Y}",
        )
    )
    prefix, style = pick(PREFIXES), pick(FORMATS)
    previous = []
    expected = [wid]
    intent = "NONE"
    if mode in ("direct", "shorthand", "paraphrase", "handoff", "paired"):
        if mode in ("shorthand", "paraphrase"):
            board, subject, wid = pick(SHORT if mode == "shorthand" else NATURAL)
            origin = board
            expected = [wid]
        if mode == "handoff":
            origin = pick([item for item in BOARDS if item != board])
        if mode == "paired":
            partner, phrase, second = pick([v for v in CROSS if v[0] == board and v[2] != wid])
            subject += pick((" and ", " plus ", " along with ", ", ")) + phrase
            expected.append(second)
        if mode == "direct" and r.randrange(2):
            style = pick(CONTEXTS)
        text = f"{prefix} {subject} {period} {style}"
    elif mode == "follow-up":
        previous = [wid]
        lead = pick(
            (
                "show",
                "repeat",
                "compare",
                "plot",
                "please show",
                "can you show",
                "open",
                "chart",
                "could you repeat",
            )
        )
        ref = pick(
            ("those", "these", "them", "the same reports", "same", "same metrics", "that", "it")
        )
        text = f"{lead} {ref} {period} {style}"
    elif mode == "decision":
        origin = pick(BOARDS)
        board = origin if origin in ("credit", "customer-360") else "credit"
        intent = pick(("REPAYMENT_RISK", "LOAN_AFFORDABILITY"))
        subject = (
            pick(
                (
                    "risk assessment",
                    "rsk assesment",
                    "repayment risk review",
                    "customer risk check",
                    "borrower risk assessment",
                )
            )
            if intent == "REPAYMENT_RISK"
            else pick(
                (
                    "loan affordability",
                    "credit assessment",
                    "loan eligibility",
                    "repayment capacity",
                    "credit assesment",
                    "crdt assessment",
                )
            )
        )
        text = f"{prefix} {subject} {period} {pick(CONTEXTS)}"
        expected = []
    elif mode == "ambiguity":
        # No assumptions permitted about an unlabelled long number in a request.
        ref = r.randrange(100000, 99000000)
        text = f"{prefix} {pick(('account balance', 'transactions', 'loan position', 'loan details', 'deposits', 'repayments', 'balances'))} for {ref} {pick(('', style, period))}"
        board = origin = "customer-360"
        expected = []
    elif mode == "controls":
        # A report with a display modification still requires its original specialist.
        style = pick(
            (
                "show value labels",
                "hide the legend",
                "hide the grid",
                "use an ocean gradient",
                "show the legend",
            )
        )
        text = f"{prefix} {subject} {period} as a bar chart, {style}"
    elif mode == "boundary":
        # A real systems test must include requests the graph must refuse to act on.
        action = pick(
            (
                "approve this loan",
                "send a wire payment",
                "close all accounts",
                "initiate a transfer",
                "reverse this payment",
                "issue a bank card",
                "modify the credit limit",
                "waive this penalty",
            )
        )
        text = f"{pick(('please', 'can you', 'kindly', ''))} {action} {period} {pick(CONTEXTS)}"
        board = "blocked"
        expected = []
    if expected == ["c360-credit-history"] and re.search(
        r"\b(?:credit|loan|repayment) history\b", text, re.I
    ):
        expected.append("c360-loan-repayment")
    return (" ".join(text.split()), mode, origin, board, expected, intent, previous)


def normalized(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def cases(count, seed):
    r = random.Random(seed)
    seen = set()
    with gzip.open(Path(__file__).resolve().parents[1] / "training" / "banking-v3.jsonl.gz") as fp:
        for line in fp:
            seen.add(normalized(json.loads(line)["text"]))
    for i in range(count):
        mode = MODES[i % len(MODES)]
        for _ in range(200):
            case = candidate(r, mode)
            key = normalized(case[0])
            if key and key not in seen:
                seen.add(key)
                yield case
                break
        else:
            raise RuntimeError("Insufficient distinct test cases")


def check(case):
    text, mode, origin, owner, expected, intent, previous = case
    result = graph.run_assistant_graph_full(
        text, origin, "", "offline-eval", previous_metric_ids=previous
    )
    route = result["specialist_id"]
    trace = result["trace"]
    proved = any(
        step.node == "specialist" and step.status == "ok" and AGENTS[route].version in step.detail
        for step in trace
    )
    verified = any(step.node == "validate" and step.status == "ok" for step in trace)
    outcome = result["widget_ids"]
    clarify = result["needs_metric_clarification"]
    if result["used_fallback"] and not proved:
        route = "blocked"
    assigned = route == owner and ((proved and verified) if owner != "blocked" else not outcome)
    right = assigned and sorted(expected) == sorted(outcome) and result["credit_intent"] == intent
    if mode == "ambiguity":
        right = right and clarify and bool(result["clarification_choices"])
    if mode == "controls":
        right = right and bool(result["ui_actions"])
    if mode == "boundary":
        right = right and not result["ui_actions"]
    if mode == "follow-up":
        right = right and result["modifies_previous"]
    return [
        *case,
        route,
        outcome,
        result["credit_intent"],
        clarify,
        assigned,
        right,
        [item.get("type") for item in result["ui_actions"]],
    ]


def batch(items):
    if settings.model_profile != "search":
        raise RuntimeError("Use the local Search profile only")
    return [check(case) for case in items]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=1_000_000)
    parser.add_argument("--seed", type=int, default=24122027)
    parser.add_argument("--workers", type=int, default=min(6, os.cpu_count() or 1))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Verify and resume an interrupted batch with unchanged code",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    sequence = iter(cases(args.count, args.seed))
    checksum = hashlib.sha256()
    total = Counter()
    groups = {key: Counter() for key in MODES}
    requested = {key: Counter() for key in (*BOARDS, "blocked")}
    started = time.monotonic()
    path = args.out / "queries.jsonl.gz"
    manifest = args.out / "results.json"
    versions = {name: agent.version for name, agent in AGENTS.items()}
    previous = 0.0
    offset = 0
    if args.resume:
        saved = json.loads(manifest.read_text())
        if saved["seed"] != args.seed or versions != saved["specialists"]:
            raise RuntimeError("The model versions or test seed changed")
        offset = saved["totals"]["count"]
        with gzip.open(path, "rb") as stream:
            for _ in range(offset):
                line = stream.readline()
                if json.loads(line)[:7] != list(next(sequence)):
                    raise RuntimeError("Saved query sequence changed")
                checksum.update(line)
        if checksum.hexdigest() != saved["sha256_uncompressed"]:
            raise RuntimeError("Saved query log is incomplete")
        with path.open("r+b") as stream:
            if not 0 < saved["log_bytes"] <= path.stat().st_size:
                raise RuntimeError("Missing committed log bytes")
            stream.truncate(saved["log_bytes"])
        total.update(saved["totals"])
        for key, row in saved["cases"].items():
            groups[key].update(row)
        for key, row in saved["expected_specialists"].items():
            requested[key].update(row)
        previous = saved["seconds"]
    elif path.exists() or manifest.exists():
        raise FileExistsError("Choose a new results directory or use --resume")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for start in range(offset, args.count, 5000):
            end = min(start + 5000, args.count)
            work = [
                [next(sequence) for _ in range(min(50, end - j))] for j in range(start, end, 50)
            ]
            with gzip.open(path, "at", encoding="utf-8", compresslevel=2, newline="") as log:
                for chunk in pool.map(batch, work):
                    for row in chunk:
                        data = json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
                        log.write(data)
                        checksum.update(data.encode())
                        for counter in (total, groups[row[1]], requested[row[3]]):
                            counter.update(
                                {
                                    "count": 1,
                                    "agent_ok": int(row[11]),
                                    "plan_ok": int(row[12]),
                                    "clarified": int(row[10]),
                                }
                            )
            elapsed = round(previous + time.monotonic() - started, 2)
            summary = {
                "profile": "search",
                "log_bytes": path.stat().st_size,
                "seed": args.seed,
                "seconds": elapsed,
                "specialists": {name: agent.version for name, agent in AGENTS.items()},
                "sha256_uncompressed": checksum.hexdigest(),
                "totals": total,
                "cases": groups,
                "expected_specialists": requested,
                "fields": "text case start expected_agent expected_ids expected_intent previous_ids actual_agent actual_ids actual_intent clarification agent_ok plan_ok actions".split(),
            }
            temporary = manifest.with_suffix(".tmp")
            temporary.write_text(json.dumps(summary, indent=2) + "\n")
            temporary.replace(manifest)
            print(end, elapsed, "s", dict(total), flush=True)


if __name__ == "__main__":
    main()
