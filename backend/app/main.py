from __future__ import annotations

import re
from datetime import date, timedelta

from flask import Flask, jsonify, request
from flask_cors import CORS
from pydantic import ValidationError

from app.agents.assistant_graph import run_assistant_graph_full
from app.auth import init_keycloak_auth, require_auth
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
from app.services.customer_repository import parse_iso_date
from app.services.oracle_intelligence import (
    answer_with_dynamic_sql,
    find_relevant_tables,
    format_schema_context,
    schema_summary,
)
from app.services.oracle_service import check_oracle, execute_approved_query, is_oracle_configured
from app.services.redis_cache import check_redis
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS


def create_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = settings.flask_secret_key
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    CORS(app, resources={r"/api/*": {"origins": origins}}, supports_credentials=True)

    init_keycloak_auth(app)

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
        payload = HealthResponse(
            status="ok",
            mode=settings.app_env,
            services={
                "postgres": check_postgres(),
                "redis": check_redis(),
                "oracle": check_oracle(),
                "llm": settings.llm_model,
                "embedding": settings.embedding_model,
                "auth": "keycloak-enabled" if settings.auth_enabled else "dev-bypass",
            },
        )
        return jsonify(payload.model_dump())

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
    def oracle_schema_info():
        return jsonify(schema_summary())

    @app.get("/api/query-registry")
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
        if not is_oracle_configured():
            if id_type == "account_no":
                return jsonify({"resolved": False, "message": "Oracle is required to resolve account numbers."}), 503
            return jsonify({"resolved": True, "cust_no": identifier, "source": "mock-fallback",
                            "verified": False, "profile": None, "as_of_date": as_of_date})
        if id_type == "account_no":
            try:
                matches = execute_approved_query("ACCOUNT_CUSTOMER", {"account_no": identifier})
            except Exception:
                return jsonify({"resolved": False, "message": "The account lookup could not reach Oracle."}), 503
            if len(matches) != 1 or not matches[0]["cust_no"]:
                return jsonify({"resolved": False, "message": "No unique customer matched that account."}), 404
            cust_no = str(matches[0]["cust_no"])
        else:
            cust_no = identifier
        profile = fetch_customer_profile(cust_no, as_of_date)
        if profile["source"] != "oracle-thin":
            return jsonify({"resolved": False, "message": "The customer lookup could not reach Oracle."}), 503
        if not profile["rows"]:
            return jsonify({"resolved": False, "message": "No customer matched that identifier."}), 404
        return jsonify({"resolved": True, "verified": True, "cust_no": cust_no,
                        "source": profile["source"], "profile": profile["rows"][0], "as_of_date": as_of_date})

    @app.get("/api/customers/<cust_no>/profile")
    @require_auth()
    def customer_profile(cust_no: str):
        from app.services.customer_repository import fetch_customer_profile

        return jsonify(fetch_customer_profile(cust_no, request.args.get("as_of_date", "2025-12-31")))

    @app.get("/api/customers/<cust_no>/accounts")
    @require_auth()
    def customer_accounts(cust_no: str):
        from app.services.customer_repository import fetch_customer_accounts

        return jsonify(fetch_customer_accounts(cust_no, request.args.get("as_of_date", "2025-12-31")))

    @app.get("/api/customers/<cust_no>/loans")
    @require_auth()
    def customer_loans(cust_no: str):
        from app.services.customer_repository import fetch_customer_loans

        return jsonify(fetch_customer_loans(cust_no, request.args.get("as_of_date", "2025-12-31")))

    @app.get("/api/customers/<cust_no>/kpis")
    @require_auth()
    def customer_kpis(cust_no: str):
        from app.services.customer_repository import fetch_customer_kpis

        return jsonify(fetch_customer_kpis(cust_no, request.args.get("as_of_date", "2025-12-31")))

    @app.get("/api/customers/<cust_no>/summary")
    @require_auth()
    def customer_summary(cust_no: str):
        from app.services.customer_summary import fetch_customer_summary

        return jsonify(fetch_customer_summary(cust_no, request.args.get("as_of_date", "2025-12-31")))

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
        return jsonify(
            fetch_customer_dataset(cust_no, request.args.get("as_of_date", "2025-12-31"), resource)
        )

    @app.get("/api/dashboards/<dashboard_id>/metrics")
    def dashboard_metrics(dashboard_id):
        ids = DASHBOARD_ALL_WIDGETS.get(dashboard_id)
        if ids is None:
            return jsonify({"message": "Unknown dashboard."}), 404
        catalog = metric_catalog()
        return jsonify({"metrics": [
            {
                "id": wid,
                "title": wid.split("-", 1)[1].replace("-", " ").title(),
                **catalog.get(wid, {}),
            } for wid in ids
        ]})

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
        reporting_date = body.as_of_date
        start_date = None
        dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", body.prompt)
        if dates:
            try:
                reporting_date = date.fromisoformat(dates[-1])
                if len(dates) == 2 and re.search(r"\b(from|between)\b", body.prompt, re.I):
                    start_date = date.fromisoformat(dates[0])
                    if not 0 <= (reporting_date - start_date).days <= 730:
                        return jsonify({"message": "Choose an ordered reporting range of up to two years."}), 400
            except ValueError:
                return jsonify({"message": "That reporting date is invalid. Use YYYY-MM-DD."}), 400
        elif body.previous_metric_ids and re.search(r"\b(previous|last) month\b", body.prompt, re.I):
            if reporting_date.year > 1:
                reporting_date = reporting_date.replace(day=1) - timedelta(days=1)
        else:
            year = re.search(r"\b(?:in|for|during|calendar year)\s+(20\d{2})\b", body.prompt, re.I)
            if year:
                reporting_date = date(int(year.group(1)), 12, 31)
        ui_actions: list[dict] = []
        custom_widgets: list[dict] = []
        mode = "analytics"
        needs_dynamic_sql = False
        is_conversational = False
        pure_ui_command = False
        data_prompt = body.prompt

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
            needs_dynamic_sql = graph_out["needs_dynamic_sql"]
            is_conversational = graph_out["is_conversational"]
            pure_ui_command = graph_out["pure_ui_command"]
            data_prompt = graph_out["data_prompt"]

        datasets = metric_results(
            widget_ids, body.cif, reporting_date.isoformat(),
            demo=demo_mode or body.demo, start_date=start_date,
        )

        # Safe dynamic read-only SQL fallback for out-of-scope banking questions
        if needs_dynamic_sql and not demo_mode and not body.demo and not datasets:
            custom_ds, sql_used, sql_err = answer_with_dynamic_sql(
                data_prompt or body.prompt,
                body.cif,
                reporting_date,
                body.dashboard_id,
                widget_index=len(body.active_widgets) + 1,
            )
            if custom_ds is not None:
                custom_widgets.append(custom_ds)
                datasets[custom_ds["id"]] = custom_ds
                trace.append(LangGraphStep(
                    node="dynamic_sql",
                    status="ok",
                    detail=f"Executed validated read-only query ({len(custom_ds['rows'])} row(s))",
                ))
                mode = "custom-sql"
            elif sql_err:
                trace.append(LangGraphStep(
                    node="dynamic_sql",
                    status="fallback",
                    detail=sql_err[:140],
                ))

        customer_context: dict | None = None
        if not demo_mode and not body.demo and is_oracle_configured() and not pure_ui_command and len(widget_ids) < 5:
            try:
                from app.services.customer_summary import fetch_customer_summary

                cs = fetch_customer_summary(body.cif, reporting_date.isoformat())
                prof = cs.get("profile") or {}
                m = cs.get("metrics") or {}
                customer_context = {
                    "segment": prof.get("business_segment"),
                    "branch": prof.get("branch_name") or prof.get("cif_branch"),
                    "kyc_status": "Verified" if str(prof.get("kyc_details") or "").upper() == "V" else prof.get("kyc_details"),
                    "credit_bureau_score_in_oracle": prof.get("credit_rating"),
                    "risk_rating": m.get("risk_rating") or prof.get("risk_rating") or prof.get("risk_profile"),
                    "tenure_years": m.get("tenure_years"),
                    "deposits_total_lcy": m.get("deposits_total"),
                    "loans_total_lcy": m.get("loans_total"),
                    "net_position_lcy": m.get("net_position"),
                    "revenue_ytd_lcy": m.get("total_revenue"),
                    "net_cash_flow_ytd_lcy": m.get("net_cash_flow"),
                    "products_count": m.get("products_count"),
                    "accounts_count": m.get("accounts_count"),
                    "loans_count": m.get("loans_count"),
                    "delinquent_loans_count": m.get("delinquent_count"),
                }
            except Exception:
                customer_context = None

        if pure_ui_command and ui_actions:
            summary = format_ui_action_summary(ui_actions)
            used_fallback = False
            confidence = 1.0
        elif datasets:
            ready = sum(data["source"] in {"oracle-thin", "partial"} for data in datasets.values())
            trace.append(LangGraphStep(
                node="oracle", status="ok" if ready else "fallback",
                detail=f"{ready} of {len(datasets)} metrics returned from an Oracle query",
            ))
            summary, narrated = conversational_reply(
                body.prompt,
                datasets,
                history=body.conversation_history,
                ui_actions=ui_actions,
                dashboard_id=body.dashboard_id,
                customer_context=customer_context,
            )
            trace.append(LangGraphStep(
                node="answer", status="ok",
                detail="Narrated with Oracle-backed Qwen synthesis" if narrated else "Answered directly from Oracle rows",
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
            else:
                summary += " Ask me to recolor any chart, change chart types, or compare another metric."
        elif is_conversational and not used_fallback:
            relevant_tbls = find_relevant_tables(data_prompt or body.prompt, limit=6)
            schema_ctx = format_schema_context(relevant_tbls)
            summary, narrated = open_ended_banking_reply(
                data_prompt or body.prompt,
                body.dashboard_id,
                body.cif,
                reporting_date.isoformat(),
                history=body.conversation_history,
                customer_context=customer_context,
                schema_context=schema_ctx,
            )
            if ui_actions:
                summary = format_ui_action_summary(ui_actions) + "\n\n" + summary
            trace.append(LangGraphStep(
                node="answer",
                status="ok" if narrated else "fallback",
                detail="Open-ended Qwen banking answer" if narrated else "Fallback guidance",
            ))

        # Best-effort audit record in Postgres (never blocks response)
        try:
            from app.db.models import DashboardAuditLog
            from app.db.session import SessionLocal

            with SessionLocal.begin() as db:
                db.add(DashboardAuditLog(
                    thread_id=body.thread_id[:128],
                    dashboard_id=body.dashboard_id,
                    cif=body.cif[:64],
                    prompt=re.sub(r"\b\d{8,}\b", "[id]", body.prompt[:500]),
                    matched_widgets=",".join([*widget_ids, *(cw["id"] for cw in custom_widgets)])[:500],
                    used_fallback=used_fallback,
                ))
        except Exception:
            pass

        return jsonify(AssistantQueryResponse(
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
            as_of_date=reporting_date,
        ).model_dump(mode="json"))

    return app


app = create_app()

if __name__ == "__main__":
    import os

    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8001")))
