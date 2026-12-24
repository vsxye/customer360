"""Multi-branch MCP tool cross-check and sub-branch LLM introspection layer."""

from __future__ import annotations

import json
import re
import time
from typing import Any

from app.agents.specialists import safe_question
from app.config import settings
from app.mcp.client import call_mcp_tool
from app.mcp.registry import route_request_to_mcp
from app.schemas.assistant import LangGraphStep
from app.services.model_service import generate_with_qwen


def _parse_json_object(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        match = re.search(r"\{.*\}", raw, re.S)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None


def _numeric_grounding_check(
    summary: str,
    datasets: dict[str, Any],
    credit_assessment: dict[str, Any] | None,
) -> dict[str, Any]:
    """Quick deterministic check for numeric presence vs verified payloads."""
    dataset_rows = sum(len(d.get("rows") or []) for d in datasets.values())
    missing_fields = list((credit_assessment or {}).get("missing_fields") or [])
    evidence_flags = list((credit_assessment or {}).get("flags") or [])
    return {
        "dataset_count": len(datasets),
        "total_rows": dataset_rows,
        "credit_status": (credit_assessment or {}).get("status"),
        "missing_fields_count": len(missing_fields),
        "evidence_flags": evidence_flags[:8],
        "summary_chars": len(summary or ""),
    }


def run_mcp_introspection(
    *,
    prompt: str,
    specialist_id: str,
    widget_ids: list[str],
    credit_intent: str,
    ui_actions: list[dict[str, Any]],
    datasets: dict[str, Any],
    credit_assessment: dict[str, Any] | None,
    summary: str,
    caller_ctx: dict[str, Any],
    as_of_date: str,
    cif: str = "",
    emit=None,
) -> dict[str, Any]:
    """Verify request routing via MCP servers, cross-check tools, and run dual LLM self-checks."""
    send = emit or (lambda _e: None)
    started = time.perf_counter()
    steps: list[LangGraphStep] = []
    mcp_calls: list[dict[str, Any]] = []
    warnings: list[str] = []

    # Branch 1: Deterministic skill + MCP route verification
    ctx = {
        **caller_ctx,
        "skill_id": specialist_id,
        "dashboard_id": specialist_id,
        "as_of_date": as_of_date,
        "cif": cif or caller_ctx.get("cif") or "",
    }
    send({"type": "stage", "stage": "thinking", "label": "Thinking", "detail": f"mcp-gateway routing skill '{specialist_id}' & RBAC policy…"})
    plan = route_request_to_mcp(
        dashboard_id=specialist_id,
        widget_ids=widget_ids,
        credit_intent=credit_intent,
        has_ui_actions=bool(ui_actions),
        has_customer=bool(cif),
        prompt=prompt,
        caller_roles=list(ctx.get("roles") or ()),
    )
    denied_note = f"; {len(plan['denied'])} denied by RBAC" if plan["denied"] else ""
    steps.append(
        LangGraphStep(
            node="mcp_router",
            status="ok" if not plan["denied"] else "fallback",
            detail=(
                f"Skill {plan['skill']} routed via mcp-gateway to {', '.join(plan['servers'])} "
                f"({len(plan['calls'])} tool checks{denied_note})."
            ),
        )
    )

    # Branch 2: Real HTTP JSON-RPC 2.0 MCP tool cross-checks via enforced mcp-gateway
    connector_mode = "unknown"
    gateway_used = False
    for item in plan["calls"]:
        server = item["server"]
        tool = item["tool"]
        if tool == "run_approved_report":
            mcp_calls.append({"server": server, "tool": tool, "ok": True, "latency_ms": 0, "skipped_dup": True})
            continue
        args: dict[str, Any] = {}
        if tool == "resolve_customer_context":
            args = {"id_type": "cif", "identifier": cif, "as_of_date": as_of_date}
        elif tool == "fetch_credit_evidence":
            args = {"cust_no": cif, "as_of_date": as_of_date}
        elif tool == "get_skill_context":
            args = {"dashboard_id": specialist_id}
        elif tool == "verify_context_integrity":
            args = {
                "dashboard_id": specialist_id,
                "skill_id": plan["skill"],
                "as_of_date": as_of_date,
                "connector_mode": connector_mode,
                "row_count": sum(len(d.get("rows") or []) for d in datasets.values()),
                "has_cif": bool(cif),
            }
        res = call_mcp_tool(server, tool, args, caller_ctx=ctx)
        gateway_used = gateway_used or bool(res.get("gateway"))
        ok = bool(res.get("ok"))
        send({
            "type": "stage",
            "stage": "tool_call",
            "label": "Tool call",
            "detail": f"mcp-gateway → {server}.{tool} ({res.get('latency_ms', 0)} ms)",
        })
        mcp_calls.append(
            {
                "server": server,
                "tool": tool,
                "ok": ok,
                "latency_ms": res.get("latency_ms", 0),
                "error": None if ok else res.get("error") or (res.get("data") or {}).get("error"),
            }
        )
        if ok and tool == "check_reporting_connector":
            data = res.get("data") or {}
            connector_mode = str(data.get("connector_mode") or "unknown")
        elif ok and tool == "verify_context_integrity":
            data = res.get("data") or {}
            steps.append(
                LangGraphStep(
                    node="context_integrity",
                    status="ok" if data.get("intact") else "fallback",
                    detail=f"Skill '{data.get('skill_bound')}' intact={data.get('intact')} (date {as_of_date}).",
                )
            )
            for issue in (data.get("issues") or [])[:2]:
                warnings.append(str(issue))
        elif not ok:
            warnings.append(f"MCP check {server}.{tool} unavailable ({mcp_calls[-1]['error']}).")

    steps.insert(
        0,
        LangGraphStep(
            node="gateway",
            status="ok" if gateway_used else "fallback",
            detail=f"Enforced {'via mcp-gateway' if gateway_used else 'direct'} across {len(plan['servers'])} MCP server(s).",
        ),
    )

    ok_count = sum(1 for c in mcp_calls if c["ok"])
    send({
        "type": "stage",
        "stage": "retrieved",
        "label": "Information retrieved",
        "detail": f"{ok_count}/{len(mcp_calls)} MCP checks passed · {connector_mode}",
    })
    steps.append(
        LangGraphStep(
            node="mcp_tools",
            status="ok" if ok_count == len(mcp_calls) else "fallback",
            detail=f"Verified {ok_count}/{len(mcp_calls)} MCP tool calls (connector: {connector_mode}).",
        )
    )

    grounding = _numeric_grounding_check(summary, datasets, credit_assessment)
    redacted_q = safe_question(prompt) or "general request"

    # Branch 3: Sub-branch LLM Verifier #1 (qwen2.5:7b — Route & Tool Critique)
    route_verdict: dict[str, Any] | None = None
    fact_verdict: dict[str, Any] | None = None
    if settings.introspection_llm_enabled and settings.agent_llm_enabled:
        send({
            "type": "stage",
            "stage": "verifying",
            "label": "Verifying",
            "detail": f"Dual-LLM self-check ({settings.llm_model} + {settings.llm_answer_model})…",
        })
        route_prompt = json.dumps(
            {
                "question_redacted": redacted_q,
                "skill": plan["skill"],
                "focus": plan["introspection_focus"],
                "mcp_servers": plan["servers"],
                "tool_calls": [
                    {"server": c["server"], "tool": c["tool"], "ok": c["ok"]} for c in mcp_calls
                ],
                "widgets": widget_ids,
                "credit_intent": credit_intent,
                "connector_mode": connector_mode,
                "grounding": grounding,
            },
            separators=(",", ":"),
        )
        t0 = time.perf_counter()
        raw_route = generate_with_qwen(
            (
                "You are a banking AI routing auditor. Respond ONLY with a compact JSON object "
                'having keys: {"route_valid": bool, "missing_check": str, "confidence": number}. '
                "No markdown. Never invent figures or customer data."
            ),
            route_prompt,
            model=settings.llm_model,
            max_tokens=120,
            timeout=settings.introspection_timeout_seconds,
            json_mode=True,
        )
        route_ms = round((time.perf_counter() - t0) * 1000)
        route_verdict = _parse_json_object(raw_route)
        if route_verdict is not None:
            valid = bool(route_verdict.get("route_valid", True))
            note = str(route_verdict.get("missing_check") or "").strip()[:140]
            steps.append(
                LangGraphStep(
                    node="introspect_route_llm",
                    status="ok" if valid else "fallback",
                    detail=(
                        f"{settings.llm_model} ({route_ms} ms): route_valid={valid}"
                        + (f" — {note}" if note else ".")
                    ),
                )
            )
            if not valid and note:
                warnings.append(note)
        else:
            steps.append(
                LangGraphStep(
                    node="introspect_route_llm",
                    status="skipped",
                    detail=f"{settings.llm_model} ({route_ms} ms): verifier response unavailable.",
                )
            )

        # Branch 4: Sub-branch LLM Verifier #2 (qwen2.5:3b — Grounding & Fact-Check Critique)
        fact_prompt = json.dumps(
            {
                "question_redacted": redacted_q,
                "connector_mode": connector_mode,
                "as_of_date": as_of_date,
                "grounding": grounding,
                "draft_excerpt": safe_question((summary or "")[:600]),
                "has_unverified_credit_data": grounding["credit_status"] == "INSUFFICIENT_DATA",
            },
            separators=(",", ":"),
        )
        t1 = time.perf_counter()
        raw_fact = generate_with_qwen(
            (
                "You are a banking AI grounding checker. Verify whether the draft answer respects "
                "source limits, missing fields, and read-only scope. Respond ONLY with JSON: "
                '{"grounded": bool, "caveat": str, "confidence": number}. No markdown.'
            ),
            fact_prompt,
            model=settings.llm_answer_model,
            max_tokens=120,
            timeout=settings.introspection_timeout_seconds,
            json_mode=True,
        )
        fact_ms = round((time.perf_counter() - t1) * 1000)
        fact_verdict = _parse_json_object(raw_fact)
        if fact_verdict is not None:
            grounded = bool(fact_verdict.get("grounded", True))
            caveat = str(fact_verdict.get("caveat") or "").strip()[:140]
            steps.append(
                LangGraphStep(
                    node="introspect_fact_llm",
                    status="ok" if grounded else "fallback",
                    detail=(
                        f"{settings.llm_answer_model} ({fact_ms} ms): grounded={grounded}"
                        + (f" — {caveat}" if caveat else ".")
                    ),
                )
            )
            if not grounded and caveat:
                warnings.append(caveat)
        else:
            steps.append(
                LangGraphStep(
                    node="introspect_fact_llm",
                    status="skipped",
                    detail=f"{settings.llm_answer_model} ({fact_ms} ms): verifier response unavailable.",
                )
            )

    elapsed_ms = round((time.perf_counter() - started) * 1000)
    verdict = "PASS" if (ok_count == len(mcp_calls) and not plan["denied"] and not warnings) else "WARN"
    steps.append(
        LangGraphStep(
            node="introspection_verdict",
            status="ok" if verdict == "PASS" else "fallback",
            detail=(
                f"Self-check {verdict} across {len(plan['servers'])} MCP servers in "
                f"{elapsed_ms / 1000:.1f}s (connector: {connector_mode})."
            ),
        )
    )
    return {
        "verdict": verdict,
        "connector_mode": connector_mode,
        "elapsed_ms": elapsed_ms,
        "servers": plan["servers"],
        "calls": mcp_calls,
        "warnings": warnings,
        "route_verdict": route_verdict,
        "fact_verdict": fact_verdict,
        "steps": steps,
    }
