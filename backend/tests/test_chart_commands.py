"""Conversation-based chart edits only address the current canvas."""

import pytest

from app import config, main
from app.config import settings
from app.services.ui_action_parser import parse_ui_actions

TILES = [
    {
        "id": report,
        "tile_id": tile,
        "title": title,
        "display_kind": kind,
        "display_type": view,
    }
    for report, tile, title, kind, view in (
        ("ceo-yoy-pnl", "tileA", "Year-over-year Profit and Loss", "chart", "bar"),
        ("ceo-cost-income", "tileB", "Cost to Income Ratio", "table", "table"),
        ("ceo-npl-segment", "tileC", "NPL Ratios by Segment", "chart", "donut"),
        ("ceo-large-exposure", "tileD", "Large Loan Exposures", "summary", "table"),
    )
]


def edit(text, tiles=TILES):
    actions, prompt, pure = parse_ui_actions(text, tiles)
    assert pure and not prompt
    (action,) = actions
    assert action["type"] == "set_chart_type"
    return action


@pytest.mark.parametrize(
    ("text", "kind", "dest"),
    [
        ("change the graphs to line graphs", "charts", "line"),
        ("change the widgets to line charts", "widgets", "line"),
        ("make all the charts line graphs", "charts", "line"),
        ("make those lines instead", "previous", "line"),
        ("can u turn them into stacked bars now?", "previous", "stacked-bar"),
        ("change all of them to bar graphs", "widgets", "bar"),
        ("sure, can u chnage allthegrAPhs to lnie charts", "charts", "line"),
        ("plz chng all grphs to linegraphs", "charts", "line"),
        ("make all widgtes a donut chart", "widgets", "donut"),
        ("change every chart to tabular view", "charts", "table"),
        ("turn every single widget into a horizontal bar chart", "widgets", "horizontal-bar"),
        ("use a line chart for all widgets", "widgets", "line"),
        ("show the widgets as bars", "widgets", "bar"),
        ("all the graphs to tables", "charts", "table"),
        ("switch the plots to bar and line", "charts", "combo"),
        ("turn all graphs to bar and line combo", "charts", "combo"),
    ],
)
def test_groups(text, kind, dest):
    action = edit(text)
    assert action["scope"] == "all" and action["target_ids"] == []
    assert action["target_kind"] == kind and action["chart_type"] == dest


@pytest.mark.parametrize(
    ("text", "dest"),
    [
        ("make it bar", "bar"),
        ("change this to stacked", "stacked-bar"),
        ("use horizontal bars", "horizontal-bar"),
        ("turn into line graph", "line"),
        ("switch it to a pie", "donut"),
        ("could you render this as a table?", "table"),
        ("change this widget to a combo", "combo"),
    ],
)
def test_latest_tile(text, dest):
    action = edit(text)
    assert action["scope"] == "latest" and action["target_ids"] == []
    assert action["chart_type"] == dest and "target_kind" not in action


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("change the NPL chart to line", ["tileC"]),
        ("change the chart type to line", ["tileC"]),
        ("turn the NPL and Cost to Income widgets into line charts", ["tileC", "tileB"]),
        ("convert the Cost to Income Ratio to lines", ["tileB"]),
        ("make the Year-over-year Profit and Loss chart a line graph", ["tileA"]),
        ('set "NPL Ratios by Segment" to bars', ["tileC"]),
        ("set the first widget to a donut", ["tileA"]),
        ("make widget #2 a line chart", ["tileB"]),
        ("change the second chart to a bar", ["tileC"]),
        ("turn the last chart into a table", ["tileC"]),
        ("change the first and third widgets to lines", ["tileA", "tileC"]),
        ("set the 1st and 2nd graphs to combo", ["tileA", "tileC"]),
        ("turn widgets 1, 2 and 3 into a bar chart", ["tileA", "tileB", "tileC"]),
    ],
)
def test_identified_targets_are_tile_ids(text, ids):
    action = edit(text)
    assert action["scope"] == "widgets"
    assert action["target_ids"] == ids


def test_source_and_destination_are_distinct():
    action = edit("all bar charts to lines")
    assert action["target_kind"] == "charts" and action["source_type"] == "bar"
    assert action["chart_type"] == "line"
    action = edit("convert every donut graph into stacked bars")
    assert action["source_type"] == "donut" and action["chart_type"] == "stacked-bar"
    action = edit("switch the charts from bar to line")
    assert action["target_kind"] == "charts" and action["source_type"] == "bar"
    action = edit("change all tables to lines")
    assert action["target_kind"] == "widgets" and action["source_type"] == "table"


def test_duplicate_source_names_require_explicit_plural():
    active = TILES + [{**TILES[2], "tile_id": "tileE"}]
    assert parse_ui_actions("change the NPL chart to lines", active) == ([], "", True)
    assert edit("change all NPL charts to lines", active)["target_ids"] == ["tileC", "tileE"]
    assert parse_ui_actions("change the donut chart to lines", active) == ([], "", True)


@pytest.mark.parametrize(
    "text",
    [
        "don't change the charts to line graphs",
        "please do not turn that widget into bars",
        "make all graphs except NPL line graphs",
        "change every widget to a bar chart but leave out the first",
        "make the unknown chart a line graph",
        "change all missing widgets to lines",
        "turn the third chart into lines",
        "change widget 0 to line",
        "change the first and eighth widgets to line",
        "make NPL and missing charts bar graphs",
        "all stacked bar charts to lines",
        "change all bar charts to scatter plots",
    ],
)
def test_no_partial_matches_or_fallback_to_latest(text):
    assert parse_ui_actions(text, TILES) == ([], "", True)


@pytest.mark.parametrize(
    "text",
    [
        "show NPL as a line chart",
        "show NPL chart as a line",
        "display the cost to income ratio in a table",
        "make me a chart of NPL",
        "make a chart of recent deposits",
        "make a bar chart for NPL",
        "show all loans excluding fixed deposits as a table",
        "make me a chart of loan balances as a line chart",
        'show deposits where branch is "line chart"',
        "show all widgets",
        "show income split by branch as a table",
    ],
)
def test_report_requests_are_untouched(text):
    assert parse_ui_actions(text, TILES) == ([], text, False)


def test_report_then_update_the_returned_view():
    actions, prompt, pure = parse_ui_actions("show deposits then turn it into a donut", TILES)
    assert not pure and prompt == "show deposits"
    assert actions[0]["chart_type"] == "donut" and actions[0]["scope"] == "latest"


@pytest.mark.parametrize("endpoint", ["demo", "query"] if config._FIXTURES_INSTALLED else ["query"])
def test_chart_edits_never_run_reports(monkeypatch, endpoint):
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "auth_enabled", False)
    monkeypatch.setattr(settings, "demo_only", False)
    monkeypatch.setattr(settings, "demo_enabled", endpoint == "demo")
    monkeypatch.setattr(settings, "agent_llm_enabled", False)
    monkeypatch.setattr(settings, "llm_narrate_enabled", False)
    monkeypatch.setattr(settings, "reporting_backend", "oracle")
    monkeypatch.setattr(main, "selected_snapshot", lambda _: None)
    monkeypatch.setattr(main, "metric_results", lambda *a, **kw: pytest.fail("Unexpected report"))
    client = main.create_app().test_client()

    def ask(prompt, active=TILES):
        response = client.post(
            "/api/assistant/" + endpoint,
            json={
                "prompt": prompt,
                "dashboard_id": "ceo",
                "as_of_date": "2025-12-31",
                "previous_metric_ids": ["ceo-cost-income"],
                "active_widgets": active,
            },
        )
        assert response.status_code == 200, response.json
        reply = response.json
        assert not reply["datasets"] and not reply["widget_ids"]
        assert reply["as_of_date"] == "2025-12-31"
        return reply

    for request in (
        "change the widgets to line charts",
        "change the graphs to line graphs",
        "change the first and third widgets to line",
        "change the NPL chart to line",
        "make those lines instead",
    ):
        result = ask(request)
        assert result["ui_actions"] == [edit(request)]
    for request, active in (
        ("don't change all widgets to bars", TILES),
        ("change the absent widget to a table", TILES),
        ("make all widgets lines", []),
    ):
        result = ask(request, active)
        assert not result["ui_actions"] and result["presentation"] == "clarify"
