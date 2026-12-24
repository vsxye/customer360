"""Multi-agent retrieval orchestrator via enforced mcp-gateway:
Retrieval (skill context + latest date) -> Question Decomposer -> Per-part Live Search/SQL ->
Unified Composer -> Independent Verification Gate.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Any

from app.config import settings
from app.mcp.client import call_mcp_tool
from app.schemas.assistant import LangGraphStep
from app.services.model_service import generate_with_qwen

EmitFn = Callable[[dict[str, Any]], None]

_MULTI_PART_RE = re.compile(
    r"(?i)(?:\?[^?]+\?|\s;\s*|(?:^|\n|\s)\d+[.)]\s+\S+.*\s\d+[.)]\s+\S+|\bcompare\s+[A-Za-z0-9 .'-]{2,35}\s+(?:and|with|vs\.?|versus|to)\s+[A-Za-z0-9 .'-]{2,35}|\band\s+also\b|\balso\b|\bas\s+well\s+as\b|\band\s+(?:how\s+many|what\s+(?:is|are)|who\s+is|which|where|tell\s+me|find|search|look\s*up|show|list|give\s+me|count|check|get|compare)\b)"
)


def _noop(_event: dict[str, Any]) -> None:
    pass


def looks_multi_part(prompt: str) -> bool:
    raw = (prompt or "").strip()
    return len(raw) >= 12 and bool(_MULTI_PART_RE.search(raw))


def should_run_dynamic_retrieval(
    prompt: str,
    *,
    dashboard_id: str,
    needs_clarification: bool,
    is_conversational: bool,
    has_datasets: bool,
    has_widget_ids: bool,
    has_ui_actions: bool,
    used_fallback: bool,
) -> bool:
    """Trigger live multi-agent Oracle retrieval for entity/name/count/multi-part questions."""
    raw = (prompt or "").strip()
    low = raw.lower()
    if used_fallback or has_ui_actions or len(raw) < 3:
        return False
    if looks_multi_part(raw):
        return True
    if re.search(r"\b(?:find|search|look ?up)\s+(?:the\s+)?(?:branch|rm|relationship manager)\s+[A-Za-z]", low):
        return True
    if re.search(r"\b(?:how many|total number of|count of)\s+(?:branches|active loans|loans|customers|rms|relationship managers|accounts)\b", low):
        return True
    if has_datasets or has_widget_ids:
        return False
    if re.fullmatch(r"(?:hi+|hello+|hey+|thanks|thank you|thx|ty|help|ok|okay)[.!? ]*", low):
        return False
    if re.search(r"^(?:what is|what are|define|explain)\s+(?:npl|nim|roe|roa|cir|foir|emi|kyc|cif|casa|ld)\b", low):
        return False
    if re.search(r"\b(?:tell me about|who is|find|search|look ?up|details (?:for|of|on)|info (?:for|on|about)|how many|count|which branch|which rm|top rm|top branch|average|sum|total|list)\b", low):
        return True
    if needs_clarification or is_conversational:
        if re.fullmatch(r"[A-Za-z][A-Za-z'-]{1,25}(?:\s+[A-Za-z][A-Za-z'-]{1,25}){0,2}", raw):
            return True
    return False


def _fmt_money(val: Any) -> str:
    if val is None:
        return "0.00"
    try:
        return f"MWK {float(val):,.2f}"
    except Exception:
        return str(val)


def _format_rm_answer(query: str, matches: list[dict[str, Any]], dossiers: list[dict[str, Any]]) -> str:
    if not matches:
        return f"I searched live Oracle (`dtmas_cif_details_fcubs`) for \"{query}\" and found no matching Relationship Managers."
    lines: list[str] = []
    if len(matches) == 1:
        lines.append(f"Found **1 Relationship Manager** matching \"{query}\" in live Oracle:")
    else:
        names = ", ".join(m["rm_name"] for m in matches[:6])
        lines.append(f"Found **{len(matches)} Relationship Managers** matching \"{query}\" in live Oracle: {names}.")
    for m in matches[:5]:
        sample_ids = ", ".join(r["rm_id"] for r in (m.get("rm_ids") or [])[:3])
        total_ids = int(m.get("rm_id_count") or len(m.get("rm_ids") or []))
        extra = f" (+{total_ids - 3} more)" if total_ids > 3 else ""
        lines.append(
            f"- **{m['rm_name']}** — {m['customer_count']} customer(s) across {total_ids} RM ID(s)"
            + (f" [{sample_ids}{extra}]" if sample_ids else "")
            + (f" · primary branch {m['primary_branch']}" if m.get("primary_branch") else "")
        )
    for d in dossiers:
        p = d.get("portfolio") or {}
        note = f" ({d['date_note']})" if d.get("date_note") else ""
        lines.append("")
        lines.append(f"**Live Oracle portfolio — {d['rm_name']}** (as of `{d['as_of_date']}`){note}:")
        lines.append(
            f"- Customers: **{d['customers']}** · RM IDs: **{d['rm_id_count']}** · Branches: **{d['branch_count']}**"
            + (f" (primary: {d['primary_branch']})" if d.get("primary_branch") else "")
        )
        lines.append(
            f"- Deposits: **{p.get('deposit_accounts', 0)}** account(s) · Total balance: **{_fmt_money(p.get('total_deposit_lcy'))}** · Dormant: **{p.get('dormant_accounts', 0)}**"
        )
        lines.append(
            f"- Loans: **{p.get('loan_accounts', 0)}** account(s) · Outstanding: **{_fmt_money(p.get('total_outstanding'))}** · Arrears: **{_fmt_money(p.get('total_arrears'))}** · Overdue: **{p.get('overdue_loans', 0)}**"
        )
    lines.append("")
    lines.append("Source: **Live Oracle (`oracle-live`, read-only)**. No customer PII was exposed.")
    return "\n".join(lines)


def _format_branch_answer(query: str, matches: list[dict[str, Any]]) -> str:
    if not matches:
        return f"I searched live Oracle (`dtmas_brn_details_fcubs`) for branch \"{query}\" and found no matching branches."
    lines = [f"Found **{len(matches)} branch(es)** matching \"{query}\" in live Oracle:"]
    for row in matches[:10]:
        lines.append(f"- **{row.get('branch_code')}** — {row.get('branch_name')}")
    lines.append("")
    lines.append("Source: **Live Oracle (`oracle-live`, read-only)**.")
    return "\n".join(lines)


def _execute_single_part(
    *,
    sub_prompt: str,
    prefix: str,
    dashboard_id: str,
    effective_date: str,
    skill_ctx: dict[str, Any],
    recent_questions: list[str],
    ctx: dict[str, Any],
    connector_mode: str,
    schema_cache: dict[str, dict[str, list[str]]],
    send: EmitFn,
    is_multi: bool,
) -> dict[str, Any] | None:
    """Execute one standalone sub-question through the enforced MCP Gateway."""
    trace: list[LangGraphStep] = []
    servers_used: list[str] = []

    send({
        "type": "stage",
        "stage": "thinking",
        "label": "Thinking",
        "detail": f"{prefix}Prompt-Builder Agent analyzing: {sub_prompt[:70]}",
    })
    brief_res = call_mcp_tool(
        "mcp-query-planner",
        "build_retrieval_brief",
        {
            "prompt": sub_prompt,
            "dashboard_id": dashboard_id,
            "as_of_date": effective_date,
            "skill_context": {"skill": skill_ctx.get("skill")},
            "recent_questions": recent_questions,
        },
        caller_ctx=ctx,
        timeout=40.0,
    )
    if not brief_res.get("ok"):
        return None
    brief_data = brief_res.get("data") or {}
    brief = brief_data.get("brief") or {}
    brief["dashboard_id"] = dashboard_id
    brief["skill_id"] = dashboard_id
    brief["as_of_date"] = effective_date
    brief["cif"] = ctx.get("cif") or ""
    intent = brief.get("intent", "general")
    entity_val = str(brief.get("entity_value") or "").strip()
    trace.append(
        LangGraphStep(
            node="prompt_builder",
            status="ok",
            detail=(
                f"{prefix}{brief_data.get('mode', 'planner')} ({brief_res.get('latency_ms', 0)} ms): "
                f"intent={intent}" + (f", entity='{entity_val}'" if entity_val else "")
            ),
        )
    )

    if intent in {"rm_lookup", "branch_lookup"} and not entity_val:
        intent = "dynamic_oracle_query"

    summary = ""
    choices: list[dict[str, str]] = []
    evidence_obj: dict[str, Any] = {}
    row_count = 0

    if intent == "general":
        if not is_multi:
            return None
        # Handle banking definition or approved-report match cleanly inside multi-part questions
        from app.services.conversation_service import _instant_concept_reply

        instant = _instant_concept_reply(sub_prompt)
        if instant:
            return {
                "question": sub_prompt,
                "intent": "concept",
                "summary": instant,
                "evidence": {"concept": True, "answer": instant},
                "row_count": 1,
                "choices": [],
                "trace": trace,
                "servers": servers_used,
                "brief": brief,
            }
        cat_res = call_mcp_tool(
            "mcp-retrieval",
            "hybrid_catalog_retrieve",
            {"prompt": sub_prompt, "dashboard_id": dashboard_id, "top_k": 3},
            caller_ctx=ctx,
            timeout=15.0,
        )
        fused = (cat_res.get("data") or {}).get("fused") or []
        if fused:
            names = ", ".join(h["widget_id"] for h in fused[:3])
            summary = f"Matching approved report(s) in catalog: `{names}`. Ask for one directly to open its widget on the canvas."
            return {
                "question": sub_prompt,
                "intent": "catalog_hint",
                "summary": summary,
                "evidence": {"catalog_hits": fused},
                "row_count": len(fused),
                "choices": [],
                "trace": trace,
                "servers": ["mcp-retrieval"],
                "brief": brief,
            }
        return None

    if intent == "rm_lookup" and entity_val:
        servers_used.append("mcp-oracle-search")
        send({
            "type": "stage",
            "stage": "tool_call",
            "label": "Tool call",
            "detail": f"{prefix}mcp-gateway → mcp-oracle-search.search_rm_by_name('{entity_val}')",
        })
        search_res = call_mcp_tool(
            "mcp-oracle-search",
            "search_rm_by_name",
            {"query": entity_val},
            caller_ctx=ctx,
            timeout=20.0,
        )
        matches = (search_res.get("data") or {}).get("matches") or []
        if not matches and " " in entity_val:
            first_tok = entity_val.split()[0]
            if len(first_tok) >= 3:
                send({
                    "type": "stage",
                    "stage": "tool_call",
                    "label": "Tool retry",
                    "detail": f"{prefix}Broader search: search_rm_by_name('{first_tok}')",
                })
                search_res = call_mcp_tool(
                    "mcp-oracle-search",
                    "search_rm_by_name",
                    {"query": first_tok},
                    caller_ctx=ctx,
                    timeout=20.0,
                )
                matches = (search_res.get("data") or {}).get("matches") or []
        if not search_res.get("ok"):
            trace.append(LangGraphStep(node="oracle_search", status="fallback", detail=f"{prefix}search_rm_by_name failed."))
            return None
        send({
            "type": "stage",
            "stage": "retrieved",
            "label": "Information retrieved",
            "detail": f"{prefix}Live Oracle · {len(matches)} RM match(es) ({search_res.get('latency_ms', 0)} ms)",
        })
        trace.append(
            LangGraphStep(
                node="oracle_search",
                status="ok" if matches else "fallback",
                detail=f"{prefix}mcp-oracle-search.search_rm_by_name('{entity_val}'): {len(matches)} RM(s) from {connector_mode}.",
            )
        )
        dossiers: list[dict[str, Any]] = []
        for match in matches[: (1 if is_multi else 2)]:
            send({
                "type": "stage",
                "stage": "tool_call",
                "label": "Tool call",
                "detail": f"{prefix}mcp-gateway → mcp-oracle-search.get_rm_dossier('{match['rm_name']}', {effective_date})",
            })
            dos_res = call_mcp_tool(
                "mcp-oracle-search",
                "get_rm_dossier",
                {"rm_name_or_id": match["rm_name"], "as_of_date": effective_date},
                caller_ctx=ctx,
                timeout=25.0,
            )
            if dos_res.get("ok") and (dos_res.get("data") or {}).get("ok"):
                dossiers.append(dos_res["data"])
                send({
                    "type": "stage",
                    "stage": "retrieved",
                    "label": "Information retrieved",
                    "detail": f"{prefix}Portfolio loaded for {match['rm_name']} ({dos_res.get('latency_ms', 0)} ms)",
                })
        row_count = len(matches)
        summary = _format_rm_answer(entity_val, matches, dossiers)
        evidence_obj = {"matches": matches[:5], "dossiers": dossiers}
        for m in matches[:4]:
            if m.get("rm_ids"):
                top_id = m["rm_ids"][0]["rm_id"]
                choices.append({"label": f"{m['rm_name']} ({top_id})", "prompt": f"RM ID {top_id}", "dashboard_id": "rm"})

    elif intent == "branch_lookup" and entity_val:
        servers_used.append("mcp-oracle-search")
        send({
            "type": "stage",
            "stage": "tool_call",
            "label": "Tool call",
            "detail": f"{prefix}mcp-gateway → mcp-oracle-search.search_branch_by_name('{entity_val}')",
        })
        br_res = call_mcp_tool(
            "mcp-oracle-search",
            "search_branch_by_name",
            {"query": entity_val},
            caller_ctx=ctx,
            timeout=15.0,
        )
        if not br_res.get("ok"):
            return None
        matches = (br_res.get("data") or {}).get("matches") or []
        row_count = len(matches)
        send({
            "type": "stage",
            "stage": "retrieved",
            "label": "Information retrieved",
            "detail": f"{prefix}Live Oracle · {row_count} branch(es) ({br_res.get('latency_ms', 0)} ms)",
        })
        trace.append(
            LangGraphStep(
                node="oracle_search",
                status="ok" if matches else "fallback",
                detail=f"{prefix}mcp-oracle-search.search_branch_by_name('{entity_val}'): {row_count} branch(es).",
            )
        )
        summary = _format_branch_answer(entity_val, matches)
        evidence_obj = {"matches": matches[:10]}

    elif intent == "dynamic_oracle_query":
        servers_used.extend(["mcp-oracle-search", "mcp-verification"])
        if "all" not in schema_cache:
            send({
                "type": "stage",
                "stage": "tool_call",
                "label": "Schema check",
                "detail": f"{prefix}mcp-gateway → mcp-oracle-search.describe_oracle_schema",
            })
            schema_res = call_mcp_tool(
                "mcp-oracle-search",
                "describe_oracle_schema",
                {"table_filter": ""},
                caller_ctx=ctx,
                timeout=25.0,
            )
            if not schema_res.get("ok"):
                trace.append(LangGraphStep(node="schema_check", status="fallback", detail=f"{prefix}Live schema inspection unavailable."))
                return None
            schema_cache["all"] = (schema_res.get("data") or {}).get("tables") or {}
            trace.append(
                LangGraphStep(
                    node="schema_check",
                    status="ok",
                    detail=f"{prefix}Verified {len(schema_cache['all'])} live Oracle table(s) ({schema_res.get('latency_ms', 0)} ms).",
                )
            )
        all_tables = schema_cache["all"]
        target_set = set(brief.get("target_tables") or [])
        focused_schema = {k: v for k, v in all_tables.items() if not target_set or k in target_set}
        if not focused_schema:
            focused_schema = dict(list(all_tables.items())[:8])

        prev_error = ""
        rows: list[dict[str, Any]] = []
        safe_sql = ""
        sql_ok = False
        for attempt in range(2):
            send({
                "type": "stage",
                "stage": "tool_call",
                "label": "Query planner" if attempt == 0 else "Query retry",
                "detail": f"{prefix}mcp-gateway → mcp-query-planner.draft_oracle_sql" + (" (fixing error)" if attempt else ""),
            })
            plan_res = call_mcp_tool(
                "mcp-query-planner",
                "draft_oracle_sql",
                {
                    "question": sub_prompt,
                    "schema_tables": focused_schema,
                    "as_of_date": effective_date,
                    "skill_context": {"skill": skill_ctx.get("skill")},
                    "previous_error": prev_error,
                },
                caller_ctx=ctx,
                timeout=50.0,
            )
            draft_sql = str((plan_res.get("data") or {}).get("sql") or "").strip()
            if not plan_res.get("ok") or not draft_sql:
                prev_error = "No SQL generated."
                continue
            trace.append(
                LangGraphStep(
                    node="query_planner",
                    status="ok",
                    detail=f"{prefix}Drafted read-only SQL (try {attempt + 1}): {draft_sql[:160]}",
                )
            )

            send({
                "type": "stage",
                "stage": "verifying",
                "label": "SQL safety gate",
                "detail": f"{prefix}mcp-gateway → mcp-verification.verify_sql_safety",
            })
            safety_res = call_mcp_tool(
                "mcp-verification",
                "verify_sql_safety",
                {"sql": draft_sql, "schema_tables": focused_schema},
                caller_ctx=ctx,
                timeout=15.0,
            )
            safety_data = (safety_res.get("data") or {}) if safety_res.get("ok") else {}
            if not safety_data.get("safe"):
                prev_error = str(safety_data.get("reason") or safety_res.get("error") or "failed_ast_check")
                trace.append(LangGraphStep(node="sql_safety", status="fallback", detail=f"{prefix}Blocked: {prev_error}"))
                continue
            safe_sql = str(safety_data.get("sql") or draft_sql)
            trace.append(LangGraphStep(node="sql_safety", status="ok", detail=f"{prefix}AST + live schema column check passed."))

            send({
                "type": "stage",
                "stage": "tool_call",
                "label": "Tool call",
                "detail": f"{prefix}mcp-gateway → mcp-oracle-search.run_safe_readonly_sql",
            })
            sql_res = call_mcp_tool(
                "mcp-oracle-search",
                "run_safe_readonly_sql",
                {"sql": safe_sql},
                caller_ctx=ctx,
                timeout=20.0,
            )
            if sql_res.get("ok"):
                rows = (sql_res.get("data") or {}).get("rows") or []
                sql_ok = True
                break
            prev_error = (
                f"Oracle failed ({(sql_res.get('data') or {}).get('error') or sql_res.get('error')}) "
                f"for SQL `{safe_sql}`. Use ONLY exact column names from available_schema."
            )
            trace.append(LangGraphStep(node="safe_sql", status="fallback", detail=f"{prefix}Try {attempt + 1} failed."))

        if not sql_ok:
            return None
        row_count = len(rows)
        send({
            "type": "stage",
            "stage": "retrieved",
            "label": "Information retrieved",
            "detail": f"{prefix}Live Oracle · {row_count} row(s) returned",
        })
        trace.append(LangGraphStep(node="safe_sql", status="ok" if row_count else "fallback", detail=f"{prefix}Returned {row_count} row(s) from live Oracle."))
        evidence_obj = {"sql": safe_sql, "rows": rows[:15]}
        if rows:
            composed = generate_with_qwen(
                "You are a concise banking analyst. Answer the question using ONLY the verified live Oracle rows below. "
                "Do not invent numbers. State the source is live Oracle (read-only). Keep it clear and concise.",
                json.dumps({"question": sub_prompt, "as_of_date": effective_date, "rows": rows[:20]}, default=str),
                model=settings.llm_answer_model,
                max_tokens=220,
                timeout=35.0,
                json_mode=False,
            )
            summary = (composed or "").strip() or (
                f"Live Oracle returned **{row_count} row(s)**:\n\n"
                + "\n".join("- " + ", ".join(f"{k}: {v}" for k, v in r.items()) for r in rows[:10])
            )
            trace.append(LangGraphStep(node="composer", status="ok", detail=f"{prefix}Composed grounded reply via {settings.llm_answer_model}."))
        else:
            summary = f"Live Oracle (as of `{effective_date}`) returned **0 matching rows**."

    if not summary.strip():
        return None
    return {
        "question": sub_prompt,
        "intent": intent,
        "summary": summary,
        "evidence": evidence_obj,
        "row_count": row_count,
        "choices": choices,
        "trace": trace,
        "servers": servers_used,
        "brief": brief,
    }


def run_multi_agent_retrieval(
    *,
    prompt: str,
    dashboard_id: str,
    as_of_date: str,
    caller_ctx: dict[str, Any],
    conversation_history: list[dict[str, str]] | None = None,
    emit: EmitFn | None = None,
) -> dict[str, Any] | None:
    """Execute full Gateway-enforced single- or multi-part pipeline across 8 MCP servers."""
    send = emit or _noop
    t_all = time.perf_counter()
    trace: list[LangGraphStep] = []
    ctx = {
        **caller_ctx,
        "skill_id": dashboard_id,
        "dashboard_id": dashboard_id,
        "as_of_date": as_of_date,
    }
    recent_questions = [
        str(turn.get("content") or "")[:200]
        for turn in (conversation_history or [])[-6:]
        if turn.get("role") == "user"
    ]

    # Stage 0: Load full agent skill context + authoritative live Oracle date via mcp-retrieval
    send({
        "type": "stage",
        "stage": "thinking",
        "label": "Thinking",
        "detail": f"mcp-gateway → mcp-retrieval.get_skill_context('{dashboard_id}')…",
    })
    skill_res = call_mcp_tool(
        "mcp-retrieval",
        "get_skill_context",
        {"dashboard_id": dashboard_id},
        caller_ctx=ctx,
        timeout=20.0,
    )
    skill_ctx = (skill_res.get("data") or {}) if skill_res.get("ok") else {}
    latest_oracle_date = skill_ctx.get("latest_oracle_date")
    effective_date = as_of_date
    if latest_oracle_date and as_of_date and as_of_date > latest_oracle_date:
        effective_date = str(latest_oracle_date)
    ctx["as_of_date"] = effective_date

    gw_label = "via mcp-gateway" if skill_res.get("gateway") else "direct"
    trace.append(
        LangGraphStep(
            node="gateway",
            status="ok" if skill_res.get("ok") else "fallback",
            detail=(
                f"Enforced {gw_label} · skill='{dashboard_id}' "
                f"({skill_ctx.get('authorized_tool_count', 0)}/{skill_ctx.get('total_tool_count', 0)} tools authorized)."
            ),
        )
    )
    trace.append(
        LangGraphStep(
            node="retrieval",
            status="ok" if skill_res.get("ok") else "fallback",
            detail=(
                f"mcp-retrieval loaded {len(skill_ctx.get('approved_reports') or [])} report(s)"
                + (f" · latest Oracle date {latest_oracle_date}" if latest_oracle_date else "")
                + f" ({skill_res.get('latency_ms', 0)} ms)."
            ),
        )
    )

    # Stage 0.5: Decompose into 1..4 standalone sub-questions via mcp-query-planner
    dec_res = call_mcp_tool(
        "mcp-query-planner",
        "decompose_question",
        {
            "prompt": prompt,
            "dashboard_id": dashboard_id,
            "skill_context": {"skill": skill_ctx.get("skill")},
            "recent_questions": recent_questions,
        },
        caller_ctx=ctx,
        timeout=35.0,
    )
    dec = (dec_res.get("data") or {}) if dec_res.get("ok") else {}
    sub_questions = [str(q).strip() for q in (dec.get("sub_questions") or []) if str(q).strip()][:4] or [prompt]
    is_multi = len(sub_questions) >= 2
    dec_mode = str(dec.get("mode") or ("multi" if is_multi else "single"))
    if is_multi:
        preview = " | ".join(f"[{i+1}] {q[:50]}" for i, q in enumerate(sub_questions))
        send({
            "type": "stage",
            "stage": "thinking",
            "label": "Decomposing",
            "detail": f"Split into {len(sub_questions)} sub-questions ({dec_mode}): {preview}",
        })
        trace.append(
            LangGraphStep(
                node="decompose",
                status="ok",
                detail=f"Split into {len(sub_questions)} sub-question(s) ({dec_mode}, {dec.get('method', 'planner')}): {preview}",
            )
        )

    # Verify live connector once
    conn_res = call_mcp_tool("mcp-reporting", "check_reporting_connector", {}, caller_ctx=ctx)
    conn_data = (conn_res.get("data") or {}) if conn_res.get("ok") else {}
    connector_mode = str(conn_data.get("connector_mode") or "unavailable")

    servers_used = ["mcp-gateway", "mcp-retrieval", "mcp-query-planner", "mcp-reporting"]
    schema_cache: dict[str, dict[str, list[str]]] = {}
    part_results: list[dict[str, Any]] = []
    choices: list[dict[str, str]] = []

    for idx, sub_q in enumerate(sub_questions, 1):
        prefix = f"[{idx}/{len(sub_questions)}] " if is_multi else ""
        res = _execute_single_part(
            sub_prompt=sub_q,
            prefix=prefix,
            dashboard_id=dashboard_id,
            effective_date=effective_date,
            skill_ctx=skill_ctx,
            recent_questions=recent_questions,
            ctx=ctx,
            connector_mode=connector_mode,
            schema_cache=schema_cache,
            send=send,
            is_multi=is_multi,
        )
        if res is None:
            if is_multi:
                trace.append(LangGraphStep(node="sub_query", status="fallback", detail=f"{prefix}Could not retrieve live Oracle rows for: {sub_q[:70]}"))
                part_results.append({
                    "question": sub_q,
                    "intent": "unavailable",
                    "summary": "Could not retrieve verified live Oracle records for this sub-question.",
                    "evidence": {"question": sub_q, "rows": []},
                    "row_count": 0,
                    "choices": [],
                    "trace": [],
                    "servers": [],
                    "brief": {"dashboard_id": dashboard_id, "skill_id": dashboard_id, "as_of_date": effective_date},
                })
            continue
        part_results.append(res)
        trace.extend(res["trace"])
        servers_used.extend(res["servers"])
        choices.extend(res["choices"])
        if is_multi:
            trace.append(
                LangGraphStep(
                    node="sub_query",
                    status="ok" if res["row_count"] > 0 else "fallback",
                    detail=f"{prefix}{res['intent']} · {res['row_count']} row(s) retrieved.",
                )
            )

    if not part_results:
        return None

    # Deduplicate choices
    seen_choices: set[str] = set()
    uniq_choices: list[dict[str, str]] = []
    for ch in choices:
        if ch["prompt"] not in seen_choices:
            seen_choices.add(ch["prompt"])
            uniq_choices.append(ch)

    if not is_multi or len(part_results) == 1:
        only = part_results[0]
        summary = only["summary"]
        total_rows = only["row_count"]
        evidence_summary = json.dumps(only["evidence"], default=str, separators=(",", ":"))
        gate_brief = only["brief"]
    else:
        sections: list[str] = []
        for idx, p in enumerate(part_results, 1):
            sections.append(f"### {idx}. {p['question']}\n{p['summary']}")
        summary = "\n\n".join(sections)
        if dec_mode == "compare" and sum(1 for p in part_results if p["row_count"] > 0) >= 2:
            cmp_text = generate_with_qwen(
                "You are a concise banking analyst. Write a 2-sentence comparison strictly using ONLY numbers present in the verified live Oracle sections below. Do not invent numbers.",
                summary[:2200],
                model=settings.llm_answer_model,
                max_tokens=140,
                timeout=30.0,
                json_mode=False,
            )
            if cmp_text and cmp_text.strip():
                summary = f"**Comparison summary:** {cmp_text.strip()}\n\n" + summary
        total_rows = sum(int(p["row_count"]) for p in part_results)
        evidence_summary = json.dumps(
            [{"q": p["question"], "evidence": p["evidence"]} for p in part_results],
            default=str,
            separators=(",", ":"),
        )
        gate_brief = {
            "intent": f"multi_part:{dec_mode}",
            "dashboard_id": dashboard_id,
            "skill_id": dashboard_id,
            "as_of_date": effective_date,
            "cif": ctx.get("cif") or "",
            "sub_count": len(part_results),
        }

    # Independent Verification Gate MCP (mcp-verification) across ALL parts combined
    if "mcp-verification" not in servers_used:
        servers_used.append("mcp-verification")
    send({
        "type": "stage",
        "stage": "verifying",
        "label": "Verifying",
        "detail": f"mcp-gateway → mcp-verification.verify_answer_gate ({len(part_results)} part(s))…",
    })
    gate_res = call_mcp_tool(
        "mcp-verification",
        "verify_answer_gate",
        {
            "question": prompt,
            "brief": gate_brief,
            "connector_mode": connector_mode,
            "row_count": total_rows,
            "evidence_summary": evidence_summary,
            "draft_answer": summary,
            "dashboard_id": dashboard_id,
            "as_of_date": effective_date,
            "latest_oracle_date": latest_oracle_date,
        },
        caller_ctx=ctx,
        timeout=45.0,
    )
    gate = (gate_res.get("data") or {}) if gate_res.get("ok") else {}
    verdict = gate.get("verdict", "WARN")
    caveats = gate.get("caveats") or []
    numeric_info = gate.get("numeric") or {}
    ctx_info = gate.get("context") or {}
    trace.append(
        LangGraphStep(
            node="numeric_grounding",
            status="ok" if numeric_info.get("grounded") else "fallback",
            detail=(
                f"Checked {numeric_info.get('checked_numbers', 0)} number(s) across {len(part_results)} part(s) "
                f"(PII leak: {numeric_info.get('pii_leak_detected', False)})."
            ),
        )
    )
    trace.append(
        LangGraphStep(
            node="context_integrity",
            status="ok" if ctx_info.get("intact") else "fallback",
            detail=f"Skill '{ctx_info.get('skill_bound') or dashboard_id}' intact={ctx_info.get('intact', False)} (date {effective_date}).",
        )
    )
    elapsed = round(time.perf_counter() - t_all, 1)
    trace.append(
        LangGraphStep(
            node="verification_gate",
            status="ok" if verdict == "PASS" else "fallback",
            detail=(
                f"mcp-verification Gate {verdict} ({elapsed}s, {len(part_results)} part(s), connector: {connector_mode}, {gw_label})"
                + (f" — {'; '.join(caveats[:2])}" if caveats else ".")
            ),
        )
    )

    return {
        "summary": summary,
        "choices": uniq_choices[:4],
        "trace": trace,
        "mode": "live-retrieval",
        "connector_mode": connector_mode,
        "servers": list(dict.fromkeys(servers_used)),
        "row_count": total_rows,
        "part_count": len(part_results),
        "verdict": verdict,
        "elapsed_ms": round((time.perf_counter() - t_all) * 1000),
    }
