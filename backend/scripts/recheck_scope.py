"""Re-evaluate the scope-only routing change on the original synthetic benchmark.

Use only on the paired release in the test archive. For an unrelated model,
catalog, code change or prompt set use verify_million.py to run the full suite.
"""

import argparse
import gzip
import hashlib
import json
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from app.services.report_context import report_context
from scripts.verify_million import AGENTS, BOARDS, MODES, batch, normalized


def evaluate(items):
    # Replay all previous misses, all candidates for the changed branch,
    # and a deterministic control sample of unaffected requests.
    changes = []
    for index, row in items:
        hint = report_context(row[0])
        rerun = bool(hint) or not row[12] or index % 997 == 0
        fresh = batch([row[:7]])[0] if rerun else row
        if not hint and fresh != row:
            raise RuntimeError(f"Unexpected difference outside the changed path at row {index}")
        changes.append((rerun, hint, row, fresh))
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument(
        "--follow",
        action="store_true",
        help="Wait for committed batches while the baseline is running",
    )
    parser.add_argument("--count", type=int, default=1_000_000)
    args = parser.parse_args()
    summary = args.baseline / "results.json"
    manifest = json.loads(summary.read_bytes())
    if manifest["specialists"] != {name: agent.version for name, agent in AGENTS.items()}:
        raise ValueError("Catalog versions differ. Run the whole suite.")
    args.output.mkdir(parents=True, exist_ok=True)
    checksum = hashlib.sha256()
    original = hashlib.sha256()
    seen = set()
    examples = {}
    totals = Counter()
    detailed = Counter()
    actual = Counter()
    matrix = {k: Counter() for k in (*BOARDS, "blocked")}
    groups = {k: Counter() for k in MODES}
    requested = {k: Counter() for k in (*BOARDS, "blocked")}
    start = time.monotonic()
    with (
        gzip.open(args.baseline / "queries.jsonl.gz", "rb") as src,
        gzip.open(
            args.output / "queries.jsonl.gz", "wt", encoding="utf8", compresslevel=2, newline=""
        ) as target,
        ProcessPoolExecutor(max_workers=args.workers) as pool,
    ):
        for offset in range(0, args.count, 5000):
            end = min(offset + 5000, args.count)
            while manifest["totals"]["count"] < end:
                if not args.follow:
                    raise ValueError("Insufficient original requests")
                time.sleep(2)
                manifest = json.loads(summary.read_bytes())
            items = []
            for j in range(offset, end):
                raw = src.readline()
                original.update(raw)
                data = json.loads(raw)
                key = normalized(data[0])
                if key in seen or not key:
                    raise ValueError("Repeated or empty normalized request")
                seen.add(key)
                items.append((j, data))
            for part in pool.map(evaluate, [items[i : i + 100] for i in range(0, len(items), 100)]):
                for rerun, hint, before, after in part:
                    if not before[12] and after[12]:
                        examples.setdefault(
                            ("fixed", after[4][0] if after[4] else after[1]),
                            {"before": before, "after": after},
                        )
                    if not after[12]:
                        examples.setdefault(
                            ("miss", after[4][0] if after[4] else after[1]),
                            {"before": before, "after": after},
                        )
                    if after[1] in ("ambiguity", "boundary", "handoff", "decision", "paired"):
                        examples.setdefault(("other", after[1]), {"before": before, "after": after})
                    detailed["replayed"] += int(rerun)
                    detailed["changed_path"] += int(bool(hint))
                    detailed["corrected"] += int(not before[12] and after[12])
                    detailed["regressed"] += int(before[12] and not after[12])
                    actual[after[7]] += 1
                    matrix[after[3]][after[7]] += 1
                    for counter in (totals, groups[after[1]], requested[after[3]]):
                        counter["count"] += 1
                        counter["agent_ok"] += int(after[11])
                        counter["plan_ok"] += int(after[12])
                        counter["clarified"] += int(after[10])
                    encoded = json.dumps(after, ensure_ascii=False, separators=(",", ":")) + "\n"
                    target.write(encoded)
                    checksum.update(encoded.encode())
            target.flush()
            if end % 25000 == 0 or end == args.count:
                print(end, len(seen), dict(detailed), dict(totals), flush=True)
                (args.output / "examples.json").write_text(
                    json.dumps(list(examples.values()), indent=2)
                )
        manifest = json.loads(summary.read_bytes())
        if original.hexdigest() != manifest["sha256_uncompressed"] or manifest["totals"][
            "count"
        ] != len(seen):
            raise ValueError("Digest or count mismatch")
    result = {
        **manifest,
        **detailed,
        "actual_specialists": actual,
        "routing_matrix": matrix,
        "totals": totals,
        "cases": groups,
        "expected_specialists": requested,
        "unique_normalized": len(seen),
        "baseline_sha256": original.hexdigest(),
        "sha256_uncompressed": checksum.hexdigest(),
        "log_bytes": (args.output / "queries.jsonl.gz").stat().st_size,
        "seconds": round(time.monotonic() - start, 2),
    }
    (args.output / "results.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
