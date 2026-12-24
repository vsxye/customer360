"""The offline assistants must understand staff wording without guessing a record."""

import json

import pytest

from app.agents import assistant_graph
from app.agents.specialists import AGENTS
from app.config import settings
from app.services.banking_corpus import PHRASES
from app.services.banking_glossary import TERMS, glossary_reply
from app.services.banking_language import preview_language, routing_text
from app.services.conversation_service import open_ended_banking_reply
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, KEYWORD_CATALOG, keyword_route
from scripts.verify_banking_language import evaluate


def route(prompt, board="customer-360", **kwargs):
    return assistant_graph.run_assistant_graph_full(prompt, board, "", "language-tests", **kwargs)


def test_held_out_language_probes_cover_all_dashboards():
    counts, failures = evaluate()
    assert set(counts) == set(DASHBOARD_ALL_WIDGETS)
    assert not failures


def test_all_new_examples_are_reachable_by_their_owning_specialist():
    assert PHRASES.keys() == KEYWORD_CATALOG.keys()
    for board, ids in DASHBOARD_ALL_WIDGETS.items():
        agent = AGENTS[board]
        assert len(agent.examples) >= sum(len(KEYWORD_CATALOG[wid]) for wid in ids)
        for wid in ids:
            for phrase in PHRASES[wid].split("|"):
                assert keyword_route(phrase, board) == [wid], (board, phrase)


def test_normalization_only_changes_words_and_never_injects_lookup_values():
    result = routing_text('pls shw acct bal DEMO-AC-001-02 2025-12-31 123405 where branch is "Example"')
    assert result == "please show account balance demo-ac-001-02 2025-12-31 123405 where branch is"
    assert routing_text("Loan outstandng") == "loan outstanding"
    assert routing_text("PAST-DUE-001") == "past-due-001"
    assert not route("acct no. 991234 balance")["widget_ids"]
    assert not route("show 991234 balance")["widget_ids"]


@pytest.mark.parametrize("prompt", ["interest", "risk", "credit risk", "loan?", "show loans or deposits", "payment?"])
def test_ambiguous_requests_never_execute_or_call_remote_services(monkeypatch, prompt):
    monkeypatch.setattr(settings, "agent_llm_enabled", True)

    def unavailable(*args, **kwargs):
        pytest.fail("Ask for confirmation locally before consulting a model")

    monkeypatch.setattr(assistant_graph, "_vector_matches", unavailable)
    monkeypatch.setattr(assistant_graph, "generate_with_qwen", unavailable)
    monkeypatch.setattr(assistant_graph, "classify_credit_intent", unavailable)
    result = route(prompt)
    assert result["needs_metric_clarification"] and not result["widget_ids"]
    assert result["confidence"] == 0
    assert result["clarification_choices"]
    for choice in result["clarification_choices"]:
        assert choice["metric_id"] in DASHBOARD_ALL_WIDGETS[choice["dashboard_id"]]
        selected = route(choice["prompt"], choice["dashboard_id"], requested_ids=[choice["metric_id"]])
        assert selected["widget_ids"] == [choice["metric_id"]]


def test_glossary_is_complete_and_no_inference_is_required(monkeypatch):
    monkeypatch.setattr(
        "app.services.conversation_service.generate_with_qwen",
        lambda *args, **kwargs: pytest.fail("Offline definitions require no external service"),
    )
    vocabulary = json.loads(json.dumps(preview_language()))
    assert len(TERMS) >= 90
    for alias, text in vocabulary["concepts"].items():
        assert glossary_reply("Explain " + alias) == text, alias
    answer, narrated = open_ended_banking_reply("diff btw ACY and LCY?", "customer-360", "2025-12-31")
    assert "account" in answer and "local reporting currency" in answer and not narrated
    assert glossary_reply("what is the balance on this account?") is None
    assert glossary_reply("what is NPL by branch?") is None
    for _, question, options in vocabulary["clarifications"]:
        assert question and set(options) <= KEYWORD_CATALOG.keys()


def test_relationship_context_and_cross_tab_handoffs_survive_normalization():
    assert route("brnch wise npl pls", "cfo")["specialist_id"] == "credit"
    assert route("cir by br", "marketing")["specialist_id"] == "ceo"
    result = route("show them again", "customer-360", previous_metric_ids=["c360-accounts"])
    assert result["widget_ids"] == ["c360-accounts"]
    assert route("show acct bal and dpd")["widget_ids"] == ["c360-accounts", "c360-delinquency"]
    assert route("credit assessment")["credit_intent"] != "NONE"
    assert route("risk assessment")["credit_intent"] == "REPAYMENT_RISK"
