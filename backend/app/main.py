from __future__ import annotations

import re
import secrets

from flask import Flask, g, jsonify, request
from flask_cors import CORS
from pydantic import ValidationError

from app.agents.assistant_graph import run_assistant_graph_full
from app.auth import can_access_customer, can_access_report, init_keycloak_auth, require_auth
from app.config import settings
from app.db.session import check_postgres
from app.schemas.assistant import (
    AssistantQueryRequest,
    AssistantQueryResponse,
    HealthResponse,
    LangGraphStep,
)
from app.services.banking_metrics import metric_catalog, metric_results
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
    execute_approved_query,
    is_reporting_configured,
)
from app.services.redis_cache import check_redis
from app.services.reporting_store import (
    CURRENT_SNAPSHOT,
    REPORT_SOURCES,
    reporting_status,
    snapshot_info,
    source_label,
)
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, DASHBOARD_SCOPES

_DEVELOPMENT_SESSION_KEY = secrets.token_urlsafe(48)
WIDGET_ACTIONS = {
    "set_widget_color", "set_all_colors", "set_series_color", "set_palette", "set_gradient",
    "set_chart_type", "set_chart_option", "set_widget_size", "rename_widget", "remove_widget",
}


def create_app() -> Flask:
    configured_session_key = settings.flask_secret_key
    strong_session_key = len(configured_session_key) >= 32 and configured_session_key != "dev-change-me-in-production"
    if settings.app_env == "production" and (
        not settings.auth_enabled or not strong_session_key
    ):
        raise RuntimeError("Production requires SSO and a deployment-specific Flask session key.")
    app = Flask(__name__)
    app.secret_key = configured_session_key if strong_session_key else _DEVELOPMENT_SESSION_KEY
    app.config.update(MAX_CONTENT_LENGTH=128 * 1024, SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=settings.app_env == "production")
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    CORS(app, resources={r"/api/*": {"origins": origins}}, supports_credentials=True)

    init_keycloak_auth(app)

    @app.before_request
    def pin_reporting_snapshot():
        if settings.reporting_backend == 'postgres' and not request.path.startswith('/api/auth/'):
            try:
                g.reporting_token = CURRENT_SNAPSHOT.set(snapshot_info())
            except Exception:
                pass

    @app.teardown_request
    def release_reporting_snapshot(_error):
        token = g.pop('reporting_token', None)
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
        reporting = reporting_status()
        payload = HealthResponse(
            status="ok",
            mode=settings.app_env,
            services={
                "postgres": check_postgres(),
                "redis": check_redis(),
                "oracle": check_oracle(),
                "reporting_backend": settings.reporting_backend,
                "reporting": 'connected (PostgreSQL snapshot)' if reporting.get('available') else (reporting.get('message', 'Oracle reporting selected')),
                "snapshot_at": reporting.get('snapshot_at', ''),
                "llm": settings.llm_model,
                "embedding": settings.embedding_model,
                "auth": "keycloak-enabled" if settings.auth_enabled else "dev-bypass",
            },
        )
        return jsonify(payload.model_dump())

    @app.get('/api/reporting/status')
    @require_auth()
    def local_reporting_status():
        response = jsonify(reporting_status())
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get("/api/health/oracle")
    def health_oracle():
        return jsonify({"service": "oracle", "status": check_oracle()})

    @app.get("/api/health/postgres")
    def health_postgres():
        return jsonify({"service": "postgres", "status": check_postgres()})

    @app.get("/api/health/redis")
    def health_redis():
        return jsonify({"service": "redis", "status": check_redis()})

    @app.get("/api/health/model")
    def health_model():
        from app.services.model_service import check_embedding_health, check_llm_health

        return jsonify(
            {
                "service": "model",
                "llm": check_llm_health(),
                "embedding": check_embedding_health(),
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

        if id_type not in {"cif", "account_no"} or not re.fullmatch(r"(?=.*[0-9])[A-Za-z0-9-]{1,64}", identifier):
            return jsonify({"resolved": False, "message": "Enter a unique identifier: CIF or account number."}), 400
        if id_type == "cif" and not can_access_customer(identifier):
            return jsonify({"resolved": False, "message": "No customer matched that identifier."}), 404
        if not is_reporting_configured():
            if id_type == "account_no":
                return jsonify({"resolved": False, "message": "The reporting database is required to resolve account numbers."}), 503
            return jsonify({"resolved": True, "cust_no": identifier, "source": "mock-fallback",
                            "verified": False, "profile": None, "as_of_date": as_of_date})
        if id_type == "account_no":
            try:
                matches = execute_approved_query("ACCOUNT_CUSTOMER", {"account_no": identifier})
            except Exception:
                return jsonify({"resolved": False, "message": "The account lookup could not reach the reporting database."}), 503
            if len(matches) != 1 or not matches[0]["cust_no"]:
                return jsonify({"resolved": False, "message": "No unique customer matched that account."}), 404
            cust_no = str(matches[0]["cust_no"])
        else:
            cust_no = identifier
        if not can_access_customer(cust_no):
            return jsonify({"resolved": False, "message": "No customer matched that identifier."}), 404
        profile = fetch_customer_profile(cust_no, as_of_date)
        if profile["source"] not in REPORT_SOURCES:
            return jsonify({"resolved": False, "message": "The customer lookup could not reach the reporting database."}), 503
        if not profile["rows"]:
            return jsonify({"resolved": False, "message": "No customer matched that identifier."}), 404
        return jsonify({"resolved": True, "verified": True, "cust_no": cust_no,
                        "source": profile["source"], "profile": profile["rows"][0], "as_of_date": as_of_date})

    @app.get("/api/customers/<cust_no>/profile")
    @require_auth()
    def customer_profile(cust_no: str):
        from app.services.customer_repository import fetch_customer_profile

        return customer_response(cust_no, fetch_customer_profile)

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
        response = jsonify(fetch(cust_no, request.args.get("as_of_date", "2025-12-31"), *args))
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
    def dashboard_metrics(dashboard_id):
        ids = DASHBOARD_ALL_WIDGETS.get(dashboard_id)
        if ids is None:
            return jsonify({"message": "Unknown dashboard."}), 404
        catalog = metric_catalog()
        scope, scope_label = DASHBOARD_SCOPES.get(dashboard_id, ("bank", "Bank-wide"))
        return jsonify({
            "dashboard_id": dashboard_id,
            "scope": scope,
            "scope_label": scope_label,
            "metrics": [
                {
                    "id": wid,
                    "title": wid.split("-", 1)[1].replace("-", " ").title(),
                    **catalog.get(wid, {}),
                } for wid in ids
            ],
        })

    @app.get("/api/dashboards/<dashboard_id>/overview")
    @require_auth()
    def dashboard_overview(dashboard_id: str):
        ids = DASHBOARD_ALL_WIDGETS.get(dashboard_id)
        if ids is None:
            return jsonify({"message": "Unknown dashboard."}), 404
        try:
            as_of_date = parse_iso_date(request.args.get("as_of_date")).isoformat()
        except ValueError:
            return jsonify({"message": "Use an as-of date in YYYY-MM-DD format."}), 400
        if request.args.get("demo", "").lower() in {"1", "true", "yes"}:
            response = jsonify({
                "dashboard_id": dashboard_id,
                "as_of_date": as_of_date,
                "source": "demo",
                "datasets": {},
            })
            response.headers["Cache-Control"] = "no-store"
            return response
        catalog = metric_catalog()
        allowed = [wid for wid in ids if can_access_report(catalog[wid]["scope"])]
        if not allowed:
            return jsonify({"message": "Your role does not have access to this dashboard."}), 403
        cif = "bank"
        if dashboard_id == "customer-360":
            requested_cif = request.args.get("cif", "").strip()
            if not re.fullmatch(r"(?=.*[0-9])[A-Za-z0-9-]{1,64}", requested_cif):
                return jsonify({"message": "Enter a valid customer number."}), 400
            if not can_access_customer(requested_cif):
                return jsonify({"message": "No customer matched that identifier."}), 404
            cif = requested_cif
        elif dashboard_id == "rm":
            requested_cif = request.args.get("cif", "").strip()
            if requested_cif and re.fullmatch(r"(?=.*[0-9])[A-Za-z0-9-]{1,64}", requested_cif) and can_access_customer(requested_cif):
                cif = requested_cif
            else:
                allowed = [wid for wid in allowed if wid == "rm-all-performance"]
        datasets = metric_results(allowed, cif, as_of_date, demo=False)
        ready = any(data.get("source") in REPORT_SOURCES for data in datasets.values())
        response = jsonify({
            "dashboard_id": dashboard_id,
            "as_of_date": as_of_date,
            "source": source_label() if ready else "unavailable",
            "datasets": datasets,
        })
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/api/assistant/query")
    @require_auth()
    def assistant_query():
        return handle_assistant_query(demo_mode=False)

    @app.post("/api/assistant/demo")
    def assistant_demo():
        return handle_assistant_query(demo_mode=True)

    def handle_assistant_query(demo_mode: bool):
        try:
            body = AssistantQueryRequest.model_validate(request.get_json(silent=True) or {})
        except ValidationError as exc:
            return jsonify({"error": "Invalid request payload", "details": exc.errors(include_context=False, include_input=False)}), 400

        if not re.fullmatch(r"(?=.*[0-9])[A-Za-z0-9-]{1,64}", body.cif):
            return jsonify({"message": "Enter a valid customer number."}), 400
        if not (demo_mode or body.demo) and not can_access_customer(body.cif):
            return jsonify({"message": "No customer matched that identifier."}), 404
        date_cond = parse_date_condition(
            body.prompt,
            body.as_of_date,
            has_previous=bool(body.previous_metric_ids),
        )
        if date_cond.error:
            return jsonify({"message": date_cond.error}), 400
        reporting_date = date_cond.as_of_date
        start_date = date_cond.start_date
        ui_actions: list[dict] = []
        custom_widgets: list[dict] = []
        mode = "analytics"
        needs_metric_clarification = False
        is_conversational = False
        pure_ui_command = False
        data_prompt = body.prompt
        credit_intent = "NONE"
        credit_assessment = None

        if body.metric_ids:
            allowed = DASHBOARD_ALL_WIDGETS[body.dashboard_id]
            if any(wid not in allowed for wid in body.metric_ids):
                return jsonify({"message": "The selected metric is outside this dashboard."}), 400
            widget_ids = list(dict.fromkeys(body.metric_ids))
            used_fallback, confidence, summary, trace = False, 1.0, "", []
        else:
            graph_out = run_assistant_graph_full(
                prompt=body.prompt,
                dashboard_id=body.dashboard_id,
                cif=body.cif,
                thread_id=body.thread_id,
                force_fallback=body.force_fallback,
                previous_metric_ids=body.previous_metric_ids,
                active_widgets=body.active_widgets,
            )
            widget_ids = graph_out["widget_ids"]
            used_fallback = graph_out["used_fallback"]
            confidence = graph_out["confidence"]
            summary = graph_out["summary"]
            trace = graph_out["trace"]
            ui_actions = graph_out["ui_actions"]
            mode = graph_out["mode"]
            needs_metric_clarification = graph_out["needs_metric_clarification"]
            is_conversational = graph_out["is_conversational"]
            pure_ui_command = graph_out["pure_ui_command"]
            data_prompt = graph_out["data_prompt"]
            credit_intent = graph_out.get("credit_intent", "NONE")

        catalog = metric_catalog()
        scope_notes = []
        bank_wide = bool(re.search(r"\b(?:bank[ -]wide|across (?:the|our) (?:whole )?bank|the entire bank)\b", body.prompt, re.I))
        customer_only = bool(re.search(r"\b(?:the selected|this|this selected)\s+customer(?:'s)?\b", body.prompt, re.I))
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
        if not (demo_mode or body.demo):
            if any(not can_access_report(catalog[wid]["scope"]) for wid in widget_ids):
                return jsonify({"message": "Your role does not have access to one or more requested reports."}), 403
        datasets = metric_results(
            widget_ids, body.cif, reporting_date.isoformat(),
            demo=demo_mode or body.demo, start_date=start_date,
            expanded_rankings=needs_full_ranking(body.prompt),
        )
        before_msgs = {wid: data.get("message") for wid, data in datasets.items()}
        datasets = filter_datasets_by_date_condition(datasets, date_cond)
        date_notes = [
            data["message"]
            for wid, data in datasets.items()
            if data.get("message") and data.get("message") != before_msgs.get(wid)
            and str(data["message"]).startswith("Filtered ")
        ]

        custom_widgets, filter_notes = customize_datasets(body.prompt, datasets)
        strict_custom = bool(
            re.search(
                r"\b(?:where|filter(?:ed)?\s+(?:to|by)|"
                r"(?:custom|new|separate)\s+(?:(?:horizontal|stacked|bar|line|pie|donut)\s+)*(?:widget|view|table|chart)|"
                r"by\s+(?:agents?|tellers?|devices?|regions?|districts?|age|gender|countries))\b",
                body.prompt,
                re.I,
            )
        )
        if datasets and requests_custom_view(body.prompt) and filter_notes and strict_custom:
            named_ids = {widget["base_metric_id"] for widget in custom_widgets}
            datasets = {wid: data for wid, data in datasets.items() if wid in named_ids}
            widget_ids = [wid for wid in widget_ids if wid in named_ids]
            if not datasets:
                needs_metric_clarification = True
        if custom_widgets:
            for widget in custom_widgets:
                datasets[widget.pop("base_metric_id")] = widget
            datasets = {data.get("id", wid): data for wid, data in datasets.items()}
            trace.append(LangGraphStep(
                node="custom_view", status="ok",
                detail=f"Built {len(custom_widgets)} views from approved Oracle results",
            ))
            mode = "custom-view"

        if needs_metric_clarification and not datasets and not widget_ids:
            ui_actions = [action for action in ui_actions if action["type"] not in WIDGET_ACTIONS]

        if pure_ui_command and ui_actions:
            active = {widget.get(key) for widget in body.active_widgets for key in ("id", "metric_id", "tile_id")}
            applicable = [
                action for action in ui_actions
                if action["type"] not in WIDGET_ACTIONS or (
                    body.active_widgets and (
                        action.get("scope") != "widgets" or active.intersection(action.get("target_ids", []))
                    )
                )
            ]
            summary = format_ui_action_summary(applicable)
            if len(applicable) != len(ui_actions):
                summary = (summary + " " if summary else "") + "Open the chart you want to customize and try again."
            ui_actions = applicable
            used_fallback = False
            confidence = 1.0
        elif credit_intent != "NONE" and not used_fallback and body.dashboard_id == "customer-360":
            if not (demo_mode or body.demo) and not can_access_report("customer"):
                return jsonify({"message": "Your role does not have access to customer reports."}), 403
            from app.services.credit_widget import credit_widget_assessment
            credit_assessment = credit_widget_assessment(
                body.prompt, body.conversation_history,
                None if demo_mode or body.demo else body.cif, reporting_date.isoformat(),
            )
            summary = credit_assessment['explanation']
            mode = "conversation"
            trace.append(LangGraphStep(
                node="credit_assessment", status="fallback",
                detail="Credit evidence checked where authorized; verification and human review required",
            ))
            ui_actions = []
        elif datasets:
            ready = sum(data["source"] in (REPORT_SOURCES | {"partial"}) for data in datasets.values())
            trace.append(LangGraphStep(
                node="reporting", status="ok" if ready else "fallback",
                detail=f"{ready} of {len(datasets)} metrics returned from the configured reporting database",
            ))
            summary, narrated = conversational_reply(
                body.prompt,
                datasets,
                ui_actions=ui_actions,
                dashboard_id=body.dashboard_id,
                narrate=body.narrate,
            )
            trace.append(LangGraphStep(
                node="answer", status="ok",
                detail="Qwen phrasing with verified facts" if narrated else "Answered directly from approved results",
            ))
        elif widget_ids:
            titles = metric_catalog()
            names = [titles.get(wid, {}).get("title", wid.split("-", 1)[1].replace("-", " ").title())
                     for wid in widget_ids[:4]]
            summary = "I opened " + ", ".join(names) + " for you using the demo data."
            if len(widget_ids) > len(names):
                summary = f"I opened all {len(widget_ids)} demo metrics for this dashboard."
            if ui_actions:
                summary += " " + format_ui_action_summary(ui_actions)
            summary += (
                "\n\nDescriptive analysis. These widgets show the demo snapshot."
                "\n\nPrescriptive next steps. Open a live workspace to confirm the date, scope and result before making a decision."
            )
        elif needs_metric_clarification:
            summary = summary or "I couldn’t match that data request to an approved report. Name the metric to use, then tell me how you want to filter, rank, or chart it."
        elif is_conversational and (demo_mode or body.demo or not body.narrate):
            summary = "Try asking me to show demo accounts and loan position, compare a report, or apply a chart gradient."
        elif is_conversational and not used_fallback:
            summary, narrated = open_ended_banking_reply(
                data_prompt or body.prompt,
                body.dashboard_id,
                reporting_date.isoformat(),
                history=body.conversation_history,
            )
            if ui_actions:
                summary = format_ui_action_summary(ui_actions) + "\n\n" + summary
            trace.append(LangGraphStep(
                node="answer",
                status="ok" if narrated else "fallback",
                detail="Open-ended Qwen banking answer" if narrated else "Fallback guidance",
            ))

        if filter_notes or scope_notes or date_notes:
            summary += " " + " ".join([*scope_notes, *date_notes, *filter_notes])

        # Record the operation without saving free-form text or client-provided demo traffic.
        try:
            from app.db.models import DashboardAuditLog
            from app.db.session import SessionLocal

            if not demo_mode and not body.demo:
                with SessionLocal.begin() as db:
                    db.add(DashboardAuditLog(
                        thread_id=body.thread_id,
                        dashboard_id=body.dashboard_id,
                        cif=body.cif,
                        prompt=mode,
                        matched_widgets=",".join([*widget_ids, *(cw["id"] for cw in custom_widgets)])[:500],
                        used_fallback=used_fallback,
                    ))
        except Exception:
            pass

        response = jsonify(AssistantQueryResponse(
            widget_ids=widget_ids,
            used_fallback=used_fallback,
            confidence=confidence,
            summary=summary,
            thread_id=body.thread_id,
            model=settings.llm_model,
            mode=mode,
            trace=trace,
            datasets=datasets,
            ui_actions=ui_actions,
            custom_widgets=custom_widgets,
            credit_assessment=credit_assessment,
            as_of_date=reporting_date,
        ).model_dump(mode="json"))
        response.headers["Cache-Control"] = "no-store"
        return response

    return app


app = create_app()

if __name__ == "__main__":
    import os

    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8001")))
