"""Offline plan, ranking and training overlap checks on two fixed test sets.

Run from backend with AGENT_LLM_ENABLED=false and LLM_NARRATE_ENABLED=false.
No customer data or company connection is required. After the initial blind run
the independent cases remain public regressions. Never fit on these prompts.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from app.agents.intents import rank_intents
from app.agents.scope_model import scope_rank
from app.agents.specialists import AGENTS
from app.config import settings
from app.services.banking_language import routing_text
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS
from scripts.verify_million import check

ROOT = Path(__file__).resolve().parents[1]


def normalized(text: str) -> str:
    return re.sub("[^a-z0-9]+", " ", text.lower()).strip()


def score(questions):
    counts = Counter()
    misses = []
    for question in questions:
        prompt, desk, wanted = (question[key] for key in ("prompt", "desk", "id"))
        prompt_copy = routing_text(prompt)
        result = check((prompt, "independent", desk, desk, [wanted], "NONE", []))
        for key, ranking in [
            ("retrieval", AGENTS[desk].rank(prompt, [])),
            ("intent", rank_intents(desk, prompt_copy)),
            ("scope", scope_rank(desk, prompt_copy)),
        ]:
            counts[key] += int(bool(ranking) and ranking[0][0] == wanted)
        support = (
            wanted == "c360-credit-history"
            and result[11]
            and result[9] == "NONE"
            and sorted(result[8]) == [wanted, "c360-loan-repayment"]
        )
        counts["questions"] += 1
        counts["validated_desk"] += int(result[11])
        counts["exact_plan"] += int(result[12])
        counts["with_supporting_report"] += int(result[12] or support)
        counts["asked_for_clarification"] += int(result[10])
        if not result[12]:
            misses.append(dict(**question, routed=result[7], reports=result[8], paired=support))
    return dict(counts), misses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--details", action="store_true")
    parser.add_argument(
        "--questions",
        type=Path,
        help="Instead of the regression sets, evaluate a separate JSON list with desk, id, prompt. No personal data.",
    )
    args = parser.parse_args()
    if settings.model_profile != "search":
        parser.error("Set AGENT_LLM_ENABLED=false and LLM_NARRATE_ENABLED=false before running")
    results = {}
    prompts = {}
    sources = (
        [args.questions]
        if args.questions
        else [
            ROOT / "validation" / (name + ".json")
            for name in ("desk-regression", "independent", "production-check", "new-wording")
        ]
    )
    for path in sources:
        name = path.stem
        data = path.read_bytes()
        queries = json.loads(data)
        if not isinstance(queries, list) or not queries:
            parser.error("Expected a nonempty list of question objects")
        for n, item in enumerate(queries, 1):
            if (
                not isinstance(item, dict)
                or any(
                    not isinstance(item.get(key), str) or not item[key].strip()
                    for key in ("prompt", "desk", "id")
                )
                or item["desk"] not in AGENTS
                or item["id"] not in DASHBOARD_ALL_WIDGETS[item["desk"]]
            ):
                parser.error(f"Review the prompt, report ID or dashboard in row {n}")
        prompts[name] = {normalized(x["prompt"]) for x in queries}
        counts, misses = score(queries)
        results[name] = dict(**counts, sha256=hashlib.sha256(data).hexdigest())
        if args.details:
            results[name]["misses"] = misses
    overlaps = {key: set() for key in prompts}
    for filename in ("banking-v3", "report-phrases", "actions"):
        with gzip.open(ROOT / "training" / (filename + ".jsonl.gz"), "rt", encoding="utf8") as f:
            for item in f:
                text = normalized(json.loads(item)["text"])
                for key in prompts:
                    if text in prompts[key]:
                        overlaps[key].add(text)
    for key in results:
        results[key]["matching_training_texts"] = len(overlaps[key])
    print(json.dumps(results, indent=2, sort_keys=True))
    if any(overlaps.values()) or any(
        data["with_supporting_report"] != data["questions"] for data in results.values()
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
