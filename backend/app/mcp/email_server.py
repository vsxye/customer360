"""Email & PDF Report MCP server: builds verified PDF reports, drafts emails, sends via SMTP or local outbox."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from app.config import settings
from app.mcp.pdf_report import build_report_pdf

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,24}$")
_UUID_RE = re.compile(r"^[0-9a-f]{32}$")
_OUTBOX_DIR = Path(os.environ.get("EMAIL_OUTBOX_DIR", "/app/data/email_outbox"))
_REPORTS_DIR = _OUTBOX_DIR / "reports"
_SENT_DIR = _OUTBOX_DIR / "sent"


def _ensure_dirs() -> None:
    _REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    _SENT_DIR.mkdir(parents=True, exist_ok=True)


def _smtp_configured() -> bool:
    return bool(
        os.environ.get("SMTP_HOST", "").strip()
        and os.environ.get("SMTP_FROM", "").strip()
    )


def email_service_status() -> dict[str, Any]:
    _ensure_dirs()
    mode = "smtp-live" if _smtp_configured() else "local-outbox"
    return {
        "ok": True,
        "delivery_mode": mode,
        "smtp_configured": _smtp_configured(),
        "outbox_reports": len(list(_REPORTS_DIR.glob("*.pdf"))),
        "outbox_sent": len(list(_SENT_DIR.glob("*.eml"))),
    }


def is_valid_email(value: str) -> bool:
    addr = (value or "").strip()
    return 5 <= len(addr) <= 254 and bool(_EMAIL_RE.fullmatch(addr))


def extract_email_from_text(text: str) -> str | None:
    m = re.search(r"\b([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,24})\b", text or "")
    return m.group(1) if m and is_valid_email(m.group(1)) else None


def save_report_pdf(pdf_bytes: bytes, *, filename: str, metadata: dict[str, Any]) -> dict[str, Any]:
    _ensure_dirs()
    report_id = uuid.uuid4().hex
    clean_name = re.sub(r"[^A-Za-z0-9._-]+", "_", filename or "customer_report.pdf")
    if not clean_name.lower().endswith(".pdf"):
        clean_name += ".pdf"
    pdf_path = _REPORTS_DIR / f"{report_id}.pdf"
    meta_path = _REPORTS_DIR / f"{report_id}.json"
    pdf_path.write_bytes(pdf_bytes)
    meta = {
        **metadata,
        "report_id": report_id,
        "filename": clean_name,
        "size_bytes": len(pdf_bytes),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    meta_path.write_text(json.dumps(meta, default=str), encoding="utf-8")
    return meta


def load_report_pdf(report_id: str) -> tuple[bytes, dict[str, Any]] | None:
    if not _UUID_RE.fullmatch(report_id or ""):
        return None
    pdf_path = _REPORTS_DIR / f"{report_id}.pdf"
    meta_path = _REPORTS_DIR / f"{report_id}.json"
    if not pdf_path.is_file() or not meta_path.is_file():
        return None
    return pdf_path.read_bytes(), json.loads(meta_path.read_text(encoding="utf-8"))


def generate_customer_report_pdf(
    *,
    cif: str,
    as_of_date: str,
    caller_user: str = "staff",
) -> dict[str, Any]:
    """Pull live Oracle Customer 360 + credit data and build a downloadable formatted PDF report."""
    from app.services.banking_metrics import metric_results
    from app.services.credit_widget import credit_widget_assessment
    from app.services.risk_review import risk_review
    from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

    wids = list(DASHBOARD_ALL_WIDGETS["customer-360"])
    datasets = metric_results(wids, cif, as_of_date, demo=False)
    ca = credit_widget_assessment("Show credit assessment widget", [], cif, as_of_date)
    ca["risk"] = risk_review(ca)

    sections: list[dict[str, Any]] = [
        {
            "heading": "Executive Summary",
            "kv": [
                ("Customer Identifier (CIF)", cif),
                ("Reporting Date", as_of_date),
                ("Data Source", "Live Oracle (oracle-live, read-only)"),
                ("Policy", f"{ca.get('policy_id')} v{ca.get('policy_version')} ({ca.get('policy_mode')})"),
                ("Credit Status", str(ca.get("status") or "UNKNOWN")),
                ("Recorded Monthly Income", f"MWK {ca['monthly_income']:,.2f}" if isinstance(ca.get("monthly_income"), (int, float)) else "Not in Oracle"),
                ("Active Monthly EMI", f"MWK {ca['existing_obligations']:,.2f}" if isinstance(ca.get("existing_obligations"), (int, float)) else "Not in Oracle"),
                ("Current FOIR", f"{ca['current_foir']}%" if isinstance(ca.get("current_foir"), (int, float)) else "Not in Oracle"),
                ("20% Income-Drop Stress FOIR", f"{ca['stress_foir_20_percent_income_drop']}%" if isinstance(ca.get("stress_foir_20_percent_income_drop"), (int, float)) else "Not in Oracle"),
                ("Max Additional EMI Headroom", f"MWK {ca['maximum_additional_emi']:,.2f}" if isinstance(ca.get("maximum_additional_emi"), (int, float)) else "Not in Oracle"),
                ("Residual Before Living Costs", f"MWK {ca['residual_income_before_living_costs']:,.2f}" if isinstance(ca.get("residual_income_before_living_costs"), (int, float)) else "Not in Oracle"),
            ],
            "lines": [
                "Prepared for authorized banking staff review only. No automated lending approval has been made.",
                f"Prepared by staff account: {caller_user}.",
            ],
        }
    ]

    if ca.get("risk", {}).get("checks"):
        sections.append(
            {
                "heading": "Repayment Risk Checks",
                "table": {
                    "headers": ["Check", "State", "Detail"],
                    "rows": [
                        [c["label"], c["state"].upper(), c["detail"]]
                        for c in ca["risk"]["checks"]
                    ],
                },
            }
        )

    for wid, ds in datasets.items():
        rows = ds.get("rows") or []
        if not rows:
            continue
        title = str(ds.get("title") or wid)
        cols = [
            c for c in rows[0].keys()
            if c.lower() not in {"cust_name", "per_e_mail", "per_mobile_number", "per_passport_no", "per_national_id"}
        ][:7]
        sections.append(
            {
                "heading": f"{title} ({len(rows)} rows)",
                "table": {
                    "headers": [c.replace("_", " ").title() for c in cols],
                    "rows": [[str(r.get(c) if r.get(c) is not None else "-") for c in cols] for r in rows[:25]],
                },
            }
        )

    pdf_bytes = build_report_pdf(
        title=f"Customer 360 Report - CIF {cif}",
        subtitle=f"Live Oracle Report | As of {as_of_date} | Confidential - Internal Review Only",
        sections=sections,
    )
    meta = save_report_pdf(
        pdf_bytes,
        filename=f"Customer360_CIF_{cif}_{as_of_date}.pdf",
        metadata={"kind": "customer-360", "cif": cif, "as_of_date": as_of_date, "widgets": len(datasets)},
    )

    acct_rows = (datasets.get("c360-accounts") or {}).get("rows") or []
    loan_rows = (datasets.get("c360-loan-repayment") or {}).get("rows") or []
    subject = f"Customer 360 Live Oracle Report - CIF {cif} ({as_of_date})"
    body_lines = [
        "Hello,",
        "",
        f"Please find attached the live Oracle Customer 360 report for CIF {cif} as of {as_of_date}.",
        "",
        "Key highlights:",
        f"- Accounts / report records retrieved: {len(acct_rows)} account row(s), {len(loan_rows)} repayment row(s)",
        f"- Credit status: {ca.get('status')}",
        "- Recorded monthly income: " + (f"MWK {ca['monthly_income']:,.2f}" if isinstance(ca.get("monthly_income"), (int, float)) else "Not in Oracle"),
        "- Active monthly loan EMI: " + (f"MWK {ca['existing_obligations']:,.2f}" if isinstance(ca.get("existing_obligations"), (int, float)) else "Not in Oracle"),
        "- Current FOIR: " + (f"{ca['current_foir']}%" if isinstance(ca.get("current_foir"), (int, float)) else "Not in Oracle"),
        "",
        "Disclaimer: Figures are read-only from live Oracle and require authorized human review before any lending decision. Customer sensitive identifiers are omitted from this email body.",
        "",
        "Regards,",
        "Rumango Customer 360 Workspace",
    ]
    return {
        "ok": True,
        **meta,
        "download_url": f"/api/reports/pdf/{meta['report_id']}?download=1",
        "view_url": f"/api/reports/pdf/{meta['report_id']}",
        "subject": subject,
        "body": "\n".join(body_lines),
        "delivery_mode": "smtp-live" if _smtp_configured() else "local-outbox",
        "smtp_configured": _smtp_configured(),
    }


def generate_custom_report_pdf(
    *,
    title: str,
    situation: str,
    sql: str,
    rows: list[dict[str, Any]],
    narrative: str,
    as_of_date: str,
    caller_user: str = "staff",
) -> dict[str, Any]:
    """Generate a formatted PDF from a Banking Tools situation-to-query readable report."""
    sections: list[dict[str, Any]] = [
        {
            "heading": "Situation & Scope",
            "kv": [
                ("Report Date", as_of_date),
                ("Source", "Live Oracle (oracle-live, read-only)"),
                ("Rows Returned", str(len(rows))),
                ("Prepared By", caller_user),
            ],
            "lines": [situation[:1200]],
        },
        {
            "heading": "Executive Findings",
            "lines": [line for line in (narrative or "").splitlines() if line.strip()][:35],
        },
    ]
    if sql:
        sections.append({"heading": "Verified Read-Only Oracle Query", "lines": [sql]})
    if rows:
        cols = list(rows[0].keys())[:7]
        sections.append(
            {
                "heading": f"Live Oracle Results ({len(rows)} rows)",
                "table": {
                    "headers": [c.replace("_", " ").title() for c in cols],
                    "rows": [[str(r.get(c) if r.get(c) is not None else "-") for c in cols] for r in rows[:35]],
                },
            }
        )

    pdf_bytes = build_report_pdf(
        title=title[:70] or "Banking Analysis Report",
        subtitle=f"Situation-to-Query Live Oracle Report | As of {as_of_date}",
        sections=sections,
    )
    meta = save_report_pdf(
        pdf_bytes,
        filename=f"Situation_Report_{as_of_date}.pdf",
        metadata={"kind": "situation-report", "as_of_date": as_of_date, "rows": len(rows)},
    )
    return {
        "ok": True,
        **meta,
        "download_url": f"/api/reports/pdf/{meta['report_id']}?download=1",
        "view_url": f"/api/reports/pdf/{meta['report_id']}",
        "subject": f"{title[:80]} ({as_of_date})",
        "body": f"Hello,\n\nPlease find attached the live Oracle analysis report: {title} ({as_of_date}).\n\nSummary:\n{narrative[:900]}\n\nSource: Live Oracle (read-only). Authorized human review required.\n\nRegards,\nRumango Customer 360 Workspace",
        "delivery_mode": "smtp-live" if _smtp_configured() else "local-outbox",
        "smtp_configured": _smtp_configured(),
    }


def _safe_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        s = val.strip().replace(",", "").replace("%", "")
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None
    return None


def _build_chart_from_rows(title: str, rows: list[dict[str, Any]], preferred_type: str = "auto") -> dict[str, Any] | None:
    """Build a pure-vector PDF chart descriptor directly from widget/report rows."""
    if not rows or not isinstance(rows[0], dict):
        return None
    skip_cols = {"cust_name", "email", "per_e_mail", "per_mobile_number", "per_passport_no", "per_national_id"}
    cols = [c for c in rows[0].keys() if str(c).lower() not in skip_cols]
    numeric_cols: list[str] = []
    label_cols: list[str] = []
    id_re = re.compile(r"(?:^|_)(?:id|cif|code|acc_no|ac_no|account_no|num|number|rn|row_num|year)(?:$|_)", re.I)
    date_re = re.compile(r"(?:date|month|period|day|quarter|week|dt)", re.I)
    for c in cols:
        vals = [r.get(c) for r in rows[:25] if r.get(c) is not None]
        if not vals:
            continue
        parsed = [_safe_float(v) for v in vals]
        if all(p is not None for p in parsed):
            numeric_cols.append(c)
        else:
            label_cols.append(c)
    measures = [c for c in numeric_cols if not id_re.search(str(c))] or numeric_cols[:2]
    if not measures:
        return None
    measures = measures[:3]
    label_key = label_cols[0] if label_cols else (cols[0] if cols else "")
    subset = rows[:14]
    labels = [str(r.get(label_key) if r.get(label_key) is not None else f"Row {i + 1}") for i, r in enumerate(subset)]
    series = [
        {
            "name": str(m).replace("_", " ").title(),
            "data": [float(_safe_float(r.get(m)) or 0.0) for r in subset],
        }
        for m in measures
    ]
    pref = (preferred_type or "auto").lower().strip()
    if pref in {"bar", "horizontal-bar", "line", "donut"}:
        ctype = pref
    elif pref in {"stacked-bar", "combo"}:
        ctype = "bar"
    elif len(subset) >= 3 and date_re.search(str(label_key)):
        ctype = "line"
    elif 2 <= len(subset) <= 5 and len(measures) == 1 and all(v >= 0 for v in series[0]["data"]):
        ctype = "donut"
    elif any(len(lb) > 13 for lb in labels) and len(subset) <= 8 and len(measures) == 1:
        ctype = "horizontal-bar"
    else:
        ctype = "bar"
    return {
        "title": f"{title[:38]} ({ctype})",
        "chart_type": ctype,
        "labels": labels,
        "series": series,
    }


def generate_bundle_report_pdf(
    *,
    title: str,
    subtitle: str = "",
    bundles: list[dict[str, Any]],
    as_of_date: str = "2025-12-31",
    cif: str = "",
    prompt_note: str = "",
    caller_user: str = "staff",
) -> dict[str, Any]:
    """Generate a single multi-section PDF with native vector charts for every email (even 0 widgets)."""
    cust_line = f"CIF {cif}" if cif else "Bank-wide / General"
    kv_overview = [
        ("Customer Focus", cust_line),
        ("Reporting Date", as_of_date),
        ("Widgets / Reports Included", str(len(bundles))),
        ("Prepared By", caller_user),
    ]
    overview_lines = [
        "Prepared for authorized banking staff review only. Sensitive customer identifiers are omitted from this PDF."
    ]
    if prompt_note:
        overview_lines.append(f"Request focus: {prompt_note[:320]}")
    sections: list[dict[str, Any]] = [
        {
            "heading": f"Executive Overview — {cust_line}" if cif else "Executive Overview",
            "kv": kv_overview,
            "lines": overview_lines,
        }
    ]
    if not bundles:
        sections.append(
            {
                "heading": "Brief & Discussion Summary",
                "lines": [
                    prompt_note[:1600] if prompt_note else "General banking correspondence prepared via Rumango Customer 360.",
                    "No specific data widgets were attached to this brief. Open Banking Tools or ask All Scope to add live Oracle charts.",
                ],
            }
        )
    for b in bundles[:16]:
        b_title = str(b.get("title") or "Report")
        highlights = [str(h) for h in (b.get("highlights") or [])[:8] if str(h).strip()]
        rows = b.get("rows") or []
        pref_chart = str(b.get("chart_type") or "auto")
        sec: dict[str, Any] = {"heading": f"{b_title} ({len(rows)} row(s))"}
        if highlights:
            sec["lines"] = highlights
        chart_obj = _build_chart_from_rows(b_title, rows, pref_chart)
        if chart_obj and pref_chart.lower() != "table":
            sec["chart"] = chart_obj
        if rows and isinstance(rows[0], dict):
            cols = [
                c for c in rows[0].keys()
                if str(c).lower() not in {"cust_name", "email", "per_e_mail", "per_mobile_number", "per_passport_no", "per_national_id"}
            ][:7]
            sec["table"] = {
                "headers": [str(c).replace("_", " ").title() for c in cols],
                "rows": [[str(r.get(c) if r.get(c) is not None else "-") for c in cols] for r in rows[:28]],
            }
        sections.append(sec)

    pdf_title = (
        f"Customer {cif} Report - {title}" if cif and cif not in (title or "") else (title or "Rumango Report Bundle")
    )[:74]
    pdf_bytes = build_report_pdf(
        title=pdf_title,
        subtitle=subtitle or f"{cust_line} | As of {as_of_date} | Confidential - Internal Review",
        sections=sections,
    )
    safe_slug = re.sub(r"[^A-Za-z0-9]+", "_", pdf_title[:42]).strip("_") or "Report_Bundle"
    meta_dict: dict[str, Any] = {
        "kind": "customer-360" if cif else "bundle-report",
        "as_of_date": as_of_date,
        "bundles": len(bundles),
    }
    if cif:
        meta_dict["cif"] = cif
    meta = save_report_pdf(
        pdf_bytes,
        filename=f"{safe_slug}_{as_of_date}.pdf",
        metadata=meta_dict,
    )
    return {
        "ok": True,
        **meta,
        "download_url": f"/api/reports/pdf/{meta['report_id']}?download=1",
        "view_url": f"/api/reports/pdf/{meta['report_id']}",
        "delivery_mode": "smtp-live" if _smtp_configured() else "local-outbox",
        "smtp_configured": _smtp_configured(),
    }


def send_prepared_email(
    *,
    to_email: str,
    cc_emails: str = "",
    subject: str,
    body: str,
    report_id: str,
    confirmed: bool,
    uploaded_pdf_b64: str | None = None,
    uploaded_filename: str | None = None,
    caller_user: str = "staff",
) -> dict[str, Any]:
    """Send an explicitly confirmed report email with MANDATORY PDF attachment via SMTP or local outbox."""
    if not confirmed:
        return {"ok": False, "error": "confirmation_required", "message": "Staff must confirm before sending."}
    recipient = (to_email or "").strip()
    if not is_valid_email(recipient):
        return {"ok": False, "error": "invalid_email", "message": "Enter a valid recipient email address."}
    clean_cc: list[str] = []
    for part in re.split(r"[,;\s]+", (cc_emails or "").strip()):
        if not part:
            continue
        if not is_valid_email(part):
            return {"ok": False, "error": "invalid_cc", "message": f"Invalid CC email address: {part}"}
        clean_cc.append(part)
    subj = (subject or "").strip()[:180]
    if not subj:
        return {"ok": False, "error": "missing_subject", "message": "Email subject cannot be empty."}
    text_body = (body or "").strip()[:8000]
    if not text_body:
        return {"ok": False, "error": "missing_body", "message": "Email body cannot be empty."}

    pdf_bytes: bytes | None = None
    attach_name = ""
    if uploaded_pdf_b64:
        import base64

        try:
            raw = base64.b64decode(uploaded_pdf_b64, validate=True)
        except Exception:
            return {"ok": False, "error": "invalid_pdf", "message": "Uploaded attachment could not be decoded."}
        if len(raw) > 10 * 1024 * 1024 or not raw.startswith(b"%PDF-"):
            return {"ok": False, "error": "invalid_pdf", "message": "Attachment must be a valid PDF under 10 MB."}
        pdf_bytes = raw
        attach_name = re.sub(r"[^A-Za-z0-9._-]+", "_", uploaded_filename or "attached_report.pdf")
        if not attach_name.lower().endswith(".pdf"):
            attach_name += ".pdf"
    elif report_id:
        loaded = load_report_pdf(report_id)
        if loaded is None:
            return {"ok": False, "error": "report_not_found", "message": "Generated PDF report was not found or expired."}
        pdf_bytes, meta = loaded
        attach_name = str(meta.get("filename") or "customer_report.pdf")
    else:
        return {"ok": False, "error": "missing_pdf", "message": "A PDF attachment is required for every email. Build or upload a PDF before sending."}

    msg = EmailMessage()
    sender = os.environ.get("SMTP_FROM", "").strip() or "noreply@customer360.local"
    msg["From"] = sender
    msg["To"] = recipient
    if clean_cc:
        msg["Cc"] = ", ".join(clean_cc)
    msg["Subject"] = subj
    msg.set_content(text_body)
    msg.add_attachment(pdf_bytes, maintype="application", subtype="pdf", filename=attach_name)

    _ensure_dirs()
    dispatch_id = uuid.uuid4().hex
    recipient_hash = hmac.digest(
        (settings.flask_secret_key or "c360").encode("utf-8"),
        recipient.lower().encode("utf-8"),
        "sha256",
    ).hex()[:16]

    if _smtp_configured():
        host = os.environ["SMTP_HOST"].strip()
        port = int(os.environ.get("SMTP_PORT", "587"))
        user = os.environ.get("SMTP_USER", "").strip()
        pwd = os.environ.get("SMTP_PASSWORD", "")
        use_ssl = os.environ.get("SMTP_SSL", "false").strip().lower() == "true"
        try:
            if use_ssl:
                with smtplib.SMTP_SSL(host, port, timeout=20) as smtp:
                    if user:
                        smtp.login(user, pwd)
                    smtp.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=20) as smtp:
                    smtp.ehlo()
                    if os.environ.get("SMTP_STARTTLS", "true").strip().lower() != "false":
                        smtp.starttls()
                        smtp.ehlo()
                    if user:
                        smtp.login(user, pwd)
                    smtp.send_message(msg)
            mode = "sent_smtp"
            status_msg = (
                f"Email sent to {recipient} with {attach_name} via SMTP."
                if attach_name
                else f"Email sent to {recipient} via SMTP."
            )
        except Exception as exc:
            return {"ok": False, "error": f"smtp_error:{type(exc).__name__}", "message": f"SMTP send failed ({type(exc).__name__}). Check .smtp.local configuration."}
    else:
        eml_path = _SENT_DIR / f"{dispatch_id}.eml"
        eml_path.write_bytes(msg.as_bytes())
        mode = "queued_local_outbox"
        status_msg = (
            f"Email prepared and saved to local outbox for {recipient} with {attach_name} (configure .smtp.local for external SMTP delivery)."
            if attach_name
            else f"Email prepared and saved to local outbox for {recipient} (configure .smtp.local for external SMTP delivery)."
        )

    return {
        "ok": True,
        "dispatch_id": dispatch_id,
        "delivery_mode": mode,
        "recipient": recipient,
        "cc": clean_cc,
        "recipient_hash": recipient_hash,
        "attachment": attach_name or None,
        "attachment_bytes": len(pdf_bytes) if pdf_bytes is not None else 0,
        "prepared_by": caller_user,
        "sent_at": datetime.now(timezone.utc).isoformat(),
        "message": status_msg,
    }
