"""Offline query resolution must respect the desk, scope and result order."""

import pytest

from app.services.query_focus import resolve_focus

IDS = ["c360-accounts", "c360-loan-position", "c360-last-30"]


@pytest.mark.parametrize(
    "question,selected,plugin",
    [
        ("only the second one", [IDS[1]], "report_position"),
        ("pls show report 2", [IDS[1]], "report_position"),
        ("just the last result as a chart", [IDS[-1]], "report_position"),
        ("same reports for last month", IDS, "report_reference"),
        ("same, last month", IDS, "report_reference"),
        ("what about previous quarter?", IDS, "report_period"),
        ("the first one for 2025-08-31", [IDS[0]], "report_position"),
    ],
)
def test_exact_request(question, selected, plugin):
    hit = resolve_focus(question, IDS, IDS)
    assert hit and hit.plugin == plugin and hit.ids == tuple(selected) and not hit.choices


@pytest.mark.parametrize(
    "text",
    [
        "second one for CIF FICT-123",
        "close the first account",
        "second one then transfer money",
        "loan number 2",
        "123456",
        "same and approve this loan",
        "first one or the last one",
        "use branch code BR004 instead",
        "same for RM 445566",
    ],
)
def test_resolver_never_overrides_new_scope_or_actions(text):
    assert resolve_focus(text, IDS, IDS) is None


def test_unknown_position_stale_or_ambiguous():
    for previous in ([], IDS, ["ceo-cost-income", IDS[1]]):
        hit = resolve_focus("that one, previous month", previous, IDS)
        assert not hit.ids and hit.choices == tuple(IDS)
    assert resolve_focus("only the second one", ["ceo-cost-income", IDS[1]], IDS).ids == ()
    assert not resolve_focus("both reports", IDS, IDS).ids
    assert resolve_focus("both reports", IDS[:2], IDS).ids == tuple(IDS[:2])
    assert resolve_focus("same report", IDS[:1], IDS).ids == (IDS[0],)
    assert resolve_focus("the 12th report", IDS, IDS).choices == tuple(IDS)
    assert not resolve_focus("last month", [], IDS)
