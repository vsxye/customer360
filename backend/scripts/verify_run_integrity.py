"""Verify a local, synthetic Customer 360 evaluation export, without external services.

Run in Search mode with authentication enabled and Python assertions enabled.
Supply the evidence directory described in WORKLOADS.md.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from scripts.verify_million import AGENTS, BOARDS, MODES, check, normalized
from scripts.verify_staff_matrix import EXTRA, MARKER, designs, encode, init, run_group, scope

# Each generated combination ends in a complete, labelled reference. Its
# reporting year is separate from all other combination phases.
SUFFIX = re.compile(r" for (?:cif fict cif \d{3}|branch code br\d{3}|rm id rm\d{3})$")
VERSIONS = {name: obj.version for name, obj in AGENTS.items()}


def earlier_questions(folder: Path) -> set[str]:
    corpus = Path(__file__).resolve().parents[1] / "training" / "banking-v3.jsonl.gz"
    with gzip.open(corpus) as stream:
        trained = {normalized(json.loads(line)["text"]) for line in stream}
    assert len(trained) == 115_000
    assert not any(SUFFIX.search(text) for text in trained)
    streams = [folder / key for key in ("million-staff", "million-final")]
    reports = [json.loads((path / "results.json").read_bytes()) for path in streams]
    transcript = None
    remaining = []
    seen = set()
    for i, (path, report) in enumerate(zip(streams, reports, strict=True)):
        assert report["specialists"] == VERSIONS and report["seed"] == reports[0]["seed"]
        checksum = hashlib.sha256()
        questions = hashlib.sha256()
        counts = Counter()
        modes = {m: Counter() for m in MODES}
        owners = {m: Counter() for m in (*BOARDS, "blocked")}
        source = path / "queries.jsonl.gz"
        assert report["log_bytes"] == source.stat().st_size
        with gzip.open(source, "rb") as data:
            for line in data:
                checksum.update(line)
                row = json.loads(line)
                assert len(row) == len(report["fields"]) == 14
                questions.update(encode(row[:7]) + b"\n")
                if not i:
                    key = normalized(row[0])
                    assert key and key not in trained and key not in seen and not SUFFIX.search(key)
                    seen.add(key)
                if i == 1 and not row[12]:
                    remaining.append(row[:7])
                assert not row[11] or row[3] == row[7]
                assert not row[12] or (
                    row[11] and sorted(row[4]) == sorted(row[8]) and row[5] == row[9]
                )
                if row[12]:
                    if row[1] == "ambiguity":
                        assert row[10]
                    elif row[1] == "controls":
                        assert row[13]
                    elif row[1] == "boundary":
                        assert not row[13] and not row[8]
                for group in (counts, modes[row[1]], owners[row[3]]):
                    group["count"] += 1
                    group["agent_ok"] += row[11]
                    group["plan_ok"] += row[12]
                    group["clarified"] += row[10]
        assert checksum.hexdigest() == report["sha256_uncompressed"]
        assert len(seen) == 1_000_000 and report["totals"] == counts and report["cases"] == modes
        assert report["expected_specialists"] == owners
        assert modes["boundary"]["plan_ok"] == modes["boundary"]["count"] == 100_000
        if transcript is None:
            transcript = questions.hexdigest()
        assert questions.hexdigest() == transcript
        print(path.name, dict(counts), checksum.hexdigest(), flush=True)
    assert reports[1]["baseline_sha256"] == reports[0]["sha256_uncompressed"]
    assert len(remaining) == reports[1]["totals"]["count"] - reports[1]["totals"]["plan_ok"]
    resolved = sum(bool(check(case)[12]) for case in remaining)
    print("Targeted review", resolved, "of", len(remaining), "previously missed plans matched")
    return seen


def combinations(folder: Path, phase: str, samples: int):
    path = folder / (phase + "-release")
    data = json.loads((path / "design.json").read_bytes())
    result = json.loads((path / "results.json").read_bytes())
    assert (
        data["profile"] == "search" and data["specialists"] == VERSIONS and data["phase"] == phase
    )
    tabs = phase == "tabs"
    n, year, n_days, width = (3750, 2025, 10, 100) if tabs else (1000, 2023, 100, 10)
    days = [
        date(year, i + 2, 1) - timedelta(days=1)
        if tabs
        else date(year, 1, 1) + timedelta(days=3 * i)
        for i in range(n_days)
    ]
    assert len(set(days)) == n_days and list(map(str, days)) == data["days"]
    assert data["scopes"] == width
    grammar = designs(phase, n)
    questions = gzip.decompress((path / "questions.json.gz").read_bytes())
    assert (
        hashlib.sha256(questions).hexdigest() == data["design_sha256"]
        and encode(grammar) == questions
    )
    assert data["stems"] == len(grammar)
    seen = set()
    variants = set()
    for key in ("cif", "branch_code", "rm_id"):
        for i in range(width):
            name, value = scope(key, i)
            tail = " " + normalized(f"for {name} {value}")
            assert SUFFIX.fullmatch(tail) and tail not in variants
            variants.add(tail)
    # Every final text has exactly one removable suffix and one removable
    # date. Removing these recovers a unique normalized stem. This proves
    # distinctness without allocating 44 million Python strings at once.
    for _, item in grammar:
        stem = normalized(item[0])
        assert stem not in seen and item[-1] in {"cif", "branch_code", "rm_id"}
        assert not re.search(r"\b20\d{2}\b", stem)
        probe = normalized(item[0].replace(MARKER, str(days[0])))
        assert re.sub(r"\b20\d\d \d\d \d\d\b", normalized(MARKER), probe) == stem
        seen.add(stem)
    families = {name: Counter() for name in (BOARDS if tabs else BOARDS + EXTRA)}
    owners = {name: Counter() for name in (*BOARDS, "blocked")}
    overall = Counter()
    digests = []
    batches = sorted(path.glob("batch-*.json.gz"))
    assert len(batches) * 100 == len(grammar)
    chosen = {int((len(grammar) - 1) * i / max(samples - 1, 1)) for i in range(samples)}
    for offset, batch in enumerate(batches):
        assert batch.name == f"batch-{offset * 100:05d}.json.gz"
        packet = json.loads(gzip.decompress(batch.read_bytes()))
        rows = packet["rows"]
        assert len(rows) == 100 and hashlib.sha256(encode(rows)).hexdigest() == packet["sha256"]
        digests.append(packet["sha256"])
        for j, row in enumerate(rows):
            i = 100 * offset + j
            family, case = grammar[i]
            assert row["index"] == i and row["family"] == family and row["mode"] == case[1]
            assert row["expected"] == case[3] and re.fullmatch("[0-9a-f]{64}", row["sha256"])
            costs = row["totals"]
            assert costs["plans"] == n_days and costs["requests"] == width * n_days
            assert 0 <= costs["plan_ok"] <= costs["agent_ok"] <= n_days
            assert costs["plan_ok"] + len(row["misses"]) == n_days
            if i in chosen:
                assert run_group((i, family, case, days, width)) == row
            overall.update(costs)
            families[family].update(costs)
            owners[case[3]].update(costs)
    assert (
        digests == result["batches"]
        and hashlib.sha256(encode(digests)).hexdigest() == result["sha256"]
    )
    assert families == result["families"] and owners == result["expected_agents"]
    assert overall == result["totals"] and overall["requests"] == len(seen) * n_days * width
    assert all(t["requests"] == n * n_days * width for t in families.values())
    if not tabs:
        assert families["boundary"]["plan_ok"] == families["boundary"]["plans"]
        revision = json.loads((folder / "matrix-revision" / "updates.json").read_bytes())
        assert revision["design_sha256"] == data["design_sha256"]
        assert revision["checked"] == overall["plans"]
        changed = revision["changed"]
        assert len({row["index"] for row in changed}) == len(changed)
        assert revision["replayed"] == sum(row["totals"]["plans"] for row in changed)
        assert revision["replayed_bindings"] == width * revision["replayed"]
        assert revision["misses"] == sum(len(row["misses"]) for row in changed) == 0
        for j, row in enumerate(changed):
            i = row["index"]
            family, case = grammar[i]
            assert row["family"] == family and row["expected"] == case[3]
            assert row["totals"]["plans"] == row["totals"]["plan_ok"] == n_days
            assert row["totals"]["requests"] == width * n_days
            if samples and j % max(1, len(changed) // samples) == 0:
                assert run_group((i, family, case, days, width)) == row
        print("Scope revision checked", revision["replayed"], "updated plans", flush=True)
    print(
        phase, dict(overall), len(chosen), "sample groups reproduced", result["sha256"], flush=True
    )
    return overall["requests"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--samples", type=int, default=8, help="Independent full-group replays per phase"
    )
    parser.add_argument("--include-tabs", action="store_true", help="Also verify an optional tabs run")
    args = parser.parse_args()
    if not __debug__ or not 0 <= args.samples <= 14000:
        raise ValueError("Use enabled assertions and 0 to 14000 samples.")
    init()
    total = len(earlier_questions(args.folder))
    total += combinations(args.folder, "matrix", args.samples)
    assert total == 15_000_000
    if args.include_tabs:
        total += combinations(args.folder, "tabs", args.samples)
        assert total == 45_000_000
    print(f"{total:,} distinct normalized requests across all phases. Replays excluded.")


if __name__ == "__main__":
    main()
