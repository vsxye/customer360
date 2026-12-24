"""Offline word and subword retrieval over public, approved report descriptions.

The model contains only non-negative, sparse feature weights for each report.
It never contains records, user input, executable code or query strings.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

MODEL_PATH = Path(__file__).resolve().parents[1] / "data" / "retrieval-v3.json.gz"
# Keep comparative words, direction and negation. Only discard presentation /
# conversational framing here. Parsing filters uses the original user text.
STOP = frozenset(
    """
a an the i we me my us you our him her his their she he they it those this that
can could would will should do does did has have had need want like please now
of is in on at to for by as and from with per across each which what any about
give show tell retrieve display get load list see view check find fetch bring
open draw make put share pull give provide include return let build create add
widget widgets dashboard report reports data details custom figures numbers
graph chart table bar line pie donut graph format tabular mode grid visual
panel cards card results information info quick summary current selected
""".split()
) - {"card", "current", "share", "line"}
STEMS = {}
for pair in (
    "accounts account",
    "deposits deposit",
    "holdings holding",
    "branches branch",
    "clients client",
    "customers customer",
    "balances balance",
    "segments segment",
    "statuses status",
    "markets market",
    "products product",
    "channels channel",
    "charges charge",
    "fees fee",
    "commissions commission",
    "transfers transfer",
    "credits credit",
    "debits debit",
    "repayments repayment",
    "payments payment",
    "transactions transaction",
    "ratios ratio",
    "facilities facility",
    "collections collection",
    "loans loan",
    "inflows inflow",
    "outflows outflow",
    "currencies currency",
    "managers manager",
    "borrowers borrower",
    "limits limit",
    "profits profit",
    "losses loss",
    "trends trend",
    "instalments instalment",
    "years year",
    "months month",
    "days day",
    "expenses expense",
    "costs cost",
    "assets asset",
    "liabilities liability",
    "remittances remittance",
    "financed financing",
    "disbursed disbursement",
    "disbursements disbursement",
    "exposures exposure",
    "statistics stats",
    "rms rm",
    "earnings earning",
):
    original, stem = pair.split()
    STEMS[original] = stem

Channels = dict[str, dict[str, float]]
Fitted = dict[str, Channels]
Ranked = list[tuple[str, float]]


def tokens(interpreted: str) -> tuple[str, ...]:
    """Input was already stripped of private terms and normalized for routing."""
    words = re.findall(r"[a-z]+", interpreted[:900].replace("p&l", "pnl"))
    return tuple(STEMS.get(w, w) for w in words if len(w) > 1 and w not in STOP)[:48]


def features(terms: tuple[str, ...]) -> tuple[set[str], set[str]]:
    words = set(terms)
    words.update(f"{left} {right}" for left, right in zip(terms, terms[1:], strict=False))
    chars = set()
    for word in terms:
        padded = f" {word} "
        chars.update(padded[pos : pos + 3] for pos in range(len(word)))
    return words, chars


def reciprocal_rank(*channels: tuple[float, Ranked], k: int = 10) -> Ranked:
    """Weighted reciprocal rank fusion. Each source votes at most once per ID.

    The score is only used for ordering. Tied scores in an input share a rank.
    """
    if k < 1:
        raise ValueError("Rank constant must be positive")
    totals: dict[str, float] = defaultdict(float)
    for weight, channel in channels:
        previous = None
        seen = set()
        rank = 0
        for wid, score in channel:
            if wid in seen or not math.isfinite(score) or score <= 0:
                continue
            seen.add(wid)
            if score != previous:
                previous = score
                rank = len(seen)
            totals[wid] += weight / (k + rank)
    return sorted(totals.items(), key=lambda pair: (-pair[1], pair[0]))


def digest(payload: object) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@lru_cache(maxsize=1)
def load_model(path: Path = MODEL_PATH) -> dict:
    """Validate the fixed catalog and model bytes before serving a single turn."""
    with gzip.open(path, "rb") as stream:
        data = json.loads(stream.read(12_000_000))
    if (
        data["format"] != 3
        or data["count"] < 100_000
        or data["count"] != data["token_sequences"]
        or set(data["counts"]) != {wid for ids in DASHBOARD_ALL_WIDGETS.values() for wid in ids}
        or any(type(count) is not int or count <= 0 for count in data["counts"].values())
        or sum(data["counts"].values()) != data["count"]
        or data["stop"] != sorted(STOP)
        or data["stems"] != STEMS
        or set(data["boards"]) != set(DASHBOARD_ALL_WIDGETS)
        or data["checksum"] != digest({k: v for k, v in data.items() if k != "checksum"})
    ):
        raise ValueError("Invalid retrieval model. Rebuild from the reviewed training inputs.")
    for board, ids in DASHBOARD_ALL_WIDGETS.items():
        labels = data["boards"][board]
        if set(labels) != set(ids):
            raise ValueError(f"Refresh retrieval weights for {board} before deployment.")
        for report in labels.values():
            if set(report) != {"words", "chars"} or not all(
                row and all(0 < value < 100 for value in row.values()) for row in report.values()
            ):
                raise ValueError("Invalid lexical weights")
    return data


class LexicalIndex:
    """Inverted indexes specific to the dashboard. No global question cache."""

    def __init__(self, fitted: Fitted):
        self.words = defaultdict(list)
        self.chars = defaultdict(list)
        for wid, weights in fitted.items():
            for channel, postings in (("words", self.words), ("chars", self.chars)):
                for feature, coefficient in weights[channel].items():
                    postings[feature].append((wid, coefficient))

    def score(self, interpreted: str) -> tuple[Ranked, Ranked]:
        words, chars = features(tokens(interpreted))

        def vote(keys: set[str], postings: dict) -> Ranked:
            scores = defaultdict(float)
            for key in sorted(keys):
                for wid, weight in postings.get(key, ()):
                    scores[wid] += weight
            return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))

        return vote(words, self.words), vote(chars, self.chars)
