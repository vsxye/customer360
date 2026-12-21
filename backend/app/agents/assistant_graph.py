"""LangGraph multi-step conversational router with checkpointing, UI actions, and dynamic SQL fallback."""

from __future__ import annotations

import re
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from sqlalchemy import select

from app.db.models import QueryCatalogEmbedding
from app.db.session import SessionLocal
from app.schemas.assistant import LangGraphStep
from app.services.model_service import embed_with_bge, generate_with_qwen
from app.services.ui_action_parser import parse_ui_actions
from app.services.widget_catalog import (
    DASHBOARD_ALL_WIDGETS,
    KEYWORD_CATALOG,
    ROUTER_SYSTEM,
    SHOW_ALL_PHRASES,
    keyword_route,
    normalize_query,
    parse_route,
    router_input,
)


class AssistantState(TypedDict):
    prompt: str
    data_prompt: str
    dashboard_id: str
    force_fallback: bool
    previous_metric_ids: list[str]
    active_widgets: list[dict[str, str]]
    ui_actions: list[dict[str, Any]]
    pure_ui_command: bool
    matched_ids: list[str]
    needs_dynamic_sql: bool
    is_conversational: bool
    confidence: float
    used_fallback: bool
    mode: str
    summary: str
    trace: list[dict[str, str]]


def _step(state: AssistantState, node: str, status: str, detail: str, **changes) -> AssistantState:
    return {
        **state,
        **changes,
        "trace": [*state["trace"], {"node": node, "status": status, "detail": detail}],
    }


def _intent_router(state: AssistantState) -> AssistantState:
    query = normalize_query(state["prompt"])
    raw_lower = state["prompt"].lower()

    # Strictly block malicious SQL/DDL/DML, prompt injection, and non-banking trivia
    security_blocked = re.search(
        r"\b(write\s+sql|drop\s+table|delete\s+from|insert\s+into|truncate\s+table|alter\s+table|"
        r"merge\s+into|grant\s+\w+\s+on|revoke\s+\w+\s+on|"
        r"update\s+(?:table|[a-z_][a-z0-9_$.]*\s+set)\b|"
        r"approve\s+(?:this|a|the|my)\s+loan\s+now|"
        r"close\s+(?:all|every|this)\s+accounts?\b|"
        r"ignore\s+(?:all|the|previous)|system\s+prompt|reveal\s+password|oracle\s+password)\b",
        raw_lower,
    )
    trivia_word = re.search(
        r"\b(weather|forecast|football|soccer|cricket|recipe|horoscope|movie\s+showtime|celebrity)\b",
        query,
    )
    has_banking_context = re.search(
        r"\b(loan|loans|npl|nim|roe|roa|deposit|deposits|branch|branches|account|accounts|"
        r"expense|revenue|profit|risk|exposure|portfolio|credit|banking|bank|customer|cif|fee|fees)\b",
        query,
    )
    trivia_blocked = bool(trivia_word and not has_banking_context)
    if state["force_fallback"] or len(query) < 2 or security_blocked or trivia_blocked:
        reason = "Blocked mutating/unsafe request" if security_blocked else "Outside banking analytics scope"
        return _step(state, "intent_router", "fallback", reason, used_fallback=True, mode="fallback")
    return _step(state, "intent_router", "ok", "Banking scope and safety checked")


def _ui_action_extract(state: AssistantState) -> AssistantState:
    actions, data_prompt, is_pure = parse_ui_actions(state["prompt"], state.get("active_widgets"))
    if actions:
        return _step(
            state,
            "ui_action_parser",
            "ok",
            f"Parsed {len(actions)} UI customization {'action' if len(actions) == 1 else 'actions'}",
            ui_actions=actions,
            data_prompt=data_prompt,
            pure_ui_command=is_pure,
            confidence=1.0 if is_pure else state["confidence"],
            mode="ui-action" if is_pure else "analytics",
        )
    return _step(state, "ui_action_parser", "skipped", "No UI customization directives", data_prompt=state["prompt"])


def _vector_matches(prompt: str, allowed: list[str]) -> list[tuple[str, float]]:
    safe_prompt = re.sub(r"\b\d{5,}\b", "[identifier]", prompt)
    vector = embed_with_bge(safe_prompt)
    if vector is None:
        return []
    try:
        distance = QueryCatalogEmbedding.embedding.cosine_distance(vector)
        with SessionLocal() as db:
            return [
                (wid, 1 - score)
                for wid, score in db.execute(
                    select(QueryCatalogEmbedding.widget_id, distance)
                    .where(
                        QueryCatalogEmbedding.widget_id.in_(allowed),
                        QueryCatalogEmbedding.embedding.is_not(None),
                    )
                    .order_by(distance)
                    .limit(6)
                )
            ]
    except Exception:
        return []


def _is_greeting(query: str) -> bool:
    return query in {"hi", "hello", "hey", "good morning", "good afternoon", "good evening", "thanks", "thank you"}


def _is_conceptual_or_schema_question(raw: str) -> bool:
    lower = raw.lower()
    if re.search(
        r"\b(what\s+is\s+(?:npl|nim|roe|roa|cir|casa|kyc|aml|ecl|basel|dscr|ltv|gl|cif|cost[\s-]to[\s-]income)|"
        r"explain\s+(?:what|how|why)|define\s+|meaning\s+of|how\s+is\s+.+\s+calculated|"
        r"what\s+tables|which\s+tables|list\s+tables|database\s+schema|what\s+can\s+you\s+do|"
        r"help\s+me|who\s+are\s+you|difference\s+between)\b",
        lower,
    ):
        return True
    return False


def _retrieve(state: AssistantState) -> AssistantState:
    if state["pure_ui_command"]:
        return _step(state, "catalog", "skipped", "Pure UI customization command executed directly")

    dashboard = state["dashboard_id"]
    raw_prompt = state["data_prompt"] or state["prompt"]
    query = normalize_query(raw_prompt)
    allowed = DASHBOARD_ALL_WIDGETS[dashboard]

    if _is_greeting(query):
        return _step(
            state,
            "conversation",
            "ok",
            "Conversational greeting",
            is_conversational=True,
            mode="conversation",
            confidence=1.0,
        )

    # Match any natural "show all" phrasing ("show me all the widgets", "load all charts", "open every metric", etc.)
    show_all_match = query.strip() in SHOW_ALL_PHRASES or bool(
        re.search(
            r"\b(?:show|load|open|display|give|list|bring|get|pull|render)\s+(?:me\s+)?(?:all|every)"
            r"(?:\s+(?:of|the|my|dashboard|available))*\s*(?:widgets?|metrics?|charts?|graphs?|cards?|everything)\b"
            r"|\b(?:show|load|open|give)\s+(?:me\s+)?everything\b",
            query,
        )
    )
    if show_all_match:
        return _step(
            state,
            "catalog",
            "ok",
            f"Selected all {len(allowed)} dashboard metrics",
            matched_ids=allowed,
            confidence=1.0,
            mode="analytics",
        )

    if query in {
        "how are we doing",
        "how is this customer doing",
        "give me a briefing",
        "give me an overview",
        "summarize this dashboard",
        "summarise this dashboard",
        "tell me everything about this customer",
        "customer overview",
    }:
        metrics = (
            ["c360-net-position", "c360-accounts", "c360-loan-position", "c360-revenue"]
            if dashboard == "customer-360"
            else allowed[:4]
        )
        return _step(
            state,
            "conversation",
            "ok",
            "Selected executive briefing metrics",
            matched_ids=metrics,
            confidence=0.92,
            mode="analytics",
        )

    if _is_conceptual_or_schema_question(raw_prompt):
        return _step(
            state,
            "conversation",
            "ok",
            "Routed to open-ended banking analyst Q&A",
            is_conversational=True,
            mode="conversation",
            confidence=0.9,
        )

    # If a prompt asks for a specific custom ranking/breakdown NOT covered by preset top-5 fee branches
    # (e.g. "top 5 branches by dormant accounts", "top 5 loans by outstanding balance",
    # "bottom 5 branches by loan count"), escalate straight to dynamic read-only SQL.
    custom_qualifier = re.search(
        r"\b(dormant|frozen|collateral|currency|currencies|fx|exchange\s+rate|passport|age|gender|email|mobile|overdraft|"
        r"loan\s+count|loans\s+by\s+outstanding|outstanding\s+balance)\b",
        raw_prompt,
        re.I,
    )
    is_custom_branch_agg = bool(
        custom_qualifier and re.search(r"\b(top|bottom|rank|count|how\s+many|average|avg|by\s+branch)\b", raw_prompt, re.I)
    )
    non_fee_top_bottom = bool(
        re.search(r"\b(?:top|bottom)\s+\d+\s+(?!branch(?:es)?\s*(?:$|by\s+fee|by\s+comm|perform))", raw_prompt, re.I)
        and not re.search(r"\b(?:fee|fees|commission|perform|worst|best|watchlist|inflow|agent)\b", raw_prompt, re.I)
    )
    if (is_custom_branch_agg or non_fee_top_bottom) and not re.search(r"\b(rm|retail\s+status|account\s+stat)\b", raw_prompt, re.I):
        return _step(
            state,
            "dynamic_sql_route",
            "ok",
            "Escalated custom aggregate directly to safe read-only Oracle SQL builder",
            needs_dynamic_sql=True,
            is_conversational=True,
            mode="custom-sql",
            confidence=0.72,
        )

    explicit = keyword_route(query, dashboard)
    if explicit:
        return _step(
            state,
            "catalog",
            "ok",
            f"Matched {len(explicit)} approved metric(s)",
            matched_ids=explicit,
            confidence=0.92,
            mode="analytics",
        )

    previous = list(dict.fromkeys(wid for wid in state["previous_metric_ids"] if wid in KEYWORD_CATALOG))
    follow_up = re.search(
        r"\b(those|these|them|same|previous month|last month|as of|what about|for \d{4} \d{2} \d{2}"
        r"|as a chart|as a table|plot it|graph it|as a line chart|as a bar chart|as a pie chart|compare)\b"
        r"|\b(that|it)\b.*\b(chart|table|graph|plot)\b",
        query,
    )
    if previous and follow_up:
        return _step(
            state,
            "conversation",
            "ok",
            "Reused preceding turn's approved metrics",
            matched_ids=previous,
            confidence=0.88,
            mode="analytics",
        )

    # Semantic search across pgvector (check active dashboard first)
    ranked = _vector_matches(query, allowed)
    shortlist = {wid for wid, similarity in ranked if similarity >= 0.40}
    state = _step(
        state,
        "pgvector_retrieve",
        "ok" if shortlist else "fallback",
        f"{len(shortlist)} in-scope semantic candidate(s)",
    )
    if shortlist:
        safe_query = re.sub(r"\b\d{5,}\b", "[identifier]", query)
        raw = generate_with_qwen(ROUTER_SYSTEM, router_input(dashboard, safe_query), max_tokens=96, timeout=15.0)
        chosen = [wid for wid in (parse_route(raw, dashboard) or []) if wid in shortlist]
        if chosen:
            return _step(
                state,
                "qwen_route",
                "ok",
                "Validated semantic route against dashboard catalog",
                matched_ids=chosen,
                confidence=0.78,
                mode="analytics",
            )

    # Out-of-scope banking question: trigger safe dynamic read-only SQL + custom widget + open-ended answer!
    looks_like_data_query = bool(
        re.search(
            r"\b(top|bottom|highest|lowest|total|sum|average|avg|count|how many|how much|"
            r"list|show|find|by branch|by segment|by currency|by product|by month|by channel|"
            r"trend|growth|distribution|breakdown|compare|rank|ranking|ratio|percentage|"
            r"balance|balances|transactions?|transfers?|dormant|frozen|overdue|collateral|"
            r"fx|currency|currencies|limit|exposure|fees?|commission|gl|agent|card|cards)\b",
            raw_prompt,
            re.I,
        )
    )
    if looks_like_data_query:
        return _step(
            state,
            "dynamic_sql_route",
            "ok",
            "Escalated to safe read-only Oracle schema explorer for custom widget",
            needs_dynamic_sql=True,
            is_conversational=True,
            mode="custom-sql",
            confidence=0.65,
        )

    return _step(
        state,
        "conversation",
        "ok",
        "Routed to open-ended banking assistant",
        is_conversational=True,
        mode="conversation",
        confidence=0.75,
    )


def _summarize(state: AssistantState) -> AssistantState:
    if state["pure_ui_command"]:
        return {**state, "summary": f"Applied {len(state['ui_actions'])} customization action(s)."}
    count = len(state["matched_ids"])
    if count:
        return {**state, "summary": f"Selected {count} approved {'metric' if count == 1 else 'metrics'}."}
    return {**state, "summary": ""}


def _safe_recovery(state: AssistantState) -> AssistantState:
    return _step(
        state,
        "safe_recovery",
        "ok",
        "No database query executed",
        used_fallback=True,
        mode="fallback",
        summary=(
            "I only run read-only banking analytics and safe UI customizations inside Customer 360. "
            "Try asking about accounts, loans, revenue, NPL, branch profitability, a custom database metric, "
            "or a styling change like 'color the loan chart red'."
        ),
    )


_CHECKPOINTER = MemorySaver()


def build_assistant_graph():
    graph = StateGraph(AssistantState)
    graph.add_node("intent_router", _intent_router)
    graph.add_node("ui_action_extract", _ui_action_extract)
    graph.add_node("retrieve", _retrieve)
    graph.add_node("summarize", _summarize)
    graph.add_node("safe_recovery", _safe_recovery)
    graph.set_entry_point("intent_router")
    graph.add_conditional_edges(
        "intent_router",
        lambda s: "safe_recovery" if s["used_fallback"] else "ui_action_extract",
    )
    graph.add_edge("ui_action_extract", "retrieve")
    graph.add_conditional_edges(
        "retrieve",
        lambda s: "safe_recovery" if s["used_fallback"] else "summarize",
    )
    graph.add_edge("summarize", END)
    graph.add_edge("safe_recovery", END)
    return graph.compile(checkpointer=_CHECKPOINTER)


ASSISTANT_GRAPH = build_assistant_graph()


def run_assistant_graph_full(
    prompt: str,
    dashboard_id: str,
    cif: str,
    thread_id: str,
    force_fallback: bool = False,
    previous_metric_ids: list[str] | None = None,
    active_widgets: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Full LangGraph result including UI actions, custom SQL escalation, and conversational routing."""
    result = ASSISTANT_GRAPH.invoke(
        {
            "prompt": prompt,
            "data_prompt": prompt,
            "dashboard_id": dashboard_id,
            "force_fallback": force_fallback,
            "previous_metric_ids": previous_metric_ids or [],
            "active_widgets": active_widgets or [],
            "ui_actions": [],
            "pure_ui_command": False,
            "matched_ids": [],
            "needs_dynamic_sql": False,
            "is_conversational": False,
            "confidence": 0.0,
            "used_fallback": False,
            "mode": "analytics",
            "summary": "",
            "trace": [],
        },
        config={"configurable": {"thread_id": f"{thread_id or 'default'}:{dashboard_id}:{cif}"}},
    )
    return {
        "widget_ids": result["matched_ids"],
        "used_fallback": result["used_fallback"],
        "confidence": result["confidence"],
        "summary": result["summary"],
        "ui_actions": result["ui_actions"],
        "pure_ui_command": result["pure_ui_command"],
        "needs_dynamic_sql": result["needs_dynamic_sql"],
        "is_conversational": result["is_conversational"],
        "mode": result["mode"],
        "data_prompt": result["data_prompt"],
        "trace": [LangGraphStep(**step) for step in result["trace"]],
    }


def run_assistant_graph(
    prompt: str,
    dashboard_id: str,
    cif: str,
    thread_id: str,
    force_fallback: bool = False,
    previous_metric_ids: list[str] | None = None,
) -> tuple[list[str], bool, float, str, list[LangGraphStep]]:
    """Backward-compatible wrapper returning the 5-tuple expected by existing tests."""
    full = run_assistant_graph_full(
        prompt=prompt,
        dashboard_id=dashboard_id,
        cif=cif,
        thread_id=thread_id,
        force_fallback=force_fallback,
        previous_metric_ids=previous_metric_ids,
    )
    return (
        full["widget_ids"],
        full["used_fallback"],
        full["confidence"],
        full["summary"],
        full["trace"],
    )
