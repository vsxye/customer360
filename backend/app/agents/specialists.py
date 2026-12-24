"""One independently fitted, read-only report retriever for each dashboard.

Each model loads fitted word and trigram weights and indexes the current catalog.
Customer data, questions and model-generated text never become training data.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher

from app.agents.intents import load_intents, rank_intents
from app.agents.retrieval import LexicalIndex, digest, load_model, reciprocal_rank, tokens
from app.agents.scope_model import OTHER, load_scope, scope_rank
from app.config import settings
from app.services.banking_language import routing_text
from app.services.banking_metrics import metric_catalog
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, KEYWORD_CATALOG, normalize_query

ROLES = {
    "customer-360": (
        "Customer 360",
        "Account holdings, customer profile, loan obligations and repayments. Separate evidence from affordability scenarios.",
    ),
    "rm": (
        "Relationship Manager",
        "Relationship portfolios. Distinguish portfolio size, deposit rankings and loan performance.",
    ),
    "ceo": (
        "CEO",
        "Executive performance, profitability, efficiency, concentration and segment risk.",
    ),
    "cfo": (
        "CFO",
        "Financial indicators, fee mix, general ledger results and branch profitability.",
    ),
    "head-of-business": (
        "Head of Business",
        "Business segment revenue, deposit trends and active loan repayments.",
    ),
    "marketing": (
        "Marketing",
        "Retail onboarding, deposit mix, account status and dormancy by branch.",
    ),
    "credit": (
        "Credit",
        "Portfolio arrears, non-performing loans and credit exposures. Never make credit decisions.",
    ),
    "agency-banking": (
        "Branch & Agency",
        "Deposit inflows and branch balances. Distinguish account currency from local currency.",
    ),
}
_STOP = frozenset(
    "a an can you me the show display get for please chart table of what are is our report open as in by graph to on".split()
)


def safe_question(text: str) -> str:
    """Strip identifiers and free-form filter literals before any remote inference."""
    text = re.split(
        r"(?i)\b(?:where(?!\s+(?:does?|did|were|was|can|is|are|has|have)\b)|whr|filter(?:ed)? by|excluding)\b|"
        r"\b(?:name|customer name|date of birth|dob|passport(?: number)?|national id|"
        r"phone|mobile|e[- ]?mail|address|password|passcode|pin)\s*(?:\bis\b|[:=])",
        text,
        maxsplit=1,
    )[0]
    text = re.sub(
        r"(?i)\b(?:cif|account(?: number| no)?|rm id|branch code)\s*[:#=]?\s*[\w-]*\d[\w-]*",
        " identifier ",
        text,
    )
    text = re.sub(r'''(?<!\w)'[^']*'|"[^"]*"|[^\s@]+@[^\s@]+|\b[\w-]*\d[\w-]*\b''', " ", text)
    return text.strip()[:900]


def _features(text: str) -> set[str]:
    grams = set()
    for term in normalize_query(text).split():
        if term in _STOP or len(term) < 2:
            continue
        word = " " + term + " "
        grams.update(word[start : start + 3] for start in range(len(word) - 2))
    return grams


@dataclass(frozen=True)
class Specialist:
    dashboard: str
    version: str
    idf: dict[str, float]
    examples: tuple[tuple[str, dict[str, float]], ...]
    postings: dict[str, list[tuple[int, float]]]
    lexical: LexicalIndex
    training_count: int

    @property
    def llm(self) -> str:
        return settings.agent_llm_models.get(self.dashboard, f"c360-{self.dashboard}:v1")

    @property
    def name(self) -> str:
        return ROLES[self.dashboard][0] + " specialist"

    @classmethod
    def fit(cls, dashboard: str, catalog: dict) -> Specialist:
        samples = [
            (wid, phrase)
            for wid in DASHBOARD_ALL_WIDGETS[dashboard]
            for phrase in [
                *KEYWORD_CATALOG[wid],
                catalog[wid]["title"],
                catalog[wid]["description"] or "",
            ]
            if phrase
        ]
        vectors = [(wid, _features(phrase)) for wid, phrase in samples]
        freq = Counter(g for _, grams in vectors for g in grams)
        weights = {g: 1 + math.log((len(vectors) + 1) / (n + 1)) for g, n in freq.items()}
        artifact = load_model()
        board = artifact["boards"][dashboard]
        lexical = LexicalIndex(board)
        version = digest([samples, artifact["checksum"], load_intents()["checksum"], load_scope()["checksum"]])[:12]
        training_count = sum(artifact["counts"][wid] for wid in board)
        model = cls(
            dashboard, f"{dashboard}-rrf-v4-{version}", weights, (), {}, lexical, training_count
        )
        examples = tuple((wid, model.vector(grams)) for wid, grams in vectors)
        postings: dict[str, list[tuple[int, float]]] = {}
        for index, (_, features) in enumerate(examples):
            for gram, weight in features.items():
                postings.setdefault(gram, []).append((index, weight))
        return cls(dashboard, model.version, weights, examples, postings, lexical, training_count)

    def vector(self, features: set[str]) -> dict[str, float]:
        weights = {g: self.idf.get(g, 3.0) for g in features}
        norm = math.sqrt(math.fsum(w * w for w in weights.values())) or 1.0
        return {key: weight / norm for key, weight in weights.items()}

    def catalog_rank(self, interpreted: str, previous: list[str]) -> list[tuple[str, float]]:
        vector = self.vector(_features(interpreted))
        # Enumerating the shared trigrams makes a larger phrase catalog cheap
        # without caching staff questions or changing cosine similarity.
        dots = [0.0] * len(self.examples)
        for gram, weight in sorted(vector.items()):
            for index, coefficient in self.postings.get(gram, ()):
                dots[index] += weight * coefficient
        scores: dict[str, float] = {}
        for (wid, _), similarity in zip(self.examples, dots, strict=True):
            scores[wid] = max(similarity, scores.get(wid, 0.0))
        ranked = [
            (wid, min(1, score + (0.035 if wid in previous else 0)))
            for wid, score in scores.items()
            if score > 0.25
        ]
        return sorted(ranked, key=lambda pair: -pair[1])

    def rank(self, prompt: str, previous: list[str]) -> list[tuple[str, float]]:
        """Fuse five complementary rankings, preserving strong catalog anchors.

        Rank fusion supplies order only. Thresholds for automatic selection use
        absolute lexical evidence separately so a weak single candidate cannot
        win by default. Scores are routing heuristics, never probabilities.
        """
        interpreted = routing_text(safe_question(prompt))
        catalog = self.catalog_rank(interpreted, previous)
        words, chars = self.lexical.score(interpreted)
        # Weak partial catalog matches should not drown out strong evidence
        # from both trained channels. Truncate near-zero tails before voting.
        catalog_weight = 1.5 if catalog and catalog[0][1] >= 0.70 else 0.65

        def supported(rows):
            return [row for row in rows if row[1] >= 0.20 * rows[0][1]]

        intent = rank_intents(self.dashboard, interpreted)
        supported_intents = [(wid, score) for wid, score in intent if score >= 0.20]
        scope = scope_rank(self.dashboard, interpreted)
        domain = []
        if scope and scope[0][0] != OTHER:
            gap = scope[0][1] - scope[1][1]
            if gap >= 0.5:
                domain = [(scope[0][0], 1.0)]
        merged = reciprocal_rank(
            (catalog_weight, catalog), (1.0, supported(words)), (0.8, supported(chars)),
            (1.35, supported_intents), (0.85, domain),
        )
        if not merged:
            return []
        # A literal match has priority. Do not disturb ties between equivalent
        # catalog aliases, which the downstream ambiguity gate must inspect.
        anchors = [wid for wid, score in catalog if score >= 0.999]
        order = anchors + [wid for wid, _ in merged if wid not in anchors]
        scores = dict(catalog)
        # Classifier certainty alone cannot clear a selection threshold.
        # A second channel must corroborate it, and the planner checks scope.
        if intent and intent[0][1] >= 0.53:
            predicted = intent[0][0]
            if any(wid == predicted for wid, _ in supported(words) + supported(chars)):
                scores[predicted] = max(scores.get(predicted, 0), 0.42)
        # An unseen paraphrase may have little catalog overlap. Retain it in
        # the clarification list when both learned views found support.
        if words and chars:
            for candidate in set(dict(supported(words))) & set(dict(supported(chars))):
                scores[candidate] = max(0.42, scores.get(candidate, 0.0))
        if words and chars and words[0][0] == chars[0][0]:
            wid = words[0][0]
            terms = set(tokens(interpreted))
            # Count distinct informative terms. Repetition, near-duplicates and
            # common syntax alone cannot clear the automatic retrieval gate.
            matched = sum(
                any(key == wid and weight >= 0.30 for key, weight in self.lexical.words.get(t, ()))
                for t in terms
            )
            coverage = matched / max(1, len(terms))
            if matched >= 2 and coverage >= 0.50:
                margin = min(
                    1 - (row[1][1] / row[0][1] if len(row) > 1 else 0) for row in (words, chars)
                )
                evidence = 0.49 + 0.24 * coverage + 0.19 * margin
                scores[wid] = max(evidence, scores.get(wid, 0))
        ranked = []
        # A disagreement between order and evidence gives a tie for review.
        ceiling = 1.0
        for wid in order:
            score = scores.get(wid, 0)
            if score > 0.25:
                ceiling = min(ceiling, score)
                ranked.append((wid, ceiling))
        return ranked

    def corrects_phrase(self, question: str, ranked: list[tuple[str, float]]) -> bool:
        """Prefer a nearly exact whole phrase over a hit on one generic word."""
        if (
            not ranked
            or ranked[0][1] < 0.69
            or (len(ranked) > 1 and ranked[0][1] - ranked[1][1] < 0.12)
        ):
            return False
        words = [w for w in normalize_query(question).split() if w not in _STOP]
        if not 1 <= len(words) <= 6 or any(not w.isalpha() for w in words):
            return False
        for phrase in KEYWORD_CATALOG[ranked[0][0]]:
            expected = [w for w in normalize_query(phrase).split() if w not in _STOP]
            if len(words) != len(expected) or words == expected:
                continue
            errors = [
                (actual, target)
                for actual, target in zip(words, expected, strict=True)
                if actual != target
            ]
            if len(errors) <= 2 and all(
                min(len(actual), len(target)) >= 5
                and actual[0] == target[0]
                and SequenceMatcher(None, actual, target).ratio() >= 0.86
                for actual, target in errors
            ):
                return True
        return False

    def info(self, status: str = "ready") -> dict:
        return {
            "dashboard_id": self.dashboard,
            "name": self.name,
            "model": self.version,
            "training_count": self.training_count,
            "intent_training_count": load_intents()["boards"][self.dashboard]["training_pairs"],
            "retrieval_channels": ["word-bigrams", "character-trigrams", "catalog-tfidf", "intent-classifier", "scope-classifier"],
            "status": status,
            "tools": DASHBOARD_ALL_WIDGETS[self.dashboard],
            "language_model": self.llm if settings.agent_llm_enabled else None,
            "model_profile": settings.model_profile,
            "router_base": (
                settings.llm_model
                if settings.agent_llm_enabled and self.dashboard not in settings.agent_llm_models
                else None
            ),
            "answer_model": settings.llm_answer_model if settings.agent_llm_enabled else None,
            "embedding_model": settings.embedding_model if settings.agent_llm_enabled else None,
        }

    def instruction(self) -> str:
        return (
            ROLES[self.dashboard][1]
            + " Use only these report IDs: "
            + ", ".join(DASHBOARD_ALL_WIDGETS[self.dashboard])
        )


def deploy() -> dict[str, Specialist]:
    catalog = metric_catalog()
    if ROLES.keys() != DASHBOARD_ALL_WIDGETS.keys():
        raise ValueError("Every dashboard needs exactly one specialist")
    if set(settings.agent_llm_models) - ROLES.keys():
        raise ValueError("Unknown dashboard in AGENT_LLM_MODELS")
    return {dashboard: Specialist.fit(dashboard, catalog) for dashboard in ROLES}


AGENTS = deploy()


def dashboard_for(wid: str, active: str) -> str:
    if wid in DASHBOARD_ALL_WIDGETS[active]:
        return active
    return next(key for key, ids in DASHBOARD_ALL_WIDGETS.items() if wid in ids)
