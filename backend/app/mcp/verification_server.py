"""Dedicated Independent Verification Gate MCP server (AST SQL, grounding, PII, context integrity)."""

from __future__ import annotations

import json
import re
from typing import Any

from app.config import settings
from app.mcp.registry import SKILL_REGISTRY
from app.services.model_service import generate_with_qwen

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3}\)?[\s-]?)\d{3}[\s-]\d{4}\b")
_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?![A-Za-z0-9_])")
_IGNORED_SMALL_INTS = {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "12", "20", "24", "30", "40", "50", "60", "100"}


def _extract_json(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None


def _normalize_num(token: str) -> str:
    clean = token.replace(",", "")
    if "." in clean:
        clean = clean.rstrip("0").rstrip(".")
    return clean or "0"


def verify_sql_safety(sql: str, schema_tables: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """Independently validate candidate SQL via sqlglot AST + live schema columns before execution."""
    from app.mcp.oracle_search import validate_safe_readonly_sql

    cleaned = (sql or "").strip().rstrip(";")
    valid, reason, _wrapped = validate_safe_readonly_sql(cleaned)
    if not valid:
        return {"ok": False, "safe": False, "reason": reason, "sql": ""}

    if schema_tables:
        try:
            from sqlglot import exp, parse

            tree = parse(cleaned, read="oracle")[0]
            known_cols = {
                str(col).split()[0].strip().upper()
                for cols in schema_tables.values()
                for col in (cols or [])
                if str(col).strip()
            } | {"ROWNUM", "SYSDATE"}
            aliases = {
                str(a.alias).upper()
                for a in tree.find_all(exp.Alias)
                if a.alias
            }
            missing = sorted({
                str(c.name).upper()
                for c in tree.find_all(exp.Column)
                if c.name and str(c.name).upper() not in known_cols and str(c.name).upper() not in aliases
            })
            if missing:
                return {
                    "ok": False,
                    "safe": False,
                    "reason": f"Column(s) not in live Oracle schema: {', '.join(missing[:5])}.",
                    "sql": "",
                }
        except Exception:
            pass
    return {"ok": True, "safe": True, "reason": None, "sql": cleaned}


def verify_numeric_grounding(draft_answer: str, evidence_summary: str) -> dict[str, Any]:
    """Deterministically verify that significant numbers in draft_answer exist in evidence_summary."""
    answer = draft_answer or ""
    evidence = evidence_summary or ""
    evidence_nums = {_normalize_num(m.group(0)) for m in _NUM_RE.finditer(evidence)}
    # Allow years / dates parts present in ISO dates
    evidence_tokens = set(re.findall(r"\b\d+\b", evidence))
    evidence_nums |= evidence_tokens

    answer_no_dates = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", answer)
    ungrounded: list[str] = []
    checked = 0
    for m in _NUM_RE.finditer(answer_no_dates):
        raw = m.group(0)
        norm = _normalize_num(raw)
        if norm in _IGNORED_SMALL_INTS:
            continue
        if len(norm) == 4 and norm.startswith(("19", "20")):
            continue
        checked += 1
        if norm not in evidence_nums:
            # Also accept rounded integer match if float exists in evidence
            int_part = norm.split(".")[0]
            if int_part not in evidence_nums:
                ungrounded.append(raw)

    pii_hits = {
        "email": bool(_EMAIL_RE.search(answer)),
        "phone": bool(_PHONE_RE.search(answer)),
    }
    has_pii = any(pii_hits.values())
    ok = (not ungrounded) and (not has_pii)
    return {
        "ok": True,
        "grounded": ok,
        "checked_numbers": checked,
        "ungrounded_numbers": ungrounded[:10],
        "pii_leak_detected": has_pii,
        "pii_hits": pii_hits,
    }


def verify_context_integrity(
    *,
    dashboard_id: str,
    skill_id: str,
    as_of_date: str,
    latest_oracle_date: str | None = None,
    connector_mode: str = "unknown",
    row_count: int = 0,
    caller_roles: list[str] | None = None,
    has_cif: bool = False,
) -> dict[str, Any]:
    """Verify agent skill binding, live Oracle date alignment, and scope integrity (prevents context loss)."""
    issues: list[str] = []
    skill = SKILL_REGISTRY.get(skill_id or dashboard_id)
    if skill is None:
        issues.append(f"Unknown skill '{skill_id or dashboard_id}'.")
    if dashboard_id == "all-scope" and skill_id == "all-scope":
        skill = SKILL_REGISTRY.get("all-scope")
    elif dashboard_id and skill_id and dashboard_id != skill_id:
        issues.append(f"Context mismatch: dashboard '{dashboard_id}' vs skill '{skill_id}'.")
    if connector_mode != "oracle-live":
        issues.append(f"Connector is '{connector_mode}', not live Oracle ('oracle-live').")
    if latest_oracle_date and as_of_date and as_of_date > latest_oracle_date:
        issues.append(
            f"Requested date {as_of_date} is after latest full Oracle date {latest_oracle_date}."
        )
    if dashboard_id == "customer-360" and row_count > 0 and not has_cif:
        issues.append("Customer 360 returned rows without an active CIF scope.")
    if not (caller_roles or ()):
        issues.append("Missing RBAC roles on caller context envelope.")

    return {
        "ok": True,
        "intact": len(issues) == 0,
        "skill_bound": skill.id if skill else None,
        "issues": issues,
        "connector_mode": connector_mode,
        "as_of_date": as_of_date,
        "latest_oracle_date": latest_oracle_date,
    }


def verify_answer_gate(
    *,
    question: str,
    brief: dict[str, Any],
    connector_mode: str,
    row_count: int,
    evidence_summary: str,
    draft_answer: str,
    dashboard_id: str = "",
    as_of_date: str = "",
    latest_oracle_date: str | None = None,
    caller_roles: list[str] | None = None,
) -> dict[str, Any]:
    """Full independent Verification Gate combining live-source, numeric grounding, PII, context & LLM checks."""
    numeric = verify_numeric_grounding(draft_answer, evidence_summary)
    ctx_check = verify_context_integrity(
        dashboard_id=dashboard_id or str(brief.get("dashboard_id") or "customer-360"),
        skill_id=str(brief.get("skill_id") or dashboard_id or "customer-360"),
        as_of_date=as_of_date or str(brief.get("as_of_date") or ""),
        latest_oracle_date=latest_oracle_date,
        connector_mode=connector_mode,
        row_count=row_count,
        caller_roles=list(caller_roles or ()),
        has_cif=bool(brief.get("cif")),
    )
    checks = {
        "live_oracle_source": connector_mode == "oracle-live",
        "has_verified_rows": row_count > 0,
        "non_empty_answer": bool((draft_answer or "").strip()),
        "numeric_grounding": bool(numeric["grounded"]),
        "no_pii_leak": not bool(numeric["pii_leak_detected"]),
        "context_intact": bool(ctx_check["intact"]),
    }
    caveats: list[str] = []
    if not checks["live_oracle_source"]:
        caveats.append(f"Connector is {connector_mode} (not live Oracle).")
    if not checks["has_verified_rows"]:
        caveats.append("No matching records were returned from live Oracle.")
    if numeric["pii_leak_detected"]:
        caveats.append("Blocked potential PII pattern in draft answer.")
    if numeric["ungrounded_numbers"]:
        caveats.append(f"Ungrounded numeric tokens: {', '.join(numeric['ungrounded_numbers'][:5])}.")
    caveats.extend(ctx_check["issues"][:2])

    llm_verdict = None
    if settings.agent_llm_enabled and draft_answer:
        raw = generate_with_qwen(
            (
                "You are the independent Verification-Gate Agent for a live banking Oracle AI. "
                "Verify whether the draft answer directly answers the user's question and stays strictly "
                "grounded in the retrieved live Oracle evidence (no invented numbers, no PII leaks). "
                'Respond ONLY with JSON: {"passed": bool, "issue": str, "confidence": number}. No markdown.'
            ),
            json.dumps(
                {
                    "question": (question or "")[:300],
                    "intent": brief.get("intent"),
                    "skill_id": brief.get("skill_id"),
                    "connector": connector_mode,
                    "row_count": row_count,
                    "numeric_check": numeric,
                    "evidence_summary": evidence_summary[:1400],
                    "draft_answer": draft_answer[:1100],
                },
                separators=(",", ":"),
            ),
            model=settings.llm_answer_model,
            max_tokens=140,
            timeout=40.0,
            json_mode=True,
        )
        llm_verdict = _extract_json(raw)
        if llm_verdict is not None and not bool(llm_verdict.get("passed", True)):
            issue = str(llm_verdict.get("issue") or "").strip()[:180]
            if issue:
                caveats.append(issue)

    passed = (
        checks["live_oracle_source"]
        and checks["non_empty_answer"]
        and checks["no_pii_leak"]
        and (llm_verdict is None or bool(llm_verdict.get("passed", True)))
    )
    return {
        "ok": True,
        "verifier": "mcp-verification",
        "verdict": "PASS" if (passed and checks["has_verified_rows"] and checks["numeric_grounding"]) else "WARN",
        "checks": checks,
        "numeric": numeric,
        "context": ctx_check,
        "caveats": caveats,
        "llm_verdict": llm_verdict,
    }
