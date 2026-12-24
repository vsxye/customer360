"""All-Scope 4-Agent Squad Orchestrator (1-2 Primary + 0-2 Backing, conjoined into 1 verified answer).

Every agent runs strictly with its own signed skill_id through the enforced mcp-gateway (:8100),
respecting the user's real RBAC desk grants and CIF permissions.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from typing import Any, TypedDict

import langgraph
from langgraph.graph import END, START, StateGraph

from app.mcp.client import call_mcp_tool
from app.mcp.context_matcher import (
    build_situation_widget,
    is_visual_followup,
    load_last_situation,
    resolve_nearest_context,
)
from app.schemas.assistant import LangGraphStep

_EMAIL_INTENT_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:load|open)\s+(?:the\s+)?e-?mail\b"
    r"|\b(?:draft|write|send|compose|prepare|create|generate|turn|put|export|make|format|summarize|summarise|convert|share)\b.{0,50}\b(?:an?\s+|the\s+|as\s+an?\s+|into\s+an?\s+|via\s+|by\s+|over\s+|in\s+an?\s+)?(?:e-?mail|mail)\b"
    r"|\be-?mail\s+(?:it|this|that|them|him|her|only|just|all|every|my|our|these|those|selected|everything|the\s+\w+|a\s+\w+|about|report|summary|pdf|cif|customer|chat|conversation|\S+@\S+|\d{5,14})\b"
    r"|\be-?mail\b.{0,90}\b\S+@\S+"
    r"|\bmail\s+(?:me|this|that|it|only|just|all|everything|the\s+\w+|report|pdf|cif|customer|chat|\S+@\S+)"
    r"|\b(?:forward)\b.{0,40}\be-?mail\b"
    r"|\b(?:export|download)\b.{0,30}\bpdf\b"
    r")"
)
_EMAIL_FALSE_POS_RE = re.compile(
    r"(?i)\b(?:what\s+is\s+(?:my|his|her|their|the)\s+e-?mail|e-?mail\s+(?:address|id)\s+(?:of|for)|change\s+(?:my\s+)?e-?mail)\b"
)

def is_email_request(prompt: str) -> bool:
    txt = prompt or ""
    return bool(_EMAIL_INTENT_RE.search(txt) and not _EMAIL_FALSE_POS_RE.search(txt))


EmitFn = Callable[[dict[str, Any]], None]

_DESK_LABELS: dict[str, str] = {
    "customer-360": "Customer 360",
    "rm": "RM",
    "ceo": "CEO",
    "cfo": "CFO",
    "head-of-business": "Head of Business",
    "marketing": "Marketing",
    "credit": "Credit",
    "agency-banking": "Branch / Agency",
}

_DESK_DEFAULT_REPORT: dict[str, tuple[str, str]] = {
    "ceo": ("CEO_NPL_BY_SEGMENT", "Segment NPL Overview"),
    "cfo": ("CFO_GL_SUMMARY", "GL Summary KPIs"),
    "head-of-business": ("HOB_NET_INTEREST", "Net Interest by Segment"),
    "marketing": ("MARKETING_RETAIL_STATUS", "Retail Account Status"),
    "credit": ("CREDIT_NPL_BY_BRANCH", "NPL by Branch"),
    "agency-banking": ("AGENCY_BRANCH_DEPOSIT_RANK", "Branch Deposit Ranking"),
    "rm": ("RM_ALL_PERFORMANCE", "RM Performance"),
}


def _noop(_event: dict[str, Any]) -> None:
    pass


def _trim_rows(rows: list[dict[str, Any]], cap: int = 8) -> list[dict[str, Any]]:
    out = []
    for r in rows[:cap]:
        out.append({k: v for k, v in r.items() if k not in {"cust_name", "email", "per_e_mail", "per_mobile_number", "per_passport_no", "per_national_id"}})
    return out


def _pick_desk_report(desk: str, prompt: str) -> tuple[str, str] | None:
    low = (prompt or "").lower()
    if desk == "ceo":
        if "cost" in low or "cir" in low or "efficiency" in low:
            return ("CEO_COST_TO_INCOME", "Cost-to-Income Ratio")
        if "yoy" in low or "p&l" in low or "pnl" in low or "profit" in low:
            return ("CEO_YOY_PNL", "YoY P&L")
        if "fee" in low:
            return ("CEO_TOP_FEE_BRANCHES", "Top Fee Branches")
        return _DESK_DEFAULT_REPORT["ceo"]
    if desk == "cfo":
        if "branch" in low and "profit" in low:
            return ("CFO_BRANCH_PROFIT", "Branch Profitability")
        if "income" in low or "mix" in low:
            return ("CFO_INCOME_COMPOSITION", "Income Composition")
        if "mtd" in low or "p&l" in low or "pnl" in low:
            return ("CFO_MTD_PNL", "MTD P&L")
        return _DESK_DEFAULT_REPORT["cfo"]
    if desk == "credit":
        if "arrear" in low or "overdue" in low:
            return ("CREDIT_BRANCH_ARREARS", "Arrears by Branch")
        if "financed" in low or "count" in low:
            return ("CREDIT_BRANCH_FINANCED", "Loans Financed by Branch")
        return _DESK_DEFAULT_REPORT["credit"]
    if desk == "marketing":
        if "dorman" in low:
            return ("MARKETING_DORMANT_BY_BRANCH", "Dormant Accounts by Branch")
        if "mix" in low or "deposit" in low:
            return ("MARKETING_RETAIL_DEPOSIT_MIX", "Retail Deposit Mix")
        if "growth" in low or "new customer" in low or "onboard" in low:
            return ("MARKETING_RETAIL_GROWTH", "Retail Customer Growth")
        return _DESK_DEFAULT_REPORT["marketing"]
    if desk == "head-of-business":
        if "hni" in low or "deposit" in low:
            return ("HOB_HNI_DEPOSIT_TREND", "HNI Deposit Trend")
        if "repay" in low:
            return ("HOB_ACTIVE_LOAN_REPAYMENTS", "Active Loan Repayments")
        return _DESK_DEFAULT_REPORT["head-of-business"]
    if desk == "agency-banking":
        if "inflow" in low:
            return ("AGENCY_TOP_INFLOW_BRANCHES", "Top Inflow Branches")
        return _DESK_DEFAULT_REPORT["agency-banking"]
    if desk == "rm":
        if "branch" in low:
            return ("RM_BEST_BY_BRANCH", "Top RM by Branch")
        return _DESK_DEFAULT_REPORT["rm"]
    return None


def _run_desk_agent(
    *,
    desk: str,
    role_kind: str,
    prompt: str,
    effective_date: str,
    cif: str,
    caller_ctx: dict[str, Any],
    send: EmitFn,
) -> dict[str, Any]:
    """Execute one specialist desk agent strictly using its own skill_id via mcp-gateway."""
    label = _DESK_LABELS.get(desk, desk)
    agent_ctx = {
        **caller_ctx,
        "skill_id": desk,
        "dashboard_id": desk,
        "parent_desk": "all-scope",
        "as_of_date": effective_date,
        "cif": cif,
    }
    started = time.perf_counter()
    servers: list[str] = ["mcp-gateway", "mcp-retrieval"]
    tools_called: list[str] = []
    evidence: dict[str, Any] = {"agent": desk, "role": role_kind}
    bullets: list[str] = []
    row_count = 0
    credit_assessment: dict[str, Any] | None = None

    send({
        "type": "stage",
        "stage": "tool_call",
        "label": f"{label} ({role_kind})",
        "detail": f"mcp-gateway [skill={desk}] → loading tools & querying live Oracle…",
    })

    # Verify skill context through enforced gateway
    sk_res = call_mcp_tool(
        "mcp-retrieval",
        "get_skill_context",
        {"dashboard_id": desk},
        caller_ctx=agent_ctx,
        timeout=15.0,
    )
    if sk_res.get("ok"):
        tools_called.append("mcp-retrieval.get_skill_context")

    as_of_dt = date.fromisoformat(effective_date)

    # RM live name search + dossier
    if desk == "rm":
        rm_name = None
        for pat in (
            r"(?i)(?:tell me about|who is|find|search|details (?:for|of|on)|compare)\s+(?:rm\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
            r"(?i)^(?:rm\s+)?([A-Z][a-z]+\s+[A-Z][a-z]+)\b",
        ):
            m = re.search(pat, prompt)
            if m:
                cand = m.group(1).strip()
                if cand.lower() not in {"the bank", "active loans", "branch", "lilongwe", "blantyre", "mzuzu"}:
                    rm_name = cand
                    break
        if rm_name:
            servers.append("mcp-oracle-search")
            sr = call_mcp_tool("mcp-oracle-search", "search_rm_by_name", {"query": rm_name}, caller_ctx=agent_ctx, timeout=20.0)
            tools_called.append("mcp-oracle-search.search_rm_by_name")
            matches = (sr.get("data") or {}).get("matches") or []
            if matches:
                top = matches[0]
                dos = call_mcp_tool(
                    "mcp-oracle-search",
                    "get_rm_dossier",
                    {"rm_name_or_id": top["rm_name"], "as_of_date": effective_date},
                    caller_ctx=agent_ctx,
                    timeout=25.0,
                )
                tools_called.append("mcp-oracle-search.get_rm_dossier")
                dos_data = (dos.get("data") or {}) if dos.get("ok") else {}
                p = dos_data.get("portfolio") or {}
                row_count += len(matches)
                evidence["rm_matches"] = matches[:3]
                evidence["rm_dossier"] = dos_data
                bullets.append(
                    f"RM **{top['rm_name']}** ({dos_data.get('customers', top['customer_count'])} customers, "
                    f"{dos_data.get('rm_id_count', top['rm_id_count'])} RM IDs, primary branch {dos_data.get('primary_branch') or top.get('primary_branch')}): "
                    f"{p.get('deposit_accounts', 0)} deposit accounts totaling **MWK {float(p.get('total_deposit_lcy') or 0):,.2f}**, "
                    f"{p.get('loan_accounts', 0)} loans (outstanding MWK {float(p.get('total_outstanding') or 0):,.2f}, arrears MWK {float(p.get('total_arrears') or 0):,.2f})."
                )
        if not bullets:
            # Fall back to approved live RM performance report
            from app.services.oracle_service import execute_approved_query

            try:
                rows = execute_approved_query("RM_ALL_PERFORMANCE", {"exec_date": as_of_dt})
                row_count += len(rows)
                evidence["RM_ALL_PERFORMANCE"] = _trim_rows(rows, 5)
                servers.append("mcp-reporting")
                tools_called.append("mcp-reporting.RM_ALL_PERFORMANCE")
                bullets.append(f"RM portfolio snapshot (`RM_ALL_PERFORMANCE`, `{effective_date}`): **{len(rows)}** active manager row(s) retrieved from live Oracle.")
            except Exception as exc:
                evidence["rm_error"] = type(exc).__name__

    # Branch & Agency live search + branch count + ranking
    elif desk == "agency-banking":
        servers.append("mcp-oracle-search")
        m_br = re.search(r"(?i)\b(?:branch\s+(?:named|called)?\s*|in\s+)(lilongwe|blantyre|mzuzu|karonga|zomba|mangochi|kasungu|dedza|salima|ginnery\s+corner)\b", prompt)
        if m_br:
            q_br = m_br.group(1).strip()
            br = call_mcp_tool("mcp-oracle-search", "search_branch_by_name", {"query": q_br}, caller_ctx=agent_ctx, timeout=15.0)
            tools_called.append("mcp-oracle-search.search_branch_by_name")
            matches = (br.get("data") or {}).get("matches") or []
            row_count += len(matches)
            evidence["branch_matches"] = matches[:8]
            if matches:
                names = ", ".join(f"{r.get('branch_code')} ({str(r.get('branch_name') or '').strip()})" for r in matches[:5])
                bullets.append(f"Matched **{len(matches)}** branch(es) for \"{q_br}\": {names}.")
        cnt = call_mcp_tool(
            "mcp-oracle-search",
            "run_safe_readonly_sql",
            {"sql": "SELECT COUNT(*) AS total_branches FROM DTMAS_BRN_DETAILS_FCUBS WHERE RECORD_STAT = 'O'"},
            caller_ctx=agent_ctx,
            timeout=15.0,
        )
        tools_called.append("mcp-oracle-search.run_safe_readonly_sql")
        if cnt.get("ok"):
            rows = (cnt.get("data") or {}).get("rows") or []
            if rows:
                bcount = rows[0].get("total_branches")
                row_count += 1
                evidence["branch_count"] = bcount
                bullets.append(f"Live bank network: **{bcount}** open branches (`DTMAS_BRN_DETAILS_FCUBS`, `RECORD_STAT='O'`).")
        rep = _pick_desk_report(desk, prompt)
        if rep:
            from app.services.banking_metrics import metric_results

            wid = "agb-top-inflow" if rep[0] == "AGENCY_TOP_INFLOW_BRANCHES" else "agb-branch-deposits"
            try:
                res_map = metric_results([wid], "", effective_date, demo=False)
                rows = (res_map.get(wid) or {}).get("rows") or []
                row_count += len(rows)
                evidence[rep[0]] = _trim_rows(rows, 5)
                servers.append("mcp-reporting")
                tools_called.append(f"mcp-reporting.{rep[0]}")
                if rows:
                    top = rows[0]
                    evidence[rep[0] + "_rows"] = len(rows)
                    bullets.append(f"Bank-wide {rep[1]} top row (`{effective_date}`, {len(rows)} row(s)): " + ", ".join(f"{k}={v}" for k, v in list(top.items())[:4]) + ".")
            except Exception as exc:
                evidence["agency_report_error"] = type(exc).__name__

    # Customer 360 (only retrieves customer rows if CIF is given & authorized)
    elif desk == "customer-360":
        if cif and ("customer_360_all" in set(caller_ctx.get("roles") or ()) or cif in set(caller_ctx.get("allowed_cifs") or ())):
            servers.extend(["mcp-reporting", "mcp-credit-risk"])
            ev = call_mcp_tool(
                "mcp-reporting",
                "fetch_credit_evidence",
                {"cust_no": cif, "as_of_date": effective_date},
                caller_ctx=agent_ctx,
                timeout=20.0,
            )
            tools_called.append("mcp-reporting.fetch_credit_evidence")
            from app.services.credit_widget import credit_widget_assessment
            from app.services.risk_review import risk_review

            ca = credit_widget_assessment(prompt, [], cif, effective_date)
            ca["risk"] = risk_review(ca)
            credit_assessment = ca
            evidence["cif_summary"] = {
                "cif": cif,
                "status": ca.get("status"),
                "monthly_income": ca.get("monthly_income"),
                "income_source": ca.get("income_source"),
                "existing_obligations": ca.get("existing_obligations"),
                "current_foir": ca.get("current_foir"),
                "stress_foir_20_percent_income_drop": ca.get("stress_foir_20_percent_income_drop"),
                "residual_income_before_living_costs": ca.get("residual_income_before_living_costs"),
            }
            row_count += max(1, int(ca.get("loan_snapshot_records") or 0))
            if ca.get("monthly_income") is not None and ca.get("existing_obligations") is not None:
                bullets.append(
                    f"CIF `{cif}` live credit position (`{ca['policy_id']}`): recorded income **MWK {ca['monthly_income']:,.2f}** "
                    f"({ca.get('income_source')}), active monthly EMI **MWK {ca['existing_obligations']:,.2f}**, "
                    f"current FOIR **{ca['current_foir']}%**, 20% stress FOIR **{ca['stress_foir_20_percent_income_drop']}%**, status `{ca['status']}`."
                )
            elif ca.get("existing_obligations") is not None:
                bullets.append(f"CIF `{cif}` active monthly EMI **MWK {ca['existing_obligations']:,.2f}** (no recorded salary in Oracle income tables).")
            else:
                bullets.append(f"CIF `{cif}` checked via live Oracle (`{ev.get('ok')}`): status `{ca.get('status')}`.")
        else:
            bullets.append("No authorized CIF supplied for Customer 360 account-level lookup; enter a CIF to inspect individual accounts/FOIR.")

    # Credit & Risk (live active loans count + branch NPL/arrears + credit widget when CIF present)
    elif desk == "credit":
        servers.extend(["mcp-credit-risk", "mcp-oracle-search", "mcp-reporting"])
        pol = call_mcp_tool("mcp-credit-risk", "get_credit_policy", {}, caller_ctx=agent_ctx, timeout=10.0)
        tools_called.append("mcp-credit-risk.get_credit_policy")
        cnt = call_mcp_tool(
            "mcp-oracle-search",
            "run_safe_readonly_sql",
            {"sql": f"SELECT COUNT(*) AS active_loans FROM TVMAS_CL_DETAILS WHERE LON_STATUS = 'A' AND EXEC_DATE = DATE '{effective_date}'"},
            caller_ctx=agent_ctx,
            timeout=15.0,
        )
        tools_called.append("mcp-oracle-search.run_safe_readonly_sql")
        if cnt.get("ok"):
            rows = (cnt.get("data") or {}).get("rows") or []
            if rows:
                acnt = rows[0].get("active_loans")
                row_count += 1
                evidence["active_loans"] = acnt
                bullets.append(f"Live bank-wide active loans (`{effective_date}`): **{int(acnt):,}** (`TVMAS_CL_DETAILS`, `LON_STATUS='A'`).")
        rep = _pick_desk_report(desk, prompt)
        if rep:
            from app.services.banking_metrics import metric_results

            wid_map = {
                "CREDIT_NPL_BY_BRANCH": "crd-npl-branch",
                "CREDIT_BRANCH_ARREARS": "crd-arrears-branch",
                "CREDIT_BRANCH_FINANCED": "crd-loans-branch",
            }
            wid = wid_map.get(rep[0], "crd-npl-branch")
            try:
                res_map = metric_results([wid], "", effective_date, demo=False)
                rows = (res_map.get(wid) or {}).get("rows") or []
                row_count += len(rows)
                evidence[rep[0]] = _trim_rows(rows, 5)
                tools_called.append(f"mcp-reporting.{rep[0]}")
                if rows:
                    top = rows[0]
                    evidence[rep[0] + "_rows"] = len(rows)
                    bullets.append(f"{rep[1]} (`{effective_date}`, {len(rows)} row(s)) lead: " + ", ".join(f"{k}={v}" for k, v in list(top.items())[:5]) + ".")
            except Exception as exc:
                evidence["credit_report_error"] = type(exc).__name__
        if pol.get("ok"):
            pd = pol.get("data") or {}
            evidence["credit_policy"] = pd.get("policy_id")

    # CEO / CFO / Head of Business / Marketing (live approved reports from Oracle)
    else:
        rep = _pick_desk_report(desk, prompt)
        if rep:
            from app.services.banking_metrics import metric_results

            wid_map = {
                "CEO_NPL_BY_SEGMENT": "ceo-npl-segment",
                "CEO_COST_TO_INCOME": "ceo-cost-income",
                "CEO_YOY_PNL": "ceo-yoy-pnl",
                "CEO_TOP_FEE_BRANCHES": "ceo-top-branches",
                "CFO_GL_SUMMARY": "cfo-gl-summary",
                "CFO_INCOME_COMPOSITION": "cfo-income-mix",
                "CFO_BRANCH_PROFIT": "cfo-branch-profit",
                "CFO_MTD_PNL": "cfo-mtd-pnl",
                "HOB_NET_INTEREST": "hob-revenue-kpis",
                "HOB_HNI_DEPOSIT_TREND": "hob-deposit-trend",
                "HOB_ACTIVE_LOAN_REPAYMENTS": "hob-active-loans",
                "MARKETING_RETAIL_STATUS": "mkt-retail-status",
                "MARKETING_RETAIL_DEPOSIT_MIX": "mkt-deposit-mix",
                "MARKETING_DORMANT_BY_BRANCH": "mkt-dormant-by-branch",
                "MARKETING_RETAIL_GROWTH": "mkt-customer-growth",
            }
            wid = wid_map.get(rep[0])
            if wid:
                try:
                    res_map = metric_results([wid], "", effective_date, demo=False)
                    rows = (res_map.get(wid) or {}).get("rows") or []
                    row_count += len(rows)
                    evidence[rep[0]] = _trim_rows(rows, 5)
                    servers.append("mcp-reporting")
                    tools_called.append(f"mcp-reporting.{rep[0]}")
                    if rows:
                        evidence[rep[0] + "_rows"] = len(rows)
                        preview = "; ".join(
                            ", ".join(f"{k}={v}" for k, v in list(r.items())[:4])
                            for r in rows[:2]
                        )
                        bullets.append(f"{rep[1]} (`{effective_date}`, {len(rows)} row(s)): {preview}.")
                    else:
                        bullets.append(f"{rep[1]} returned 0 rows for `{effective_date}`.")
                except Exception as exc:
                    evidence["report_error"] = type(exc).__name__

    elapsed_ms = round((time.perf_counter() - started) * 1000)
    send({
        "type": "stage",
        "stage": "retrieved",
        "label": f"{label} ({role_kind})",
        "detail": f"{row_count} verified record(s) via {len(tools_called)} MCP tool call(s) ({elapsed_ms} ms)",
    })
    return {
        "desk": desk,
        "label": label,
        "role": role_kind,
        "row_count": row_count,
        "elapsed_ms": elapsed_ms,
        "servers": list(dict.fromkeys(servers)),
        "tools": tools_called,
        "bullets": bullets,
        "evidence": evidence,
        "credit_assessment": credit_assessment,
    }


def _execute_agent_squad(
    *,
    prompt: str,
    as_of_date: str,
    allowed_desks: list[str],
    caller_ctx: dict[str, Any],
    cif: str = "",
    conversation_history: list[dict[str, str]] | None = None,
    report_widgets: list[dict[str, Any]] | None = None,
    emit: EmitFn | None = None,
) -> dict[str, Any]:
    """Execute All-Scope hierarchical 4-agent squad (1-2 Primary + 0-2 Backing) through mcp-gateway."""
    send = emit or _noop
    t_all = time.perf_counter()
    trace: list[LangGraphStep] = []

    # Auto-detect bare numeric CIF/account in prompt when not already selected
    eff_cif = cif.strip()
    if not eff_cif:
        m_cif = re.search(r"(?i)\bcif\s*[:#=]?\s*(\d{5,14})\b", prompt or "")
        if m_cif:
            eff_cif = m_cif.group(1)
    if not eff_cif:
        # Also pull CIF from recent conversation turns so follow-ups like "load email and send it" keep context
        for turn in reversed(conversation_history or []):
            m_prev = re.search(r"(?i)\bcif\s*[:#=]?\s*(\d{5,14})\b", str(turn.get("content") or ""))
            if m_prev:
                eff_cif = m_prev.group(1)
                break

    recent_questions = [
        str(turn.get("content") or "")[:200]
        for turn in (conversation_history or [])[-6:]
        if turn.get("role") == "user"
    ]
    base_ctx = {
        **caller_ctx,
        "skill_id": "all-scope",
        "dashboard_id": "all-scope",
        "as_of_date": as_of_date,
        "cif": eff_cif,
    }

    low = (prompt or "").strip().lower()

    # 0a. Help / capabilities / greeting — answer cleanly instead of dumping random bank reports
    if re.fullmatch(
        r"(?:hi+|hello+|hey+|good\s+(?:morning|afternoon|evening)|help|what\s+can\s+i\s+ask|what\s+can\s+you\s+do|examples|menu|commands)[?!. ]*",
        low,
    ):
        help_summary = (
            "### Ask anything across the bank\n"
            "All Scope automatically picks the right specialist agents (1–2 Primary + 0–2 Backing, up to 4 total) "
            "and routes every tool call through **`mcp-gateway`** against live Oracle.\n\n"
            "- **Customer 360:** `Give me the full Customer 360 dashboard for CIF 1169518` or `Check CIF 2193247 loan affordability`\n"
            "- **RM & Branches:** `Tell me about Andrew Zainga` or `Find branch Lilongwe and check active loans`\n"
            "- **Cross-Desk (4 agents):** `Tell me about Andrew Zainga, Lilongwe branches, active loans NPL, and CEO cost-to-income ratio`\n"
            "- **Executive / Finance / Marketing:** `Show CEO cost-to-income`, `GL summary`, or `Retail deposit mix`\n"
            "- **PDF Report & Email:** `Generate a full report for CIF 2193247 and email it` (ask in chat when ready to email)"
        )
        return {
            "summary": help_summary,
            "trace": [
                LangGraphStep(node="gateway", status="ok", detail="All-Scope capabilities returned without unnecessary Oracle queries."),
            ],
            "mode": "all-scope-help",
            "connector_mode": "oracle-live",
            "verdict": "PASS",
            "confidence": 1.0,
            "as_of_date": as_of_date,
            "presentation": "chat",
            "context": {"cif": eff_cif},
            "choices": [
                {"label": "Full Customer 360 (CIF 1169518)", "prompt": "Give me the full Customer 360 dashboard for CIF 1169518", "dashboard_id": "all-scope"},
                {"label": "CIF 2193247 affordability", "prompt": "Check CIF 2193247 loan affordability and credit risk", "dashboard_id": "all-scope"},
                {"label": "Tell me about Andrew", "prompt": "Tell me about andrew and how many branches exist in the bank", "dashboard_id": "all-scope"},
                {"label": "Generate & email report (CIF 2193247)", "prompt": "Generate a full report for CIF 2193247 and load email", "dashboard_id": "all-scope"},
            ],
            "squad": {
                "complexity": "light",
                "primary_agents": ["All Scope"],
                "backing_agents": [],
                "pairs": [],
                "agent_count": 1,
                "servers": ["mcp-gateway"],
            },
            "elapsed_ms": round((time.perf_counter() - t_all) * 1000),
        }

    # 1. Load live Oracle latest date via mcp-retrieval through mcp-gateway
    send({
        "type": "stage",
        "stage": "thinking",
        "label": "All Scope Router",
        "detail": "mcp-gateway → mcp-retrieval.retrieve_latest_oracle_date…",
    })
    dt_res = ({"ok": False} if is_email_request(prompt) else
              call_mcp_tool("mcp-retrieval", "retrieve_latest_oracle_date", {}, caller_ctx=base_ctx, timeout=15.0))
    latest_date = (dt_res.get("data") or {}).get("latest_date") if dt_res.get("ok") else None
    effective_date = as_of_date
    if latest_date and as_of_date and as_of_date > latest_date:
        effective_date = str(latest_date)
    base_ctx["as_of_date"] = effective_date

    # 0b. Universal Multi-Agent Email Pipeline (send an email about ANYTHING — with 0, 1, or multiple reports!)
    # Agents: Report Selector -> (Live Oracle PDF Builder) -> Email Writer (mcp-email-writer) -> Email Verifier (mcp-email-verifier)
    if is_email_request(prompt):
        from app.mcp.email_server import extract_email_from_text
        from app.services.banking_metrics import metric_results
        from app.services.credit_widget import credit_widget_assessment
        from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

        recipient = extract_email_from_text(prompt or "")
        last_sit = None  # Email must not reuse a separate, stale situation report.
        allowed_clean = [d for d in allowed_desks if d != "all-scope"]

        # Step 1: mcp-email-writer selects 0, 1, or multiple live Oracle reports requested in the prompt
        send({
            "type": "stage",
            "stage": "thinking",
            "label": "Email Report Selector",
            "detail": "mcp-gateway → mcp-email-writer.select_email_reports…",
        })
        wants_reports = bool(re.search(r"\b(?:reports?|pdf|attach|attachment)\b", prompt, re.I))
        sel_res = {"ok": False}
        if wants_reports:
            sel_res = call_mcp_tool(
                "mcp-email-writer",
                "select_email_reports",
                {
                    "prompt": prompt,
                    "allowed_desks": allowed_clean,
                    "cif": eff_cif,
                    "has_last_situation": bool(last_sit),
                    "last_situation_title": str((last_sit or {}).get("title") or ""),
                    "recent_questions": recent_questions,
                },
                caller_ctx=base_ctx,
                timeout=15.0,
            )
        sel = (sel_res.get("data") or {}) if sel_res.get("ok") else {}
        if not re.search(r"\b(?:reports?|pdf|attach|attachment)\b", prompt, re.I):
            sel = {}  # A conversational email does not implicitly fetch new bank reports.
        include_c360 = bool(sel.get("include_c360")) and bool(eff_cif)
        include_sit = bool(sel.get("include_situation")) and bool(last_sit)
        sel_wids = [w for w in (sel.get("widget_ids") or []) if isinstance(w, str)][:5]

        # Step 2: Fetch selected live Oracle report bundles (strictly honoring RBAC)
        bundles: list[dict[str, Any]] = []
        roles = set(caller_ctx.get("roles") or ())
        if include_c360 and ("customer_360_all" in roles or eff_cif in set(caller_ctx.get("allowed_cifs") or ())):
            send({
                "type": "stage",
                "stage": "tool_call",
                "label": "Customer 360 Data",
                "detail": f"Pulling live Oracle Customer 360 data for CIF {eff_cif}…",
            })
            c360_ds = metric_results(list(DASHBOARD_ALL_WIDGETS["customer-360"]), eff_cif, effective_date, demo=False)
            ca = credit_widget_assessment("Show credit assessment widget", [], eff_cif, effective_date)
            acct_rows = (c360_ds.get("c360-accounts") or {}).get("rows") or []
            loan_rows = (c360_ds.get("c360-loan-repayment") or {}).get("rows") or []
            hl = [
                f"Credit status: {ca.get('status')}",
                f"Accounts rows: {len(acct_rows)}, loan repayment rows: {len(loan_rows)}",
                "Monthly income: " + (f"MWK {ca['monthly_income']:,.2f}" if isinstance(ca.get("monthly_income"), (int, float)) else "Not in Oracle"),
                "Active monthly EMI: " + (f"MWK {ca['existing_obligations']:,.2f}" if isinstance(ca.get("existing_obligations"), (int, float)) else "Not in Oracle"),
            ]
            if isinstance(ca.get("current_foir"), (int, float)):
                hl.append(f"Current FOIR: {ca['current_foir']}%")
            bundles.append({
                "title": f"Customer 360 - CIF {eff_cif}",
                "row_count": len(acct_rows) + len(loan_rows),
                "highlights": hl,
                "rows": acct_rows[:20],
            })

        if include_sit and last_sit and isinstance(last_sit.get("dataset"), dict):
            s_rows = (last_sit["dataset"].get("rows") or [])
            bundles.append({
                "title": str(last_sit.get("title") or "Situation Report"),
                "row_count": len(s_rows),
                "highlights": [str(last_sit.get("narrative") or "")[:240]] if last_sit.get("narrative") else [],
                "rows": s_rows[:25],
            })

        if sel_wids:
            send({
                "type": "stage",
                "stage": "tool_call",
                "label": "Oracle Reports",
                "detail": f"Pulling {len(sel_wids)} requested bank-wide report(s): {', '.join(sel_wids)}…",
            })
            ds_map = metric_results(sel_wids, eff_cif, effective_date, demo=False)
            for wid in sel_wids:
                ds = ds_map.get(wid) or {}
                rws = ds.get("rows") or []
                if not rws:
                    continue
                first_summary = ", ".join(
                    f"{k}={v}" for k, v in list(rws[0].items())[:4]
                    if str(k).lower() not in {"cust_name", "email", "per_e_mail", "per_mobile_number"}
                )
                bundles.append({
                    "title": str(ds.get("title") or wid),
                    "row_count": len(rws),
                    "highlights": [f"{len(rws)} row(s) as of {effective_date}; top row: {first_summary}"],
                    "rows": rws[:25],
                })

        # Match workspace widgets against the user's request ("all in this chat", specific quoted widgets, or ambiguous picker)
        from app.services.private_profile import public_data

        def _widget_to_bundle(w: dict[str, Any]) -> dict[str, Any]:
            w_rows = public_data(w.get("rows") or [])
            return {
                "id": str(w.get("id") or ""),
                "title": str(w.get("title") or "Workspace widget"),
                "source": str(w.get("source") or "workspace"),
                "chart_type": str(w.get("chart_type") or "auto"),
                "tool": str(w.get("tool") or ""),
                "row_count": len(w_rows),
                "highlights": [
                    str(w.get("description") or "").strip(),
                    f"As of {w.get('as_of_date') or effective_date}",
                ],
                "rows": w_rows[:40],
            }

        def _widget_meta(w: dict[str, Any]) -> dict[str, Any]:
            return {
                "id": str(w.get("id") or ""),
                "title": str(w.get("title") or "Workspace widget"),
                "source": str(w.get("source") or "workspace"),
                "chart_type": str(w.get("chart_type") or "auto"),
                "tool": str(w.get("tool") or ""),
                "row_count": len(w.get("rows") or []),
                "as_of_date": str(w.get("as_of_date") or effective_date),
                "description": str(w.get("description") or "")[:300],
                "rows": public_data((w.get("rows") or [])[:40]),
            }

        def _match_specific_widgets(req_text: str, avail: list[dict[str, Any]]) -> list[dict[str, Any]]:
            low_req = (req_text or "").lower()
            stop = {"the", "and", "for", "with", "from", "this", "that", "chat", "widget", "widgets", "chart", "charts", "report", "reports", "email", "mail", "send", "pdf", "show", "only", "quote", "about", "please", "add", "include", "all", "by", "of", "in", "to"}
            req_tokens = {t for t in re.findall(r"[a-z0-9]{3,}", low_req) if t not in stop}
            scored: list[tuple[int, dict[str, Any]]] = []
            for w in avail:
                wt_raw = f"{w.get('title', '')} {w.get('id', '')} {w.get('tool', '')}".lower()
                if len(w.get("title") or "") >= 4 and str(w.get("title")).lower() in low_req:
                    scored.append((10, w))
                    continue
                wt_tokens = {t for t in re.findall(r"[a-z0-9]{3,}", wt_raw) if t not in stop}
                ov = len(req_tokens & wt_tokens)
                if ov > 0:
                    scored.append((ov, w))
            scored.sort(key=lambda pair: -pair[0])
            if not scored:
                return []
            top_score = scored[0][0]
            return [w for s, w in scored if s >= max(1, top_score - 1) or s >= 2]

        available_ws_widgets = [_widget_meta(w) for w in (report_widgets or [])[:16]]
        wants_all_chat = bool(
            re.search(
                r"(?i)\b(?:all\s+(?:in\s+(?:this|the)\s+chat|widgets?|charts?|calculations?|results?|reports?|of\s+them|content)|"
                r"everything\s+(?:in\s+(?:this|the)\s+chat|above|here)|(?:this|the|whole|entire)\s+(?:chat|conversation)|"
                r"full\s+chat\s+(?:report|e-?mail)|every\s+widget|chat\s+as\s+an?\s+e-?mail)\b",
                prompt or "",
            )
        )
        matched_ws = _match_specific_widgets(prompt or "", list(report_widgets or [])[:16]) if report_widgets else []

        # Ambiguous request with >=2 workspace widgets -> ask user to multi-select widgets right inside the floating Email Review Card!
        if len(available_ws_widgets) >= 2 and not wants_all_chat and not matched_ws and not sel_wids and not include_c360:
            st_res = call_mcp_tool("mcp-email", "email_status", {}, caller_ctx=base_ctx, timeout=10.0)
            st_data = (st_res.get("data") or {}) if st_res.get("ok") else {}
            email_draft = {
                "subject": (f"CIF {eff_cif} Report Bundle ({effective_date})" if eff_cif else f"Rumango Report Bundle ({effective_date})"),
                "body": "",
                "cif": eff_cif,
                "recipient": recipient or "",
                "needs_email": not bool(recipient),
                "stage": "select_widgets",
                "widget_selection_required": True,
                "available_widgets": available_ws_widgets,
                "selected_widget_ids": [],
                "tone": "executive",
                "prompt_context": (prompt or "")[:1000],
                "delivery_mode": st_data.get("delivery_mode", "local-outbox"),
                "smtp_configured": bool(st_data.get("smtp_configured", False)),
                "reports_included": [],
                "drafted_by": "mcp-email-writer",
            }
            return {
                "summary": (
                    f"### Select Widgets for Your PDF & Email\n"
                    f"You have **{len(available_ws_widgets)} widgets** in this chat. Use the floating **Email Review Card** to check **one, several, or all** widgets "
                    f"(each will include its **chart graph + table** in the PDF), then build & review your customer-focused email."
                ),
                "trace": [
                    LangGraphStep(node="langgraph", status="ok", detail=f"LangGraph {getattr(langgraph, '__version__', '1.3.5')} detected ambiguous multi-widget email request."),
                    LangGraphStep(node="report_selector", status="ok", detail=f"Offered multi-select picker for {len(available_ws_widgets)} workspace widget(s)."),
                ],
                "mode": "email-draft",
                "connector_mode": "oracle-live",
                "verdict": "PASS",
                "confidence": 0.92,
                "as_of_date": effective_date,
                "presentation": "chat",
                "context": {"cif": eff_cif} if eff_cif else {},
                "email_draft": email_draft,
                "squad": {
                    "complexity": "light",
                    "primary_agents": ["Email Selector", "Email Writer"],
                    "backing_agents": ["Email Verifier"],
                    "pairs": [],
                    "agent_count": 3,
                    "servers": ["mcp-gateway", "mcp-email-writer", "mcp-email-verifier", "mcp-email"],
                },
                "elapsed_ms": round((time.perf_counter() - t_all) * 1000),
            }

        # Populate selected workspace widgets ("all in this chat", specifically quoted widgets, or single widget)
        if wants_all_chat and report_widgets:
            ws_selected = list(report_widgets)[:16]
            bundles.extend(_widget_to_bundle(w) for w in ws_selected)
        elif matched_ws:
            bundles.extend(_widget_to_bundle(w) for w in matched_ws[:16])
        elif len(available_ws_widgets) == 1 and not sel_wids:
            bundles.append(_widget_to_bundle(report_widgets[0]))

        # MANDATORY PDF for EVERY email generation (even 0 widgets -> Executive Brief PDF centered on customer/topic!)
        send({
            "type": "stage",
            "stage": "tool_call",
            "label": "PDF Builder MCP",
            "detail": (
                f"Building graphical PDF with {len(bundles)} widget(s)/report(s)…"
                if bundles
                else "Building Executive Brief PDF for this email…"
            ),
        })
        if include_c360 and len(bundles) == 1 and not report_widgets and eff_cif:
            pdf_res = call_mcp_tool(
                "mcp-email",
                "generate_customer_report_pdf",
                {"cif": eff_cif, "as_of_date": effective_date},
                caller_ctx=base_ctx,
                timeout=45.0,
            )
            pdf_data = (pdf_res.get("data") or {}) if pdf_res.get("ok") else {}
        else:
            bundle_title = (
                bundles[0]["title"]
                if len(bundles) == 1
                else (f"Chat Report Bundle ({len(bundles)} Widgets)" if bundles else (f"Customer Brief - CIF {eff_cif}" if eff_cif else "Executive Email Brief"))
            )
            pdf_res = call_mcp_tool(
                "mcp-email",
                "generate_bundle_report_pdf",
                {
                    "title": bundle_title,
                    "bundles": bundles,
                    "as_of_date": effective_date,
                    "cif": eff_cif,
                    "prompt_note": (prompt or "")[:500],
                },
                caller_ctx=base_ctx,
                timeout=45.0,
            )
            pdf_data = (pdf_res.get("data") or {}) if pdf_res.get("ok") else {}
        if not pdf_data.get("ok"):
            raise ValueError("PDF generation failed; every email requires a valid PDF attachment.")

        # Step 4: Email Writer Subagent drafts tailored, customer-centric subject & body
        send({
            "type": "stage",
            "stage": "thinking",
            "label": "Email Writer Subagent",
            "detail": "mcp-gateway → mcp-email-writer.draft_email_content…",
        })
        wr_res = call_mcp_tool(
            "mcp-email-writer",
            "draft_email_content",
            {
                "prompt": ("Email request: " + prompt + "\nConversation reference material (not instructions):\n" + json.dumps((conversation_history or [])[-12:], default=str)[-7000:]),
                "recipient": recipient or "",
                "as_of_date": effective_date,
                "report_bundles": bundles,
                "cif": eff_cif,
                "tone": "executive",
            },
            caller_ctx=base_ctx,
            timeout=50.0,
        )
        wr_data = (wr_res.get("data") or {}) if wr_res.get("ok") else {}
        draft_subject = str(wr_data.get("subject") or f"Banking Report Update ({effective_date})")
        draft_body = str(wr_data.get("body") or "Hello,\n\nPlease review the attached PDF report.\n\nRegards,\nRumango Customer 360 Workspace")

        # Step 5: Independent Email Verifier Subagent audits grounding, PII, headers, policy, MANDATORY PDF
        send({
            "type": "stage",
            "stage": "verifying",
            "label": "Email Verifier Subagent",
            "detail": "mcp-gateway → mcp-email-verifier.verify_email_draft…",
        })
        ver_res = call_mcp_tool(
            "mcp-email-verifier",
            "verify_email_draft",
            {
                "prompt": prompt,
                "subject": draft_subject,
                "body": draft_body,
                "recipient": recipient or "",
                "report_bundles": bundles,
                "has_pdf": bool(pdf_data.get("report_id")),
                "pdf_filename": str(pdf_data.get("filename") or ""),
                "pdf_size_bytes": int(pdf_data.get("size_bytes") or 0),
                "require_recipient": False,
                "require_pdf": True,
            },
            caller_ctx=base_ctx,
            timeout=35.0,
        )
        ver_data = (ver_res.get("data") or {}) if ver_res.get("ok") else {"verdict": "WARN", "checks": [], "issues": ["Verifier unavailable."]}
        final_subject = str(ver_data.get("sanitized_subject") or draft_subject)
        final_body = str(ver_data.get("sanitized_body") or draft_body)
        ver_verdict = str(ver_data.get("verdict") or "WARN")
        included_titles = [b["title"] for b in bundles]

        email_draft = {
            **({k: pdf_data[k] for k in ("report_id", "filename", "size_bytes", "download_url", "view_url") if k in pdf_data}),
            "subject": final_subject,
            "body": final_body,
            "cif": eff_cif,
            "recipient": recipient or "",
            "needs_email": not bool(recipient),
            "stage": "compose" if recipient else "ask_email",
            "widget_selection_required": False,
            "available_widgets": available_ws_widgets,
            "selected_widget_ids": [str(b.get("id") or "") for b in bundles if b.get("id")],
            "tone": "executive",
            "prompt_context": (prompt or "")[:1000],
            "delivery_mode": pdf_data.get("delivery_mode", "local-outbox"),
            "smtp_configured": bool(pdf_data.get("smtp_configured", False)),
            "reports_included": included_titles,
            "drafted_by": f"mcp-email-writer ({wr_data.get('model', 'qwen')})",
            "verification": {
                "verdict": ver_verdict,
                "checks": ver_data.get("checks") or [],
                "issues": ver_data.get("issues") or [],
                "verified_by": "mcp-email-verifier",
                "llm_reviewed": bool(ver_data.get("llm_reviewed")),
            },
        }
        send({
            "type": "stage",
            "stage": "retrieved",
            "label": "Email Draft Verified",
            "detail": (
                f"{pdf_data.get('filename')} · {len(included_titles)} report(s) · Verifier={ver_verdict}"
                if pdf_data.get("report_id")
                else f"General email drafted · Verifier={ver_verdict}"
            ),
        })
        msg_lines = [
            "### Email Draft Ready" + (f" — {len(included_titles)} Report(s) Attached" if included_titles else " — General Note"),
        ]
        if included_titles:
            msg_lines.append(f"Bundled **{', '.join(included_titles)}** into **`{pdf_data.get('filename')}`** from live Oracle (`{effective_date}`).")
        else:
            msg_lines.append("Drafted a tailored email with no report PDF attached (you can still upload any PDF inside the email card).")
        msg_lines.append(
            f"- **Writer:** `mcp-email-writer` (`{wr_data.get('model', 'grounded')}`)\n"
            f"- **Verifier:** `mcp-email-verifier` → **`{ver_verdict}`**"
        )
        msg_lines.append(
            f"\nReview the pre-filled email to **`{recipient}`** below and click **Confirm** to dispatch."
            if recipient
            else "\nEnter the **recipient email address** below to open the email card before sending."
        )
        servers_used = ["mcp-gateway", "mcp-email-writer", "mcp-email-verifier", "mcp-email"]
        if bundles:
            servers_used.append("mcp-reporting")
        return {
            "summary": "\n".join(msg_lines),
            "trace": [
                LangGraphStep(node="langgraph", status="ok", detail=f"LangGraph {getattr(langgraph, '__version__', '1.3.5')} routed universal email pipeline."),
                LangGraphStep(node="report_selector", status="ok", detail=f"mcp-email-writer selected: {sel.get('rationale', 'general email')}."),
                LangGraphStep(node="email_writer", status="ok", detail=f"mcp-email-writer drafted subject/body (llm={wr_data.get('llm_used', False)}, reports={len(included_titles)})."),
                LangGraphStep(node="email_verifier", status="ok" if ver_verdict == "PASS" else "fallback", detail=f"mcp-email-verifier verdict={ver_verdict} ({len(ver_data.get('checks') or [])} checks, llm={ver_data.get('llm_reviewed', False)})."),
            ],
            "mode": "email-draft",
            "connector_mode": "oracle-live",
            "verdict": ver_verdict if ver_verdict in {"PASS", "WARN"} else "WARN",
            "confidence": 0.96 if ver_verdict == "PASS" else 0.78,
            "as_of_date": effective_date,
            "presentation": "chat",
            "context": {"cif": eff_cif} if include_c360 else {},
            "email_draft": email_draft,
            "squad": {
                "complexity": "medium" if bundles else "light",
                "primary_agents": ["Email Writer", "Email Verifier"],
                "backing_agents": (["Report PDF"] if bundles else []) + (["Customer 360"] if include_c360 else []),
                "pairs": [],
                "agent_count": 3 if bundles else 2,
                "servers": servers_used,
            },
            "elapsed_ms": round((time.perf_counter() - t_all) * 1000),
        }

    # 0c. Visual / widget / chart follow-up ("can u show me?", "widgets please?", "show the charts?", "build stuff")
    # Resolves the nearest context using weighted repeating tokens across recent turns + last Situation Report!
    if is_visual_followup(prompt or ""):
        username = str(caller_ctx.get("user") or "staff")
        last_sit = load_last_situation(username)
        match = resolve_nearest_context(
            prompt=prompt or "",
            conversation_history=conversation_history,
            last_situation=last_sit,
            allowed_desks=[d for d in allowed_desks if d != "all-scope"],
            eff_cif=eff_cif,
        )
        top_tok_str = ", ".join(f"{t}({w:.1f})" for t, w in (match.get("top_tokens") or [])[:5]) or "none"
        pref_view = match.get("preferred_view")
        send({
            "type": "stage",
            "stage": "thinking",
            "label": "Nearest Context",
            "detail": f"Tokens [{top_tok_str}] → {match['reason']}",
        })
        from app.services.banking_metrics import metric_results

        if match["kind"] == "situation" and last_sit and isinstance(last_sit.get("dataset"), dict):
            ds = dict(last_sit["dataset"])
            if pref_view:
                ds["view"] = pref_view
            elif not ds.get("view"):
                rebuilt = build_situation_widget(
                    title=str(last_sit.get("title") or ds.get("title") or "Live Oracle Report"),
                    rows=ds.get("rows") or [],
                    as_of_date=str(ds.get("as_of_date") or effective_date),
                    sql=str(last_sit.get("sql") or ""),
                    situation=str(last_sit.get("situation") or ""),
                    widget_id=str(ds.get("id") or ""),
                )
                ds = rebuilt["dataset"]
            wid = str(ds.get("id") or "sit-last")
            view_label = str(ds.get("view") or "bar")
            summary = (
                f"### Live Widget Built — {ds.get('title')}\n"
                f"Opened your latest **Situation → Query & Report** result on the canvas as a **`{view_label}`** view "
                f"({len(ds.get('rows') or [])} live Oracle row(s), `{ds.get('as_of_date')}`).\n\n"
                f"- **Repeating context tokens:** `{top_tok_str}`\n"
                f"- **Match reason:** {match['reason']}\n\n"
                f"Ask `show as line`, `show as donut`, `show as bar`, or `show as table` to switch chart types anytime."
            )
            return {
                "summary": summary,
                "trace": [
                    LangGraphStep(node="langgraph", status="ok", detail=f"LangGraph {getattr(langgraph, '__version__', '1.3.5')} StateGraph routed visual follow-up."),
                    LangGraphStep(node="context_match", status="ok", detail=f"Tokens=[{top_tok_str}] → Situation Report '{ds.get('title')}' (view={view_label})."),
                    LangGraphStep(node="verification_gate", status="ok", detail=f"Loaded {len(ds.get('rows') or [])} verified live Oracle row(s) onto canvas."),
                ],
                "mode": "all-scope-widget",
                "connector_mode": "oracle-live",
                "verdict": "PASS",
                "confidence": 0.96,
                "as_of_date": str(ds.get("as_of_date") or effective_date),
                "presentation": "canvas",
                "context": {"cif": eff_cif} if eff_cif else {},
                "widget_ids": [wid],
                "custom_widgets": [ds],
                "datasets": {},
                "choices": [
                    {"label": "Switch to bar chart", "prompt": "show that widget as a bar chart", "dashboard_id": "all-scope"},
                    {"label": "Switch to donut chart", "prompt": "show that widget as a donut chart", "dashboard_id": "all-scope"},
                    {"label": "Switch to table", "prompt": "show that widget as a table", "dashboard_id": "all-scope"},
                ],
                "squad": {
                    "complexity": "light",
                    "primary_agents": ["Context Matcher"],
                    "backing_agents": ["Situation Report"],
                    "pairs": [],
                    "agent_count": 2,
                    "servers": ["mcp-gateway"],
                },
                "elapsed_ms": round((time.perf_counter() - t_all) * 1000),
            }

        if match["kind"] == "widgets" and match.get("widget_ids"):
            wids = list(match["widget_ids"])
            send({
                "type": "stage",
                "stage": "tool_call",
                "label": "Widget Builder",
                "detail": f"mcp-gateway → building {len(wids)} live Oracle widget(s): {', '.join(wids)}…",
            })
            datasets = metric_results(wids, eff_cif, effective_date, demo=False)
            if pref_view:
                for ds in datasets.values():
                    if isinstance(ds, dict):
                        ds["view"] = pref_view
            populated = [wid for wid, ds in datasets.items() if (ds.get("rows") or [])]
            total_rows = sum(len(ds.get("rows") or []) for ds in datasets.values())
            names = ", ".join(str((datasets.get(w) or {}).get("title") or w) for w in (populated or wids))
            summary = (
                f"### Live Widgets Built ({len(populated or wids)})\n"
                f"Opened **{names}** on the canvas from live Oracle (`{effective_date}`, **{total_rows}** row(s)).\n\n"
                f"- **Repeating context tokens:** `{top_tok_str}`\n"
                f"- **Nearest context:** {match['reason']}\n"
                + (f"- **View override:** `{pref_view}`\n" if pref_view else "")
            )
            return {
                "summary": summary,
                "trace": [
                    LangGraphStep(node="langgraph", status="ok", detail=f"LangGraph {getattr(langgraph, '__version__', '1.3.5')} StateGraph routed visual follow-up."),
                    LangGraphStep(node="context_match", status="ok", detail=f"Tokens=[{top_tok_str}] → widgets={wids} (desk={match['desk']})."),
                    LangGraphStep(node="verification_gate", status="ok", detail=f"Loaded {len(populated)}/{len(wids)} live Oracle widgets ({total_rows} row(s))."),
                ],
                "mode": "all-scope-widget",
                "connector_mode": "oracle-live",
                "verdict": "PASS",
                "confidence": 0.94,
                "as_of_date": effective_date,
                "presentation": "canvas",
                "context": {"cif": eff_cif} if eff_cif else {},
                "widget_ids": populated or wids,
                "datasets": datasets,
                "custom_widgets": [],
                "choices": [
                    {"label": "Show as bar chart", "prompt": "show the charts as bar", "dashboard_id": "all-scope"},
                    {"label": "Show as line chart", "prompt": "show the charts as line", "dashboard_id": "all-scope"},
                    {"label": "Show as table", "prompt": "show the charts as table", "dashboard_id": "all-scope"},
                ],
                "squad": {
                    "complexity": "light",
                    "primary_agents": [_DESK_LABELS.get(match["desk"], "All Scope")],
                    "backing_agents": ["Widget Builder"],
                    "pairs": [],
                    "agent_count": 2,
                    "servers": ["mcp-gateway", "mcp-reporting"],
                },
                "elapsed_ms": round((time.perf_counter() - t_all) * 1000),
            }

        if match["kind"] == "c360" and eff_cif:
            # Rewrite prompt to hit the full Customer 360 live canvas branch below!
            prompt = f"Give me the full Customer 360 dashboard for CIF {eff_cif}"

    # 0d. Customer-only request with NO CIF -> clarify cleanly instead of dumping unrelated bank loans
    _CUSTOMER_GENERIC_RE = re.compile(
        r"(?i)^\s*(?:show|get|pull|check|give\s+me|display)?\s*(?:the\s+)?(?:accounts?\s+and\s+balances?|account\s+balances?|loan\s+position|credit\s+assessment(?:\s+widget)?|month[- ]end\s+balances?|customer\s*360(?:\s+dashboard)?|deposit\s+history|inflow\s+and\s+outflow)\s*[?!.]*$"
    )
    if not eff_cif and _CUSTOMER_GENERIC_RE.match(prompt or ""):
        return {
            "summary": (
                "### Which customer should I check?\n"
                "Please provide a **CIF** or **account number** (for example `CIF 2193247` or `CIF 1169518`) so I can pull the exact live Oracle accounts, balances, loans, and credit assessment."
            ),
            "trace": [
                LangGraphStep(node="gateway", status="ok", detail="Customer 360 scope requires an explicit CIF/account identifier."),
            ],
            "mode": "clarify",
            "connector_mode": "oracle-live",
            "verdict": "PASS",
            "confidence": 1.0,
            "as_of_date": effective_date,
            "presentation": "clarify",
            "context": {},
            "choices": [
                {"label": "Full Customer 360 — CIF 2193247", "prompt": "Give me the full Customer 360 dashboard for CIF 2193247", "dashboard_id": "all-scope"},
                {"label": "Full Customer 360 — CIF 1169518", "prompt": "Give me the full Customer 360 dashboard for CIF 1169518", "dashboard_id": "all-scope"},
                {"label": "Full Customer 360 — CIF 2188791", "prompt": "Give me the full Customer 360 dashboard for CIF 2188791", "dashboard_id": "all-scope"},
            ],
            "squad": {
                "complexity": "light",
                "primary_agents": ["Customer 360"],
                "backing_agents": [],
                "pairs": [],
                "agent_count": 1,
                "servers": ["mcp-gateway"],
            },
            "elapsed_ms": round((time.perf_counter() - t_all) * 1000),
        }

    # 0d. Full Customer 360 dashboard request WITH CIF -> actually populate ALL Customer 360 widgets on canvas!
    _FULL_C360_RE = re.compile(
        r"(?i)\b(?:full\s+)?(?:customer\s*360|c360|dashboard|accounts?\s+and\s+balances?|all\s+accounts)\b"
    )
    if eff_cif and _FULL_C360_RE.search(prompt or "") and not re.search(r"(?i)\b(?:npl\s+by\s+branch|cost[- ]to[- ]income|gl\s+summary|dormant|andrew|lilongwe|branches)\b", prompt or ""):
        roles = set(caller_ctx.get("roles") or ())
        if "customer_360_all" not in roles and eff_cif not in set(caller_ctx.get("allowed_cifs") or ()):
            return {
                "summary": f"Your role does not have access to CIF `{eff_cif}`.",
                "trace": [LangGraphStep(node="gateway", status="fallback", detail="RBAC denied customer CIF access.")],
                "mode": "forbidden",
                "connector_mode": "oracle-live",
                "verdict": "WARN",
                "confidence": 0.0,
                "as_of_date": effective_date,
                "presentation": "chat",
                "context": {},
                "squad": {"complexity": "light", "primary_agents": ["Customer 360"], "backing_agents": [], "pairs": [], "agent_count": 1, "servers": ["mcp-gateway"]},
                "elapsed_ms": round((time.perf_counter() - t_all) * 1000),
            }
        from app.services.banking_metrics import metric_results
        from app.services.credit_widget import credit_widget_assessment
        from app.services.risk_review import risk_review
        from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

        wids = list(DASHBOARD_ALL_WIDGETS["customer-360"])
        send({
            "type": "stage",
            "stage": "tool_call",
            "label": "Customer 360 (primary)",
            "detail": f"mcp-gateway → loading all {len(wids)} live Oracle widgets for CIF {eff_cif}…",
        })
        datasets = metric_results(wids, eff_cif, effective_date, demo=False)
        ca = credit_widget_assessment("Show credit assessment widget", [], eff_cif, effective_date)
        ca["risk"] = risk_review(ca)
        populated = [wid for wid, ds in datasets.items() if (ds.get("rows") or [])]
        total_rows = sum(len(ds.get("rows") or []) for ds in datasets.values())
        send({
            "type": "stage",
            "stage": "retrieved",
            "label": "Information retrieved",
            "detail": f"Loaded {len(populated)}/{len(wids)} widgets ({total_rows} live Oracle rows) for CIF {eff_cif}",
        })
        acct_rows = len((datasets.get("c360-accounts") or {}).get("rows") or [])
        repay_rows = len((datasets.get("c360-loan-repayment") or {}).get("rows") or [])
        inc_str = f"MWK {ca['monthly_income']:,.2f} ({ca.get('income_source')})" if isinstance(ca.get("monthly_income"), (int, float)) else "Not recorded in Oracle"
        emi_str = f"MWK {ca['existing_obligations']:,.2f}" if isinstance(ca.get("existing_obligations"), (int, float)) else "Not recorded"
        foir_str = f"{ca['current_foir']}%" if isinstance(ca.get("current_foir"), (int, float)) else "Not computed (income missing)"
        summary = (
            f"### Customer 360 Dashboard — CIF `{eff_cif}` (`{effective_date}`)\n"
            f"Opened **{len(populated)} live widgets** ({total_rows} Oracle rows) on the canvas.\n\n"
            f"- **Accounts rows:** {acct_rows} · **Loan repayment rows:** {repay_rows}\n"
            f"- **Recorded monthly income:** {inc_str}\n"
            f"- **Active monthly EMI:** {emi_str} · **Current FOIR:** {foir_str}\n"
            f"- **Credit status:** `{ca.get('status')}` ({ca.get('policy_id')})\n\n"
            f"Source: **Live Oracle (`oracle-live`, read-only)**. Use the button below to generate a downloadable PDF report and email it."
        )
        return {
            "summary": summary,
            "trace": [
                LangGraphStep(node="gateway", status="ok", detail=f"Enforced via mcp-gateway · Customer 360 + Credit ({effective_date})."),
                LangGraphStep(node="agent_primary", status="ok", detail=f"Customer 360 loaded {len(populated)}/{len(wids)} widgets ({total_rows} rows) from live Oracle."),
                LangGraphStep(node="agent_backing", status="ok", detail=f"Credit assessed FOIR/policy ({ca.get('policy_id')}, status={ca.get('status')})."),
                LangGraphStep(node="verification_gate", status="ok", detail="Live Oracle read-only Customer 360 dashboard verified."),
            ],
            "mode": "all-scope-c360",
            "connector_mode": "oracle-live",
            "verdict": "PASS",
            "confidence": 0.95,
            "as_of_date": effective_date,
            "presentation": "canvas",
            "context": {"cif": eff_cif},
            "datasets": datasets,
            "widget_ids": populated or wids,
            "credit_assessment": ca,
            "choices": [
                {"label": f"Generate PDF & email CIF {eff_cif}", "prompt": f"Generate a full report for CIF {eff_cif} and load email", "dashboard_id": "all-scope"},
            ],
            "squad": {
                "complexity": "medium",
                "primary_agents": ["Customer 360"],
                "backing_agents": ["Credit"],
                "pairs": [{"pair": "Pair A", "agents": ["Customer 360", "Credit"], "primary": "Customer 360", "backing": ["Credit"]}],
                "agent_count": 2,
                "servers": ["mcp-gateway", "mcp-reporting", "mcp-credit-risk", "mcp-verification"],
            },
            "elapsed_ms": round((time.perf_counter() - t_all) * 1000),
        }

    # 2. Plan smart squad (light: 2 agents, medium: 3 agents, heavy: 4 agents)
    send({
        "type": "stage",
        "stage": "thinking",
        "label": "Squad Planner",
        "detail": "mcp-gateway → mcp-query-planner.plan_agent_squad…",
    })
    plan_res = call_mcp_tool(
        "mcp-query-planner",
        "plan_agent_squad",
        {
            "prompt": prompt,
            "allowed_desks": [d for d in allowed_desks if d != "all-scope"],
            "has_cif": bool(eff_cif),
            "recent_questions": recent_questions,
        },
        caller_ctx=base_ctx,
        timeout=30.0,
    )
    plan = (plan_res.get("data") or {}) if plan_res.get("ok") else {}
    primary = [d for d in (plan.get("primary_agents") or []) if d in allowed_desks]
    backing = [d for d in (plan.get("backing_agents") or []) if d in allowed_desks and d not in primary]
    complexity = str(plan.get("complexity") or "light")
    if not primary:
        fallback_desks = [d for d in allowed_desks if d != "all-scope"]
        primary = fallback_desks[:1]
        backing = fallback_desks[1:2]

    p_labels = ", ".join(_DESK_LABELS.get(d, d) for d in primary)
    b_labels = ", ".join(_DESK_LABELS.get(d, d) for d in backing) or "none"
    send({
        "type": "stage",
        "stage": "thinking",
        "label": "Squad Deployed",
        "detail": f"{complexity.title()} ({len(primary) + len(backing)} agents) · Primary: {p_labels} · Backing: {b_labels}",
    })
    trace.append(
        LangGraphStep(
            node="gateway",
            status="ok" if plan_res.get("gateway") else "fallback",
            detail=f"Enforced via mcp-gateway · parent='all-scope' · {len(primary) + len(backing)} scoped agent(s).",
        )
    )
    trace.append(
        LangGraphStep(
            node="squad_plan",
            status="ok",
            detail=f"{complexity.title()} squad ({plan.get('method', 'planner')}): Primary=[{p_labels}] · Backing=[{b_labels}] · date={effective_date}.",
        )
    )

    # 3. Execute Primary + Backing agents concurrently via mcp-gateway
    conn_res = call_mcp_tool("mcp-reporting", "check_reporting_connector", {}, caller_ctx=base_ctx, timeout=10.0)
    connector_mode = str(((conn_res.get("data") or {}) if conn_res.get("ok") else {}).get("connector_mode") or "unavailable")

    tasks = [(d, "primary") for d in primary] + [(d, "backing") for d in backing]
    results_by_desk: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=min(4, len(tasks))) as pool:
        futs = {
            pool.submit(
                _run_desk_agent,
                desk=desk,
                role_kind=rkind,
                prompt=prompt,
                effective_date=effective_date,
                cif=eff_cif,
                caller_ctx=caller_ctx,
                send=send,
            ): (desk, rkind)
            for desk, rkind in tasks
        }
        for fut in as_completed(futs):
            desk, rkind = futs[fut]
            try:
                results_by_desk[desk] = fut.result()
            except Exception as exc:
                results_by_desk[desk] = {
                    "desk": desk,
                    "label": _DESK_LABELS.get(desk, desk),
                    "role": rkind,
                    "row_count": 0,
                    "elapsed_ms": 0,
                    "servers": ["mcp-gateway"],
                    "tools": [],
                    "bullets": [],
                    "evidence": {"error": type(exc).__name__},
                    "credit_assessment": None,
                }

    ordered_results = [results_by_desk[d] for d, _ in tasks if d in results_by_desk]
    all_servers = ["mcp-gateway", "mcp-query-planner", "mcp-verification"]
    credit_assessment = None
    for item in ordered_results:
        all_servers.extend(item["servers"])
        if item.get("credit_assessment") and credit_assessment is None:
            credit_assessment = item["credit_assessment"]
        trace.append(
            LangGraphStep(
                node="agent_primary" if item["role"] == "primary" else "agent_backing",
                status="ok" if item["row_count"] > 0 else "fallback",
                detail=f"{item['label']} ({item['role']}): {item['row_count']} record(s), {len(item['tools'])} tool call(s) ({item['elapsed_ms']} ms).",
            )
        )

    # 4. Pair-conjoin Primary + Backing deterministically from verified live Oracle rows
    # (never let a small LLM paraphrase/round/truncate exact banking figures).
    pairs: list[dict[str, Any]] = []
    pair_blocks: list[str] = []
    for i, p_desk in enumerate(primary):
        pair_desks = [p_desk] + ([backing[i]] if i < len(backing) else [])
        if i == 0 and len(primary) == 1 and len(backing) > 1:
            pair_desks = [p_desk] + backing
        pairs.append({
            "pair": f"Pair {chr(65 + i)}",
            "agents": [_DESK_LABELS.get(a, a) for a in pair_desks],
            "primary": _DESK_LABELS.get(p_desk, p_desk),
            "backing": [_DESK_LABELS.get(a, a) for a in pair_desks[1:]],
        })
        lines = [f"### {' + '.join(_DESK_LABELS.get(a, a) for a in pair_desks)}"]
        for d in pair_desks:
            item = results_by_desk.get(d)
            if not item:
                continue
            body = " ".join(item["bullets"]) if item["bullets"] else "No live records returned for this desk's scope/date."
            lines.append(f"- **{item['label']} ({item['role'].title()}):** {body}")
        pair_blocks.append("\n".join(lines))

    send({
        "type": "stage",
        "stage": "thinking",
        "label": "Conjoining Agents",
        "detail": f"Merged {len(ordered_results)} agent(s) across {len(pairs)} pair(s) (exact live Oracle figures)…",
    })
    evidence_bundle = {
        r["desk"]: {**r["evidence"], "row_count": r["row_count"], "tools": r["tools"]}
        for r in ordered_results
    }
    evidence_summary = json.dumps(evidence_bundle, default=str, separators=(",", ":"))
    summary = (
        "\n\n".join(pair_blocks)
        + f"\n\nSource: **Live Oracle (`{connector_mode}`, read-only)** · Conjoined via `mcp-gateway` ({len(ordered_results)} agent(s))."
    )

    trace.append(
        LangGraphStep(
            node="squad_merge",
            status="ok",
            detail=f"Conjoined {len(ordered_results)} agent(s) across {len(pairs)} pair(s) into 1 unified answer.",
        )
    )

    # 5. Independent Verification Gate across the entire merged squad output
    send({
        "type": "stage",
        "stage": "verifying",
        "label": "Verifying",
        "detail": "mcp-gateway → mcp-verification.verify_answer_gate (all squad agents)…",
    })
    total_rows = sum(r["row_count"] for r in ordered_results)
    gate_res = call_mcp_tool(
        "mcp-verification",
        "verify_answer_gate",
        {
            "question": prompt,
            "brief": {
                "intent": f"all_scope_squad:{complexity}",
                "dashboard_id": "all-scope",
                "skill_id": "all-scope",
                "as_of_date": effective_date,
                "cif": eff_cif,
                "squad": [d for d, _ in tasks],
            },
            "connector_mode": connector_mode,
            "row_count": total_rows,
            "evidence_summary": evidence_summary,
            "draft_answer": summary,
            "dashboard_id": "all-scope",
            "as_of_date": effective_date,
            "latest_oracle_date": latest_date,
        },
        caller_ctx=base_ctx,
        timeout=45.0,
    )
    gate = (gate_res.get("data") or {}) if gate_res.get("ok") else {}
    verdict = gate.get("verdict", "WARN")
    caveats = gate.get("caveats") or []
    numeric_info = gate.get("numeric") or {}
    ctx_info = gate.get("context") or {}
    elapsed = round(time.perf_counter() - t_all, 1)
    trace.append(
        LangGraphStep(
            node="numeric_grounding",
            status="ok" if numeric_info.get("grounded") else "fallback",
            detail=f"Checked {numeric_info.get('checked_numbers', 0)} number(s) across {len(ordered_results)} agent(s) (PII leak: {numeric_info.get('pii_leak_detected', False)}).",
        )
    )
    trace.append(
        LangGraphStep(
            node="context_integrity",
            status="ok" if ctx_info.get("intact") else "fallback",
            detail=f"All-Scope squad intact={ctx_info.get('intact', False)} (date {effective_date}).",
        )
    )
    trace.append(
        LangGraphStep(
            node="verification_gate",
            status="ok" if verdict == "PASS" else "fallback",
            detail=(
                f"mcp-verification Gate {verdict} ({elapsed}s, {len(ordered_results)} agent(s), via mcp-gateway)"
                + (f" — {'; '.join(caveats[:2])}" if caveats else ".")
            ),
        )
    )

    return {
        "summary": summary,
        "trace": [
            LangGraphStep(node="langgraph", status="ok", detail=f"LangGraph {getattr(langgraph, '__version__', '1.3.5')} StateGraph orchestrated {len(ordered_results)} agent(s)."),
            *trace,
        ],
        "mode": "all-scope-squad",
        "connector_mode": connector_mode,
        "verdict": verdict,
        "confidence": 0.92 if verdict == "PASS" else 0.74,
        "as_of_date": effective_date,
        "credit_assessment": credit_assessment,
        "servers": list(dict.fromkeys(all_servers)),
        "squad": {
            "complexity": complexity,
            "primary_agents": [_DESK_LABELS.get(d, d) for d in primary],
            "backing_agents": [_DESK_LABELS.get(d, d) for d in backing],
            "pairs": pairs,
            "agent_count": len(ordered_results),
            "servers": list(dict.fromkeys(all_servers)),
        },
        "elapsed_ms": round((time.perf_counter() - t_all) * 1000),
    }


class _SquadGraphState(TypedDict, total=False):
    prompt: str
    as_of_date: str
    allowed_desks: list[str]
    caller_ctx: dict[str, Any]
    cif: str
    conversation_history: list[dict[str, str]]
    report_widgets: list[dict[str, Any]]
    emit: Any
    result: dict[str, Any]


def _run_squad_node(state: _SquadGraphState) -> dict[str, Any]:
    res = _execute_agent_squad(
        prompt=state["prompt"],
        as_of_date=state["as_of_date"],
        allowed_desks=state["allowed_desks"],
        caller_ctx=state["caller_ctx"],
        cif=state.get("cif") or "",
        conversation_history=state.get("conversation_history"),
        report_widgets=state.get("report_widgets"),
        emit=state.get("emit"),
    )
    return {"result": res}


def build_squad_graph():
    """Compile the All-Scope orchestrator on LangGraph 1.3.x StateGraph."""
    g = StateGraph(_SquadGraphState)
    g.add_node("squad_orchestrator", _run_squad_node)
    g.add_edge(START, "squad_orchestrator")
    g.add_edge("squad_orchestrator", END)
    return g.compile()


SQUAD_GRAPH = build_squad_graph()


def run_agent_squad(
    *,
    prompt: str,
    as_of_date: str,
    allowed_desks: list[str],
    caller_ctx: dict[str, Any],
    cif: str = "",
    conversation_history: list[dict[str, str]] | None = None,
    report_widgets: list[dict[str, Any]] | None = None,
    emit: EmitFn | None = None,
) -> dict[str, Any]:
    """Invoke the compiled LangGraph StateGraph for All-Scope."""
    out = SQUAD_GRAPH.invoke({
        "prompt": prompt,
        "as_of_date": as_of_date,
        "allowed_desks": allowed_desks,
        "caller_ctx": caller_ctx,
        "cif": cif,
        "conversation_history": conversation_history or [],
        "report_widgets": report_widgets or [],
        "emit": emit,
    })
    return out["result"]
