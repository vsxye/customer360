from __future__ import annotations

import hmac
import json
import re
import secrets
from datetime import date
from typing import Any

from flask import Flask, g, jsonify, request
from flask_cors import CORS
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException

from app.agents.assistant_graph import run_assistant_graph_full
from app.agents.review import review_reports
from app.agents.specialists import AGENTS
from app.agents.workspace import Turn
from app.auth import (
    browser_origins,
    can_access_customer,
    can_access_report,
    can_open_dashboard,
    current_staff,
    dashboard_ids,
    init_staff_auth,
    require_auth,
)
from app.config import settings
from app.db.session import check_postgres
from app.schemas.assistant import (
    AssistantQueryRequest,
    AssistantQueryResponse,
    HealthResponse,
    LangGraphStep,
)
from app.services.banking_metrics import account_kind_for, metric_catalog, metric_results
from app.services.context_resolver import (
    ContextError,
    demo_credit_assessment,
    init_context_routes,
    resolve_context,
)
from app.services.conversation_service import (
    conversational_reply,
    format_ui_action_summary,
    open_ended_banking_reply,
)
from app.services.custom_widgets import customize_datasets, needs_full_ranking, requests_custom_view
from app.services.customer_repository import parse_iso_date
from app.services.date_conditions import filter_datasets_by_date_condition, parse_date_condition
from app.services.oracle_intelligence import schema_summary
from app.services.oracle_service import (
    check_oracle,
    is_reporting_configured,
)
from app.services.period_comparison import REPORT_MEASURES, compare_reports, comparison_periods
from app.services.private_profile import PRIVATE_FIELDS, PURPOSES, public_data, record_reveal
from app.services.query_focus import resolve_focus
from app.services.redis_cache import check_redis
from app.services.reporting_store import (
    CURRENT_SNAPSHOT,
    REPORT_SOURCES,
    reporting_status,
    selected_snapshot,
    source_label,
    synthetic_snapshot,
)
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, DASHBOARD_SCOPES

_DEVELOPMENT_SESSION_KEY = secrets.token_urlsafe(48)
WIDGET_ACTIONS = {
    "set_widget_color",
    "set_all_colors",
    "set_series_color",
    "set_palette",
    "set_gradient",
    "set_chart_type",
    "set_chart_option",
    "set_widget_size",
    "rename_widget",
    "remove_widget",
}


def create_app() -> Flask:
    if (settings.demo_enabled or settings.demo_only) and not settings.developer_fixtures:
        raise RuntimeError(
            "Staff deployments require DEMO_ENABLED=false and DEMO_ONLY=false."
        )
    configured_session_key = settings.flask_secret_key
    strong_session_key = (
        len(configured_session_key) >= 32
        and configured_session_key != "dev-change-me-in-production"
    )
    if settings.app_env in {"production", "workstation"} and (
        not settings.auth_enabled or not strong_session_key
    ):
        raise RuntimeError(
            "Staff deployments require sign-in and a deployment-specific Flask session key."
        )
    app = Flask(__name__)
    app.secret_key = configured_session_key if strong_session_key else _DEVELOPMENT_SESSION_KEY
    app.config.update(
        MAX_CONTENT_LENGTH=128 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=settings.app_env == "production",
    )
    origins = browser_origins()
    # Treat every configured hostname as a literal, including dots and IPv6 brackets.
    CORS(
        app,
        resources={r"/api/.*": {"origins": [re.compile(re.escape(o) + r"\Z") for o in origins]}},
        supports_credentials=True,
        always_send=False,
        expose_headers=["X-Session-Idle-Until"],
    )

    init_staff_auth(app, origins)
    init_context_routes(app)

    @app.errorhandler(413)
    def request_too_large(_error):
        return jsonify(message="The request exceeds the allowed size."), 413

    if settings.app_env in {"production", "workstation"}:
        @app.errorhandler(Exception)
        def unexpected_error(error):
            if isinstance(error, HTTPException):
                return error
            # Flask's default exception log includes the URL and may include SQL parameters.
            app.logger.error("Request failed in %s (%s)", request.endpoint, type(error).__name__)
            return jsonify(message="The service could not complete this request."), 500

    @app.errorhandler(ContextError)
    def context_failure(error):
        return jsonify(resolved=False, message=str(error)), error.status_code

    @app.get("/api/agents")
    @require_auth()
    def specialists():
        return jsonify(
            agents=[
                agent.info()
                for agent in AGENTS.values()
                if settings.demo_only or can_open_dashboard(agent.dashboard)
            ]
        )

    @app.before_request
    def pin_reporting_snapshot():
        # A removed route, preflight or unauthenticated request must not probe
        # the reporting store while Flask prepares the response.
        if not request.url_rule or request.method == "OPTIONS":
            return
        if request.path.startswith(("/api/auth/", "/api/health", "/api/agents", "/api/demo/reset")):
            return
        if settings.auth_enabled and not current_staff():
            return
        demo = settings.demo_only or request.endpoint == "assistant_demo"
        if request.endpoint == "dashboard_overview" or request.blueprint == "conversations":
            demo |= request.args.get("demo", "").lower() in {"true", "yes", "1"}
        if request.method == "POST" and request.blueprint == "conversations":
            # History sets its larger body limit inside its own handler.
            return
        if request.endpoint == "context_lookup":
            payload = request.get_json(silent=True)
            demo = isinstance(payload, dict) and payload.get("demo") is True
        if demo and not settings.developer_fixtures:
            return jsonify(message="This data source is unavailable."), 403
        if demo or settings.reporting_backend == "postgres":
            try:
                g.reporting_token = CURRENT_SNAPSHOT.set(selected_snapshot(demo))
            except Exception:
                # A missing snapshot must not disable concepts or the catalog.
                # The reporting services return an unavailable state on data requests.
                app.logger.debug("Reporting snapshot is not ready")

    @app.teardown_request
    def release_reporting_snapshot(_error):
        token = g.pop("reporting_token", None)
        if token is not None:
            CURRENT_SNAPSHOT.reset(token)

    @app.before_request
    def validate_dates():
        if not request.path.startswith("/api/customers/"):
            return None
        try:
            parse_iso_date(request.args.get("as_of_date"))
        except ValueError:
            return jsonify({"message": "Use an as-of date in YYYY-MM-DD format."}), 400
        return None

    @app.get("/api/health")
    def health():
        if settings.app_env in {"production", "workstation"} and not current_staff():
            return jsonify(status="ok", release=HealthResponse.model_fields["release"].default)
        if settings.demo_only:
            try:
                info = selected_snapshot(True)
                reporting = {
                    "available": True,
                    "snapshot_at": info["source_snapshot_at"].isoformat(),
                }
            except Exception:
                reporting = {"available": False, "message": "The synthetic database is not ready."}
        else:
            reporting = reporting_status()
        payload = HealthResponse(
            status="ok",
            mode=settings.app_env,
            services={
                "postgres": check_postgres(),
                "redis": check_redis(),
                "oracle": "not used (offline)" if settings.demo_only else check_oracle(),
                "reporting_backend": settings.reporting_backend,
                "reporting": (
                    "connected (Synthetic Demo Data)"
                    if settings.demo_only
                    else "connected (PostgreSQL snapshot)"
                )
                if reporting.get("available")
                else reporting.get("message", "Oracle reporting selected"),
                "snapshot_at": reporting.get("snapshot_at", ""),
                "model_profile": settings.model_profile,
                "llm": settings.llm_model if settings.model_profile != "search" else "disabled",
                "answer_model": settings.llm_answer_model
                if settings.agent_llm_enabled
                else "disabled",
                "specialists": f"{len(AGENTS)} local models ready",
                "embedding": settings.embedding_model if settings.agent_llm_enabled else "disabled",
                "auth": "staff-enabled" if settings.auth_enabled else "dev-bypass",
            },
        )
        return jsonify(payload.model_dump())

    @app.get("/api/reporting/status")
    @require_auth()
    def local_reporting_status():
        response = jsonify(reporting_status())
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/health/oracle")
    @require_auth(("admin",))
    def health_oracle():
        return jsonify({"service": "oracle", "status": check_oracle()})

    @app.get("/api/health/postgres")
    @require_auth(("admin",))
    def health_postgres():
        return jsonify({"service": "postgres", "status": check_postgres()})

    @app.get("/api/health/redis")
    @require_auth(("admin",))
    def health_redis():
        return jsonify({"service": "redis", "status": check_redis()})

    @app.get("/api/health/model")
    @require_auth(("admin",))
    def health_model():
        from app.services.model_service import check_embedding_health, check_llm_health

        return jsonify(
            {
                "service": "model",
                "model_profile": settings.model_profile,
                "llm": check_llm_health() if settings.model_profile != "search" else "disabled",
                "embedding": check_embedding_health() if settings.agent_llm_enabled else "disabled",
            }
        )

    @app.get("/api/mcp/status")
    @require_auth(("admin",))
    def mcp_status():
        from app.mcp.client import check_all_mcp_servers

        if not settings.mcp_enabled:
            return jsonify({"enabled": False, "all_healthy": False, "servers": {}})
        return jsonify({"enabled": True, **check_all_mcp_servers()})

    @app.get("/api/reports/pdf/<report_id>")
    @require_auth()
    def get_report_pdf(report_id: str):
        from flask import Response

        from app.mcp.email_server import load_report_pdf

        loaded = load_report_pdf(report_id)
        if loaded is None:
            return jsonify({"message": "PDF report not found or expired."}), 404
        pdf_bytes, meta = loaded
        if meta.get("cif"):
            if not can_access_customer(str(meta["cif"])):
                return jsonify({"message": "Your role does not have access to this customer."}), 403
        fname = str(meta.get("filename") or "customer_report.pdf")
        disp = "attachment" if request.args.get("download") == "1" else "inline"
        resp = Response(pdf_bytes, mimetype="application/pdf")
        resp.headers["Content-Disposition"] = f'{disp}; filename="{fname}"'
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    @app.post("/api/email/prepare")
    @require_auth()
    def prepare_email():
        from app.mcp.client import call_mcp_tool
        from app.mcp.email_server import extract_email_from_text

        data = request.get_json(silent=True) or {}
        cif = str(data.get("cif") or "").strip()
        as_of = str(data.get("as_of_date") or "2025-12-31").strip()
        recipient = str(data.get("recipient") or "").strip() or (extract_email_from_text(str(data.get("prompt") or "")) or "")
        if not cif or not re.fullmatch(r"(?=.*[0-9])[A-Za-z0-9-]{1,64}", cif):
            return jsonify({"message": "Provide a valid CIF to generate the report PDF."}), 400
        if not can_access_customer(cif):
            return jsonify({"message": "Your role does not have access to this customer."}), 403
        operator = current_staff() or {}
        ctx = {
            "user": operator.get("username") or "staff",
            "roles": list(operator.get("roles") or ()),
            "allowed_cifs": list(operator.get("allowed_cifs") or ()),
            "request_id": secrets.token_hex(8),
            "skill_id": "all-scope",
            "dashboard_id": "all-scope",
            "as_of_date": as_of,
            "cif": cif,
        }
        res = call_mcp_tool(
            "mcp-email",
            "generate_customer_report_pdf",
            {"cif": cif, "as_of_date": as_of},
            caller_ctx=ctx,
            timeout=45.0,
        )
        payload = (res.get("data") or {}) if res.get("ok") else {}
        if not payload.get("ok"):
            return jsonify({"message": str(payload.get("error") or res.get("error") or "Failed to generate PDF report.")}), 502
        return jsonify({**payload, "cif": cif, "recipient": recipient, "needs_email": not bool(recipient)})

    @app.post("/api/email/compose-bundle")
    @require_auth()
    def compose_email_bundle():
        from app.mcp.client import call_mcp_tool
        from app.services.private_profile import public_data

        operator = current_staff() or {}
        roles = set(operator.get("roles") or ())
        if not roles.intersection({"admin", "bank_reporting", "customer_360_all"}):
            return jsonify({"message": "Your role cannot prepare report emails."}), 403

        data = request.get_json(silent=True) or {}
        cif = str(data.get("cif") or "").strip()
        if cif and not can_access_customer(cif):
            return jsonify({"message": "Your role does not have access to this customer."}), 403
        as_of = str(data.get("as_of_date") or "2025-12-31").strip()
        prompt_text = str(data.get("prompt") or "Prepare customer-focused banking report email").strip()
        recipient = str(data.get("recipient") or "").strip()
        tone = str(data.get("tone") or "executive").strip().lower()
        widgets = data.get("widgets") if isinstance(data.get("widgets"), list) else []
        selected_ids = {str(x) for x in (data.get("selected_widget_ids") or []) if x}
        chosen = [w for w in widgets if isinstance(w, dict) and (not selected_ids or str(w.get("id") or "") in selected_ids)][:16]

        bundles = [{
            "id": str(w.get("id") or ""),
            "title": str(w.get("title") or "Workspace widget"),
            "source": str(w.get("source") or "workspace"),
            "chart_type": str(w.get("chart_type") or "auto"),
            "tool": str(w.get("tool") or ""),
            "row_count": len(w.get("rows") or []),
            "highlights": [str(w.get("description") or "").strip(), f"As of {w.get('as_of_date') or as_of}"],
            "rows": public_data((w.get("rows") or [])[:40]),
        } for w in chosen]

        ctx = {
            "user": operator.get("username") or "staff",
            "roles": list(roles),
            "allowed_cifs": list(operator.get("allowed_cifs") or ()),
            "request_id": secrets.token_hex(8),
            "skill_id": "all-scope",
            "dashboard_id": "all-scope",
            "as_of_date": as_of,
            "cif": cif,
        }
        title = (
            bundles[0]["title"]
            if len(bundles) == 1
            else (f"Chat Report Bundle ({len(bundles)} Widgets)" if bundles else (f"Customer Brief - CIF {cif}" if cif else "Executive Email Brief"))
        )
        pdf_res = call_mcp_tool(
            "mcp-email",
            "generate_bundle_report_pdf",
            {
                "title": title,
                "bundles": bundles,
                "as_of_date": as_of,
                "cif": cif,
                "prompt_note": prompt_text[:500],
            },
            caller_ctx=ctx,
            timeout=45.0,
        )
        pdf_data = (pdf_res.get("data") or {}) if pdf_res.get("ok") else {}
        if not pdf_data.get("ok"):
            return jsonify({"message": str(pdf_data.get("error") or pdf_res.get("error") or "Failed to build PDF.")}), 502

        wr_res = call_mcp_tool(
            "mcp-email-writer",
            "draft_email_content",
            {
                "prompt": prompt_text,
                "recipient": recipient,
                "as_of_date": as_of,
                "report_bundles": bundles,
                "cif": cif,
                "tone": tone,
            },
            caller_ctx=ctx,
            timeout=50.0,
        )
        wr_data = (wr_res.get("data") or {}) if wr_res.get("ok") else {}
        draft_subject = str(wr_data.get("subject") or f"{title} ({as_of})")
        draft_body = str(wr_data.get("body") or "Hello,\n\nPlease review the attached PDF report.\n\nRegards,\nRumango Customer 360 Workspace")

        ver_res = call_mcp_tool(
            "mcp-email-verifier",
            "verify_email_draft",
            {
                "prompt": prompt_text,
                "subject": draft_subject,
                "body": draft_body,
                "recipient": recipient,
                "report_bundles": bundles,
                "has_pdf": True,
                "pdf_filename": str(pdf_data.get("filename") or ""),
                "pdf_size_bytes": int(pdf_data.get("size_bytes") or 0),
                "require_recipient": False,
                "require_pdf": True,
            },
            caller_ctx=ctx,
            timeout=30.0,
        )
        ver_data = (ver_res.get("data") or {}) if ver_res.get("ok") else {"verdict": "WARN", "checks": [], "issues": ["Verifier unavailable."]}
        return jsonify({
            "ok": True,
            "draft": {
                **{k: pdf_data[k] for k in ("report_id", "filename", "size_bytes", "download_url", "view_url") if k in pdf_data},
                "subject": str(ver_data.get("sanitized_subject") or draft_subject),
                "body": str(ver_data.get("sanitized_body") or draft_body),
                "cif": cif,
                "recipient": recipient,
                "needs_email": not bool(recipient),
                "stage": "compose" if recipient else "ask_email",
                "widget_selection_required": False,
                "available_widgets": widgets,
                "selected_widget_ids": [str(b.get("id") or "") for b in bundles if b.get("id")],
                "tone": tone,
                "prompt_context": prompt_text[:1000],
                "delivery_mode": pdf_data.get("delivery_mode", "local-outbox"),
                "smtp_configured": bool(pdf_data.get("smtp_configured", False)),
                "reports_included": [b["title"] for b in bundles],
                "drafted_by": f"mcp-email-writer ({wr_data.get('model', 'qwen')})",
                "verification": {
                    "verdict": str(ver_data.get("verdict") or "WARN"),
                    "checks": ver_data.get("checks") or [],
                    "issues": ver_data.get("issues") or [],
                    "verified_by": "mcp-email-verifier",
                    "llm_reviewed": bool(ver_data.get("llm_reviewed")),
                },
            },
        })

    @app.post("/api/email/send")
    @require_auth()
    def send_email():
        import base64

        from app.db.models import DashboardAuditLog
        from app.db.session import SessionLocal
        from app.mcp.client import call_mcp_tool

        operator = current_staff() or {}
        roles = set(operator.get("roles") or ())
        if not roles.intersection({"admin", "bank_reporting", "customer_360_all"}):
            return jsonify({"message": "Your role cannot dispatch report emails."}), 403

        uploaded_b64 = None
        uploaded_name = None
        if request.content_type and "multipart/form-data" in request.content_type:
            to_email = str(request.form.get("to_email") or "").strip()
            cc_emails = str(request.form.get("cc_emails") or "").strip()
            subject = str(request.form.get("subject") or "").strip()
            body_text = str(request.form.get("body") or "").strip()
            report_id = str(request.form.get("report_id") or "").strip()
            confirmed = str(request.form.get("confirmed") or "").lower() in {"1", "true", "yes"}
            fobj = request.files.get("pdf")
            if fobj and fobj.filename:
                raw = fobj.read(10 * 1024 * 1024 + 1)
                if len(raw) > 10 * 1024 * 1024 or not raw.startswith(b"%PDF-"):
                    return jsonify({"message": "Uploaded attachment must be a valid PDF under 10 MB."}), 400
                uploaded_b64 = base64.b64encode(raw).decode("ascii")
                uploaded_name = fobj.filename
        else:
            data = request.get_json(silent=True) or {}
            to_email = str(data.get("to_email") or "").strip()
            cc_emails = str(data.get("cc_emails") or "").strip()
            subject = str(data.get("subject") or "").strip()
            body_text = str(data.get("body") or "").strip()
            report_id = str(data.get("report_id") or "").strip()
            confirmed = bool(data.get("confirmed"))

        ctx = {
            "user": operator.get("username") or "staff",
            "roles": list(roles),
            "allowed_cifs": list(operator.get("allowed_cifs") or ()),
            "request_id": secrets.token_hex(8),
            "skill_id": "all-scope",
            "dashboard_id": "all-scope",
        }
        # Independent server-side verification gate via mcp-email-verifier before dispatch
        ver_res = call_mcp_tool(
            "mcp-email-verifier",
            "verify_email_draft",
            {
                "subject": subject,
                "body": body_text,
                "recipient": to_email,
                "cc_emails": cc_emails,
                "has_pdf": bool(uploaded_b64 or report_id),
                "pdf_filename": uploaded_name or ("report.pdf" if report_id else ""),
                "pdf_size_bytes": len(uploaded_b64) * 3 // 4 if uploaded_b64 else (1024 if report_id else 0),
                "require_recipient": True,
                "require_pdf": True,
            },
            caller_ctx=ctx,
            timeout=25.0,
        )
        ver_data = (ver_res.get("data") or {}) if ver_res.get("ok") else {}
        if not ver_res.get("ok") or not ver_data.get("ok") or ver_data.get("verdict") not in {"PASS", "WARN", "BLOCK"}:
            return jsonify(message="Email verification is unavailable. Please retry; nothing was sent."), 503
        if ver_data.get("verdict") == "BLOCK":
            return jsonify({
                "message": "; ".join(ver_data.get("issues") or ["Email blocked by verification gate."]),
                "verification": ver_data,
            }), 400
        safe_subject = str(ver_data.get("sanitized_subject") or subject)
        safe_body = str(ver_data.get("sanitized_body") or body_text)

        res = call_mcp_tool(
            "mcp-email",
            "send_prepared_email",
            {
                "to_email": to_email,
                "cc_emails": cc_emails,
                "subject": safe_subject,
                "body": safe_body,
                "report_id": report_id,
                "confirmed": confirmed,
                "uploaded_pdf_b64": uploaded_b64,
                "uploaded_filename": uploaded_name,
            },
            caller_ctx=ctx,
            timeout=35.0,
        )
        payload = (res.get("data") or {}) if res.get("ok") else (res.get("data") or {})
        if not res.get("ok") or not payload.get("ok"):
            return jsonify({"message": str(payload.get("message") or payload.get("error") or res.get("error") or "Email failed.")}), 400
        try:
            with SessionLocal.begin() as db:
                db.add(
                    DashboardAuditLog(
                        thread_id="email-" + str(payload.get("dispatch_id") or secrets.token_hex(8)),
                        dashboard_id="all-scope",
                        cif="",
                        prompt=json.dumps({
                            "action": "email_dispatch",
                            "delivery_mode": payload.get("delivery_mode"),
                            "recipient_hash": payload.get("recipient_hash"),
                            "attachment_bytes": payload.get("attachment_bytes"),
                            "staff_id": operator.get("id"),
                        }),
                        matched_widgets="mcp-email",
                        used_fallback=False,
                    )
                )
        except Exception:
            app.logger.warning("Email audit record unavailable")
        return jsonify(payload)

    @app.get("/api/mcp/tools")
    @require_auth(("admin",))
    def mcp_tools():
        from app.mcp.registry import MCP_SERVERS, SKILL_REGISTRY, TOOL_REGISTRY

        return jsonify(
            {
                "servers": [
                    {
                        "name": s.name,
                        "title": s.title,
                        "purpose": s.purpose,
                        "trust_boundary": s.trust_boundary,
                    }
                    for s in MCP_SERVERS.values()
                ],
                "skills": [
                    {
                        "id": sk.id,
                        "name": sk.name,
                        "servers": list(sk.servers),
                        "primary_tools": list(sk.primary_tools),
                        "introspection_focus": sk.introspection_focus,
                    }
                    for sk in SKILL_REGISTRY.values()
                ],
                "tools": [
                    {
                        "name": t.name,
                        "server": t.server,
                        "scope": t.scope,
                        "required_roles": list(t.required_roles),
                        "description": t.description,
                    }
                    for t in TOOL_REGISTRY.values()
                ],
            }
        )

    @app.get("/api/schema/summary")
    @require_auth(("admin",))
    def oracle_schema_info():
        return jsonify(schema_summary())

    @app.get("/api/query-registry")
    @require_auth(("admin",))
    def query_registry_list():
        from app.services.query_registry import APPROVED_QUERY_REGISTRY

        return jsonify(
            {
                "tools": [
                    {
                        "name": spec.name,
                        "required_params": list(spec.required_params),
                        "scope": spec.scope,
                        "timeout_seconds": spec.timeout_seconds,
                        "max_rows": spec.max_rows,
                        "description": spec.description,
                    }
                    for spec in APPROVED_QUERY_REGISTRY.values()
                ]
            }
        )

    @app.post("/api/search/resolve")
    @require_auth()
    def search_resolve():
        from app.services.customer_repository import fetch_customer_profile

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"resolved": False, "message": "Enter a unique identifier."}), 400
        identifier = str(payload.get("identifier", "")).strip()
        id_type = str(payload.get("id_type", "cif")).strip().lower()
        try:
            as_of_date = parse_iso_date(payload.get("as_of_date")).isoformat()
        except (TypeError, ValueError):
            return jsonify({"resolved": False, "message": "Use a valid as-of date."}), 400

        if id_type not in {"cif", "account_no"} or not re.fullmatch(
            r"(?=.*[0-9])[A-Za-z0-9-]{1,64}", identifier
        ):
            return jsonify(
                {"resolved": False, "message": "Enter a unique identifier: CIF or account number."}
            ), 400
        resolved = resolve_context(id_type, identifier, as_of_date, demo=False)
        cust_no = resolved["cust_no"]
        profile = fetch_customer_profile(cust_no, as_of_date)
        if profile["source"] not in REPORT_SOURCES:
            return jsonify(
                {
                    "resolved": False,
                    "message": "The customer lookup could not reach the reporting database.",
                }
            ), 503
        if not profile["rows"]:
            return jsonify(
                {"resolved": False, "message": "No customer matched that identifier."}
            ), 404
        return jsonify(
            {
                "resolved": True,
                "verified": True,
                "cust_no": cust_no,
                "source": profile["source"],
                "profile": public_data(profile["rows"][0]),
                "as_of_date": as_of_date,
            }
        )

    @app.get("/api/customers/<cust_no>/profile")
    @require_auth()
    def customer_profile(cust_no: str):
        from app.services.customer_repository import fetch_customer_profile

        return customer_response(cust_no, fetch_customer_profile)

    @app.post("/api/customers/<cust_no>/private-profile")
    @require_auth(("private_profile",))
    def reveal_customer_profile(cust_no: str):
        from app.services.customer_repository import fetch_profile_source

        # This route never accepts development bypass, synthetic records or client
        # overrides of the reporting source. Both role and CIF grants are required.
        operator = current_staff()
        if (
            not settings.auth_enabled
            or not operator
            or not operator.get("id")
            or settings.demo_only
            or synthetic_snapshot()
            or cust_no.upper().startswith("DEMO-")
            or "demo" in request.args
        ):
            return jsonify(message="Private profiles require a signed-in banking workspace."), 403
        body = request.get_json(silent=True)
        if (
            not re.fullmatch(r"(?=.*[0-9])[A-Za-z0-9-]{1,64}", cust_no)
            or request.args
            or not isinstance(body, dict)
            or set(body) != {"as_of_date", "purpose"}
            or not isinstance(body["purpose"], str)
            or body["purpose"] not in PURPOSES
            or not body["as_of_date"]
        ):
            return jsonify(message="Select an approved purpose and reporting date."), 400
        try:
            as_of = parse_iso_date(body["as_of_date"]).isoformat()
        except ValueError:
            return jsonify(message="Use a reporting date in YYYY-MM-DD format."), 400
        if not can_access_customer(cust_no):
            return jsonify(message="No customer matched that identifier."), 404
        try:
            result = fetch_profile_source(cust_no, as_of)
            if result.get("source") not in {"oracle-thin", "postgres-snapshot"} or (
                result.get("source") != source_label()
                or result.get("demo")
                or result.get("tool") not in {"CUSTOMER_PROFILE", "CUSTOMER_PROFILE_FCUBS"}
                or result.get("cust_no") != cust_no
            ):
                raise ValueError("Unexpected reporting source")
            rows = result["rows"]
            if not rows:
                return jsonify(message="No customer matched that identifier."), 404
            if len(rows) != 1 or str(rows[0].get("cust_no", "")).strip() != cust_no:
                raise ValueError("Unexpected customer scope")
            profile = {key: rows[0].get(key) for key in PRIVATE_FIELDS}
            if not all(
                value is None or isinstance(value, (str, int, float)) for value in profile.values()
            ):
                raise ValueError("Invalid profile field")
            audit_ref = record_reveal(
                operator["id"], cust_no, as_of, body["purpose"], result["source"]
            )
        except Exception:
            return jsonify(
                message="Private profile unavailable. Check reporting and audit services."
            ), 503
        return jsonify(profile=profile, audit_ref=audit_ref)

    @app.get("/api/customers/<cust_no>/accounts")
    @require_auth()
    def customer_accounts(cust_no: str):
        from app.services.customer_repository import fetch_customer_accounts

        return customer_response(cust_no, fetch_customer_accounts)

    @app.get("/api/customers/<cust_no>/loans")
    @require_auth()
    def customer_loans(cust_no: str):
        from app.services.customer_repository import fetch_customer_loans

        return customer_response(cust_no, fetch_customer_loans)

    @app.get("/api/customers/<cust_no>/kpis")
    @require_auth()
    def customer_kpis(cust_no: str):
        from app.services.customer_repository import fetch_customer_kpis

        return customer_response(cust_no, fetch_customer_kpis)

    @app.get("/api/customers/<cust_no>/summary")
    @require_auth()
    def customer_summary(cust_no: str):
        from app.services.customer_summary import fetch_customer_summary

        return customer_response(cust_no, fetch_customer_summary)

    def customer_response(cust_no, fetch, *args):
        if not re.fullmatch(r"(?=.*[0-9])[A-Za-z0-9-]{1,64}", cust_no):
            return jsonify({"message": "Enter a valid customer number."}), 400
        if not can_access_customer(cust_no):
            return jsonify({"message": "No customer matched that identifier."}), 404
        response = jsonify(
            public_data(fetch(cust_no, request.args.get("as_of_date", "2025-12-31"), *args))
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/customers/<cust_no>/<resource>")
    @require_auth()
    def customer_dataset(cust_no: str, resource: str):
        from app.services.customer_repository import fetch_customer_dataset

        allowed = {
            "deposit-history",
            "inflow-outflow",
            "delinquency",
            "cross-border",
            "transaction-channels",
            "credit-utilisation",
        }
        if resource not in allowed:
            return jsonify({"error": f"Unknown customer resource '{resource}'"}), 404
        return customer_response(cust_no, fetch_customer_dataset, resource)

    @app.get("/api/dashboards/<dashboard_id>/metrics")
    @require_auth()
    def dashboard_metrics(dashboard_id):
        catalog = metric_catalog()
        demo = request.args.get("demo") == "true" and settings.developer_fixtures
        if dashboard_id == "all-scope":
            operator = current_staff() or {}
            permitted = [d for d in dashboard_ids(operator) if d != "all-scope" and d in DASHBOARD_ALL_WIDGETS]
            seen: set[str] = set()
            ids = []
            for d in permitted:
                for wid in DASHBOARD_ALL_WIDGETS[d]:
                    if wid in seen or wid not in catalog:
                        continue
                    if demo or can_access_report(catalog[wid]["scope"], wid):
                        seen.add(wid)
                        ids.append(wid)
            scope, scope_label = ("all", "All Scope")
        else:
            raw_ids = DASHBOARD_ALL_WIDGETS.get(dashboard_id)
            if raw_ids is None:
                return jsonify({"message": "Unknown dashboard."}), 404
            ids = [
                wid
                for wid in raw_ids
                if demo
                or (can_open_dashboard(dashboard_id) and can_access_report(catalog[wid]["scope"], wid))
            ]
            scope, scope_label = DASHBOARD_SCOPES.get(dashboard_id, ("bank", "Bank-wide"))
        return jsonify(
            {
                "dashboard_id": dashboard_id,
                "scope": scope,
                "scope_label": scope_label,
                "metrics": [
                    {
                        "id": wid,
                        "title": wid.split("-", 1)[1].replace("-", " ").title(),
                        **catalog.get(wid, {}),
                    }
                    for wid in ids
                ],
            }
        )

    @app.get("/api/dashboards/<dashboard_id>/overview")
    @require_auth()
    def dashboard_overview(dashboard_id: str):
        if dashboard_id == "all-scope":
            try:
                ov_date = parse_iso_date(request.args.get("as_of_date")).isoformat()
            except ValueError:
                return jsonify({"message": "Use an as-of date in YYYY-MM-DD format."}), 400
            return jsonify(
                {
                    "dashboard_id": "all-scope",
                    "scope": "all",
                    "scope_label": "All Scope",
                    "as_of_date": ov_date,
                    "datasets": {},
                    "widget_ids": [],
                }
            )
        ids = DASHBOARD_ALL_WIDGETS.get(dashboard_id)
        if ids is None:
            return jsonify({"message": "Unknown dashboard."}), 404
        try:
            as_of_date = parse_iso_date(request.args.get("as_of_date")).isoformat()
        except ValueError:
            return jsonify({"message": "Use an as-of date in YYYY-MM-DD format."}), 400
        demo = request.args.get("demo", "").lower() in {"1", "true", "yes"}
        if demo and not settings.developer_fixtures:
            return jsonify(message="This data source is unavailable."), 403
        catalog = metric_catalog()
        allowed = [
            wid
            for wid in ids
            if demo
            or (can_open_dashboard(dashboard_id) and can_access_report(catalog[wid]["scope"], wid))
        ]
        if not allowed:
            return jsonify({"message": "Your role does not have access to this dashboard."}), 403
        cif = "bank"
        rm_id = ""
        if dashboard_id == "customer-360":
            requested_cif = request.args.get("cif", "").strip()
            if not re.fullmatch(r"(?=.*[0-9])[A-Za-z0-9-]{1,64}", requested_cif):
                return jsonify({"message": "Enter a valid customer number."}), 400
            if not demo and not can_access_customer(requested_cif):
                return jsonify({"message": "No customer matched that identifier."}), 404
            cif = requested_cif
        elif dashboard_id == "rm":
            rm_id = request.args.get("rm_id", "").strip()
            if rm_id:
                resolve_context("rm_id", rm_id, as_of_date, demo=demo)
            else:
                allowed = [wid for wid in allowed if catalog[wid]["scope"] == "bank"]
        datasets = metric_results(allowed, cif, as_of_date, demo=demo, rm_id=rm_id)
        review_reports(
            allowed,
            datasets,
            as_of_date,
            demo=demo,
            customer=cif != "bank",
            account=False,
            manager=rm_id,
        )
        ready = any(data.get("source") in REPORT_SOURCES for data in datasets.values())
        response = jsonify(
            {
                "dashboard_id": dashboard_id,
                "as_of_date": as_of_date,
                "source": ("demo-reporting" if demo else source_label())
                if ready
                else "unavailable",
                "demo": demo,
                "datasets": datasets,
            }
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/api/assistant/query")
    @require_auth()
    def assistant_query():
        return handle_assistant_query(demo_mode=False)

    @app.post("/api/assistant/stream")
    @require_auth()
    def assistant_stream():
        import queue
        import threading
        import time as _time

        from flask import Response, copy_current_request_context, stream_with_context

        events: queue.Queue = queue.Queue()
        done_flag = object()
        captured_staff = current_staff()
        captured_idle = g.get("staff_idle_until")

        def emit(event: dict[str, Any]) -> None:
            events.put(event)

        @copy_current_request_context
        def worker():
            try:
                if captured_staff is not None:
                    g.staff_identity = captured_staff
                if captured_idle is not None:
                    g.staff_idle_until = captured_idle
                resp = handle_assistant_query(demo_mode=False, emit=emit)
                flask_resp = app.make_response(resp)
                payload = flask_resp.get_json(silent=True) or {}
                if flask_resp.status_code >= 400:
                    events.put({"type": "error", "status": flask_resp.status_code, "message": payload.get("message") or payload.get("error") or "Request failed."})
                    return
                text = str(payload.get("summary") or "")
                if text:
                    # Stream verified text smoothly word-by-word for a live typing effect.
                    chunks = re.findall(r"\S+\s*|\n", text)
                    step = max(1, len(chunks) // 90)
                    for i in range(0, len(chunks), step):
                        events.put({"type": "token", "text": "".join(chunks[i : i + step])})
                        _time.sleep(0.018)
                events.put({"type": "done", "payload": payload})
            except Exception as exc:
                events.put({"type": "error", "status": 500, "message": f"Stream error ({type(exc).__name__})."})
            finally:
                events.put(done_flag)

        threading.Thread(target=worker, daemon=True).start()

        def generate():
            while True:
                item = events.get()
                if item is done_flag:
                    break
                yield f"data: {json.dumps(item, default=str, separators=(',', ':'))}\n\n"

        return Response(
            stream_with_context(generate()),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-store",
                "X-Accel-Buffering": "no",
            },
        )

    if settings.developer_fixtures:
        @app.post("/api/assistant/demo")
        @require_auth()
        def assistant_demo():
            return handle_assistant_query(demo_mode=True)

    def handle_assistant_query(demo_mode: bool, emit=None):
        _emit = emit or (lambda _e: None)
        _emit({"type": "stage", "stage": "thinking", "label": "Thinking", "detail": "Understanding your request & checking scope…"})
        try:
            body = AssistantQueryRequest.model_validate(request.get_json(silent=True) or {})
        except ValidationError as exc:
            return jsonify(
                {
                    "error": "Invalid request payload",
                    "details": exc.errors(include_context=False, include_input=False),
                }
            ), 400

        if body.cif and not re.fullmatch(r"(?=.*[0-9])[A-Za-z0-9-]{1,64}", body.cif):
            return jsonify({"message": "Enter a valid customer number."}), 400
        if demo_mode and not settings.developer_fixtures:
            return jsonify(message="This data source is unavailable."), 403
        if not demo_mode and not can_open_dashboard(body.dashboard_id):
            return jsonify(message="Your role does not have access to this dashboard."), 403
        if body.demo and not demo_mode:
            return jsonify(message="This data source is unavailable."), 403
        try:
            periods = comparison_periods(body.prompt, body.as_of_date)
        except ValueError as exc:
            return jsonify(message=str(exc)), 400
        date_cond = (
            periods[1]
            if periods
            else parse_date_condition(
                body.prompt,
                body.as_of_date,
                has_previous=bool(body.previous_metric_ids),
            )
        )
        if date_cond.error:
            return jsonify({"message": date_cond.error}), 400
        reporting_date = date_cond.as_of_date

        # Fast-path pure UI modifications (chart types, colors, theme, size, legend, grid, clear board)
        # immediately — never spin up multi-agent squads, LLMs, or live Oracle queries for UI edits.
        from app.mcp.squad import is_email_request
        from app.services.ui_action_parser import parse_ui_actions

        if not is_email_request(body.prompt):
            ui_actions, _ui_rem, is_pure_ui = parse_ui_actions(body.prompt, body.active_widgets)
            if ui_actions and is_pure_ui:
                _emit({"type": "stage", "stage": "thinking", "label": "UI Controller", "detail": "Applying UI update directly (skipped agents & Oracle)."})
                resp = jsonify(
                    AssistantQueryResponse(
                        widget_ids=[],
                        used_fallback=False,
                        confidence=1.0,
                        summary=format_ui_action_summary(ui_actions),
                        thread_id=body.thread_id,
                        model="instant-ui-parser",
                        agent={
                            "name": "UI Controller",
                            "dashboard_id": body.dashboard_id,
                            "model": "instant-ui-parser",
                            "status": "complete",
                        },
                        context={"cif": body.cif or ""},
                        choices=[],
                        presentation="canvas",
                        demo=demo_mode,
                        mode="ui_action",
                        trace=[
                            LangGraphStep(
                                node="ui_action",
                                status="ok",
                                detail=f"Applied {len(ui_actions)} UI modification(s) directly in fast path (no Oracle/LLM calls).",
                            )
                        ],
                        datasets={},
                        ui_actions=ui_actions,
                        custom_widgets=[],
                        as_of_date=reporting_date,
                    ).model_dump(mode="json")
                )
                resp.headers["Cache-Control"] = "no-store"
                return resp

        if (body.dashboard_id == "all-scope" or is_email_request(body.prompt)) and not demo_mode:
            from app.mcp.squad import run_agent_squad

            operator = current_staff() or {}
            allowed = [d for d in dashboard_ids(operator) if d != "all-scope"]
            caller_ctx = {
                "user": operator.get("username") or "staff",
                "roles": list(operator.get("roles") or ()),
                "allowed_cifs": list(operator.get("allowed_cifs") or ()),
                "request_id": secrets.token_hex(8),
                "snapshot_id": "",
            }
            sq = run_agent_squad(
                prompt=body.prompt,
                as_of_date=reporting_date.isoformat(),
                allowed_desks=allowed,
                caller_ctx=caller_ctx,
                cif=body.cif or "",
                conversation_history=body.conversation_history,
                report_widgets=[w.model_dump() for w in body.report_widgets],
                emit=_emit,
            )
            sq_info = sq["squad"]
            resp = jsonify(
                AssistantQueryResponse(
                    widget_ids=sq.get("widget_ids") or [],
                    used_fallback=False,
                    confidence=sq["confidence"],
                    summary=sq["summary"],
                    thread_id=body.thread_id,
                    model=f"all-scope-squad-{sq_info['complexity']}",
                    agent={
                        "name": "All Scope Squad",
                        "dashboard_id": "all-scope",
                        "model": f"{sq_info['complexity']} · {sq_info['agent_count']} agents",
                        "status": "complete",
                        "squad": sq_info,
                    },
                    context=sq.get("context") or {"cif": body.cif or ""},
                    choices=sq.get("choices") or [],
                    presentation=sq.get("presentation") or "chat",
                    demo=False,
                    mode=sq["mode"],
                    trace=sq["trace"],
                    datasets=sq.get("datasets") or {},
                    ui_actions=sq.get("ui_actions") or [],
                    custom_widgets=sq.get("custom_widgets") or [],
                    credit_assessment=sq.get("credit_assessment"),
                    email_draft=sq.get("email_draft"),
                    as_of_date=date.fromisoformat(sq["as_of_date"]),
                ).model_dump(mode="json")
            )
            resp.headers["Cache-Control"] = "no-store"
            return resp

        turn = Turn(body, demo_mode, reporting_date)
        clean = turn.prepare()
        agent = AGENTS[body.dashboard_id]
        trace = []

        def reply_early():
            return jsonify(
                AssistantQueryResponse(
                    widget_ids=[],
                    used_fallback=False,
                    confidence=1,
                    summary=("Synthetic Demo Data · " if demo_mode else "") + turn.message,
                    thread_id=body.thread_id,
                    model=agent.version,
                    mode="conversation",
                    trace=trace,
                    as_of_date=reporting_date,
                    context=turn.context(),
                    choices=turn.choices,
                    account_selection=turn.account_selection,
                    presentation=turn.presentation,
                    agent=agent.info("waiting" if turn.presentation != "chat" else "ready"),
                    demo=demo_mode,
                ).model_dump(mode="json")
            )

        if turn.message:
            return reply_early()
        allowed = DASHBOARD_ALL_WIDGETS[body.dashboard_id]
        if any(wid not in allowed for wid in body.metric_ids):
            return jsonify({"message": "The selected metric is outside this dashboard."}), 400
        if turn.picker_requested(clean):
            turn.open_picker(clean)
            return reply_early()
        changing = bool(turn.refs.keys() & {"cif", "account_no", "rm_id"})
        focused = None
        if not body.metric_ids and not turn.refs and not body.account_no:
            # Choose only among IDs valid for this desk. Keep server-side
            # account and report checks even for explicit, resolved choices.
            catalog = metric_catalog()
            visible = [
                wid for wid in allowed
                if demo_mode or can_access_report(catalog[wid]["scope"], wid)
            ]
            focused = resolve_focus(body.prompt, body.previous_metric_ids, visible)
            if focused and not focused.ids:
                turn.message = "Which report should I use?" if focused.choices else "No reports are available for this desk."
                turn.presentation = "clarify"
                # The clarification is anchored to the original date, so
                # choosing an option applies a relative period exactly once.
                turn.day = body.as_of_date
                reporting_date = body.as_of_date
                suffix = (" for " + focused.period if focused.period else "") + (
                    " as a " + focused.view if focused.view else ""
                )
                turn.choices = [
                    {"label": catalog[wid]["title"], "metric_id": wid,
                     "dashboard_id": body.dashboard_id,
                     "prompt": "Show " + catalog[wid]["title"] + suffix}
                    for wid in focused.choices
                ]
                trace.append(LangGraphStep(node=focused.plugin,status="ok",detail="Requested an explicit report before retrieval."))
                return reply_early()
        graph_out = run_assistant_graph_full(
            prompt=clean or "hello",
            dashboard_id=body.dashboard_id,
            cif=body.cif,
            thread_id=body.thread_id,
            force_fallback=body.force_fallback,
            previous_metric_ids=[] if changing else body.previous_metric_ids,
            active_widgets=[] if changing else body.active_widgets,
            requested_ids=list(focused.ids) if focused else list(dict.fromkeys(body.metric_ids)),
        )
        agent = AGENTS[graph_out["specialist_id"]]
        widget_ids = graph_out["widget_ids"]
        used_fallback = graph_out["used_fallback"]
        confidence = graph_out["confidence"]
        summary = graph_out["summary"]
        trace = graph_out["trace"]
        if focused and not used_fallback:
            trace.insert(0, LangGraphStep(
                node=focused.plugin,
                status="ok",
                detail="Used the previous result order for " + ", ".join(
                    catalog[wid]["title"] for wid in focused.ids
                ) + " as of " + reporting_date.isoformat() + "."
            ))
        ui_actions = graph_out["ui_actions"]
        mode = graph_out["mode"]
        needs_metric_clarification = graph_out["needs_metric_clarification"]
        is_conversational = graph_out["is_conversational"]
        pure_ui_command = graph_out["pure_ui_command"]
        data_prompt = graph_out["data_prompt"]
        credit_intent = graph_out.get("credit_intent", "NONE")
        credit_assessment = None
        if used_fallback:
            return jsonify(
                AssistantQueryResponse(
                    widget_ids=[],
                    used_fallback=True,
                    confidence=0,
                    summary=summary,
                    thread_id=body.thread_id,
                    model=agent.version,
                    mode="fallback",
                    trace=trace,
                    as_of_date=body.as_of_date,
                    context=turn.context(),
                    agent=agent.info("declined"),
                    demo=demo_mode,
                ).model_dump(mode="json")
            )

        catalog = metric_catalog()
        scope_notes = []
        bank_wide = bool(
            re.search(
                r"\b(?:bank[ -]wide|across (?:the|our) (?:whole )?bank|the entire bank)\b",
                body.prompt,
                re.I,
            )
        )
        customer_only = bool(
            re.search(
                r"\b(?:the selected|this|this selected)\s+customer(?:'s)?\b", body.prompt, re.I
            )
        )
        if bank_wide != customer_only:
            requested_scope = "bank" if bank_wide else "customer"
            mismatched = [wid for wid in widget_ids if catalog[wid]["scope"] != requested_scope]
            widget_ids = [wid for wid in widget_ids if wid not in mismatched]
            scope_notes = [
                f"{catalog[wid]['title']} is scoped to {catalog[wid]['scope'].replace('-', ' ')} data."
                for wid in mismatched
            ]
            if mismatched and not widget_ids:
                needs_metric_clarification = True
                summary = "The requested scope is unavailable."
        turn.resolve(
            clean,
            widget_ids,
            credit_intent,
            validate_existing=bool(CURRENT_SNAPSHOT.get())
            or (not demo_mode and is_reporting_configured()),
        )
        if turn.id_detection_note:
            trace.append(
                LangGraphStep(
                    node="identifier_detect",
                    status="ok",
                    detail=turn.id_detection_note,
                )
            )
        if turn.message:
            return reply_early()
        if widget_ids or credit_intent != "NONE":
            trace.append(
                LangGraphStep(
                    node="context_review",
                    status="ok",
                    detail="Checked the requested scope, required identifiers and reporting date.",
                )
            )
        if needs_metric_clarification and graph_out.get("clarification_choices"):
            turn.choices = [
                choice
                for choice in graph_out["clarification_choices"]
                if choice.get("metric_id") in catalog
                and (
                    demo_mode
                    or can_access_report(catalog[choice["metric_id"]]["scope"], choice["metric_id"])
                )
            ]
            if len(turn.choices) < len(graph_out["clarification_choices"]):
                summary = summary.split(" Options include ", 1)[0]
                if not turn.choices:
                    summary = "No matching report is available for your access level. Choose an authorized report."
        elif (
            needs_metric_clarification
            and "RM ranking" in summary
            and (demo_mode or can_open_dashboard("rm"))
        ):
            turn.choices = [
                {
                    "label": label,
                    "prompt": f"Show top 1 all RM performance rank by {key}",
                    "dashboard_id": "rm",
                }
                for label, key in (
                    ("Deposits", "balance"),
                    ("Customers", "customers"),
                    ("Loans", "loan count"),
                )
            ]
        is_customer = any(catalog[wid]["scope"] == "customer" for wid in widget_ids)
        if periods and credit_intent != "NONE":
            turn.ask(
                "Compare two periods using a report such as loan repayments. Assess affordability one date at a time."
            )
            return reply_early()

        modifying = not changing and (bool(focused) or graph_out["modifies_previous"])
        if modifying:
            clean = turn.refine(clean, widget_ids)

        def fetch_period(condition):
            results = (
                metric_results(
                    widget_ids,
                    body.cif if is_customer else "bank",
                    condition.as_of_date.isoformat(),
                    demo=demo_mode,
                    start_date=condition.start_date,
                    rm_id=body.rm_id,
                    account_id=body.account_id if is_customer else "",
                    branch_code=body.branch_code,
                    currency=body.currency,
                    expanded_rankings=needs_full_ranking(clean)
                    or bool(body.branch_code or body.currency),
                )
                if widget_ids
                else {}
            )
            trace.extend(
                review_reports(
                    widget_ids,
                    results,
                    condition.as_of_date,
                    demo=demo_mode,
                    customer=body.cif,
                    account=body.account_id,
                    manager=body.rm_id,
                )
            )
            before = {wid: data.get("message") for wid, data in results.items()}
            results = filter_datasets_by_date_condition(results, condition)
            dates = [
                data["message"]
                for wid, data in results.items()
                if data.get("message") != before.get(wid)
                and str(data.get("message")).startswith("Filtered ")
            ]
            custom, notes = customize_datasets(clean, results) if results else ([], [])
            if results and requests_custom_view(clean) and notes:
                named = {widget["base_metric_id"] for widget in custom}
                results = {wid: data for wid, data in results.items() if wid in named}
            for widget in custom:
                widget["view_prompt"] = clean
                results[widget.pop("base_metric_id")] = widget
            if periods and condition.start_date:
                results = {
                    wid: {**data, "start_date": condition.start_date.isoformat()}
                    for wid, data in results.items()
                }
            return results, dates, notes

        # A masked suffix alone cannot establish identity across dates. Only
        # offer selectors linked to the same customer on both dates.
        paired = []
        if periods and turn.verified_accounts and is_customer:
            old = resolve_context("cif", body.cif, periods[0].as_of_date, demo=demo_mode)
            earlier_ids = {a["account_id"] for a in old["accounts"]}
            paired = [a for a in turn.verified_accounts if a["account_id"] in earlier_ids]
            if body.account_id and body.account_id not in earlier_ids:
                metric = widget_ids[0] if len(widget_ids) == 1 else ""
                turn.offer_accounts(
                    paired, clean, kind=account_kind_for(metric), one=True, metric=metric
                )
                return reply_early()
        datasets, date_notes, filter_notes = fetch_period(date_cond)
        if periods and widget_ids:
            earlier, _, notes = fetch_period(periods[0])
            filter_notes = list(dict.fromkeys([*notes, *filter_notes]))
            date_notes = []
            datasets = compare_reports(earlier, datasets)
            if (
                not body.account_id
                and turn.verified_accounts
                and any(
                    "Select one account" in (report.get("message") or "")
                    for report in datasets.values()
                )
            ):
                kinds = {kind for wid in widget_ids if (kind := account_kind_for(wid))}
                if len(kinds) > 1:
                    turn.ask(
                        "Compare deposits and loans in separate requests to match each account.", []
                    )
                else:
                    metric = widget_ids[0] if len(widget_ids) == 1 else None
                    turn.offer_accounts(
                        paired, clean, kind=next(iter(kinds), ""), one=True, metric=metric
                    )
                return reply_early()
            trace.append(
                LangGraphStep(
                    node="compare",
                    status="ok",
                    detail="Checked matching observations, periods and units",
                )
            )
        if filter_notes and requests_custom_view(clean):
            widget_ids = [wid for wid in widget_ids if wid in datasets]
            if not datasets:
                needs_metric_clarification = True
        custom_widgets = [data for data in datasets.values() if data.get("is_custom")]
        if custom_widgets:
            trace.append(
                LangGraphStep(
                    node="custom_view",
                    status="ok",
                    detail=f"Built {len(custom_widgets)} views from approved report results",
                )
            )
            mode = "custom-view"
        if modifying:
            for wid in set(body.previous_metric_ids).intersection(datasets):
                if any(widget.get("metric_id") == wid for widget in body.active_widgets):
                    datasets[wid].update(replace_previous=True, metric_id=wid)
                    turn.presentation = "canvas"
        datasets = {data.get("id", wid): data for wid, data in datasets.items()}
        turn.offer_periods(widget_ids, datasets)
        if needs_metric_clarification and not datasets:
            turn.presentation = "clarify"

        if needs_metric_clarification and not datasets and not widget_ids:
            ui_actions = [action for action in ui_actions if action["type"] not in WIDGET_ACTIONS]

        if pure_ui_command and ui_actions:
            active = {
                widget.get(key)
                for widget in body.active_widgets
                for key in ("id", "metric_id", "tile_id")
            }
            applicable = [
                action
                for action in ui_actions
                if action["type"] not in WIDGET_ACTIONS
                or (
                    body.active_widgets
                    and (
                        action.get("scope") != "widgets"
                        or active.intersection(action.get("target_ids", []))
                    )
                )
            ]
            summary = format_ui_action_summary(applicable)
            if len(applicable) != len(ui_actions):
                if not applicable:
                    turn.presentation = "clarify"
                guidance = (
                    "Open a widget first, then apply the change."
                    if not body.active_widgets
                    else "Open the chart you want to customize and try again."
                )
                summary = (summary + " " if summary else "") + guidance
            ui_actions = applicable
            used_fallback = False
            confidence = 1.0
        elif (
            credit_intent != "NONE"
            and not used_fallback
            and agent.dashboard in {"customer-360", "credit"}
        ):
            if not demo_mode and (
                not can_access_report("customer")
                or (body.cif and not can_access_customer(body.cif))
            ):
                return jsonify(
                    {"message": "Your role does not have access to customer reports."}
                ), 403
            from app.services.credit_widget import credit_widget_assessment

            assess = demo_credit_assessment if demo_mode else credit_widget_assessment
            credit_assessment = assess(
                clean,
                body.conversation_history,
                body.cif or None,
                reporting_date.isoformat(),
            )
            from app.services.risk_review import risk_review

            review = risk_review(credit_assessment)
            credit_assessment["risk"] = review
            credit_assessment["focus"] = "risk" if credit_intent == "REPAYMENT_RISK" else "credit"
            summary = (
                review["summary"]
                if credit_intent == "REPAYMENT_RISK"
                else credit_assessment["explanation"]
            )
            if credit_intent == "REPAYMENT_RISK":
                trace.append(
                    LangGraphStep(
                        node="repayment_risk",
                        status="ok",
                        detail="Reviewed payment evidence, obligations, expenses and income stress",
                    )
                )
            mode = "conversation"
            trace.append(
                LangGraphStep(
                    node="credit_assessment",
                    status="ok",
                    detail="Credit evidence checked where authorized; verification and human review required",
                )
            )
            ui_actions = []
        elif datasets:
            _emit({"type": "stage", "stage": "retrieved", "label": "Information retrieved", "detail": f"Live reporting query returned {len(datasets)} dataset(s)."})
            ready = sum(
                data["source"] in (REPORT_SOURCES | {"partial"}) for data in datasets.values()
            )
            trace.append(
                LangGraphStep(
                    node="reporting",
                    status="ok" if ready else "fallback",
                    detail=f"{ready} of {len(datasets)} metrics returned from the configured reporting database",
                )
            )
            summary, narrated = conversational_reply(
                clean,
                datasets,
                ui_actions=ui_actions,
                dashboard_id=body.dashboard_id,
                narrate=body.narrate and not settings.demo_only,
            )
            trace.append(
                LangGraphStep(
                    node="answer",
                    status="ok",
                    detail="Qwen phrasing with verified facts"
                    if narrated
                    else "Answered directly from approved results",
                )
            )
        elif widget_ids:
            summary = "No results were returned. Check that the reporting database is available."
        elif needs_metric_clarification:
            if filter_notes:
                summary = "I could not apply the requested view."
            summary = (
                summary
                or "I couldn’t match that data request to an approved report. Name the metric to use, then tell me how you want to filter, rank, or chart it."
            )
        elif is_conversational and not used_fallback:
            summary, narrated = open_ended_banking_reply(
                data_prompt or body.prompt,
                body.dashboard_id,
                reporting_date.isoformat(),
                history=body.conversation_history,
                allow_model=body.narrate and settings.agent_llm_enabled,
            )
            unavailable = summary.startswith(
                ("The language model did not", "I cannot verify", "I couldn’t verify")
            )
            if narrated:
                summary += "\n\nGeneral AI explanation. No customer records were retrieved. Verify against your bank’s current policy."
            if ui_actions:
                summary = format_ui_action_summary(ui_actions) + "\n\n" + summary
            trace.append(
                LangGraphStep(
                    node="answer",
                    status="fallback" if unavailable else "ok",
                    detail=(
                        "General explanation by "
                        + settings.llm_answer_model
                        + ". No report data supplied."
                    )
                    if narrated
                    else (
                        "No verified answer was available."
                        if unavailable
                        else "Local banking glossary and guidance. No report data retrieved."
                    ),
                )
            )

        if filter_notes or scope_notes or date_notes:
            summary += " " + " ".join([*scope_notes, *date_notes, *filter_notes])

        if demo_mode:
            summary = summary.replace("live Oracle", "synthetic").replace(
                "Oracle", "the synthetic database"
            )
            if not summary.startswith("Synthetic Demo Data"):
                summary = "Synthetic Demo Data · " + summary
        elif settings.reporting_backend == "postgres" and datasets:
            summary = summary.replace("live Oracle", "the reporting snapshot").replace(
                "Oracle", "the reporting snapshot"
            )
        if any(d.get("scope_note") for d in datasets.values()):
            summary += " " + " ".join(
                dict.fromkeys(d["scope_note"] for d in datasets.values() if d.get("scope_note"))
            )
        for data in datasets.values():
            data["analysis_measure"] = data.get("primary_measure") or REPORT_MEASURES.get(
                data.get("tool")
            )
        dynamic_retrieval = None
        if (
            settings.mcp_enabled
            and not demo_mode
            and not credit_assessment
            and not (pure_ui_command and ui_actions)
        ):
            from app.mcp.orchestrator import (
                run_multi_agent_retrieval,
                should_run_dynamic_retrieval,
            )

            if should_run_dynamic_retrieval(
                body.prompt,
                dashboard_id=agent.dashboard,
                needs_clarification=needs_metric_clarification,
                is_conversational=is_conversational,
                has_datasets=bool(datasets),
                has_widget_ids=bool(widget_ids),
                has_ui_actions=bool(ui_actions),
                used_fallback=used_fallback,
            ):
                operator = current_staff() or {}
                caller_ctx = {
                    "user": operator.get("username") or "staff",
                    "roles": list(operator.get("roles") or ()),
                    "allowed_cifs": list(operator.get("allowed_cifs") or ()),
                    "request_id": secrets.token_hex(8),
                    "snapshot_id": "",
                    "skill_id": agent.dashboard,
                    "dashboard_id": agent.dashboard,
                    "as_of_date": reporting_date.isoformat(),
                    "cif": body.cif or "",
                    "conversation_summary": " | ".join(
                        str(t.get("content") or "")[:90]
                        for t in (body.conversation_history or [])[-3:]
                        if t.get("role") == "user"
                    ),
                }
                dynamic_retrieval = run_multi_agent_retrieval(
                    prompt=body.prompt,
                    dashboard_id=agent.dashboard,
                    as_of_date=reporting_date.isoformat(),
                    caller_ctx=caller_ctx,
                    conversation_history=body.conversation_history,
                    emit=_emit,
                )
                if dynamic_retrieval:
                    summary = dynamic_retrieval["summary"]
                    turn.choices = dynamic_retrieval["choices"] or turn.choices
                    turn.presentation = "chat"
                    needs_metric_clarification = False
                    if re.search(
                        r"(?i)\b(?:find|search|look ?up)\s+(?:the\s+)?(?:branch|rm|relationship manager)\s+[A-Za-z]"
                        r"|\b(?:how many|total number of|count of)\s+(?:branches|active loans|loans|customers|rms|relationship managers|accounts)\b",
                        body.prompt,
                    ) and int(dynamic_retrieval.get("part_count") or 1) == 1:
                        datasets = {}
                        widget_ids = []
                    elif int(dynamic_retrieval.get("part_count") or 1) >= 2 and not (
                        datasets and re.search(r"(?i)\bshow\b", body.prompt)
                    ):
                        datasets = {}
                        widget_ids = []
                    mode = dynamic_retrieval["mode"]
                    trace = [t for t in trace if t.node != "answer"] + dynamic_retrieval["trace"]
                    confidence = 0.9 if dynamic_retrieval["verdict"] == "PASS" else 0.72

        introspection_meta = None
        if settings.mcp_enabled and settings.introspection_enabled and not demo_mode and not dynamic_retrieval:
            from app.mcp.introspection import run_mcp_introspection

            operator = current_staff() or {}
            caller_ctx = {
                "user": operator.get("username") or "staff",
                "roles": list(operator.get("roles") or ()),
                "allowed_cifs": list(operator.get("allowed_cifs") or ()),
                "request_id": secrets.token_hex(8),
                "skill_id": agent.dashboard,
                "dashboard_id": agent.dashboard,
                "as_of_date": reporting_date.isoformat(),
                "cif": body.cif or "",
                "snapshot_id": next(
                    (
                        str(d["snapshot_id"])
                        for d in datasets.values()
                        if d.get("snapshot_id")
                    ),
                    "",
                ),
                "conversation_summary": " | ".join(
                    str(t.get("content") or "")[:90]
                    for t in (body.conversation_history or [])[-3:]
                    if t.get("role") == "user"
                ),
            }
            introspection_meta = run_mcp_introspection(
                prompt=body.prompt,
                specialist_id=agent.dashboard,
                widget_ids=widget_ids,
                credit_intent=credit_intent,
                ui_actions=ui_actions,
                datasets=datasets,
                credit_assessment=credit_assessment,
                summary=summary,
                caller_ctx=caller_ctx,
                as_of_date=reporting_date.isoformat(),
                cif=body.cif or "",
                emit=_emit,
            )
            trace.extend(introspection_meta["steps"])
        elif dynamic_retrieval:
            introspection_meta = {
                "verdict": dynamic_retrieval["verdict"],
                "servers": dynamic_retrieval.get("servers") or [
                    "mcp-gateway",
                    "mcp-retrieval",
                    "mcp-query-planner",
                    "mcp-oracle-search",
                    "mcp-reporting",
                    "mcp-verification",
                ],
                "connector_mode": dynamic_retrieval["connector_mode"],
                "elapsed_ms": dynamic_retrieval["elapsed_ms"],
            }
        # Record the operation without saving free-form text or client-provided demo traffic.
        audit_ref = None
        try:
            from app.db.models import DashboardAuditLog
            from app.db.session import SessionLocal

            if not demo_mode:
                run_id = secrets.token_hex(16)
                operator = current_staff()

                def pseudonym(value):
                    if not value:
                        return ""
                    key = app.secret_key
                    return hmac.digest(
                        key.encode() if isinstance(key, str) else key, value.encode(), "sha256"
                    ).hex()

                audit = {
                    "ref": run_id,
                    "staff_id": (operator or {}).get("id"),
                    "mode": mode,
                    "specialist": agent.dashboard,
                    "retriever": agent.version,
                    "date": reporting_date.isoformat(),
                    "credit": credit_intent,
                    "steps": [[step.node, step.status] for step in trace],
                    "sources": sorted({str(data.get("source")) for data in datasets.values()}),
                    "snapshots": sorted(
                        {
                            str(data["snapshot_id"])
                            for data in datasets.values()
                            if data.get("snapshot_id")
                        }
                    ),
                }
                if credit_assessment:
                    audit.update(
                        source_mode=credit_assessment.get("source_mode"),
                        policy=credit_assessment.get("policy_id"),
                        policy_version=credit_assessment.get("policy_version"),
                    )
                if introspection_meta:
                    audit.update(
                        mcp_verdict=introspection_meta.get("verdict"),
                        mcp_servers=introspection_meta.get("servers"),
                        mcp_connector=introspection_meta.get("connector_mode"),
                        introspection_ms=introspection_meta.get("elapsed_ms"),
                    )
                with SessionLocal.begin() as db:
                    db.add(
                        DashboardAuditLog(
                            thread_id=pseudonym("thread/" + body.thread_id),
                            dashboard_id=body.dashboard_id,
                            cif=pseudonym("customer/" + body.cif) if body.cif else "",
                            prompt=json.dumps(audit, separators=(",", ":")),
                            matched_widgets=",".join(widget_ids)[:500],
                            used_fallback=used_fallback,
                        )
                    )
                audit_ref = run_id
        except Exception:
            app.logger.warning("Audit record unavailable for dashboard %s", body.dashboard_id)
            if settings.app_env in {"production", "workstation"} and (
                datasets or credit_assessment
            ):
                return jsonify(
                    message="The audit store is unavailable. No report was released. Retry after service is restored."
                ), 503

        response = jsonify(
            AssistantQueryResponse(
                audit_ref=audit_ref,
                widget_ids=widget_ids,
                used_fallback=used_fallback,
                confidence=confidence,
                summary=summary,
                thread_id=body.thread_id,
                model=agent.version,
                agent=agent.info(
                    "local fallback"
                    if any(t.node == "qwen_route" and t.status == "fallback" for t in trace)
                    else "complete"
                ),
                context=turn.context(),
                choices=turn.choices,
                presentation=turn.presentation,
                demo=demo_mode,
                mode=mode,
                trace=trace,
                datasets=datasets,
                ui_actions=ui_actions,
                custom_widgets=custom_widgets,
                credit_assessment=credit_assessment,
                as_of_date=reporting_date,
            ).model_dump(mode="json")
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    return app


app = create_app()

if __name__ == "__main__":
    import os

    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8001")))
