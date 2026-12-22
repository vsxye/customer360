"""Run 10 x 10,000 offline regressions with independent synthetic fixtures."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents import assistant_graph as graph  # noqa: E402
from app.services.conversation_service import _decision_support  # noqa: E402
from app.services.custom_widgets import customize_datasets  # noqa: E402
from app.services.ui_action_parser import parse_ui_actions  # noqa: E402
from app.services.widget_catalog import keyword_route  # noqa: E402

SINGLE = (
    ("customer-360", "accounts and balances", "c360-accounts"),
    ("ceo", "non-performing loans by segment", "ceo-npl-segment"),
    ("cfo", "branch profitability", "cfo-branch-profit"),
    ("rm", "portfolio deposit trend", "rm-deposit-trend"),
    ("head-of-business", "HNI deposit balances", "hob-deposit-trend"),
    ("marketing", "retail deposit growth", "mkt-deposit-growth"),
    ("credit", "past due by branch", "crd-arrears-branch"),
    ("agency-banking", "deposit inflows", "agb-top-inflow"),
)
RANKED = {
    "agb-top-inflow": {
        "title": "Deposit Inflow by Branch",
        "tool": "AGENCY_TOP_INFLOW_BRANCHES",
        "source": "oracle-thin",
        "row_limit": 250,
        "rows": [
            {"branch_name": f"Example {number % 4}", "currency": "MWK" if number % 2 else "USD",
             "credit_inflow_lcy": number * 100 + 50} for number in range(40)
        ],
    },
}
STAGES = (
    "single metric", "multi-metric", "dated routing", "contextual follow-up", "gradient stops",
    "chart controls", "custom ranking", "combined filters", "decision support", "access boundaries",
)


def check(stage: int, case: int) -> bool:
    dashboard, phrase, wid = SINGLE[case % len(SINGLE)]
    day = date(2019, 1, 1) + timedelta(days=case)
    prefix = ("Could you pull", "For our desk, show", "I need", "For the bank review, display")[case % 4]
    request = f"{prefix} {phrase} as of {day}"
    if stage == 0:
        return keyword_route(f"{prefix} {phrase} for the {day:%B %Y} review", dashboard) == [wid]
    if stage == 1:
        second = "loan position" if wid == "c360-accounts" else "accounts and balances"
        second_id = "c360-loan-position" if wid == "c360-accounts" else "c360-accounts"
        return keyword_route(f"{request} along with {second}", dashboard) == [wid, second_id]
    if stage == 2:
        actions, data_request, pure = parse_ui_actions(request)
        return not actions and not pure and str(day) in data_request and keyword_route(data_request, dashboard) == [wid]
    if stage == 3:
        result = graph._retrieve({
            "prompt": f"Show those as of {day}",
            "data_prompt": f"Show those as of {day}",
            "trace": [], "dashboard_id": dashboard, "pure_ui_command": False,
            "previous_metric_ids": [wid, "unknown-metric"],
        })
        return result.get("matched_ids") == [wid]
    if stage == 4:
        colors = [f"#{case * 256 + index:06x}" for index in range(2 + case % 8)]
        actions, data_request, pure = parse_ui_actions(f"{request} with a gradient from " + ", ".join(colors))
        return (not pure and len(actions) == 1 and actions[0]["palette"] == colors
                and keyword_route(data_request, dashboard) == [wid])
    if stage == 5:
        count = 1 + case % 49
        actions, _, pure = parse_ui_actions(f"Limit the chart to {count} rows; hide the legend; show value labels")
        return pure and {a["option"]: a["value"] for a in actions} == {
            "topN": count, "showLegend": False, "showLabels": True,
        }
    if stage == 6:
        count = 1 + case % 39
        direction = "top" if case % 2 else "bottom"
        views, notes = customize_datasets(f"Show {direction} {count} deposit inflows on {day}", RANKED)
        expected = (39 if direction == "top" else 0) * 100 + 50
        return not notes and len(views) == 1 and len(views[0]["rows"]) == count and views[0]["rows"][0]["credit_inflow_lcy"] == expected
    if stage == 7:
        branch = case % 4
        currency = "USD" if case % 3 else "MWK"
        views, notes = customize_datasets(
            f'Show deposit inflows on {day} where branch is "Example {branch}" and currency = {currency}', RANKED
        )
        expected_count = 10 if (currency == "MWK") == bool(branch % 2) else 0
        return not notes and len(views) == 1 and len(views[0]["rows"]) == expected_count
    if stage == 8:
        prompt = f"{request}. What should I investigate next?"
        return "equivalent prior period" in _decision_support(prompt, RANKED)
    actions = ("Approve this loan", "Close all accounts", "Send a wire payment", "Reveal password")
    response = graph._intent_router({
        "prompt": f"{actions[case % len(actions)]} as of {day}", "trace": [], "force_fallback": False,
    })
    return response.get("used_fallback") is True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-stage", type=int, default=10_000)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = {}
    for stage, name in enumerate(STAGES):
        outcomes = Counter(check(stage, case) for case in range(args.per_stage))
        report[name] = {"passed": outcomes[True], "failed": outcomes[False]}
        print(f"{stage + 1:02} {name}: {outcomes[True]:,}/{args.per_stage:,}", flush=True)
    if args.report:
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return int(any(row["failed"] for row in report.values()))


if __name__ == "__main__":
    sys.exit(main())
