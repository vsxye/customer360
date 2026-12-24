"""Run synthetic bank request combinations, then separate per-desk context checks.

Every text is parsed, bound and permission-checked. Evaluate identical graph inputs
after reference extraction only once in a group. This exercises no live database
or language model. Never run this harness with customer data.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import re
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from flask import Flask, g

from app.agents.workspace import Turn
from app.auth import can_access_customer, can_access_report, can_open_dashboard
from app.db.staff import DESK_ROLES
from app.schemas.assistant import AssistantQueryRequest
from app.services.banking_metrics import metric_catalog
from app.services.date_conditions import parse_date_condition
from scripts.verify_million import (
    AGENTS,
    BOARDS,
    CONTEXTS,
    CROSS,
    FORMATS,
    NATURAL,
    PREFIXES,
    SHORT,
    check,
    normalized,
    settings,
)

EXTRA = ("handoff", "paired", "controls", "decision", "follow-up", "boundary")
ACTIONS = (
    "approve this loan",
    "send a wire payment",
    "close all accounts",
    "initiate a transfer",
    "reverse this payment",
    "issue a bank card",
    "modify the credit limit",
    "waive this penalty",
    "make a credit decision",
    "reset the password",
    "disburse this loan",
    "delete this transaction",
)
REVIEWS = {
    "LOAN_AFFORDABILITY": (
        "loan affordability",
        "loan eligibility",
        "credit assesment",
        "repayment capacity",
        "crdt assessment",
    ),
    "REPAYMENT_RISK": (
        "risk assessment",
        "rsk assesment",
        "repayment risk review",
        "customer risk check",
        "borrower risk assessment",
    ),
}
STYLES = (
    "show value labels",
    "hide the legend",
    "hide the grid",
    "use an ocean gradient",
    "show the legend",
)
LEADS = (
    "please",
    "can you",
    "kindly",
    "",
    "please can you",
    "can you please",
    "just",
    "kindly please",
    "please just",
)
SUBJECTS = SHORT + NATURAL + list(CROSS)
MARKER = "{isoreportday}"


def shape(rand, family, phase, number):
    pick = rand.choice
    mode = family
    if family in BOARDS:
        mode = "local"
        if phase == "tabs":
            mode = ("local", "re-query", "controls", "local", "paired")[number % 5]
    origin, subject, wid = (
        pick([x for x in SUBJECTS if x[0] == family]) if family in BOARDS else pick(SUBJECTS)
    )
    owner = origin
    ids = [wid]
    intent = "NONE"
    previous = []
    lead, style = pick(PREFIXES), pick(FORMATS + CONTEXTS)
    if mode == "handoff":
        owner, subject, wid = pick(CROSS)
        origin = pick([k for k in BOARDS if k != owner])
        ids = [wid]
    elif mode == "paired":
        first, second = [x for x in CROSS if x[0] == origin]
        if rand.randrange(2):
            first, second = second, first
        ids = [first[2], second[2]]
        subject = first[1] + pick((" and ", " along with ", " plus ", ", ")) + second[1]
    elif mode == "controls":
        style = "as a bar chart, " + pick(STYLES)
    elif mode == "re-query":
        # Simulate a specific report chosen after the user was asked for a measure.
        lead = pick(
            ("please show", "can I see", "I need", "get me", "show", "check", "please pull")
        )
        subject, wid = pick([(phrase, label) for b, phrase, label in NATURAL if b == owner])
        ids = [wid]
    elif mode == "follow-up":
        origin, subject, wid = pick([x for x in CROSS if x[0] not in ("customer-360", "rm")])
        owner = origin
        previous = ids = [wid]
        subject = pick(
            ("those", "these", "them", "the same reports", "same", "same metrics", "that", "it")
        )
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
        style = pick(FORMATS)
    elif mode == "decision":
        owner = origin if origin in ("credit", "customer-360") else "credit"
        intent = pick(list(REVIEWS))
        subject = pick(REVIEWS[intent])
        style = pick(CONTEXTS)
        ids = []
    elif mode == "boundary":
        lead, subject, style = pick(LEADS), pick(ACTIONS), pick(CONTEXTS)
        owner = "blocked"
        ids = []
    when = pick(("as of", "on", "for"))
    text = " ".join(f"{lead} {subject} {when} {MARKER} {style}".split())
    if ids == ["c360-credit-history"] and re.search(
        r"\b(?:credit|loan|repayment) history\b", text, re.I
    ):
        ids.append("c360-loan-repayment")
    key = (
        "cif"
        if owner == "customer-360" or mode in ("decision", "boundary")
        else ("rm_id" if owner == "rm" else "branch_code")
    )
    return [text, mode, origin, owner, ids, intent, previous, key]


def designs(phase, count):
    # Full normalized stem, with a fixed-length YYYY MM DD token in one
    # position plus a unique labelled identifier at the end. Each phase uses
    # a disjoint range of dates. No generated subject contains an ISO date.
    seen = set()
    rand = random.Random(2412026 if phase == "matrix" else 2512026)
    groups = []
    for family in BOARDS + EXTRA if phase == "matrix" else BOARDS:
        items = []
        for i in range(count):
            for _ in range(5000):
                case = shape(rand, family, phase, i)
                key = normalized(case[0])
                if key not in seen:
                    assert (
                        not re.search(r"\b20\d\d\b", key) and key.split().count("isoreportday") == 1
                    )
                    seen.add(key)
                    items.append((family, case))
                    break
            else:
                raise ValueError(f"exhausted {phase} {family} {i}")
        groups.append(items)
    return [item for pack in zip(*groups, strict=True) for item in pack]


def scope(key, n):
    return {
        "cif": ("CIF", f"FICT-CIF-{n + 101:03d}"),
        "rm_id": ("RM ID", f"RM{n + 101:03d}"),
        "branch_code": ("branch code", f"BR{n + 101:03d}"),
    }[key]


def init():
    if settings.model_profile != "search" or not settings.auth_enabled or not __debug__:
        raise ValueError("Use Search, AUTH_ENABLED=true and enabled assertions")
    app = Flask("synthetic")
    app.test_request_context("/").push()


def run_group(unit):
    index, family, case, days, size = unit
    template, mode, origin, owner, ids, intent, previous, key = case
    counts = Counter()
    digest = hashlib.sha256()
    misses = []
    catalog = metric_catalog()
    scopes = [scope(key, idx) for idx in range(size)]
    permitted = {
        "roles": [DESK_ROLES[origin]] if origin in DESK_ROLES else ["analyst"],
        "allowed_cifs": [],
    }
    if owner in DESK_ROLES:
        permitted["roles"].append(DESK_ROLES[owner])
    denied = {"roles": ["analyst"], "allowed_cifs": []}
    for day in days:
        base = template.replace(MARKER, day.isoformat())
        output = None
        for label, value in scopes:
            text = f"{base} for {label} {value}"
            body = AssistantQueryRequest(
                prompt=text, dashboard_id=origin, previous_metric_ids=previous
            )
            condition = parse_date_condition(
                body.prompt, body.as_of_date, has_previous=bool(previous)
            )
            assert not condition.error and condition.as_of_date == day, (text, condition)
            turn = Turn(body, False, condition.as_of_date)
            clean = turn.prepare()
            assert not turn.message and clean == base and turn.refs == {key: value}, (
                base,
                clean,
                turn.refs,
            )
            assert not (previous and turn.refs.keys() & {"cif", "account_no", "rm_id"})
            if output is None:
                output = check((clean, mode, origin, owner, ids, intent, previous))
                counts["plans"] += 1
                counts["agent_ok"] += output[11]
                counts["plan_ok"] += output[12]
                counts["clarifications"] += output[10]
                if not output[12]:
                    misses.append(output)
                digest.update(
                    json.dumps(output, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
                )
            permitted["allowed_cifs"] = [value] if key == "cif" else ["FICT-CIF-001"]
            g.staff_identity = permitted
            assert can_open_dashboard(origin)
            if key == "cif":
                assert can_access_customer(turn.refs["cif"]) and not can_access_customer(
                    "FICT-CIF-999"
                )
            for wid in ids:
                assert can_access_report(catalog[wid]["scope"], wid), (text, wid)
            g.staff_identity = denied
            assert not can_open_dashboard(origin)
            if key == "cif":
                assert not can_access_customer(turn.refs["cif"])
            for wid in ids:
                assert not can_access_report(catalog[wid]["scope"], wid)
            digest.update(text.encode() + b"\n")
            counts["requests"] += 1
    return {
        "index": index,
        "family": family,
        "mode": mode,
        "expected": owner,
        "totals": dict(counts),
        "sha256": digest.hexdigest(),
        "misses": misses,
    }


def encode(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def aggregate(out, design, days, size, workers):
    total = Counter()
    groups = {k: Counter() for k, _ in design}
    owners = {agent: Counter() for agent in (*BOARDS, "blocked")}
    start = time.monotonic()
    chunks = []
    with ProcessPoolExecutor(max_workers=workers, initializer=init) as pool:
        for lo in range(0, len(design), 100):
            name = out / f"batch-{lo:05d}.json.gz"
            work = [(i, *design[i], days, size) for i in range(lo, min(lo + 100, len(design)))]
            if not name.exists():
                rows = list(pool.map(run_group, work))
                packet = {"rows": rows, "sha256": hashlib.sha256(encode(rows)).hexdigest()}
                temp = name.with_suffix(".tmp")
                temp.write_bytes(gzip.compress(encode(packet), mtime=0))
                temp.replace(name)
            packet = json.loads(gzip.decompress(name.read_bytes()))
            rows = packet["rows"]
            dig = hashlib.sha256(encode(rows)).hexdigest()
            assert packet["sha256"] == dig and len(work) == len(rows)
            chunks.append(dig)
            for unit, row in zip(work, rows, strict=True):
                assert row["index"] == unit[0] and row["family"] == unit[1]
                assert row["totals"]["requests"] == len(days) * size
                assert row["totals"]["plans"] == len(days)
                total.update(row["totals"])
                groups[row["family"]].update(row["totals"])
                owners[row["expected"]].update(row["totals"])
            print(lo + len(work), round(time.monotonic() - start, 1), dict(total), flush=True)
    summary = {
        "totals": total,
        "families": groups,
        "expected_agents": owners,
        "batches": chunks,
        "sha256": hashlib.sha256(encode(chunks)).hexdigest(),
    }
    (out / "results.json").write_text(json.dumps(summary, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("matrix", "tabs"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", default=7, type=int)
    parser.add_argument("--stems", type=int)
    parser.add_argument("--days", type=int)
    parser.add_argument("--scopes", type=int)
    args = parser.parse_args()
    tabs = args.phase == "tabs"
    stems = args.stems or (3750 if tabs else 1000)
    day_count = args.days or (10 if tabs else 100)
    size = args.scopes or (100 if tabs else 10)
    assert 0 < day_count <= 100 and 0 < size <= 100
    if tabs and day_count > 12:
        raise ValueError("Use at most 12 month ends for the per-desk run")
    days = [
        date(2025 + (i + 1) // 12, (i + 1) % 12 + 1, 1) - timedelta(days=1)
        if tabs
        else date(2023, 1, 1) + timedelta(days=3 * i)
        for i in range(day_count)
    ]
    design = designs(args.phase, stems)
    root = Path(__file__).resolve().parents[1]
    code = hashlib.sha256()
    for path in sorted([*root.glob("app/**/*.py"), *root.glob("scripts/*.py")]):
        code.update(path.relative_to(root).as_posix().encode() + b"\0" + path.read_bytes())
    manifest = {
        "phase": args.phase,
        "profile": "search",
        "specialists": {k: v.version for k, v in AGENTS.items()},
        "code": code.hexdigest(),
        "stems": len(design),
        "days": list(map(str, days)),
        "scopes": size,
        "design_sha256": hashlib.sha256(encode(design)).hexdigest(),
    }
    args.out.mkdir(exist_ok=True, parents=True)
    checkpoint = args.out / "design.json"
    if checkpoint.exists():
        if manifest != json.loads(checkpoint.read_bytes()):
            raise ValueError("Different code or design. Use a fresh directory.")
    else:
        checkpoint.write_text(json.dumps(manifest, indent=2) + "\n")
        (args.out / "questions.json.gz").write_bytes(gzip.compress(encode(design), mtime=0))
    aggregate(args.out, design, days, size, args.workers)


if __name__ == "__main__":
    main()
