"""Bounded, offline query helpers. These select approved report IDs only.

The server handles permissions and parses dates independently. Only a whole
follow-up with no other instruction can match. Raw history never enters here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

ORDINALS = (
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
    "ninth",
    "tenth",
    "eleventh",
    "twelfth",
    "thirteenth",
    "fourteenth",
    "fifteenth",
    "sixteenth",
)
POSITIONS = {v: i for i, v in enumerate(ORDINALS)}
POSITIONS.update({str(i + 1): i for i in range(16)})
POSITIONS.update(
    {
        v: i
        for i, v in enumerate(
            "1st 2nd 3rd 4th 5th 6th 7th 8th 9th 10th 11th 12th 13th 14th 15th 16th".split()
        )
    }
)
LEAD = r"^(?:(?:pls|please|can you|could you) )?(?:(?:show|show me|give me|repeat|open|get|run|pull up) )?"
PERIOD = r"(?:last month|previous month|last quarter|previous quarter|20[0-9]{2}-[0-9]{2}-[0-9]{2})"
END = r"(?:,? (?:for |as of |on )?(" + PERIOD + r"))?(?: (?:as |in )(?:a )?(table|chart))?[?.!]*$"
PATTERNS = {
    "report_position": LEAD
    + r"(?:(?:only|just) )?(?:the )?(?:report |item |number |#)?("
    + "|".join(POSITIONS)
    + r"|last)(?: (?:one|report|result|item))?(?: only)?"
    + END,
    "report_reference": LEAD
    + r"(?:the )?(that one|this one|same one|same report|that report|same reports|both reports|those reports|all those reports|the same|same)"
    + END,
    "report_period": LEAD + r"(?:(?:what about|and|for) )?(" + PERIOD + r")\??$",
}
COMPILED = {k: re.compile(v) for k, v in PATTERNS.items()}


@dataclass(frozen=True)
class Focus:
    plugin: str
    ids: tuple[str, ...]
    choices: tuple[str, ...]
    period: str
    view: str


def resolve_focus(prompt: str, previous: list[str], available: list[str]) -> Focus | None:
    text = " ".join(prompt.lower().split())
    # An unlabelled number can be an identifier. Preserve ordinary CIF handling.
    if re.fullmatch(r"[0-9]+[.!?]*", text):
        return None
    for name, rule in COMPILED.items():
        if not (match := rule.fullmatch(text)):
            continue
        token = match[1]
        prior = tuple(dict.fromkeys(previous))
        known = bool(prior) and all(key in available for key in prior)
        options = prior if known else tuple(available[:5])
        selected = ()
        if name == "report_period":
            # A standalone date is normally a scope change. Leave it alone
            # when no earlier report is in scope.
            if not prior:
                return None
            period, view = token, ""
            if known:
                selected = prior
        else:
            period, view = match[2] or "", match[3] or ""
            if name == "report_position":
                # An isolated "last month" belongs to the period helper.
                if token == "last" and not re.search(r"\b(?:one|result|report|item)\b", text):
                    continue
                i = len(prior) - 1 if token == "last" else POSITIONS[token]
                if known and 0 <= i < len(prior):
                    selected = (prior[i],)
            elif known and (
                (token == "both reports" and len(prior) == 2)
                or token
                in {"same reports", "those reports", "all those reports", "the same", "same"}
                or (token != "both reports" and len(prior) == 1)
            ):
                selected = prior
        return Focus(name, selected, () if selected else options, period, view)
    return None


def preview_focus():
    return {"patterns": PATTERNS, "positions": POSITIONS}
