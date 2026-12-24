"""Optional report-scope evidence from the eight calibrated desk models.

No access to SQL, credentials or source values. The outside label is never a
report. Output may order approved candidates or suggest a clarification only.
"""

from __future__ import annotations

import gzip
import json
import math
from functools import lru_cache
from pathlib import Path

from app.agents.intents import intent_terms
from app.agents.retrieval import digest
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

MODEL_PATH = Path(__file__).with_name("scope-models.json.gz")
OTHER = "@outside"
SCALE = 1000


def features(terms):
    """Binary terms plus ordered word pairs and within-word character evidence."""
    terms = tuple(terms)
    data = {"w" + t: 1.0 for t in terms}
    for a, b in zip(terms, terms[1:], strict=False):
        data["b" + a + " " + b] = 0.6
    for t in terms:
        s = "^" + t + "$"
        for n in (3, 4):
            for i in range(len(s) - n + 1):
                data["c" + s[i : i + n]] = 0.24
    return data


@lru_cache(maxsize=1)
def load_scope(path: Path = MODEL_PATH):
    with gzip.open(path, "rb") as stream:
        raw = stream.read(16_000_001)
    if len(raw) > 16_000_000:
        raise ValueError("Unexpected scope model size")
    packet = json.loads(raw)
    if (
        packet.get("format") != 1
        or set(packet["boards"]) != set(DASHBOARD_ALL_WIDGETS)
        or digest({k: v for k, v in packet.items() if k != "checksum"}) != packet.get("checksum")
    ):
        raise ValueError("Scope model checksum or board mismatch")
    for board, ids in DASHBOARD_ALL_WIDGETS.items():
        model = packet["boards"][board]
        if (
            model["labels"] != sorted([OTHER, *ids])
            or not model["coef"]
            or not all(
                k[:1] in {"b", "w", "c"}
                and len(v) == len(ids) + 1
                and all(type(w) is int and abs(w) < 1_000_000 for w in v)
                for k, v in model["coef"].items()
            )
        ):
            raise ValueError("Unapproved scope labels or coefficients")
    return packet


def scope_rank(desk: str, interpreted: str) -> list[tuple[str, float]]:
    """Return normalized margins including the out-of-desk class if supported."""
    model = load_scope()["boards"].get(desk)
    if not model:
        return []
    terms = intent_terms(interpreted)
    scores = [0.0] * len(model["labels"])
    norm = 0.0
    hits = 0
    for feature, value in features(terms).items():
        vector = model["coef"].get(feature)
        if not vector:
            continue
        hits += feature[0] == "w"
        norm += value * value
        for i, weight in enumerate(vector):
            scores[i] += weight * value
    if not hits:
        return []
    norm = math.sqrt(norm) * SCALE
    return sorted(
        ((k, s / norm) for k, s in zip(model["labels"], scores, strict=True)),
        key=lambda item: (-item[1], item[0]),
    )
