"""Read-only, per-desk intent models. Raw inputs are never cached.

The caller supplies the routing copy, already interpreted by banking_language.
Returned scores compare reports within this desk. They are not estimates of
user identity, authority, approval probability or correctness on real data.
"""

from __future__ import annotations

import gzip
import json
import math
from functools import lru_cache
from pathlib import Path

from app.agents.retrieval import STEMS, STOP, digest, tokens
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

MODEL_PATH = Path(__file__).with_name("intent-models.json.gz")
# Presentation and politeness terms can occur more often in some desks' frames.
# Do not learn to predict the report from them.
FILLER = frozenset("up look review team meeting briefing canvas form one pls plz shw".split())
WEIGHTS = {"w": 1.0, "b": 0.65, "c": 0.38}
QUANT = 1000


def intent_terms(text: str) -> tuple[str, ...]:
    return tuple(t for t in tokens(text) if t not in FILLER and len(t) <= 48)


def intent_features(terms: tuple[str, ...]) -> dict[str, float]:
    # Binary rather than count features prevent repeated words dominating the vote.
    features = {"w" + w: WEIGHTS["w"] for w in terms}
    for a, b in zip(terms, terms[1:], strict=False):
        features["b" + a + " " + b] = WEIGHTS["b"]
    for w in terms:
        padded = "^" + w + "$"
        for i in range(len(w)):
            features["c" + padded[i : i + 3]] = WEIGHTS["c"]
    return features


@lru_cache(maxsize=1)
def load_intents(path: Path = MODEL_PATH) -> dict:
    with gzip.open(path, "rb") as f:
        payload = f.read(8_000_001)
    if len(payload) > 8_000_000:
        raise ValueError("Oversized intent model")
    data = json.loads(payload)
    if (
        data.get("format") != 1
        or data.get("checksum") != digest({k: v for k, v in data.items() if k != "checksum"})
        or data["stop"] != sorted(STOP)
        or data["filler"] != sorted(FILLER)
        or data["stems"] != STEMS
        or data["weights"] != WEIGHTS
        or data["scale"] != QUANT
        or not 0.1 <= data["temperature"] <= 5
        or set(data["boards"]) != set(DASHBOARD_ALL_WIDGETS)
    ):
        raise ValueError("Invalid intent models. Rebuild using the reviewed training inputs.")
    for desk, ids in DASHBOARD_ALL_WIDGETS.items():
        board = data["boards"][desk]
        if (
            board["labels"] != sorted(ids)
            or type(board.get("training_pairs")) is not int
            or board["training_pairs"] < 1
            or not board["coef"]
            or not all(
                feature[:1] in WEIGHTS
                and len(values) == len(ids)
                and all(type(i) is int and abs(i) < 1_000_000 for i in values)
                for feature, values in board["coef"].items()
            )
        ):
            raise ValueError(f"Invalid intent weights or labels for {desk}")
    return data


def preview_intents() -> dict:
    """Read the same fitted parameters into the standalone offline preview."""
    return load_intents()


def rank_intents(dashboard: str, text: str) -> list[tuple[str, float]]:
    model = load_intents()
    board = model["boards"].get(dashboard)
    if not board:
        return []
    terms = intent_terms(text)
    labels = board["labels"]
    scores = [0.0] * len(labels)
    norm = 0.0
    words = set(terms)
    known = 0
    for feature, x in intent_features(terms).items():
        vector = board["coef"].get(feature)
        if vector is None:
            continue
        known += feature.startswith("w")
        norm += x * x
        for i, w in enumerate(vector):
            scores[i] += x * w
    # Do not force a winner for an unseen request. A partial match may help
    # rank clarification choices, but must not get the score of a complete one.
    if not known:
        return []
    peak = max(scores)
    denominator = math.sqrt(norm) * QUANT * model["temperature"]
    raw = [math.exp((s - peak) / denominator) for s in scores]
    multiplier = math.sqrt(known / len(words)) / sum(raw)
    pairs = [(label, raw[i] * multiplier) for i, label in enumerate(labels)]
    return sorted(pairs, key=lambda pair: (-pair[1], pair[0]))
