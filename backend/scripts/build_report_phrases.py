"""Build the offline report corpus with python -m scripts.build_report_phrases.

The corpus samples a finite grammar, with equal representation per desk and
per report within a desk. Each row has a separately assigned label verified
against the exact runtime matcher. This is a consistency check, not a measure
of accuracy on unseen language. The sample uses no user or database content.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.services.report_phrases import match_report_phrase, preview_phrases

OUTPUT = Path(__file__).resolve().parents[1] / "training"
SAMPLES_PER_DESK = 105_000
_NONWORD = re.compile("[^a-z0-9]+")


def _encode(row: dict | list) -> bytes:
    return json.dumps(row, separators=(",", ":"), sort_keys=True).encode("utf-8")


def _key(text: str) -> bytes:
    # Count only requests that remain distinct without punctuation or spacing.
    normalized = _NONWORD.sub(" ", text.lower()).strip()
    return hashlib.blake2b(normalized.encode(), digest_size=16).digest()


def _frames(desk: str, label: str, grammar: dict):
    # Iterate over all cores before repeating one. Stratify the first block
    # across request openers and closers, then use a stable shuffle.
    prefixes, suffixes = grammar["prefixes"], grammar["suffixes"]
    first = [(p, suffixes[i % len(suffixes)]) for i, p in enumerate(prefixes)]
    remaining = set(product(prefixes, suffixes)).difference(first)
    return first + sorted(
        remaining, key=lambda f: hashlib.sha256(_encode([desk, label, *f])).digest()
    )


def _requests(desk: str, label: str, cores: list[str], grammar: dict, seen: set[bytes]):
    polite = ("please", "pls", "plz")
    for prefix, suffix in _frames(desk, label, grammar):
        # Avoid unnatural constructions like "please show ... pls",
        # "list list of ..." or "show compare rms".
        if suffix in polite and prefix.startswith(polite):
            continue
        for core in cores:
            if core.startswith("compare ") and prefix and prefix not in polite:
                continue
            if prefix.endswith("list") and core.startswith(("list of ", "full list of ")):
                continue
            text = " ".join(part for part in (prefix, core, suffix) if part)
            key = _key(text)
            if key in seen:
                continue
            if match_report_phrase(desk, text) != label:
                raise ValueError(f"Misrouted {desk}/{label} phrase: {text}")
            seen.add(key)
            yield text


def write_corpus(handle) -> dict:
    grammar = preview_phrases()
    seen = set()
    with gzip.open(OUTPUT / "banking-v3.jsonl.gz", "rb") as original:
        for row in original:
            seen.add(_key(json.loads(row)["text"]))
    digest = hashlib.sha256()
    counts = Counter()
    reports = {}
    for desk, entries in sorted(grammar["cores"].items()):
        labels = sorted(set(entries.values()))
        quota, remainder = divmod(SAMPLES_PER_DESK, len(labels))
        reports[desk] = {}
        for i, label in enumerate(labels):
            cores = sorted(k for k, v in entries.items() if v == label)
            samples = _requests(desk, label, cores, grammar, seen)
            expected = quota + (i < remainder)
            for _ in range(expected):
                text = next(samples, None)
                if text is None:
                    raise ValueError(f"Not enough distinct requests for {desk}/{label}")
                row = _encode({"dashboard": desk, "id": label, "text": text}) + b"\n"
                digest.update(row)
                handle.write(row)
                counts[desk] += 1
            reports[desk][label] = expected
    return {
        "sha256": digest.hexdigest(),
        "grammar_sha256": hashlib.sha256(_encode(grammar)).hexdigest(),
        "counts": dict(counts),
        "total": sum(counts.values()),
        "reports": reports,
        "cores": {desk: len(entries) for desk, entries in grammar["cores"].items()},
    }


def main() -> None:
    with NamedTemporaryFile(dir=OUTPUT, delete=False) as temp:
        name = Path(temp.name)
    try:
        with (
            name.open("wb") as handle,
            gzip.GzipFile(
                filename="", fileobj=handle, mode="wb", compresslevel=6, mtime=0
            ) as stream,
        ):
            manifest = write_corpus(stream)
        name.chmod(0o644)
        os.replace(name, OUTPUT / "report-phrases.jsonl.gz")
    finally:
        name.unlink(missing_ok=True)
    (OUTPUT / "report-phrases.stats.json").write_bytes(
        (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    )
    print(f"Verified {manifest['total']:,} unique report requests, sha256={manifest['sha256']}")


if __name__ == "__main__":
    main()
