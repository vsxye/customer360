"""Time-bounded offline scope training. Use the separate train_intents environment.

Example: python -m scripts.train_scope --seconds 12600 --out ../../run-scope
The inference artifact is checkpointed outside the app until validation.
"""

import argparse
import gzip
import json
import random
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import SGDClassifier
from sklearn.preprocessing import normalize

from app.agents.retrieval import digest
from app.agents.scope_model import OTHER, SCALE, features, load_scope
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS
from scripts.train_intents import LEGACY, REPORTS, TRAIN, group, read, terms


def metadata(catalog):
    data = []
    lookup = defaultdict(set)
    for label, item in sorted(catalog["reports"].items()):
        data.append((terms(item["title"]), label))
        for tool in item["queries"]:
            lookup[tool].add(label)
    seen = set()
    for name, spec in sorted(catalog["queries"].items()):
        # Bind the catalog to scope using only approved metadata. A supporting
        # lookup or policy tool must not be predicted as an independent report.
        labels = lookup.get(name, set())
        target = next(iter(labels)) if len(labels) == 1 else OTHER
        tool = name.replace("_", " ").lower()
        data.append((terms(tool), target))
        data.append((terms(spec["description"]), target))
        for table, cols in spec["sources"].items():
            seen.add(table)
            source = table.replace("_", " ").lower()
            data.append((terms(tool + " " + source), target))
            fields = " ".join(x.replace("_", " ").lower() for x in cols)
            data.append((terms(tool + " " + fields), target))
            data.append((terms(source), OTHER))
    assert seen == set(catalog["objects"]) and len(seen) == 24
    return sorted(set((k, label) for k, label in data if k))


def distort(key, rng):
    # Ballast words, transpositions, missing whitespace and dropped vowels.
    out = list(key)
    i = rng.randrange(len(out))
    w = out[i]
    j = rng.randrange(1, max(2, len(w) - 1))
    method = rng.randrange(6)
    if method == 0 and len(w) >= 5:
        out[i] = w[:j] + w[j + 1 :]
    elif method == 1 and len(w) >= 4:
        out[i] = w[:j] + w[j : j + 2][::-1] + w[j + 2 :]
    elif method == 2 and len(w) >= 6:
        out[i] = w[0] + "".join(c for c in w[1:] if c not in "aeiou")
    elif method == 3 and len(out) > 2:
        out[i : i + 2] = ["".join(out[i : i + 2])]
    elif method == 4 and len(out) > 2:
        rng.shuffle(out)
    else:
        out.insert(
            i, rng.choice(["pls", "bring", "again", "review", "urgently", "kindly", "quickly"])
        )
    return tuple(out)


def samples():
    a, sa = read(REPORTS)
    b, sb = read(LEGACY)
    cat = json.loads((TRAIN / "scope-catalog.json").read_bytes())
    counts = defaultdict(int)
    for d in a:
        for pair, n in (a[d] + b[d]).items():
            counts[pair] += n
    keys = sorted(counts)
    schema = metadata(cat)
    return (
        keys,
        counts,
        schema,
        {
            "sources": [sa, sb],
            "schema_digest": digest(cat),
            "coverage": {k: len(v) for k, v in cat.items()},
            "metadata_examples": len(schema),
        },
    )


def targets(pairs, desk):
    allowed = DASHBOARD_ALL_WIDGETS[desk]
    return np.array([label if label in allowed else OTHER for key, label in pairs])


def evaluate(pred, target, desk):
    active = target != OTHER
    correct = pred == target
    recall = float(correct[active].mean())
    spec = float(correct[~active].mean())
    per_report = [
        float(correct[target == label].mean())
        for label in DASHBOARD_ALL_WIDGETS[desk]
        if (target == label).any()
    ]
    return 0.4 * recall + 0.3 * sum(per_report) / len(per_report) + 0.3 * spec, recall, spec


def fit(desk, x, y, weights, cfg, seed):
    # The default negative class includes every off-desk label.
    model = SGDClassifier(
        loss="log_loss",
        fit_intercept=False,
        average=True,
        max_iter=cfg["epochs"],
        tol=None,
        alpha=cfg["alpha"],
        random_state=seed,
    )
    model.fit(x, y, sample_weight=weights * np.where(y == OTHER, cfg["negative"], 1.0))
    if model.classes_.tolist() != sorted([OTHER, *DASHBOARD_ALL_WIDGETS[desk]]):
        raise ValueError("Insufficient training coverage")
    return model


def config(seed):
    rng = random.Random(seed)
    return dict(
        alpha=10 ** rng.uniform(-5.4, -3.5),
        negative=rng.uniform(0.12, 0.62),
        noisy=rng.uniform(0.15, 1.2),
        schema=rng.uniform(0.2, 2.0),
        power=rng.uniform(0, 0.6),
        epochs=rng.randint(8, 22),
    )


def dataset(pairs, counts, schema, seed):
    rng = random.Random(seed)
    noisy = [(distort(k, rng), label) for k, label in pairs]
    examples = pairs + noisy + schema
    encoder = DictVectorizer()
    x = normalize(encoder.fit_transform(features(key) for key, _ in examples))
    counts = np.array([counts[p] for p in pairs])

    def weights(cfg):
        base = counts ** cfg["power"]
        base = base / base.mean()
        return np.concatenate([base, base * cfg["noisy"], np.full(len(schema), cfg["schema"])])

    return encoder, examples, x, weights


def test_matrix(encoder, examples, seed):
    rng = random.Random(seed)
    validation = examples + [(distort(k, rng), label) for k, label in examples]
    return normalize(encoder.transform(features(key) for key, _ in validation)), validation


def save(run, keys, counts, schema, winners):
    encoder, rows, x, weights = dataset(keys, counts, schema, 2480)
    names = encoder.get_feature_names_out().tolist()
    boards = {}
    for desk, row in winners.items():
        cfg = row["config"]
        model = fit(desk, x, targets(rows, desk), weights(cfg), cfg, row["seed"])
        coef = np.rint(model.coef_.T * SCALE).astype(int)
        boards[desk] = {
            "labels": model.classes_.tolist(),
            "coef": {name: coef[i].tolist() for i, name in enumerate(names) if coef[i].any()},
        }
    payload = {"format": 1, "schema_digest": run["schema_digest"], "boards": boards}
    payload["checksum"] = digest(payload)
    return payload


def checkpoint(out, payload, run):
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    path = out / "checkpoint.tmp"
    path.write_bytes(gzip.compress(raw, compresslevel=4, mtime=0))
    load_scope.cache_clear()
    if load_scope(path) != payload:
        raise ValueError("Checkpoint read-back failed.")
    path.replace(out / "scope-models.json.gz")
    report = dict(run, checksum=payload["checksum"])
    temp = out / "stats.tmp"
    temp.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temp.replace(out / "scope.stats.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=12600)
    parser.add_argument(
        "--rounds", type=int, default=0, help="Use a fixed number of rounds for reproducibility"
    )
    args = parser.parse_args()
    if args.seconds < 1 or args.rounds < 0:
        parser.error("positive duration or number of rounds required")
    args.out.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    keys, counts, schema, run = samples()
    winners = {}
    seed = 0
    valid = [p for p in keys if int(digest(["scope-validation", group(p[0])])[:8], 16) % 5 == 0]
    excluded = set(valid)
    training = [p for p in keys if p not in excluded]
    run.update(
        validation="Distinct normalized word groups withheld. Includes a fixed noisy variant per group. Scores select parameters, not independent test results.",
        development_rows=len(training),
        validation_rows=len(valid) * 2,
        boards=winners,
    )
    print("Training on approved catalog", run, flush=True)
    last_save = 0
    while True:
        seed += 1
        encoder, rows, x, weights = dataset(training, counts, schema, seed)
        xv, check = test_matrix(encoder, valid, 10009)
        cfg = config(seed)
        weight = weights(cfg)
        stats = {}
        for desk in sorted(DASHBOARD_ALL_WIDGETS):
            model = fit(desk, x, targets(rows, desk), weight, cfg, seed)
            score, recall, spec = evaluate(model.predict(xv), targets(check, desk), desk)
            stats[desk] = round(score, 6)
            if desk not in winners or score > winners[desk]["score"]:
                winners[desk] = dict(
                    seed=seed,
                    config=cfg,
                    score=score,
                    in_scope_recall=recall,
                    outside_rejection=spec,
                )
        elapsed = time.monotonic() - start
        run.update(rounds=seed, elapsed_seconds=round(elapsed, 3), candidate_fits=8 * seed)
        print(json.dumps(dict(round=seed, elapsed=round(elapsed, 2), validation=stats)), flush=True)
        done = seed >= args.rounds if args.rounds else elapsed >= args.seconds
        if done or not last_save or elapsed - last_save >= 300:
            packet = save(run, keys, counts, schema, winners)
            checkpoint(args.out, packet, run)
            last_save = elapsed
        if done:
            break


if __name__ == "__main__":
    main()
