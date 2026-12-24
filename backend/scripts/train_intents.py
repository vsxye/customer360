"""Train eight offline, quantized, multinomial logistic regression models.

Run from backend with a separate Python 3.12 training environment:
    python -m pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
    python -m scripts.train_intents

The serving environment uses only the standard library. No question logs,
bank credentials, identifiers or client records are read by this trainer.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np  # noqa: E402
import scipy  # noqa: E402
import sklearn  # noqa: E402
from scipy.optimize import minimize_scalar  # noqa: E402
from scipy.special import logsumexp  # noqa: E402
from sklearn.feature_extraction import DictVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.preprocessing import normalize  # noqa: E402

from app.agents.intents import (  # noqa: E402
    FILLER,
    MODEL_PATH,
    QUANT,
    WEIGHTS,
    intent_features,
    intent_terms,
    load_intents,
)
from app.agents.retrieval import STEMS, STOP, digest  # noqa: E402
from app.services.banking_language import routing_text  # noqa: E402
from app.services.report_phrases import PREFIXES, SUFFIXES  # noqa: E402
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS  # noqa: E402
from scripts.train_retrieval import CONTEXT, FRAMES, SORTABLE  # noqa: E402

TRAIN = Path(__file__).resolve().parents[1] / "training"
REPORTS = "report-phrases.jsonl.gz"
LEGACY = "banking-v3.jsonl.gz"


def options(values):
    return "|".join(re.escape(x) for x in sorted(set(values) - {""}, key=lambda x: (-len(x), x)))


PREFIX = re.compile("^" + "(?:" + options(v + " " for v in PREFIXES if v) + ")")
SUFFIX = re.compile("(?:" + options(" " + v for v in SUFFIXES if v) + ")$")
CONTEXT_END = re.compile("(?:" + options(CONTEXT) + ")$")
SORT = re.compile(r" sort by .+ (?:ascending|descending)$")


def core(question: str, source: str) -> str:
    if source == REPORTS:
        return SUFFIX.sub("", PREFIX.sub("", question))
    plain = CONTEXT_END.sub("", question)
    if " sort by " in plain and any(v in plain for v in SORTABLE.values()):
        return SORT.sub("", plain)
    for frame in sorted(FRAMES, key=lambda v: -len(v)):
        first, last = frame.split("{}")
        if plain.startswith(first) and plain.endswith(last):
            return plain[len(first) : len(plain) - len(last)]
    return plain


# Count identical normalized inputs once, retaining their multiplicity as
# sample weights. The only cached strings are synthetic public training cores.
@lru_cache(maxsize=100_000)
def terms(text):
    return intent_terms(routing_text(text))


def read(source):
    counts = defaultdict(Counter)
    by_id = defaultdict(list)
    for desk, labels in DASHBOARD_ALL_WIDGETS.items():
        for label in labels:
            by_id[label].append(desk)
    sha = hashlib.sha256()
    n = 0
    with gzip.open(TRAIN / source, "rb") as f:
        for raw in f:
            sha.update(raw)
            row = json.loads(raw)
            label = row["id"]
            desks = [row["dashboard"]] if source == REPORTS else by_id[label]
            key = terms(core(row["text"], source))
            if not desks or not key:
                raise ValueError(f"Review empty example {row}")
            for desk in desks:
                if label not in DASHBOARD_ALL_WIDGETS[desk]:
                    raise ValueError("Outside desk catalog")
                counts[desk][(key, label)] += 1
            n += 1
    return counts, {"rows": n, "sha256": sha.hexdigest()}


def group(terms):
    # All wrappers, reorderings and repetitions of a normalized bag travel together.
    return tuple(sorted(set(terms)))


def split(terms):
    return int(digest(["intent-v1", group(terms)])[:8], 16) % 100


def fit(counts):
    pairs = sorted(counts)
    encoder = DictVectorizer()
    x = normalize(encoder.fit_transform(intent_features(k) for k, _ in pairs))
    y = [label for _, label in pairs]
    # Retain the exact likelihood contribution of repeated synthetic requests.
    model = LogisticRegression(C=0.5, fit_intercept=False, max_iter=350, tol=1e-7)
    model.fit(x, y, sample_weight=[counts[p] for p in pairs])
    coefficients = np.rint(model.coef_.T * QUANT).astype(int)
    if model.n_iter_.max() >= model.max_iter:
        raise RuntimeError("Optimization did not converge")
    return {
        "labels": model.classes_.tolist(),
        "coef": {name: coefficients[i].tolist() for name, i in encoder.vocabulary_.items()},
    }


def logits(model, pairs):
    labels = model["labels"]
    rows = []
    for key, label in sorted(pairs):
        features = intent_features(key)
        matched = {f: w for f, w in features.items() if f in model["coef"]}
        if not any(f.startswith("w") for f in matched):
            rows.append((None, labels.index(label)))
            continue
        vector = np.array([model["coef"][f] for f in matched])
        x = np.array(list(matched.values()))
        rows.append((x @ vector / (np.linalg.norm(x) * QUANT), labels.index(label)))
    return rows


def evaluate(rows, temperature):
    predicted = [(x, y) for x, y in rows if x is not None]
    rank = [list(np.argsort(-x, kind="stable")).index(y) + 1 for x, y in predicted]
    return {
        "examples": len(rows),
        "abstained": len(rows) - len(predicted),
        "correct": rank.count(1),
        "accuracy": round(rank.count(1) / len(rows), 6),
        "mrr": round(sum(1 / r for r in rank) / len(rows), 6),
        "mean_log_loss_answered": round(
            sum(logsumexp(x / temperature) - x[y] / temperature for x, y in predicted)
            / len(predicted),
            6,
        ),
    }


def main():
    reports, a = read(REPORTS)
    old, b = read(LEGACY)
    print("Read", a, b, flush=True)
    sources = {REPORTS: a, LEGACY: b}
    calibration = []
    test = {}
    challenge = {}
    boards = {}
    stats = {}
    for desk in sorted(DASHBOARD_ALL_WIDGETS):
        examples = reports[desk]
        train = Counter({k: v for k, v in examples.items() if split(k[0]) < 70})
        valid = {k for k in examples if 70 <= split(k[0]) < 85}
        held = {k for k in examples if split(k[0]) >= 85}
        probe = fit(train)
        calibration.extend(logits(probe, valid))
        test[desk] = logits(probe, held)
        # Score a second generator before it enters training. Exclude every
        # core signature in the first corpus and reserve separate legacy groups
        # for temperature tuning (never classifier fitting at this stage).
        used = {group(k) for k, _ in examples}
        unseen = {k for k in old[desk] if group(k[0]) not in used}
        legacy_valid = {k for k in unseen if split(k[0]) < 25}
        calibration.extend(logits(probe, legacy_valid))
        challenge[desk] = logits(probe, unseen - legacy_valid)
        # The final model sees both full datasets, including all evaluation items.
        combined = examples + old[desk]
        boards[desk] = fit(combined)
        boards[desk]["training_pairs"] = combined.total()
        stats[desk] = {
            "training_pairs": combined.total(),
            "distinct_normalized_pairs": len(combined),
            "features": len(boards[desk]["coef"]),
            "probe_fit_groups": len({group(k) for k, _ in train}),
            "calibration_groups": len({group(k) for k, _ in valid}),
            "test_groups": len({group(k) for k, _ in held}),
            "challenge_calibration_groups": len({group(k) for k, _ in legacy_valid}),
            "challenge_test_groups": len({group(k) for k, _ in unseen - legacy_valid}),
        }
        print(desk, stats[desk], flush=True)

    # Do not sharpen already confident predictions on synthetic language.
    width = max(len(x) for x, _ in calibration if x is not None)
    centered = np.array(
        [
            np.pad(x - x[y], (0, width - len(x)), constant_values=-np.inf)
            for x, y in calibration
            if x is not None
        ]
    )

    def loss(t):
        return logsumexp(centered / t, axis=1).sum()

    temperature = round(float(minimize_scalar(loss, bounds=(1, 5), method="bounded").x), 6)
    for desk in stats:
        stats[desk]["probe_test"] = evaluate(test[desk], temperature)
        stats[desk]["challenge_test"] = evaluate(challenge[desk], temperature)
    payload = {
        "format": 1,
        "temperature": temperature,
        "source_rows": sum(r["rows"] for r in sources.values()),
        "source_fingerprint": digest(sources),
        "boards": boards,
        "stop": sorted(STOP),
        "filler": sorted(FILLER),
        "stems": STEMS,
        "scale": QUANT,
        "weights": WEIGHTS,
    }
    payload["checksum"] = digest(payload)
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    MODEL_PATH.write_bytes(gzip.compress(raw, mtime=0))
    load_intents.cache_clear()
    if load_intents() != payload:
        raise ValueError("Saved parameters differ from fitted model")
    report = {
        "training": "Eight multinomial logistic regressions. L2-normalized binary word, bigram and character trigram features. Repeated synthetic frames collapsed with frequency weights. Full refit after evaluation.",
        "probe": "Fit probes only on report-phrases. Fixed hash of sorted distinct normalized core terms assigned 70/15/15 fit, temperature, test. Separate banking-v3 challenge excludes those signatures and assigns 25/75 temperature, test. Unique normalized labeled phrases scored once. Related templates and typos can share terms. No real-user or end-to-end accuracy inferred.",
        "score": "Within-desk softmax rank score times square root of word coverage. Log loss measures logits before coverage discount. No known words counts as abstention and miss.",
        "sources": sources,
        "environment": {
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "sklearn": sklearn.__version__,
        },
        "source_rows": payload["source_rows"],
        "training_pairs": sum(v["training_pairs"] for v in stats.values()),
        "boards": stats,
        "temperature": temperature,
        "probe_test": evaluate(sum(test.values(), []), temperature),
        "challenge_test": evaluate(sum(challenge.values(), []), temperature),
        "checksum": payload["checksum"],
        "artifact_sha256": hashlib.sha256(MODEL_PATH.read_bytes()).hexdigest(),
    }
    (TRAIN / "intents.stats.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf8"
    )
    print(
        report["probe_test"],
        report["challenge_test"],
        "temperature",
        temperature,
        "model",
        MODEL_PATH.stat().st_size,
        flush=True,
    )


if __name__ == "__main__":
    main()
