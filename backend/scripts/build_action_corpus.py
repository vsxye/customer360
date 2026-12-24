"""Build offline synthetic canvas commands and independently specified action labels.

Run from backend with python -m scripts.build_action_corpus. The compressed
JSONL is for language training and evaluation only. No customer data, model,
application session, database connection, or runtime lookup is involved.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter
from itertools import permutations, product
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.services.ui_action_parser import (
    COLOR_MAP,
    GRADIENT_PRESETS,
    parse_ui_actions,
)

OUTPUT = Path(__file__).resolve().parents[1] / "training" / "actions.jsonl.gz"
LEADS = ("", "please ", "can you ", "could you ")
SOLID = tuple(c for c in COLOR_MAP if c not in ("monochrome", "mono", "grayscale", "greyscale"))
DESKS = {
    "customer-360": ("Customer 360", "C360"),
    "rm": ("RM", "relationship manager"),
    "ceo": ("CEO", "executive"),
    "cfo": ("CFO", "treasury"),
    "head-of-business": ("head of business", "HOB"),
    "agency-banking": ("agency banking", "agency"),
    "credit": ("credit",),
    "marketing": ("marketing", "MKT"),
}
TARGETS = {
    "widgets": (
        "all widgets",
        "every widget",
        "all of the widgets",
        "all my widgets",
        "the visible widgets",
        "every single widget",
        "all the panels",
        "all of them",
        "everything",
        "these widgets",
        "all cards",
        "all of these",
        "every single one",
    ),
    "charts": (
        "all graphs",
        "all the charts",
        "every graph",
        "every chart",
        "all of the graphs",
        "all of the charts",
        "the charts",
        "all the plots",
        "all charts",
        "these graphs",
    ),
    "previous": ("them", "those", "these"),
    "latest": ("it", "this chart", "that graph", "the current widget", "the last chart"),
}


def colors():
    forms = (
        "make {} {}",
        "turn {} {}",
        "paint {} {}",
        "change {} to {}",
        "show {} in {}",
        "display {} in {}",
        "change the color of {} to {}",
        "set {} to {}",
        "color {} {}",
        "recolour {} {}",
    )
    for kind, targets in TARGETS.items():
        label = (
            {"type": "set_widget_color", "scope": "latest"}
            if kind == "latest"
            else {"type": "set_all_colors", "scope": "all", "target_kind": kind}
        )
        for lead, form, target, color in product(LEADS, forms, targets, SOLID):
            yield lead + form.format(target, color), {**label, "color": COLOR_MAP[color]}
    for text, kind in (
        ("sure, can u make them yellow now", "previous"),
        ("all_the_charts yelow pls", "charts"),
        ("makeallthechartsyellow", "charts"),
        ("pls change allOfThem to yellow", "widgets"),
        ("make the grphs yelllow nw", "charts"),
        ("make all widgtes yellow", "widgets"),
    ):
        yield (
            text,
            {
                "type": "set_all_colors",
                "scope": "all",
                "target_kind": kind,
                "color": COLOR_MAP["yellow"],
            },
        )
    for lead, verb, number, color in product(LEADS, ("color", "turn", "paint"), range(1, 5), SOLID):
        yield (
            f"{lead}{verb} series {number} {color}",
            {
                "type": "set_series_color",
                "scope": "latest",
                "series_index": number - 1,
                "color": COLOR_MAP[color],
            },
        )


def gradients():
    stops = "navy teal blue green orange red crimson gold purple pink lime gray bronze indigo yellow brown".split()
    tails = {
        "": "latest",
        " on all charts": "all",
        " to every graph": "all",
        " on all widgets": "all",
    }
    for lead, verb, tail in product(LEADS, ("apply", "use", "add"), tails):
        base = {"type": "set_gradient", "scope": tails[tail]}
        for start, end in permutations(stops, 2):
            yield (
                f"{lead}{verb} a {start} to {end} gradient{tail}",
                {**base, "palette": [COLOR_MAP[start], COLOR_MAP[end]]},
            )
        for preset, direction in product(GRADIENT_PRESETS, ("vertical", "horizontal", "diagonal")):
            yield (
                f"{lead}{verb} a {direction} {preset} gradient{tail}",
                {**base, "palette": GRADIENT_PRESETS[preset], "direction": direction},
            )


def chart_views():
    names = {
        "bar": ("bar chart", "bar graph"),
        "line": ("line chart", "line graph"),
        "donut": ("pie chart", "donut chart", "doughnut chart"),
        "table": ("table", "tabular view"),
        "combo": ("combo chart",),
        "horizontal-bar": ("horizontal bar chart",),
        "stacked-bar": ("stacked bar chart",),
    }
    references = ("it", "this", "the current widget", "the last chart", "this graph")
    for kind, labels in names.items():
        for lead, verb, target, name in product(
            LEADS,
            ("turn {} into", "render {} as", "change {} to", "convert {} to"),
            references,
            labels,
        ):
            yield (
                f"{lead}{verb.format(target)} a {name}",
                {"type": "set_chart_type", "scope": "latest", "chart_type": kind},
            )
    for lead, word, target, option in product(
        LEADS,
        ("show", "enable", "display", "hide", "disable", "turn off"),
        ("this chart", "the latest graph", "all charts", "every graph"),
        ("legend", "gridlines", "data labels"),
    ):
        yield (
            f"{lead}{word} the {option} on {target}",
            {
                "type": "set_chart_option",
                "scope": "all" if target.startswith(("all", "every")) else "latest",
                "option": {
                    "legend": "showLegend",
                    "gridlines": "showGrid",
                    "data labels": "showLabels",
                }[option],
                "value": word in ("show", "enable", "display"),
            },
        )
    for lead, phrase, limit in product(
        LEADS, ("only show top", "show only top", "limit the chart to"), range(2, 26)
    ):
        yield (
            f"{lead}{phrase} {limit} items",
            {"type": "set_chart_option", "scope": "latest", "option": "topN", "value": limit},
        )


def workspace():
    for desk, aliases in DESKS.items():
        for lead, verb, alias, dest in product(
            LEADS,
            ("open", "switch to", "navigate to", "go to", "jump to"),
            aliases,
            ("dashboard", "tab", "view"),
        ):
            yield (
                f"{lead}{verb} the {alias} {dest}",
                {"type": "switch_dashboard", "dashboard_id": desk},
            )
    for lead, verb, obj, size in product(
        LEADS,
        ("make", "set"),
        ("all widgets", "every chart", "this widget", "the current chart"),
        ("full width", "half width"),
    ):
        yield (
            f"{lead}{verb} {obj} {size}",
            {
                "type": "set_widget_size",
                "scope": "all" if obj.startswith(("all", "every")) else "latest",
                "size": "full" if size == "full width" else "half",
            },
        )
    for lead, obj, title in product(
        LEADS,
        ("this chart", "the last widget", "this card"),
        ("Portfolio summary", "Cost trends", "Monthly activity"),
    ):
        yield (
            f"{lead}rename {obj} to {title}",
            {"type": "rename_widget", "scope": "latest", "value": title},
        )
    for lead, obj in product(LEADS, ("this chart", "the last widget", "this card")):
        yield f"{lead}remove {obj}", {"type": "remove_widget", "scope": "latest"}
    for lead, obj in product(LEADS, ("all widgets", "the canvas", "the board", "the workspace")):
        yield f"{lead}clear {obj}", {"type": "clear_board"}
    for lead, color in product(LEADS, SOLID):
        yield (
            f"{lead}set the dashboard background to {color}",
            {"type": "set_background", "color": COLOR_MAP[color]},
        )
    for lead, name in product(LEADS, ("dark", "light")):
        yield f"{lead}switch to {name} mode", {"type": "set_theme", "value": name}
    for lead, verb in product(LEADS, ("enable", "disable", "turn on", "turn off")):
        enabled = verb in ("enable", "turn on")
        for feature, key, value in (
            ("high contrast", "highContrast", enabled),
            ("animations", "reducedMotion", not enabled),
        ):
            yield (
                f"{lead}{verb} {feature}",
                {"type": "set_accessibility", "key": key, "value": value},
            )
    for lead in LEADS:
        yield lead + "reset colors", {"type": "reset_colors"}
        yield (
            lead + "apply a colorful palette to all charts",
            {"type": "set_palette", "scope": "all", "load_all": False},
        )
        yield lead + "mask sensitive fields", {"type": "set_pii_mask", "value": True}


def records():
    for group in (colors, gradients, chart_views, workspace):
        for text, label in group():
            yield {"text": text, "action": label}


def check(row):
    actions, data, pure = parse_ui_actions(row["text"])
    if (
        not pure
        or data
        or len(actions) != 1
        or any(actions[0].get(k) != v for k, v in row["action"].items())
    ):
        raise ValueError(f"Action mismatch for {row!r}: {actions}, {data!r}, {pure}")


def build(path: Path, verify_all: bool):
    seen = set()
    totals = Counter()
    digest = hashlib.sha256()
    raw = NamedTemporaryFile(dir=path.parent, delete=False)
    tmp = Path(raw.name)
    try:
        with (
            raw,
            gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as out,
        ):
            for row in records():
                key = " ".join(row["text"].casefold().split())
                if key in seen:
                    raise ValueError(f"Duplicate command {key}")
                seen.add(key)
                typ = row["action"]["type"]
                if verify_all or totals[typ] % 251 == 0:
                    check(row)
                totals[typ] += 1
                line = (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode()
                digest.update(line)
                out.write(line)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    print(path.name, len(seen), digest.hexdigest(), dict(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify-all", action="store_true", help="Compare every generated label to the parser."
    )
    args = parser.parse_args()
    build(OUTPUT, args.verify_all)
