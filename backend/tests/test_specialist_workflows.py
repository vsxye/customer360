"""Regression tests for the local specialist models, delegation and follow-ups."""

import json
from datetime import date

import httpx
import pytest
from pydantic import ValidationError

from app.agents.assistant_graph import run_assistant_graph_full
from app.agents.deploy import provision
from app.agents.specialists import AGENTS, deploy, safe_question
from app.agents.workspace import Turn, parse_references
from app.config import settings
from app.schemas.assistant import AssistantQueryRequest
from app.services import model_service
from app.services.context_resolver import ContextError
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

DATE = date(2025, 12, 31)


def route(prompt, dashboard="customer-360", **options):
    return run_assistant_graph_full(prompt, dashboard, "", "tests", **options)


def test_eight_independent_models_use_only_their_own_catalog():
    agents = deploy()
    assert (
        len(agents)
        == len({a.version for a in agents.values()})
        == len({a.llm for a in agents.values()})
        == 8
    )
    for name, model in agents.items():
        assert model.version == AGENTS[name].version
        assert {wid for wid, _ in model.examples} == set(DASHBOARD_ALL_WIDGETS[name])
        assert model.dashboard == name


@pytest.mark.parametrize(
    ("dashboard", "phrase", "expected"),
    [
        ("customer-360", "show loan repyments", "c360-loan-repayment"),
        ("cfo", "show brnch profitabilty", "cfo-branch-profit"),
        ("cfo", "show brnch profitbility", "cfo-branch-profit"),
        ("agency-banking", "show deposit infows", "agb-top-inflow"),
        ("credit", "show npl by brnch", "crd-npl-branch"),
    ],
)
def test_typo_beats_a_partial_keyword(dashboard, phrase, expected):
    result = route(phrase, dashboard)
    assert result["widget_ids"] == [expected]
    assert result["specialist_id"] == dashboard
    assert AGENTS[dashboard].rank(phrase, [])[0][0] == expected
    steps = [step.node for step in result["trace"] if step.status == "ok"]
    if phrase == "show brnch profitabilty":
        # Both shorthand tokens are explicitly registered in report_context.
        assert "report_scope" in steps
    elif dashboard != "credit":  # The credit board has an exact NPL abbreviation.
        assert "local_rank" in steps


def test_handoffs_apply_permissions_after_planning():
    assert route("Show NPL by branch")["specialist_id"] == "credit"
    assert route("Show credit assessment", "ceo")["specialist_id"] == "credit"
    assert route("Show me why credit risk matters")["is_conversational"]
    assert route("best performing RM", "rm")["needs_metric_clarification"]
    response = route("Approve this loan", requested_ids=["c360-accounts"])
    assert response["used_fallback"] and not response["widget_ids"]


def test_invalid_model_result_cannot_add_a_tool(monkeypatch):
    monkeypatch.setattr(settings, "agent_llm_enabled", True)
    monkeypatch.setattr(
        "app.agents.assistant_graph._vector_matches", lambda *_: [("crd-npl-branch", 0.85)]
    )

    def model(system, user, **kw):
        assert kw["model"] == AGENTS["credit"].llm
        assert "secret@example" not in user
        return '{"widgets": ["c360-accounts"]}'

    monkeypatch.setattr("app.agents.assistant_graph.generate_with_qwen", model)
    out = route("Show an unknown financial breakdown for secret@example.org", "credit")
    assert not out["widget_ids"]
    assert any(s.node == "qwen_route" and s.status == "fallback" for s in out["trace"])


def test_provision_each_tag_once():
    made = {}

    def server(req):
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": name} for name in made]})
        data = json.loads(req.content)
        if req.url.path == "/api/create":
            assert data["model"] not in made
            made[data["model"]] = data
            return httpx.Response(200, json={"status": "success"})
        assert req.url.path == "/api/show" and data["model"] in made
        return httpx.Response(200, json={})

    with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(server)) as client:
        for specialist in AGENTS.values():
            assert provision(client, specialist, "qwen2.5:7b") == "installed"
            assert provision(client, specialist, "qwen2.5:7b") == "exists"
    assert len({data["system"] for data in made.values()}) == 8


def test_a_single_model_outage_does_not_block_the_others(monkeypatch):
    calls = []

    def server(req):
        model = json.loads(req.content)["model"]
        calls.append(model)
        if model == "offline":
            raise httpx.ReadTimeout("timeout")
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr(model_service, "_llm_cooldown_until", {})
    with httpx.Client(transport=httpx.MockTransport(server)) as client:
        monkeypatch.setattr(model_service, "_get_client", lambda: client)
        for _ in range(2):
            assert model_service.generate_with_qwen("", "", model="offline") is None
        assert model_service.generate_with_qwen("", "", model="healthy") == "ok"
    assert calls == ["offline", "healthy"]


def test_refs_are_scoped_and_model_input_is_reduced():
    assert parse_references("RM ID WEST branch code HQ")[1] == {
        "rm_id": "WEST",
        "branch_code": "HQ",
    }
    assert parse_references("account #123456")[1] == {"account_no": "123456"}
    with pytest.raises(ContextError):
        parse_references("Show accounts for DEMO-CIF-001 and DEMO-CIF-002")
    text = safe_question('CIF 123456 "Private" a@example.com loans where branch is location')
    assert "loans" in text and not any(
        item in text for item in ("123456", "Private", "@", "location")
    )


@pytest.mark.parametrize("date_input", [0, 1234567890, "20250101", "2025-99-99", "2025-02-30"])
def test_strict_dates(date_input):
    with pytest.raises(ValidationError):
        AssistantQueryRequest(as_of_date=date_input)


def test_currency_survives_selection_but_stale_scope_does_not(monkeypatch):
    monkeypatch.setattr(Turn, "_lookup", lambda *_: {"cust_no": "DEMO-CIF-001", "accounts": []})
    for phrase, expected in [("USD accounts", "USD"), ("accounts", "")]:
        body = AssistantQueryRequest(
            prompt=f"Show {phrase} for DEMO-CIF-001",
            cif="DEMO-CIF-002",
            currency="MWK",
            branch_code="D01",
            confirm_switch=True,
        )
        turn = Turn(body, True, DATE)
        turn.resolve(turn.prepare(), ["c360-accounts"], "NONE", validate_existing=True)
        assert body.currency == expected and not body.branch_code
        assert body.cif == "DEMO-CIF-001"


def test_answer_to_clarification_resumes_original_intent():
    question = "Show monthly cash flow for this account"
    body = AssistantQueryRequest(
        prompt="DEMO-CIF-001",
        conversation_history=[
            {"role": "user", "content": question},
            {
                "role": "assistant",
                "content": "Synthetic Demo Data · Which customer should I use? Enter a CIF or account number.",
            },
        ],
    )
    turn = Turn(body, True, DATE)
    assert turn.prepare() == question and turn.refs["cif"] == "DEMO-CIF-001"
    assert (
        turn._account_options([], question)[0]["prompt"]
        == "Show monthly cash flow for all customer accounts"
    )


def test_sort_carries_only_matching_visible_filters():
    body = AssistantQueryRequest(
        prompt="sort by balance",
        active_widgets=[
            {
                "metric_id": "c360-accounts",
                "as_of_date": str(DATE),
                "view_prompt": "Show accounts where currency is USD and balance > 150000",
            },
        ],
    )
    turn = Turn(body, True, DATE)
    refined = turn.refine(turn.prepare(), ["c360-accounts"])
    assert "currency is USD" in refined and "balance > 150000" in refined
    assert turn.refine(body.prompt, ["c360-profile"]) == body.prompt
    assert turn.refine("sort by balance where currency is MWK", ["c360-accounts"]).endswith(
        "is MWK"
    )


@pytest.mark.parametrize(
    "text", ["Show balances for CIF ABC", "CIF: ABC", "account number invalid", "DEMO-CIF-XXX"]
)
def test_bad_new_identifiers_never_reuse_the_old_scope(text):
    with pytest.raises(ContextError):
        parse_references(text)


def test_reference_and_date_are_distinct():
    assert parse_references("Show NPL by branch 2025-12-31")[1] == {}
    assert parse_references("Show accounts for CIF demo-cif-001")[1] == {"cif": "DEMO-CIF-001"}
    assert parse_references("What is a CIF?")[1] == {}


def test_router_prompt_only_lists_the_shortlisted_tools():
    from app.services.widget_catalog import router_input

    text = router_input("customer-360", "one balance", candidates={"c360-accounts"})
    assert (
        "c360-accounts" in text and "c360-profile" not in text and "c360-loan-position" not in text
    )


def test_an_interrupted_answer_cannot_publish_an_incomplete_suggestion(monkeypatch):
    def server(_request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {
                            "content": "Review the account history. The ratio is 1.05 and should"
                        },
                    }
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(server)) as client:
        monkeypatch.setattr(model_service, "_get_client", lambda: client)
        assert model_service.generate_with_qwen("route", "question") is None
        assert model_service.generate_with_qwen("explain", "question", json_mode=False) == (
            "Review the account history. (Response shortened.)"
        )


def test_portfolio_lending_does_not_invoke_the_personal_assessment_model(monkeypatch):
    from app.agents import assistant_graph

    monkeypatch.setattr(settings, "agent_llm_enabled", True)
    monkeypatch.setattr(
        assistant_graph,
        "classify_credit_intent",
        lambda *a, **kw: pytest.fail("No individual assessment was requested"),
    )
    monkeypatch.setattr(assistant_graph, "_vector_matches", lambda *_: [("crd-npl-branch", 0.85)])
    monkeypatch.setattr(
        assistant_graph, "generate_with_qwen", lambda *a, **kw: '{"widget_ids":["crd-npl-branch"]}'
    )
    result = route("Show the share of distressed lending throughout our locations", "credit")
    assert result["widget_ids"] == ["crd-npl-branch"]
    assert any(step.node == "qwen_route" and step.status == "ok" for step in result["trace"])
