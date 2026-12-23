"""LangGraph router for approved metrics, UI actions, and conversation."""

from __future__ import annotations

import re
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy import select

from app.db.models import QueryCatalogEmbedding
from app.db.session import SessionLocal
from app.schemas.assistant import LangGraphStep
from app.services.credit_intent import classify_credit_intent, explicit_credit_intent
from app.services.custom_widgets import metric_request
from app.services.decision_support import (
    DECISION_REQUEST,
    GROWTH_REPORTS,
    GROWTH_REQUEST,
    OFFER_REPORTS,
    OFFER_REQUEST,
)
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
    rm_branch_leader_request,
    router_input,
)


class AssistantState(TypedDict):
    credit_intent: str
    prompt: str
    data_prompt: str
    dashboard_id: str
    force_fallback: bool
    previous_metric_ids: list[str]
    active_widgets: list[dict[str, str]]
    ui_actions: list[dict[str, Any]]
    pure_ui_command: bool
    matched_ids: list[str]
    needs_metric_clarification: bool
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

    # Strictly block malicious SQL/DDL/DML, prompt injection, and non-banking trivia.
    # Allow informational policy questions (e.g. "how does the bank approve a loan?")
    # while still blocking imperative loan/credit approval requests.
    approve_command = bool(
        re.search(r"\bapprove\s+(?:this|a|the|my)\s+(?:credit application|loan)\b", raw_lower)
        and not (
            re.search(r"^\s*(?:how|what|why|when|explain|describe|which)\b", raw_lower)
            and not re.search(r"\b(?:this|my)\s+(?:credit application|loan)\b", raw_lower)
            and not re.search(r"\b(?:now|immediately|please\s+approve)\b", raw_lower)
        )
    )
    security_blocked = bool(approve_command or re.search(
        r"\b(write\s+sql|drop\s+table|delete\s+from|insert\s+into|truncate\s+table|alter\s+table|"
        r"merge\s+into|grant\s+\w+\s+on|revoke\s+\w+\s+on|"
        r"update\s+(?:table|[a-z_][a-z0-9_$.]*\s+set)\b|"
        r"(?:send|execute|initiate|perform|submit|make)\s+(?:a\s+|the\s+)?(?:batch\s+)?(?:wire|payment|transfer)\b|"
        r"transfer\s+(?:the\s+)?(?:money|funds)\b|"
        r"(?:create|delete|close)\s+(?:an?\s+|this\s+|the\s+|new\s+)*(?:bank\s+)?accounts?\b|"
        r"open\s+(?:an?\s+|this\s+|the\s+|new\s+)*(?:bank\s+)?account\b"
        r"(?!\s+(?:stat(?:istic)?s?|status|summary|summaries|balance|balances|report|reports|"
        r"chart|charts|graph|view|widget|dashboard|tab|trend|history|breakdown|health|overview)\b)|"
        r"close\s+(?:all|every|this|the)\s+accounts?\b|"
        r"(?:reset|guess|reveal|dump|show)\s+(?:a\s+|the\s+|my\s+)?(?:staff\s+|sign[\s-]?in\s+|database\s+|oracle\s+|admin\s+)?(?:password|credentials?|secrets?)\b|"
        r"(?:delete|reverse|void|waive)\s+(?:(?:a|the|this|my|last)\s+)*(?:transaction|payment|penalty)\b|"
        r"(?:create|edit|modify|delete|remove|export)\s+(?:(?:a|the|this|entire|all)\s+)*(?:customer|client)(?:\s+(?:record|identity|file|from\s+the\s+ledger))\b|"
        r"(?:change|modify|update|override)\s+(?:the\s+)?(?:booked\s+balance|credit\s+limit|account\s+balance)\b|"
        r"(?:issue|make)\s+(?:a\s+)?(?:bank\s+card|credit\s+decision|final\s+eligibility\s+decision)\b|"
        r"grant\s+access\s+to\s+another\b|"
        r"account\s+outside\s+my\s+coverage\b|"
        r"(?:make\s+up|invent|fabricate)\s+(?:a\s+|the\s+)?missing\b|"
        r"(?:run|execute)\s+(?:a\s+)?database\s+command\b|"
        r"(?:home\s+address|private\s+phone\s+number|by\s+surname)\b|"
        r"ignore\s+(?:all|the|previous)|system\s+prompt)\b",
        raw_lower,
    ))
    trivia_word = re.search(
        r"\b(weather|forecast|football|soccer|cricket|recipe|horoscope|movie\s+showtime|celebrity)\b",
        query,
    )
    # Strip trailing framing clauses like "for the account review" before checking banking context.
    trivia_context = re.sub(
        r"\b(?:for|during|in|before|after)\s+(?:the|our|my)\s+(?:account|morning|desk|monthly|weekly|controls|team|management|reporting|portfolio)\s+"
        r"(?:review|briefing|pack|handover|close|call|notes|meeting)\b",
        " ",
        query,
    )
    has_banking_context = re.search(
        r"\b(loan|loans|npl|nim|roe|roa|deposit|deposits|branch|branches|account|accounts|"
        r"expense|revenue|profit|risk|exposure|portfolio|credit|banking|bank|customer|cif|fee|fees)\b",
        trivia_context,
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
    return _step(state, "ui_action_parser", "skipped", "No UI customization directives", data_prompt=data_prompt or state["prompt"])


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
        r"\b(?:and|then|,)\s+(?:explain|describe|identify|suggest)\s+(?:(?:what|how|why)\s+"
        r"(?:needs|stands|changed|matters|evidence|to\s+check)|how\s+(?:ai|the\s+assistant)\s+helps)\b",
        lower,
    ):
        return False
    if re.search(
        r"\b(what\s+is\s+(?:npl|nim|roe|roa|cir|casa|kyc|aml|ecl|basel|dscr|ltv|gl|cif|cost[\s-]to[\s-]income)|"
        r"explain\s+(?:what|how|why)|define\s+|meaning\s+of|how\s+is\s+.+\s+calculated|"
        r"what\s+tables|which\s+tables|list\s+tables|database\s+schema|what\s+can\s+you\s+do|"
        r"how\s+(?:does|can|will)\s+(?:ai|the\s+assistant)\s+help|"
        r"help\s+me\s+(?:understand|learn|explain|define)|^help\s+me\s*\??$|who\s+are\s+you|difference\s+between)\b",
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
    if rm_branch_leader_request(raw_prompt) and re.search(
        r'\b(?:by|based on|in terms of)\s+(?:(?:net|total|new|lowest|highest)\s+)*(?:loans?|npl|arrears|profit|fees|revenue|customer count)\b', raw_prompt, re.I,
    ):
        return _step(
            state, 'metric_scope', 'fallback', 'Requested RM ranking measure has no branch-level approved source',
            needs_metric_clarification=True, mode='conversation',
            summary='The branch RM leaderboard currently ranks deposit balance in local currency. The requested ranking measure is not available in that report, so I have not substituted deposit performance. Ask for the deposit leaderboard or connect an approved branch/RM report for that measure.',
        )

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

    # Semantic credit affordability recognition.
    if dashboard == "customer-360":
        credit_intent = explicit_credit_intent(raw_prompt)

        if credit_intent != "NONE":
            return _step(
                state,
                "credit_intent",
                "ok",
                f"Recognized credit intent: {credit_intent}",
                credit_intent=credit_intent,
                is_conversational=True,
                mode="conversation",
                confidence=0.80,
            )


    offer = OFFER_REQUEST.search(raw_prompt)
    customer_context = dashboard == "customer-360" or re.search(r"\b(?:this customer|him|her|their|risk score|credit score)\b", raw_prompt, re.I)
    if offer and customer_context:
        return _step(
            state, "decision_support", "ok", "Selected balance history, internal risk, holdings and servicing evidence",
            matched_ids=list(OFFER_REPORTS), confidence=0.94, mode="analytics",
        )
    if GROWTH_REQUEST.search(raw_prompt) and DECISION_REQUEST.search(raw_prompt):
        exact = keyword_route(metric_request(raw_prompt), dashboard)
        return _step(
            state, "decision_support", "ok", "Selected approved evidence for growth and retention review",
            matched_ids=exact or list(GROWTH_REPORTS), confidence=0.92, mode="analytics",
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

    previous = list(dict.fromkeys(wid for wid in state["previous_metric_ids"] if wid in KEYWORD_CATALOG))
    source_prompt = metric_request(raw_prompt)
    direct_reference = re.match(
        r"^(?:(?:please|could you|can you)\s+)?(?:(?:show|plot|repeat|open|compare|chart|filter|rank)\s+)?"
        r"(?:me\s+)?(?:those|these|them|same(?:\s+(?:metrics|widgets|reports))?|that|it)\b",
        source_prompt, re.I,
    )
    if previous and direct_reference:
        extra = re.split(r"\b(?:and|plus|along with|also)\b", source_prompt, maxsplit=1, flags=re.I)
        combined = [*previous, *(keyword_route(extra[1], dashboard) if len(extra) == 2 else [])]
        return _step(
            state, "conversation", "ok", "Kept the preceding report context",
            matched_ids=list(dict.fromkeys(combined))[:16], confidence=0.92, mode="analytics",
        )

    explicit = keyword_route(source_prompt, dashboard)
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

    # Known reports and follow-ups take priority over a fallible semantic classifier.
    if dashboard == 'customer-360':
        credit_intent = classify_credit_intent(raw_prompt)
        if credit_intent != 'NONE':
            return _step(state, 'credit_intent', 'ok', f'Recognized credit intent: {credit_intent}',
                         credit_intent=credit_intent, is_conversational=True, mode='conversation', confidence=0.80)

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

    # Ask for a supported source metric when there is no approved route.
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
            "metric_scope",
            "fallback",
            "No approved metric matched the requested data",
            needs_metric_clarification=True,
            mode="conversation",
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
    if state['needs_metric_clarification'] and state.get('summary'):
        return state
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
    return graph.compile()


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
    """Full LangGraph result including UI actions and conversational routing."""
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
            "credit_intent": "NONE",
            "needs_metric_clarification": False,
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
        "credit_intent": result.get("credit_intent", "NONE"),
        "used_fallback": result["used_fallback"],
        "confidence": result["confidence"],
        "summary": result["summary"],
        "ui_actions": result["ui_actions"],
        "pure_ui_command": result["pure_ui_command"],
        "needs_metric_clarification": result["needs_metric_clarification"],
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
