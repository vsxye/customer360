"""Check synthetic command coverage, labels and reproducibility from source."""

import gzip
import hashlib
import json
from collections import Counter

from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS
from scripts.build_action_corpus import OUTPUT, check, records

CORPUS_SHA = "7cc3f307d06573b46b6d14148b32cc22165804c146fd264122aef447a361388b"


def test_corpus_is_reproducible_and_scoped():
    digest = hashlib.sha256()
    targets, dashboards, views, seen = set(), set(), set(), set()
    totals = Counter()
    with gzip.open(OUTPUT, "rb") as stream:
        for line, expected in zip(stream, records(), strict=True):
            digest.update(line)
            record = json.loads(line)
            assert record == expected
            key = " ".join(record["text"].casefold().split())
            assert key not in seen
            seen.add(key)
            action = record["action"]
            kind = action["type"]
            if kind == "switch_dashboard":
                dashboards.add(action["dashboard_id"])
            if kind == "set_all_colors":
                targets.add(action["target_kind"])
            if kind == "set_chart_type":
                views.add(action["chart_type"])
            if kind == "set_pii_mask":
                assert action["value"] is True
            # Include the start of every action family, plus regular samples.
            if totals[kind] % 251 == 0:
                check(record)
            totals[kind] += 1
    assert digest.hexdigest() == CORPUS_SHA
    assert len(seen) == 108_754 and len(totals) == 17
    assert dashboards == set(DASHBOARD_ALL_WIDGETS)
    assert targets == {"widgets", "charts", "previous"}
    assert views == {"line", "bar", "stacked-bar", "horizontal-bar", "combo", "table", "donut"}


def test_top_five_and_directional_gradient_never_redirect():
    check(
        {
            "text": "only show top 5 items",
            "action": {"type": "set_chart_option", "option": "topN", "value": 5, "scope": "latest"},
        }
    )
    check(
        {
            "text": "please add a horizontal ocean gradient to all charts",
            "action": {"type": "set_gradient", "direction": "horizontal", "scope": "all"},
        }
    )
