"""Email Writer Subagent MCP server (mcp-email-writer:8110).

Selects live Oracle reports requested in an email (no stale situation reports) and drafts
customer-centric, tone-aware email subject + body grounded strictly in attached widget/report bundles.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.config import settings
from app.services.model_service import generate_with_qwen

_REPORT_RULES: list[tuple[str, str, tuple[str, ...]]] = [
    ("crd-npl-branch", "credit", ("npl by branch", "branch npl", "npl ratio", "npl", "non-performing", "nonperforming")),
    ("crd-arrears-branch", "credit", ("arrears", "arrear", "overdue", "delinquen")),
    ("crd-loans-branch", "credit", ("loans financed", "active loans", "loan count", "disbursed", "loan portfolio")),
    ("ceo-cost-income", "ceo", ("cost-to-income", "cost to income", "cir", "efficiency ratio")),
    ("ceo-yoy-pnl", "ceo", ("yoy", "year-over-year", "year over year", "annual p&l", "ceo p&l")),
    ("ceo-npl-segment", "ceo", ("segment npl", "npl by segment")),
    ("ceo-top-branches", "ceo", ("top fee", "top 5 branch", "best fee")),
    ("ceo-bottom-branches", "ceo", ("bottom fee", "bottom 5 branch", "worst fee")),
    ("ceo-large-exposure", "ceo", ("large exposure", "concentration")),
    ("cfo-gl-summary", "cfo", ("gl summary", "general ledger", "gl kpi", "gl")),
    ("cfo-mtd-pnl", "cfo", ("mtd p&l", "mtd pnl", "monthly p&l")),
    ("cfo-income-mix", "cfo", ("income mix", "revenue mix", "fee composition", "income composition")),
    ("cfo-branch-profit", "cfo", ("branch profit", "branch profitability")),
    ("agb-branch-deposits", "agency-banking", ("branch deposit", "deposit ranking", "deposits by branch")),
    ("agb-top-inflow", "agency-banking", ("inflow", "top inflow")),
    ("mkt-deposit-mix", "marketing", ("deposit mix", "retail deposit mix")),
    ("mkt-dormant-by-branch", "marketing", ("dormant", "inactive account")),
    ("mkt-customer-growth", "marketing", ("customer growth", "new customer", "onboard")),
    ("hob-revenue-kpis", "head-of-business", ("net interest", "total revenue", "hob")),
    ("hob-deposit-trend", "head-of-business", ("hni deposit",)),
    ("rm-all-performance", "rm", ("rm performance", "relationship manager", "manager ranking")),
]

_TONE_GUIDANCE = {
    "executive": "crisp, board-ready executive tone with clear key bullets and action focus",
    "concise": "short, crisp, scannable tone (under 110 words) highlighting only essential numbers",
    "formal": "formal banking correspondence tone suitable for senior committee or external stakeholders",
    "friendly": "warm, collaborative, clear internal-team tone while keeping banking precision",
}


def _clean_subject(val: str) -> str:
    text = re.sub(r"[\r\n]+", " ", (val or "").strip())
    return re.sub(r"\s{2,}", " ", text)[:160]


def _clean_body(val: str) -> str:
    return (val or "").replace("\r\n", "\n").replace("\r", "\n").strip()[:7000]


def select_email_reports(
    *,
    prompt: str,
    allowed_desks: list[str],
    cif: str = "",
    has_last_situation: bool = False,
    last_situation_title: str = "",
    recent_questions: list[str] | None = None,
) -> dict[str, Any]:
    """Select which live Oracle reports should be bundled into the email."""
    low = (prompt or "").lower()
    allowed = set(allowed_desks or ())

    include_c360 = False
    if cif and "customer-360" in allowed:
        if re.search(r"(?i)\b(?:cif|customer|full\s+report|c360|account|afford|credit|loan|all)\b", low) or cif in (prompt or ""):
            include_c360 = True

    widget_ids: list[str] = []
    for wid, desk, keywords in _REPORT_RULES:
        if desk not in allowed:
            continue
        if any(re.search(rf"(?i)\b{re.escape(kw)}\b", low) for kw in keywords):
            if wid not in widget_ids:
                widget_ids.append(wid)

    if not widget_ids and not include_c360:
        if re.search(r"(?i)\b(?:executive|management|board)\s+(?:report|brief|pack|summary)\b", low):
            for wid, desk in (("ceo-npl-segment", "ceo"), ("ceo-cost-income", "ceo"), ("cfo-gl-summary", "cfo")):
                if desk in allowed and wid not in widget_ids:
                    widget_ids.append(wid)
        elif re.search(r"(?i)\b(?:that|this|the)\s+(?:report|chart|data|table)\b", low) and recent_questions:
            joined = " ".join(recent_questions[-2:]).lower()
            for wid, desk, keywords in _REPORT_RULES:
                if desk in allowed and any(kw in joined for kw in keywords):
                    if wid not in widget_ids:
                        widget_ids.append(wid)
            widget_ids = widget_ids[:3]

    widget_ids = widget_ids[:5]
    is_general_only = not (include_c360 or widget_ids)

    reasons: list[str] = []
    if include_c360:
        reasons.append(f"Customer 360 (CIF {cif})")
    if widget_ids:
        reasons.append(f"{len(widget_ids)} bank-wide report(s): {', '.join(widget_ids)}")
    if is_general_only:
        reasons.append("Executive brief PDF (no extra bank-wide reports matched)")

    return {
        "ok": True,
        "include_c360": include_c360,
        "include_situation": False,
        "widget_ids": widget_ids,
        "is_general_only": is_general_only,
        "rationale": "; ".join(reasons),
        "selected_by": "mcp-email-writer",
    }


def _compact_bundles(bundles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    compact: list[dict[str, Any]] = []
    for b in bundles[:16]:
        rows = b.get("rows") or []
        safe_rows = []
        for r in rows[:8]:
            if isinstance(r, dict):
                safe_rows.append({
                    k: v for k, v in r.items()
                    if str(k).lower() not in {"cust_name", "email", "per_e_mail", "per_mobile_number", "per_passport_no", "per_national_id"}
                })
        compact.append({
            "title": str(b.get("title") or "Report"),
            "source": str(b.get("source") or "live-oracle"),
            "row_count": int(b.get("row_count") or len(rows)),
            "highlights": list(b.get("highlights") or [])[:8],
            "sample_rows": safe_rows,
        })
    return compact


def _deterministic_draft(
    *,
    prompt: str,
    topic: str,
    cif: str,
    tone: str,
    as_of_date: str,
    compact_bundles: list[dict[str, Any]],
) -> tuple[str, str]:
    clean_topic = (topic or prompt or "Banking Update").strip()
    clean_topic = re.sub(r"(?i)\b(?:please|kindly|can you|could you|send|draft|write|load|open|prepare)\s+(?:an?\s+)?(?:e-?mail|mail)\b\s*(?:to\s+\S+@\S+\s*)?(?:about|regarding|on|for)?\s*", "", clean_topic).strip()
    clean_topic = re.sub(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,24}\b", "", clean_topic).strip(" .,-:")
    if not clean_topic:
        clean_topic = f"Customer Report (CIF {cif})" if cif else "Banking Report Update"

    cust_prefix = f"CIF {cif} — " if cif else ""
    if compact_bundles:
        names = ", ".join(b["title"] for b in compact_bundles[:3])
        if len(compact_bundles) > 3:
            names += f" (+{len(compact_bundles) - 3} more)"
        subject = _clean_subject(f"{cust_prefix}{names} ({as_of_date})")
        greeting = "Dear Colleague," if tone == "formal" else ("Hi Team," if tone == "friendly" else "Hello,")
        lines = [
            greeting,
            "",
            (
                f"Please find attached the customer-focused PDF report for CIF {cif} ({as_of_date}) including graphs and tables for: {names}."
                if cif
                else f"Please find attached the PDF report ({as_of_date}) including graphs and tables for: {names}."
            ),
            "",
            "Key figures:",
        ]
        for b in compact_bundles:
            if b["highlights"]:
                lines.append(f"- {b['title']}: " + "; ".join(str(h) for h in b["highlights"][:3]))
            else:
                lines.append(f"- {b['title']}: {b['row_count']} row(s) included with chart & table in the attached PDF.")
        lines.extend([
            "",
            "Disclaimer: Figures are read-only from live Oracle / calculator estimates and require authorized human review before any lending action.",
            "",
            "Regards,",
            "Rumango Customer 360 Workspace",
        ])
        return subject, "\n".join(lines)

    subject = _clean_subject(f"{cust_prefix}{clean_topic[:82].capitalize()} ({as_of_date})")
    lines = [
        "Dear Colleague," if tone == "formal" else "Hello,",
        "",
        (
            f"Please find attached the executive brief PDF for CIF {cif} regarding: {clean_topic}."
            if cif
            else f"Please find attached the executive brief PDF regarding: {clean_topic}."
        ),
        "",
        "Please let me know if you need additional live Oracle widgets, calculations, or follow-up details.",
        "",
        "Regards,",
        "Rumango Customer 360 Workspace",
    ]
    return subject, "\n".join(lines)


def draft_email_content(
    *,
    prompt: str,
    topic: str = "",
    recipient: str = "",
    as_of_date: str = "2025-12-31",
    report_bundles: list[dict[str, Any]] | None = None,
    cif: str = "",
    tone: str = "executive",
    caller_user: str = "staff",
) -> dict[str, Any]:
    """Draft a customer-centric, tone-aware, grounded email subject & body using local Qwen."""
    norm_tone = tone.lower().strip() if tone else "executive"
    if norm_tone not in _TONE_GUIDANCE:
        norm_tone = "executive"
    bundles = _compact_bundles(report_bundles or [])
    fallback_subj, fallback_body = _deterministic_draft(
        prompt=prompt,
        topic=topic,
        cif=cif,
        tone=norm_tone,
        as_of_date=as_of_date,
        compact_bundles=bundles,
    )

    used_llm = False
    subject = fallback_subj
    body = fallback_body

    if settings.agent_llm_enabled:
        sys_prompt = (
            "You are the Email Writer subagent inside Rumango Customer 360. "
            f"Write in a {_TONE_GUIDANCE[norm_tone]}.\n"
            "Rules:\n"
            "1. Return ONLY valid JSON: {\"subject\": \"...\", \"body\": \"...\"}.\n"
            "2. Always mention that the formatted PDF report (with charts/tables where widgets are included) is attached.\n"
            "3. If cif is provided, keep the ENTIRE email centered on that same customer (CIF) and do not mix in other customers.\n"
            "4. If report_bundles is non-empty, copy ONLY exact numbers from report_bundles (never invent, round, or estimate figures).\n"
            "5. If report_bundles is empty, write clearly about the user's topic with NO fabricated statistics.\n"
            "6. Never claim a loan is approved, a wire/payment was executed, or include passwords/IDs/phone numbers/full account numbers.\n"
            "7. Plain text only (no markdown hashes or asterisks). End with 'Regards,\\nRumango Customer 360 Workspace'."
        )
        user_payload = json.dumps({
            "request": (prompt or "")[:1400],
            "topic": (topic or "")[:200],
            "customer_cif": cif or "",
            "tone": norm_tone,
            "recipient_hint": recipient or "",
            "as_of_date": as_of_date,
            "has_attached_pdf": True,
            "report_bundles": bundles,
            "prepared_by": caller_user,
        }, default=str)
        raw = generate_with_qwen(
            sys_prompt,
            user_payload,
            model=settings.llm_model,
            max_tokens=560,
            timeout=45.0,
            json_mode=True,
        )
        if raw:
            try:
                parsed = json.loads(raw)
                cand_subj = _clean_subject(str(parsed.get("subject") or ""))
                cand_body = _clean_body(str(parsed.get("body") or ""))
                if cand_subj and len(cand_body) >= 20:
                    subject = cand_subj
                    body = cand_body
                    used_llm = True
            except Exception:
                pass

    return {
        "ok": True,
        "subject": subject,
        "body": body,
        "tone": norm_tone,
        "cif": cif or "",
        "drafted_by": "mcp-email-writer",
        "model": settings.llm_model if used_llm else "deterministic-grounded",
        "llm_used": used_llm,
        "bundle_count": len(bundles),
    }
