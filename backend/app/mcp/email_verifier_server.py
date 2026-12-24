"""Independent Email Verification Subagent MCP server (mcp-email-verifier:8111).

Audits every drafted email before display AND again before dispatch:
1. Header, recipient, and CC syntax / CRLF injection guard.
2. PII & secret redaction (passwords, OTP, PIN, CVV, passport, national ID, long account numbers).
3. Deterministic numeric grounding against attached live Oracle & calculator widget bundles.
4. Banking policy safety (flags misleading automated loan-approval / wire-transfer claims).
5. Mandatory PDF attachment integrity check.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.config import settings
from app.services.model_service import generate_with_qwen

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,24}$")
_SECRET_PATTERNS = [
    ("password_or_secret", re.compile(r"(?i)\b(?:password|passcode|otp|cvv|pin\s+code|secret\s+key|api[ _-]?key)\s*(?:is|:|=)\s*\S+")),
    ("raw_id_number", re.compile(r"(?i)\b(?:passport|national[ _-]?id)\s*(?:no\.?|number|is|:|=)\s*[A-Z0-9-]{4,32}")),
    ("long_account_number", re.compile(r"(?<!\d)\d{13,19}(?!\d)")),
]
_POLICY_RISK_RE = re.compile(
    r"(?i)\b(?:your\s+loan\s+(?:has\s+been|is)\s+approved|loan\s+approval\s+confirmed|"
    r"wire\s+transfer\s+(?:has\s+been\s+)?executed|funds\s+have\s+been\s+transferred|"
    r"guaranteed\s+loan\s+approval)\b"
)
_NUM_RE = re.compile(r"\b\d{1,3}(?:,\d{3})*(?:\.\d+)?\b|\b\d+(?:\.\d+)?\b")
_DATE_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b|\b20\d{2}\b")


def _extract_numbers(text: str) -> list[str]:
    stripped = _DATE_RE.sub(" ", text or "")
    stripped = re.sub(r"(?i)\bcustomer\s*360\b", " ", stripped)
    stripped = re.sub(r"(?i)\b(?:cif|branch|code|id|v\d)\s*[:#]?\s*[A-Za-z0-9.-]+", " ", stripped)
    found: list[str] = []
    for raw in _NUM_RE.findall(stripped):
        clean = raw.replace(",", "")
        try:
            val = float(clean)
        except ValueError:
            continue
        if val.is_integer() and 0 <= val <= 10:
            continue
        found.append(clean)
    return found


def verify_email_draft(
    *,
    prompt: str = "",
    subject: str = "",
    body: str = "",
    recipient: str = "",
    cc_emails: str = "",
    report_bundles: list[dict[str, Any]] | None = None,
    has_pdf: bool = False,
    pdf_filename: str = "",
    pdf_size_bytes: int = 0,
    require_recipient: bool = False,
    require_pdf: bool = False,
) -> dict[str, Any]:
    """Run independent safety, PII, policy, attachment, CC, and numeric grounding checks."""
    checks: list[dict[str, Any]] = []
    issues: list[str] = []
    verdict = "PASS"

    def elevate(level: str) -> None:
        nonlocal verdict
        order = {"PASS": 0, "WARN": 1, "BLOCK": 2}
        if order[level] > order[verdict]:
            verdict = level

    raw_subj = subject or ""
    raw_body = body or ""
    sanitized_subj = re.sub(r"[\r\n]+", " ", raw_subj).strip()
    sanitized_body = raw_body.replace("\r\n", "\n").replace("\r", "\n").strip()

    # 1. Header, recipient & CC safety
    hdr_issues: list[str] = []
    if "\r" in raw_subj or "\n" in raw_subj:
        hdr_issues.append("Stripped newline characters from subject (header injection protection).")
    if not sanitized_subj:
        hdr_issues.append("Subject is empty.")
        elevate("BLOCK")
    elif len(sanitized_subj) > 180:
        sanitized_subj = sanitized_subj[:180]
        hdr_issues.append("Subject trimmed to 180 characters.")
        elevate("WARN")
    if not sanitized_body:
        hdr_issues.append("Email body is empty.")
        elevate("BLOCK")
    elif len(sanitized_body) > 8000:
        sanitized_body = sanitized_body[:8000]
        hdr_issues.append("Body trimmed to 8,000 characters.")
        elevate("WARN")
    rec = (recipient or "").strip()
    if rec:
        if not (5 <= len(rec) <= 254 and _EMAIL_RE.fullmatch(rec)):
            hdr_issues.append(f"Recipient '{rec}' is not a valid email address.")
            elevate("BLOCK")
    elif require_recipient:
        hdr_issues.append("Recipient email address is required before sending.")
        elevate("BLOCK")
    clean_cc: list[str] = []
    for part in re.split(r"[,;\s]+", (cc_emails or "").strip()):
        if not part:
            continue
        if not (5 <= len(part) <= 254 and _EMAIL_RE.fullmatch(part)):
            hdr_issues.append(f"CC address '{part}' is not valid.")
            elevate("BLOCK")
        else:
            clean_cc.append(part)
    checks.append({
        "name": "Header & recipient safety",
        "status": "fail" if any("empty" in i or "valid" in i or "required" in i for i in hdr_issues) else ("warn" if hdr_issues else "pass"),
        "detail": "; ".join(hdr_issues) if hdr_issues else ("Headers clean, recipient" + (f" + {len(clean_cc)} CC" if clean_cc else "") + " verified."),
    })
    issues.extend(hdr_issues)

    # 2. PII & secret scan + automatic redaction
    pii_hits: list[str] = []
    for label, pat in _SECRET_PATTERNS:
        if pat.search(sanitized_subj):
            sanitized_subj = pat.sub("[redacted]", sanitized_subj)
            pii_hits.append(f"subject:{label}")
        if pat.search(sanitized_body):
            sanitized_body = pat.sub("[redacted]", sanitized_body)
            pii_hits.append(f"body:{label}")
    if pii_hits:
        elevate("WARN")
        msg = f"Redacted sensitive pattern(s): {', '.join(pii_hits)}."
        checks.append({"name": "PII & secret guard", "status": "warn", "detail": msg})
        issues.append(msg)
    else:
        checks.append({"name": "PII & secret guard", "status": "pass", "detail": "No credentials, raw IDs, or full account numbers detected."})

    # 3. Numeric grounding against attached widget/report bundles
    bundles = report_bundles or []
    if bundles:
        evidence_blob = json.dumps(bundles, default=str) + " " + (prompt or "")
        allowed_nums: set[float] = set()
        for num in _extract_numbers(evidence_blob):
            try:
                allowed_nums.add(float(num))
            except ValueError:
                pass
        body_nums = _extract_numbers(sanitized_body)
        ungrounded: list[str] = []
        for raw_n in body_nums[:35]:
            try:
                val = float(raw_n)
            except ValueError:
                continue
            if not any(abs(val - ref) <= max(0.02, abs(ref) * 0.002) for ref in allowed_nums):
                ungrounded.append(raw_n)
        if ungrounded:
            elevate("WARN")
            detail = f"Found {len(ungrounded)} number(s) not matched verbatim in attached reports: {', '.join(ungrounded[:5])}."
            checks.append({"name": "Numeric grounding", "status": "warn", "detail": detail})
            issues.append(detail)
        else:
            checks.append({"name": "Numeric grounding", "status": "pass", "detail": f"Verified {len(body_nums)} number(s) against {len(bundles)} attached report/widget bundle(s)."})
    else:
        checks.append({"name": "Numeric grounding", "status": "pass", "detail": "Brief email — no numeric widgets attached."})

    # 4. Banking policy safety check
    if _POLICY_RISK_RE.search(sanitized_body) or _POLICY_RISK_RE.search(sanitized_subj):
        elevate("WARN")
        detail = "Email mentions loan approval or fund transfer execution; staff review required."
        checks.append({"name": "Policy safety", "status": "warn", "detail": detail})
        issues.append(detail)
    else:
        checks.append({"name": "Policy safety", "status": "pass", "detail": "No unauthorized lending approval or payment-execution claims."})

    # 5. Mandatory PDF attachment integrity check
    if has_pdf:
        safe_name = bool(pdf_filename) and ".." not in pdf_filename and "/" not in pdf_filename and "\\" not in pdf_filename
        if safe_name and 0 < pdf_size_bytes <= 10 * 1024 * 1024:
            checks.append({"name": "PDF attachment", "status": "pass", "detail": f"PDF '{pdf_filename}' ({pdf_size_bytes:,} bytes) verified."})
        else:
            elevate("WARN")
            detail = "PDF attachment metadata failed validation; review before sending."
            checks.append({"name": "PDF attachment", "status": "warn", "detail": detail})
            issues.append(detail)
    elif require_pdf:
        elevate("BLOCK")
        detail = "Every email must include a generated or uploaded PDF attachment."
        checks.append({"name": "PDF attachment", "status": "fail", "detail": detail})
        issues.append(detail)
    else:
        checks.append({"name": "PDF attachment", "status": "warn", "detail": "Pending PDF selection/generation."})

    # 6. Optional quick LLM second-pass compliance critique
    llm_reviewed = False
    if settings.agent_llm_enabled and verdict != "BLOCK" and len(sanitized_body) >= 20:
        critique_raw = generate_with_qwen(
            "You are an independent bank compliance email reviewer. Check tone, clarity, and safety. "
            "Return ONLY JSON: {\"ok\": true|false, \"note\": \"one short sentence\"}. Flag false ONLY if clearly unsafe, misleading, or unprofessional.",
            json.dumps({"subject": sanitized_subj, "body": sanitized_body[:1500], "has_pdf": has_pdf}),
            model=settings.llm_answer_model,
            max_tokens=90,
            timeout=20.0,
            json_mode=True,
        )
        if critique_raw:
            try:
                crit = json.loads(critique_raw)
                llm_reviewed = True
                note = str(crit.get("note") or "").strip()[:180]
                if crit.get("ok") is False:
                    elevate("WARN")
                    checks.append({"name": "Compliance review (LLM)", "status": "warn", "detail": note or "Flagged for human review."})
                    if note:
                        issues.append(note)
                else:
                    checks.append({"name": "Compliance review (LLM)", "status": "pass", "detail": note or "Tone, clarity, and compliance look appropriate."})
            except Exception:
                pass

    return {
        "ok": True,
        "verdict": verdict,
        "checks": checks,
        "issues": issues,
        "sanitized_subject": sanitized_subj,
        "sanitized_body": sanitized_body,
        "clean_cc": clean_cc,
        "verified_by": "mcp-email-verifier",
        "llm_reviewed": llm_reviewed,
    }
