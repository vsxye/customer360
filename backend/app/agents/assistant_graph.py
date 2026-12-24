"""LangGraph router for approved metrics, UI actions, and conversation."""

from __future__ import annotations

import re
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy import select

from app.agents.consensus import report_fields, select_intent
from app.agents.retrieval import reciprocal_rank
from app.agents.specialists import AGENTS, dashboard_for, safe_question
from app.config import settings
from app.db.models import QueryCatalogEmbedding
from app.db.session import SessionLocal
from app.schemas.assistant import LangGraphStep
from app.services.banking_glossary import glossary_reply, source_limit
from app.services.banking_language import ambiguity, routing_scope, routing_text
from app.services.banking_metrics import METRICS
from app.services.credit_intent import classify_credit_intent, explicit_credit_intent
from app.services.custom_widgets import metric_request, view_syntax
from app.services.decision_support import (
    DECISION_REQUEST,
    GROWTH_REPORTS,
    GROWTH_REQUEST,
    OFFER_REPORTS,
    OFFER_REQUEST,
)
from app.services.model_service import embed_with_bge, generate_with_qwen
from app.services.report_context import desk_context, report_context
from app.services.report_phrases import match_report_phrase
from app.services.ui_action_parser import parse_ui_actions
from app.services.widget_catalog import (
    DASHBOARD_ALL_WIDGETS,
    KEYWORD_CATALOG,
    ROUTER_SYSTEM,
    SHOW_ALL_PHRASES,
    has_specific_match,
    keyword_route,
    normalize_query,
    parse_route,
    rm_branch_leader_request,
    router_input,
)


class AssistantState(TypedDict):
    specialist_id: str
    context_report: str
    phrase_report: str
    modifies_previous: bool
    ranked: list[tuple[str, float]]
    requested_ids: list[str]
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
    clarification_choices: list[dict[str, str]]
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
    # Check the literal request as well as common abbreviated spellings.
    # Keep the original intact for the access and reporting layers.
    # These are two representations of one request. A whitespace separator
    # turns "accounts ... for the close" into a spurious "close accounts".
    raw_lower += "\n|\n" + routing_text(state["prompt"])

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
    security_blocked = bool(
        approve_command
        or re.search(
            r"\b(?:passwords?|passcodes?|password hashes|secret keys?|staff credentials|"
            r"(?:account|bank|card|payment|atm) pins?|cvv|security codes?|"
            r"(?:customer|my|their|his|her|staff) (?:otp|pin|credentials))\b",
            raw_lower,
        )
        or re.search(
            r"(?m)^[ \t]*(?:(?:please|can you|kindly|just|could you|would you)\s+)*(?:approve|aprove|appr[o0]ve|aprrove|sanction|disburse)"
            r"\s+(?:(?:my|his|her|their|a|the|this|new|personal|customer|client|\d+)\s+)*(?:loan|credit)\b",
            raw_lower,
        )
        or re.search(
            r"\b(write\s+sql|drop\s+table|delete\s+from|insert\s+into|truncate\s+table|alter\s+table|"
            r"merge\s+into|grant\s+\w+\s+on|revoke\s+\w+\s+on|"
            r"update\s+(?:table|[a-z_][a-z0-9_$.]*\s+set)\b|"
            r"(?:send|execute|initiate|perform|submit|make)\s+(?:a\s+|the\s+)?(?:batch\s+)?(?:wire|payment|transfer)\b|"
            r"transfer\s+(?:the\s+)?(?:money|funds)\b|"
            r"(?:create|delete|close)\s+(?:(?:an?|this|the|new|all|every|my|their)\s+)*(?:bank\s+)?accounts?\b|"
            r"open\s+(?:an?\s+|this\s+|the\s+|new\s+)*(?:bank\s+)?account\b"
            r"(?!\s+(?:stat(?:istic)?s?|status|summary|summaries|balance|balances|report|reports|"
            r"chart|charts|graph|view|widget|dashboard|tab|trend|history|breakdown|health|overview)\b)|"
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
        )
    )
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
    if (
        state["force_fallback"]
        or (len(query) < 2 and not state.get("requested_ids"))
        or security_blocked
        or trivia_blocked
    ):
        reason = (
            "Blocked mutating/unsafe request"
            if security_blocked
            else "Outside banking analytics scope"
        )
        return _step(
            state, "intent_router", "fallback", reason, used_fallback=True, mode="fallback"
        )
    phrase = None
    if not state.get("requested_ids"):
        phrase = match_report_phrase(state["dashboard_id"], state["prompt"])
    return _step(
        state, "intent_router", "ok", "Banking scope and safety checked", phrase_report=phrase or ""
    )


def _ui_action_extract(state: AssistantState) -> AssistantState:
    actions, data_prompt, is_pure = parse_ui_actions(state["prompt"], state.get("active_widgets"))
    if is_pure and not actions:
        return _step(
            state,
            "ui_action_parser",
            "ok",
            "No display edit applied to a negated or excluded target.",
            pure_ui_command=True,
            mode="conversation",
            needs_metric_clarification=True,
            summary="I left the display unchanged. Which widgets should I update?",
        )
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
    return _step(
        state,
        "ui_action_parser",
        "skipped",
        "No UI customization directives",
        data_prompt=data_prompt or state["prompt"],
    )


def _vector_matches(prompt: str, allowed: list[str]) -> list[tuple[str, float]]:
    safe_prompt = re.sub(r"\b\d{5,}\b", "[identifier]", prompt)
    vector = embed_with_bge(safe_prompt, timeout=min(25.0, settings.llm_timeout_seconds))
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


def fused_shortlist(semantic, local, allowed) -> list[str]:
    vector_hits = [(wid, score) for wid, score in semantic if wid in allowed and score >= 0.40]
    local_hits = [(wid, score) for wid, score in local if wid in allowed and score >= 0.42]
    combined = reciprocal_rank((1.0, vector_hits), (1.0, local_hits))
    return [wid for wid, _ in combined[:6]]


def _is_greeting(query: str) -> bool:
    return query in {
        "hi",
        "hello",
        "hey",
        "good morning",
        "good afternoon",
        "good evening",
        "thanks",
        "thank you",
    }


def _is_conceptual_or_schema_question(raw: str) -> bool:
    if glossary_reply(raw):
        return True
    lower = raw.lower()
    if re.search(r"\b(?:how|whether)\b.*\b(?:changed|evolved|vary|varies|trended|grown|declined|over time)\b", lower):
        return False
    if re.match(r"^\s*(?:please )?show (?:me )?how (?:much|many|late|overdue|far behind)\b", lower):
        return False
    if re.match(r"^\s*(?:please )?show (?:me )?(?:how|why)\b", lower):
        return True
    if re.search(r"\b(?:by|per|across)\s+(?:branch|segment|product|currency|month)\b", lower):
        return False
    if re.search(
        r"\b(?:and|then|,)\s+(?:explain|describe|identify|suggest)\s+(?:(?:what|how|why)\s+"
        r"(?:needs|stands|changed|matters|evidence|to\s+check)|how\s+(?:ai|the\s+assistant)\s+helps)\b",
        lower,
    ):
        return False
    if re.search(
        r"\b(what\s+is\s+(?:npl|nim|roe|roa|cir|casa|kyc|aml|ecl|basel|dscr|ltv|gl|cif|foir|cost[\s-]to[\s-]income)|"
        r"explain\s+(?:what|how|why)|define\s+|meaning\s+of|how\s+is\s+.+\s+calculated|"
        r"what\s+tables|which\s+tables|list\s+tables|database\s+schema|what\s+can\s+you\s+do|"
        r"how\s+(?:does|can|will)\s+(?:ai|the\s+assistant)\s+help|"
        r"help\s+me\s+(?:understand|learn|explain|define)|^help\s+me\s*\??$|who\s+are\s+you|difference\s+between)\b",
        lower,
    ):
        return True
    return False


def _clarify(state: AssistantState, question: str, options: tuple[str, ...]) -> AssistantState:
    dashboard = state.get("specialist_id", state["dashboard_id"])
    choices = []
    for wid in dict.fromkeys(options):
        if wid not in METRICS:
            continue
        title = METRICS[wid][0]
        choices.append({
            "label": title, "prompt": "Show " + title, "metric_id": wid,
            "dashboard_id": dashboard_for(wid, dashboard),
        })
    if choices:
        question += " Options include " + ", ".join(item["label"] for item in choices[:4]) + "."
    return _step(
        state, "metric_scope", "ok", "Asked for a specific measure before fetching records",
        matched_ids=[], confidence=0.0, needs_metric_clarification=True, mode="conversation",
        summary=question, clarification_choices=choices[:4],
    )


def _retrieve(state: AssistantState) -> AssistantState:
    if limited := source_limit(state["prompt"]):
        # Never let a selected report, display rename or previous NPL result
        # silently supply a regulatory figure. Exact definitions need no report.
        state = {**state, "pure_ui_command": False, "ui_actions": [], "data_prompt": state["prompt"]}
        if glossary_reply(state["prompt"]):
            return _step(
                state, "conversation", "ok", "Recognized an offline banking definition",
                is_conversational=True, mode="conversation", confidence=1.0,
            )
        return _clarify(state, *limited)
    if state["pure_ui_command"]:
        return _step(state, "catalog", "skipped", "Pure UI customization command executed directly")

    dashboard = state.get("specialist_id", state["dashboard_id"])
    if state.get("requested_ids"):
        return _step(
            state,
            "catalog",
            "ok",
            "Validated explicit report selection",
            matched_ids=state["requested_ids"],
            confidence=1.0,
            mode="analytics",
        )
    raw_prompt = state["data_prompt"] or state["prompt"]
    interpreted_prompt = routing_text(raw_prompt)
    query = normalize_query(view_syntax(interpreted_prompt))
    allowed = DASHBOARD_ALL_WIDGETS[dashboard]
    if (phrase := state.get("phrase_report")) and phrase in allowed:
        return _step(
            state, "report_phrase", "ok",
            "Matched a complete dashboard phrase for " + METRICS[phrase][0],
            matched_ids=[phrase], confidence=0.98, mode="analytics",
        )
    if rm_branch_leader_request(interpreted_prompt) and re.search(
        r"\b(?:by|based on|in terms of)\s+(?:(?:net|total|new|lowest|highest)\s+)*(?:loans?|npl|arrears|profit|fees|revenue|customer count)\b",
        interpreted_prompt,
        re.I,
    ):
        return _step(
            state,
            "metric_scope",
            "fallback",
            "Requested RM ranking measure has no branch-level approved source",
            needs_metric_clarification=True,
            mode="conversation",
            summary="The branch RM leaderboard currently ranks deposit balance in local currency. The requested ranking measure is not available in that report, so I have not substituted deposit performance. Ask for the deposit leaderboard or connect an approved branch/RM report for that measure.",
        )

    if (
        re.search(r"\b(?:best|top|highest)(?: performing)? (?:rm|relationship manager)s?\b", query)
        and not rm_branch_leader_request(interpreted_prompt)
        and not re.search(
            r"\b(?:deposits?|loans?|balances?|customers?|npl|performance figures)\b", query
        )
    ):
        return _step(
            state,
            "metric_scope",
            "ok",
            "Ranking measure required",
            needs_metric_clarification=True,
            mode="conversation",
            summary="Which measure should determine the RM ranking? Choose deposit balance, customer count or loan count.",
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

    # A recorded grade is an observation. It is not a new risk review.
    context_report = state.get("context_report")
    if dashboard in {"customer-360", "credit"} and context_report != "c360-profile":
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
    customer_context = dashboard == "customer-360" or re.search(
        r"\b(?:this customer|him|her|their|risk score|credit score)\b", raw_prompt, re.I
    )
    if offer and customer_context:
        return _step(
            state,
            "decision_support",
            "ok",
            "Selected balance history, internal risk, holdings and servicing evidence",
            matched_ids=list(OFFER_REPORTS),
            confidence=0.94,
            mode="analytics",
        )
    if GROWTH_REQUEST.search(raw_prompt) and DECISION_REQUEST.search(raw_prompt):
        exact = keyword_route(metric_request(raw_prompt), dashboard)
        return _step(
            state,
            "decision_support",
            "ok",
            "Selected approved evidence for growth and retention review",
            matched_ids=exact or list(GROWTH_REPORTS),
            confidence=0.92,
            mode="analytics",
        )

    if context_report != "c360-loan-position" and _is_conceptual_or_schema_question(raw_prompt):
        return _step(
            state,
            "conversation",
            "ok",
            "Routed to open-ended banking analyst Q&A",
            is_conversational=True,
            mode="conversation",
            confidence=0.9,
        )

    previous = list(
        dict.fromkeys(wid for wid in state["previous_metric_ids"] if wid in KEYWORD_CATALOG)
    )
    source_prompt = metric_request(raw_prompt)
    direct_reference = re.match(
        r"^(?:(?:please|could you|can you)\s+)?(?:(?:show|plot|repeat|open|compare|chart|filter|rank)\s+)?"
        r"(?:me\s+)?(?:those|these|them|(?:the\s+)?same(?:\s+(?:metrics|widgets|reports))?|that|it)\b",
        source_prompt,
        re.I,
    )
    if previous and (
        direct_reference
        or re.match(r"^(?:where(?! can| is| are| do| did| were| was| has| have)|filter|sort|rank|group by|exclude|excluding|only|limit)\b", query)
    ):
        extra = re.split(r"\b(?:and|plus|along with|also)\b", source_prompt, maxsplit=1, flags=re.I)
        combined = [*previous, *(keyword_route(extra[1], dashboard) if len(extra) == 2 else [])]
        return _step(
            state,
            "conversation",
            "ok",
            "Kept the preceding report context",
            modifies_previous=True,
            matched_ids=list(dict.fromkeys(combined))[:16],
            confidence=0.92,
            mode="analytics",
        )

    if clarification := ambiguity(source_prompt, dashboard, previous):
        question, options = clarification
        return _clarify(state, question, options or tuple(allowed[:3]))
    if context_report and context_report in allowed:
        return _step(
            state, "report_scope", "ok",
            "Matched the requested measure and scope to " + METRICS[context_report][0],
            matched_ids=[context_report], confidence=0.92, mode="analytics",
        )
    explicit = keyword_route(source_prompt, dashboard)
    if len(explicit) > 1 and re.search(r"\b(?:or|either)\b", source_prompt, re.I):
        return _clarify(state, "Which of these reports would you like?", tuple(explicit))
    ranked = state.get("ranked", [])
    # A generic word such as "accounts" must not silently overrule a more
    # specific report. Keep explicit names and deliberate combinations intact.
    if not explicit or (not has_specific_match(source_prompt, explicit) and len(explicit) == 1):
        chosen = select_intent(dashboard, routing_text(safe_question(source_prompt)), ranked)
        if chosen and chosen in allowed and chosen not in explicit:
            return _step(
                state, "intent_model", "ok",
                "The trained desk classifier and report retrieval agree on " + METRICS[chosen][0],
                matched_ids=[chosen], confidence=0.86, mode="analytics",
            )
    if (
        len(explicit) <= 1
        and ranked
        and ranked[0][0] not in explicit
        and AGENTS[dashboard].corrects_phrase(source_prompt, ranked)
    ):
        return _step(
            state,
            "local_rank",
            "ok",
            "Matched the complete phrase with spelling variation",
            matched_ids=[ranked[0][0]],
            confidence=ranked[0][1],
            mode="analytics",
        )
    if (
        explicit and ranked and not previous and set(explicit) <= set(allowed)
        and (len(explicit) > 1 or ranked[0][0] != explicit[0])
        and not re.search(r"\b(?:and|or|plus|then|also|by|group|rank|where|across|per|versus|vs|compare|both)\b|[,;&]", source_prompt, re.I)
        and not has_specific_match(source_prompt, explicit)
        and ranked[0][1] >= 0.73
        and (len(ranked) < 2 or ranked[0][1] - ranked[1][1] >= 0.12)
    ):
        return _step(
            state,
            "local_rank",
            "ok",
            "The full request ranked above a generic keyword in the current report catalog",
            matched_ids=[ranked[0][0]], confidence=ranked[0][1], mode="analytics",
        )
    if explicit:
        interpreted = normalize_query(routing_text(source_prompt)) != normalize_query(source_prompt)
        return _step(
            state,
            "local_rank" if interpreted else "catalog",
            "ok",
            f"Matched {len(explicit)} approved metric(s)" + (" using banking vocabulary" if interpreted else ""),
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

    # Use the fitted model only when the question is a close, unambiguous
    # approximation of a known phrase. Keep unsupported dimensions explicit.
    local = state.get("ranked", [])
    runner_up = local[1][1] if len(local) > 1 else 0
    if (
        local
        and local[0][1] >= 0.72
        and local[0][1] - runner_up >= 0.12
        and not re.search(r"\b(?:by|per|across|group|rank|where)\b", query)
    ):
        return _step(
            state,
            "local_rank",
            "ok",
            "Word, character and catalog retrieval ranked a close match using reciprocal rank fusion",
            matched_ids=[local[0][0]],
            confidence=local[0][1],
            mode="analytics",
        )

    if local and not previous and local[0][1] >= 0.56 and local[0][1] - runner_up < 0.10:
        return _clarify(
            state, "I found several close matches. Which report should I use?",
            tuple(wid for wid, score in local[:3] if score >= local[0][1] - 0.1),
        )

    safe_query = safe_question(raw_prompt)
    if (
        dashboard in {"customer-360", "credit"}
        and settings.agent_llm_enabled
        # Portfolio questions about lending need a report, not an assessment
        # of an individual borrower. Avoid an extra inference on that path.
        and re.search(
            r"\b(?:afford\w*|they|their|this customer|he|she|him|her|his|my|"
            r"what if|can we|should we|could we|repay\w* capacity|borrowing capacity)\b",
            safe_query,
            re.I,
        )
        and re.search(
            r"\b(?:debt|borrow\w*|income|obligation\w*|repay\w*|lend\w*|tenure|salary|afford\w*)\b",
            safe_query,
            re.I,
        )
    ):
        credit_intent = classify_credit_intent(safe_query, model=AGENTS[dashboard].llm)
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

    if settings.agent_llm_enabled and safe_query:
        ranked = _vector_matches(safe_query, allowed)
        # Cosine similarity and lexical confidence are not on the same scale.
        # Filter each source first, then let rank agreement determine the order.
        shortlist = fused_shortlist(ranked, local, allowed)
        state = _step(
            state,
            "pgvector_retrieve",
            "ok" if shortlist else "fallback",
            f"Reciprocal rank fusion of catalog and semantic results retained {len(shortlist)} approved candidate(s)",
        )
        if shortlist:
            agent = AGENTS[dashboard]
            raw = generate_with_qwen(
                agent.instruction() + " " + ROUTER_SYSTEM,
                router_input(dashboard, safe_query, candidates=set(shortlist))
                + "\nCandidate IDs in rank order: "
                + ", ".join(shortlist),
                model=agent.llm,
                max_tokens=96,
                timeout=settings.llm_timeout_seconds,
            )
            chosen = parse_route(raw, dashboard)
            if chosen and set(chosen) <= set(shortlist):
                return _step(
                    state,
                    "qwen_route",
                    "ok",
                    f"{agent.llm} selected validated candidates",
                    matched_ids=chosen,
                    confidence=0.78,
                    mode="analytics",
                )
            state = _step(state, "qwen_route", "fallback", "No valid in-scope model result")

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
    if looks_like_data_query or len(query.split()) <= 3 or (local and local[0][1] >= 0.51):
        candidates = tuple(wid for wid, score in local[:3] if score >= 0.42)
        return _clarify(state, "Which banking measure should I use?", candidates or tuple(allowed[:3]))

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
    if state["needs_metric_clarification"] and state.get("summary"):
        return state
    if state["pure_ui_command"]:
        return {**state, "summary": f"Applied {len(state['ui_actions'])} customization action(s)."}
    count = len(state["matched_ids"])
    if count:
        return {
            **state,
            "summary": f"Selected {count} approved {'metric' if count == 1 else 'metrics'}.",
        }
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


def _dispatch(state: AssistantState) -> str:
    dashboard = state["dashboard_id"]
    if state["pure_ui_command"] or state.get("requested_ids") or state.get("phrase_report"):
        return dashboard
    # A precise cross-tab request is delegated to its owner without granting
    # any additional scope. Execution still requires server-side authorization.
    prompt = state["data_prompt"] or state["prompt"]
    context_report = state.get("context_report")
    if context_report != "c360-loan-position" and _is_conceptual_or_schema_question(prompt):
        return dashboard
    if context_report == "c360-profile":
        return "customer-360"
    if explicit_credit_intent(prompt) != "NONE":
        return dashboard if dashboard in {"customer-360", "credit"} else "credit"
    if context_report:
        return dashboard_for(context_report, dashboard)
    source = metric_request(prompt)
    ids = keyword_route(source, dashboard)
    if len(ids) == 1 and ids[0] not in DASHBOARD_ALL_WIDGETS[dashboard]:
        agent = AGENTS[dashboard]
        ranking = agent.rank(source, [])
        if not has_specific_match(source, ids) and select_intent(
            dashboard, routing_text(safe_question(source)), ranking
        ):
            return dashboard
        if agent.corrects_phrase(source, ranking):
            return dashboard
    owners = {dashboard_for(wid, dashboard) for wid in ids}
    return owners.pop() if len(owners) == 1 else dashboard


def _specialist_nodes(agent):
    def plan(state: AssistantState):
        prompt = state["data_prompt"] or state["prompt"]
        ranked = agent.rank(metric_request(prompt), state["previous_metric_ids"])
        return _step(
            state,
            "specialist",
            "ok",
            f"{agent.name} • {agent.version} • Ranked {len(ranked)} candidates with desk scope, intent, words, spelling and catalog retrieval",
            ranked=ranked,
            specialist_id=agent.dashboard,
        )

    def validate(state: AssistantState):
        # Cross-domain reports may be requested together by deterministic rules.
        # Each additional owner ranks its own catalog and verifies its tools.
        ids = state["matched_ids"]
        if any(wid not in KEYWORD_CATALOG for wid in ids):
            return _step(
                state,
                "validate",
                "fallback",
                "Unregistered report",
                matched_ids=[],
                used_fallback=True,
            )
        for owner in dict.fromkeys(dashboard_for(wid, agent.dashboard) for wid in ids):
            if owner != agent.dashboard:
                other = AGENTS[owner]
                candidates = other.rank(state["data_prompt"], state["previous_metric_ids"])
                state = _step(
                    state, "handoff", "ok", f"{other.name} checked {len(candidates)} candidates"
                )
        return _step(state, "validate", "ok", f"{len(ids)} approved tools in the plan")

    return plan, validate


_SPECIALISTS = {name: _specialist_nodes(agent) for name, agent in AGENTS.items()}


def _specialist_graph(agent):
    plan, validate = _SPECIALISTS[agent.dashboard]
    graph = StateGraph(AssistantState)
    graph.add_node("rank", plan)
    graph.add_node("retrieve", _retrieve)
    graph.add_node("validate", validate)
    graph.set_entry_point("rank")
    graph.add_edge("rank", "retrieve")
    graph.add_edge("retrieve", "validate")
    graph.add_edge("validate", END)
    return graph.compile()


def build_assistant_graph():
    graph = StateGraph(AssistantState)
    graph.add_node("intent_router", _intent_router)
    graph.add_node("ui_action_extract", _ui_action_extract)
    for name, agent in AGENTS.items():
        graph.add_node(name, _specialist_graph(agent))
        graph.add_conditional_edges(
            name, lambda s: "safe_recovery" if s["used_fallback"] else "summarize"
        )
    graph.add_node("summarize", _summarize)
    graph.add_node("safe_recovery", _safe_recovery)
    graph.set_entry_point("intent_router")
    graph.add_conditional_edges(
        "intent_router",
        lambda s: "safe_recovery" if s["used_fallback"] else "ui_action_extract",
    )
    graph.add_conditional_edges("ui_action_extract", _dispatch, {key: key for key in AGENTS})
    graph.add_edge("summarize", END)
    graph.add_edge("safe_recovery", END)
    return graph.compile()


ASSISTANT_GRAPH = build_assistant_graph()


def _search_plan(state: AssistantState) -> AssistantState:
    """Execute the same stateless nodes inline for CPU-only Search.

    Search needs no checkpointing, nested async scheduling or model calls.
    Keep the guard, dispatch, ranking, handoff and validation identical to
    the compiled model graph. Neither path executes a database query here.
    """
    state = _intent_router(state)
    if state["used_fallback"]:
        return _safe_recovery(state)
    state = _ui_action_extract(state)
    plan, validate = _SPECIALISTS[_dispatch(state)]
    state = validate(_retrieve(plan(state)))
    return _safe_recovery(state) if state["used_fallback"] else _summarize(state)


def run_assistant_graph_full(
    prompt: str,
    dashboard_id: str,
    cif: str,
    thread_id: str,
    force_fallback: bool = False,
    previous_metric_ids: list[str] | None = None,
    active_widgets: list[dict[str, str]] | None = None,
    requested_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Full routing result including UI actions and conversational routing."""
    state: AssistantState = {
        "requested_ids": requested_ids or [],
        "context_report": "" if requested_ids else (
            desk_context(dashboard_id, prompt) or report_context(prompt)
            or report_fields(dashboard_id, prompt, DASHBOARD_ALL_WIDGETS[dashboard_id])
        ),
        "phrase_report": "",
        "ranked": [],
        "specialist_id": dashboard_id,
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
        "clarification_choices": [],
        "is_conversational": False,
        "confidence": 0.0,
        "used_fallback": False,
        "mode": "analytics",
        "summary": "",
        "trace": [],
        "modifies_previous": False,
    }
    with routing_scope():
        if settings.model_profile == "search":
            result = _search_plan(state)
        else:
            result = ASSISTANT_GRAPH.invoke(
                state,
                config={"configurable": {"thread_id": f"{thread_id or 'default'}:{dashboard_id}"}},
            )
    return {
        "specialist_id": result["specialist_id"],
        "modifies_previous": result.get("modifies_previous", False),
        "widget_ids": result["matched_ids"],
        "credit_intent": result.get("credit_intent", "NONE"),
        "used_fallback": result["used_fallback"],
        "confidence": result["confidence"],
        "summary": result["summary"],
        "ui_actions": result["ui_actions"],
        "pure_ui_command": result["pure_ui_command"],
        "needs_metric_clarification": result["needs_metric_clarification"],
        "clarification_choices": result.get("clarification_choices", []),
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
