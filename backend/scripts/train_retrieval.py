"""Fit eight local report retrievers from a reproducible public synthetic corpus.

Run python -m scripts.train_retrieval from backend. No user input, live records,
access tokens, numerical amounts, dates or identifiers are training sources.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import random
from collections import Counter
from pathlib import Path

from app.agents.retrieval import MODEL_PATH, STEMS, STOP, digest, features, tokens
from app.services.banking_corpus import PHRASES
from app.services.banking_language import training_text
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS
from scripts.retrieval_phrases import PARAPHRASES

TRAIN_PATH = MODEL_PATH.parents[2] / "training" / "banking-v3.jsonl.gz"
PER_INTENT = 2500
# Different discourse and UI tasks for the same underlying report, including
# fragments and low-context requests. Never use identifiers as augmentation.
FRAMES = (
    "show {}",
    "need {}",
    "give me {}",
    "look up {} for me",
    "can i see {} please",
    "could you pull up {}",
    "display {} in a table",
    "check {} for me",
    "{} as a chart",
    "pls shw {}",
    "{} plz",
    "i need to review {}",
    "please get me {}",
    "open {} in a widget",
    "fetch {}",
    "{} breakdown please",
    "let me see {}",
    "can you bring back {}",
    "bring up {}",
    "{} for review",
    "want {} now",
    "{} as a custom table",
    "where can i see {}",
    "create a widget for {}",
    "get {} in tabular format",
    "{} in a custom widget",
    "need to check {}",
    "pull {} into the dashboard",
    "show the figures for {}",
    "please find {}",
    "review {} with me",
    "report on {}",
    "give {} details",
    "open the {} report",
    "display {} on the dashboard",
    "help me understand {}",
)
# Users often ask for the analysis, coverage, or evidence in the same turn.
# Mix these objectives evenly between report labels so they are weak predictors.
CONTEXT = (
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    " with the source",
    " with its reporting period",
    " with any gaps flagged",
    " with the underlying records",
    " for the current snapshot",
    " with data coverage",
    " with the reporting date",
    " with supporting information",
    " for the review meeting",
    " including the calculation",
    " and show the supporting evidence",
    " and flag missing data",
    " and the checks to run",
    " with a short explanation",
    " and explain the figures",
    " and what needs review",
    " with the units",
    " and summarise the result",
    " for the selected period",
    " with a note on coverage",
    " and the recommended checks",
    " in plain language",
    " for a quick reconciliation",
    " with a breakdown",
    " for my briefing",
    " and tell me what to verify",
    " with the most recent observation",
    " using the reporting date selected",
)
SHORT = {
    "account": "acct",
    "accounts": "accts",
    "branches": "brnchs",
    "branch": "brnch",
    "customer": "cust",
    "customers": "custs",
    "loan": "ln",
    "loans": "lns",
    "balances": "bals",
    "balance": "bal",
    "deposit": "dep",
    "deposits": "deps",
    "relationship manager": "rm",
    "manager": "mgr",
    "transaction": "txn",
    "transactions": "txns",
    "amount": "amt",
    "monthly": "mthly",
    "month": "mth",
    "performance": "perf",
    "payment": "pmt",
    "payments": "pmts",
    "currencies": "ccys",
    "currency": "ccy",
    "segments": "segs",
    "segment": "seg",
    "interest": "int",
    "revenue": "rev",
    "outstanding": "o/s",
    "dormant": "dormnt",
    "client": "clnt",
    "transfer": "xfer",
    "transfers": "xfers",
    "repayments": "repymts",
    "year": "yr",
    "instalments": "emis",
    "instalment": "emi",
}
SORTABLE = {
    "c360-accounts": "balance",
    "c360-loan-position": "outstanding",
    "crd-npl-branch": "npl ratio",
    "crd-arrears-branch": "arrears",
    "crd-loans-branch": "loan count",
    "mkt-dormant-accounts": "balance",
    "mkt-dormant-by-branch": "account count",
    "mkt-customer-growth": "customers",
    "agb-branch-deposits": "balance",
    "agb-top-inflow": "deposit inflow",
    "agb-inflow-by-account-currency": "deposit inflow",
    "cfo-branch-profit": "net profit",
}


def surface_forms(core: str, rng: random.Random) -> list[str]:
    """Keep the intent phrase intact or apply a conservative single change."""
    words = core.split()
    forms = [core]
    forms.append(" ".join(SHORT.get(w, w) for w in words))
    forms.append(
        " ".join(
            w for w in words if w not in {"in", "for", "the", "of", "by", "a", "on", "with", "is"}
        )
    )
    if " by " in core:
        forms.append(core.replace(" by ", " per "))
        forms.append(core.replace(" by ", " split by "))
    if len(words) >= 2:
        index = rng.randrange(1, len(words))
        forms.append(
            " ".join(
                [*words[: index - 1], words[index - 1] + words[index].title(), *words[index + 1 :]]
            )
        )
    if any(len(w) >= 6 for w in words):
        pos = rng.choice([i for i, w in enumerate(words) if len(w) >= 6])
        term = words[pos]
        n = rng.randrange(1, len(term) - 1)
        for changed in (term[:n] + term[n + 1 :], term[:n] + term[n : n + 2][::-1] + term[n + 2 :]):
            forms.append(" ".join([*words[:pos], changed, *words[pos + 1 :]]))
    return list(dict.fromkeys(x for x in forms if x))


def documents():
    if set(PHRASES) != set(PARAPHRASES):
        raise RuntimeError("Review each report label before training.")
    used = set()
    for wid in sorted(PHRASES):
        # Label-specific random streams ensure reproducible augmentation.
        rng = random.Random("customer360-v3/" + wid)
        cases = []
        frames = list(FRAMES)
        if wid in SORTABLE:
            frames += [
                f"{{}} sort by {SORTABLE[wid]} {direction}"
                for direction in ("ascending", "descending")
            ]
        for phrase in (PHRASES[wid] + "|" + PARAPHRASES[wid]).split("|"):
            for form in surface_forms(phrase, rng):
                for frame in frames:
                    cases.append(frame.format(form))
        emitted = 0
        for _ in range(PER_INTENT * 8):
            text = rng.choice(cases) + rng.choice(CONTEXT)
            key = tokens(training_text(text))
            if not key or key in used:
                continue
            used.add(key)
            yield {"id": wid, "text": text}
            emitted += 1
            if emitted == PER_INTENT:
                break
        if emitted != PER_INTENT:
            raise RuntimeError(f"{wid} has only {emitted} examples")


def gzip_stream(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with (
        path.open("wb") as fp,
        gzip.GzipFile(fileobj=fp, filename="", mode="wb", mtime=0, compresslevel=9) as out,
    ):
        for raw in payload:
            out.write(raw)


def json_bytes(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()


def weights(channels, labels):
    """Fit saturated document-frequency weights and inter-report specificity.

    A term frequent in the target and rare in peer reports gets a high weight.
    Uniformly distributed background language contributes little or nothing.
    """
    totals = Counter()
    for wid in labels:
        totals.update(channels[wid])
    fitted = {}
    for wid in labels:
        row = {}
        for feature, df in channels[wid].items():
            if df < 4:
                continue
            # Smoothed positive log lift over a balanced label prior.
            contrast = math.log((df + 2) * len(labels) / (totals[feature] + 2 * len(labels)))
            weight = contrast * df / (df + 18)
            if weight >= 0.075:
                row[feature] = round(weight, 5)
        fitted[wid] = row
    return fitted


def train(corpus: Path):
    counts = Counter()
    word_df = {wid: Counter() for wid in PHRASES}
    char_df = {wid: Counter() for wid in PHRASES}
    seen = set()
    normalized = set()
    content = hashlib.sha256()
    with gzip.open(corpus, "rb") as raw:
        for line in raw:
            content.update(line)
            doc = json.loads(line)
            wid, text = doc["id"], doc["text"]
            if wid not in PHRASES or not isinstance(text, str) or len(text) > 240:
                raise ValueError("Unexpected input")
            key = text.casefold()
            if key in seen:
                raise ValueError("Duplicate question")
            seen.add(key)
            interpreted = training_text(text)
            terms = tokens(interpreted)
            if not terms:
                raise ValueError(f"No usable terms in {text}")
            if terms in normalized:
                raise ValueError("Duplicate normalized question")
            normalized.add(terms)
            words, chars = features(terms)
            counts[wid] += 1
            word_df[wid].update(words)
            char_df[wid].update(chars)
    if counts != Counter(dict.fromkeys(PHRASES, PER_INTENT)):
        raise ValueError("Unbalanced corpus")
    model = {
        "format": 3,
        "count": len(seen),
        "counts": dict(counts),
        "token_sequences": len(normalized),
        "corpus_sha256": content.hexdigest(),
        "stop": sorted(STOP),
        "stems": STEMS,
        "boards": {},
    }
    for name, labels in DASHBOARD_ALL_WIDGETS.items():
        words = weights(word_df, labels)
        chars = weights(char_df, labels)
        model["boards"][name] = {wid: {"words": words[wid], "chars": chars[wid]} for wid in labels}
    model["checksum"] = digest(model)
    return model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Refit from the shipped corpus and compare weights without writing",
    )
    options = parser.parse_args()
    if not options.check:
        gzip_stream(TRAIN_PATH, (json_bytes(row) for row in documents()))
    result = train(TRAIN_PATH)
    if options.check:
        with gzip.open(MODEL_PATH, "rb") as existing:
            if result != json.load(existing):
                raise ValueError("Stored weights do not match the corpus")
    else:
        gzip_stream(MODEL_PATH, [json_bytes(result)])
    print(f"{result['count']:,} utterances across {len(result['counts'])} balanced labels")
    print(f"{result['token_sequences']:,} distinct normalized lexical sequences")
    print(f"{len(result['boards'])} fitted indexes · corpus SHA-256 {result['corpus_sha256']}")
    print(f"Model checksum {result['checksum']}")


if __name__ == "__main__":
    main()
