"""Standalone Streamable HTTP MCP servers (one process per trust boundary)."""

from __future__ import annotations

import os
from datetime import date
from typing import Any

from flask import Flask, jsonify, request
from sqlalchemy import text

from app.config import settings
from app.mcp.protocol import (
    CONTEXT_HEADER,
    MCP_PROTOCOL_VERSION,
    SIGNATURE_HEADER,
    jsonrpc_error,
    jsonrpc_result,
    tool_text_content,
    verify_context,
)
from app.mcp.registry import MCP_SERVERS, SKILL_REGISTRY, TOOL_REGISTRY, tools_for_server


def _mcp_secret() -> str:
    return settings.mcp_shared_secret or settings.flask_secret_key


def _authorized_for_tool(tool_name: str, caller: dict[str, Any]) -> bool:
    spec = TOOL_REGISTRY[tool_name]
    if not spec.required_roles:
        return True
    return bool(set(caller.get("roles") or ()).intersection(spec.required_roles))


def _can_access_cif(caller: dict[str, Any], cif: str) -> bool:
    roles = set(caller.get("roles") or ())
    return "customer_360_all" in roles or cif in set(caller.get("allowed_cifs") or ())


def _reporting_connector_status() -> dict[str, Any]:
    from app.services.oracle_service import check_oracle, is_oracle_configured
    from app.services.reporting_store import reporting_status

    if settings.reporting_backend == "oracle" and is_oracle_configured():
        oracle_state = check_oracle()
        return {
            "backend": "oracle",
            "connector_mode": "oracle-live",
            "live_oracle_configured": True,
            "status": oracle_state,
            "read_only": True,
        }
    snap = reporting_status()
    return {
        "backend": settings.reporting_backend,
        "connector_mode": "postgres-snapshot",
        "live_oracle_configured": is_oracle_configured(),
        "status": "connected (PostgreSQL reporting copy)" if snap.get("available") else "unavailable",
        "latest_reporting_date": snap.get("latest_reporting_date"),
        "tables": snap.get("tables"),
        "rows": snap.get("rows"),
        "read_only": True,
        "note": "Live Oracle credentials are not mounted in .oracle.local; serving local PostgreSQL copy.",
    }


def _check_data_contracts() -> dict[str, Any]:
    from app.db.session import get_engine
    from app.services.reporting_store import selected_snapshot, uses_postgres

    if not uses_postgres():
        from app.services.oracle_service import execute_readonly_query

        rows = execute_readonly_query(
            """
            SELECT COUNT(*) AS overlap_count FROM (
              SELECT TRIM(account_no) FROM tvmas_account_products
              WHERE (module IS NULL OR UPPER(module) <> 'CL')
                AND (product_category IS NULL OR UPPER(product_category) <> 'LOAN')
              INTERSECT
              SELECT TRIM(account_no) FROM tvmas_account_products_loans
            )
            """,
            timeout_ms=15000,
            max_rows=1,
        )
        overlap = int((rows[0] if rows else {}).get("overlap_count", -1))
        return {
            "ok": overlap == 0,
            "mode": "oracle-live",
            "loan_deposit_overlap_after_filter": overlap,
        }
    info = selected_snapshot(False)
    schema = info["data_schema"]
    engine = get_engine()
    if engine is None:
        return {"ok": False, "error": "postgres_unavailable"}
    with engine.connect() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        overlap = conn.execute(
            text(
                f"""
                SELECT COUNT(*) FROM (
                  SELECT TRIM(account_no) FROM "{schema}".tvmas_account_products
                  WHERE (module IS NULL OR UPPER(module) <> 'CL')
                    AND (product_category IS NULL OR UPPER(product_category) <> 'LOAN')
                  INTERSECT
                  SELECT TRIM(account_no) FROM "{schema}".tvmas_account_products_loans
                ) z
                """
            )
        ).scalar_one()
        table_count = conn.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = :s"
            ),
            {"s": schema},
        ).scalar_one()
    return {
        "ok": overlap == 0 and table_count >= 24,
        "mode": "postgres-snapshot",
        "tables": int(table_count),
        "loan_deposit_overlap_after_filter": int(overlap),
    }


def _dispatch_reporting(tool_name: str, args: dict[str, Any], caller: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    if tool_name == "check_reporting_connector":
        return _reporting_connector_status(), False
    if tool_name == "check_data_contracts":
        data = _check_data_contracts()
        return data, not data.get("ok", False)
    if tool_name == "resolve_customer_context":
        from app.services.context_resolver import _linked_accounts
        from app.services.customer_repository import parse_iso_date
        from app.services.reporting_store import selected_snapshot, using_snapshot

        id_type = str(args.get("id_type") or "")
        identifier = str(args.get("identifier") or "").strip()
        if id_type != "cif" or not identifier:
            return {"error": "Provide id_type='cif' and identifier."}, True
        if not _can_access_cif(caller, identifier):
            return {"error": "forbidden_customer_scope"}, True
        as_of = parse_iso_date(args.get("as_of_date"))
        info = selected_snapshot(False)
        with using_snapshot(info):
            accts = _linked_accounts(identifier, as_of)
        counts: dict[str, int] = {}
        for item in accts.values():
            kind = str(item.get("kind") or "unknown")
            counts[kind] = counts.get(kind, 0) + 1
        return {
            "resolved": True,
            "cust_no_checked": True,
            "as_of_date": as_of.isoformat(),
            "total_accounts": len(accts),
            "accounts_by_kind": counts,
        }, False
    if tool_name == "run_approved_report":
        from app.services.oracle_service import execute_approved_query
        from app.services.query_registry import APPROVED_QUERY_REGISTRY
        from app.services.reporting_store import selected_snapshot, using_snapshot

        qname = str(args.get("tool_name") or "")
        params = args.get("params") if isinstance(args.get("params"), dict) else {}
        spec = APPROVED_QUERY_REGISTRY.get(qname)
        if spec is None:
            return {"error": "unapproved_query_tool"}, True
        if spec.scope == "customer":
            cif = str(params.get("cust_no") or "")
            if not cif or not _can_access_cif(caller, cif):
                return {"error": "forbidden_customer_scope"}, True
        info = selected_snapshot(False) if settings.reporting_backend == "postgres" else None
        with using_snapshot(info):
            rows = execute_approved_query(qname, params)
        return {"tool_name": qname, "row_count": len(rows), "rows": rows[:50]}, False
    if tool_name == "fetch_credit_evidence":
        from app.services.customer_repository import fetch_credit_evidence

        cust_no = str(args.get("cust_no") or "").strip()
        as_of = str(args.get("as_of_date") or date.today().isoformat())
        if not cust_no or not _can_access_cif(caller, cust_no):
            return {"error": "forbidden_customer_scope"}, True
        ev = fetch_credit_evidence(cust_no, as_of)
        return {
            "source": ev.get("source"),
            "as_of_date": ev.get("as_of_date"),
            "flags": ev.get("flags", []),
            "counts": {
                k: len(ev.get(k) or [])
                for k in ("income", "profile_income", "nbs_income", "application_income", "loans", "history")
            },
        }, False
    return {"error": "unsupported_tool"}, True


def _dispatch_credit(tool_name: str, args: dict[str, Any], _caller: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    if tool_name == "get_credit_policy":
        from app.services.credit_policy import load_credit_policy

        return load_credit_policy(), False
    if tool_name == "assess_affordability":
        from app.services.credit_policy import assess_with_policy

        res = assess_with_policy(
            args.get("monthly_income"),
            args.get("existing_obligations"),
            args.get("loan_amount"),
            args.get("annual_rate"),
            args.get("tenure_months"),
        )
        return res, res.get("status") == "INVALID_INPUT"
    if tool_name == "simulate_loan_scenario":
        from app.services.credit_simulation import simulation_assessment

        res = simulation_assessment(str(args.get("prompt") or ""), args.get("history") or [])
        if res is None:
            return {"status": "NOT_A_SIMULATION", "message": "Prefix prompt with 'simulate' or 'assume'."}, True
        return res, res.get("status") == "INVALID_INPUT"
    return {"error": "unsupported_tool"}, True


def _dispatch_ui(tool_name: str, args: dict[str, Any], _caller: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    if tool_name == "list_skills":
        return {
            "skills": [
                {
                    "id": s.id,
                    "name": s.name,
                    "mission": s.mission,
                    "servers": list(s.servers),
                    "primary_tools": list(s.primary_tools),
                }
                for s in SKILL_REGISTRY.values()
            ]
        }, False
    if tool_name == "get_catalog_summary":
        from app.services.banking_metrics import metric_catalog
        from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

        desk = str(args.get("dashboard_id") or "")
        catalog = metric_catalog()
        desks = [desk] if desk in DASHBOARD_ALL_WIDGETS else list(DASHBOARD_ALL_WIDGETS)
        return {
            "desks": {
                d: [
                    {"id": wid, "title": catalog[wid]["title"], "scope": catalog[wid]["scope"]}
                    for wid in DASHBOARD_ALL_WIDGETS[d]
                    if wid in catalog
                ]
                for d in desks
            }
        }, False
    if tool_name == "extract_ui_actions":
        from app.services.ui_action_parser import parse_ui_actions

        actions = parse_ui_actions(str(args.get("prompt") or ""), args.get("active_widgets") or [])
        return {"actions": actions, "count": len(actions)}, False
    return {"error": "unsupported_tool"}, True


def _dispatch_compliance(tool_name: str, args: dict[str, Any], caller: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    from app.services.private_profile import PURPOSES

    if tool_name == "get_purpose_codes":
        return {"purposes": sorted(PURPOSES)}, False
    if tool_name == "audit_policy_status":
        from app.db.session import check_postgres

        pg_state = check_postgres()
        return {
            "audit_store": "ready" if pg_state.startswith("connected") else "unavailable",
            "fail_closed": True,
            "private_reveal_ttl_seconds": 60,
            "required_role": "private_profile",
        }, not pg_state.startswith("connected")
    if tool_name == "verify_private_access":
        cif = str(args.get("cif") or "").strip()
        purpose = str(args.get("purpose") or "").strip()
        roles = set(caller.get("roles") or ())
        allowed = (
            "private_profile" in roles
            and _can_access_cif(caller, cif)
            and purpose in PURPOSES
        )
        return {
            "allowed": allowed,
            "has_private_role": "private_profile" in roles,
            "has_cif_access": _can_access_cif(caller, cif) if cif else False,
            "valid_purpose": purpose in PURPOSES,
        }, not allowed
    return {"error": "unsupported_tool"}, True


def _dispatch_oracle_search(tool_name: str, args: dict[str, Any], _caller: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    from app.mcp.oracle_search import (
        describe_oracle_schema,
        get_rm_dossier,
        run_safe_readonly_sql,
        search_branch_by_name,
        search_rm_by_name,
    )

    if tool_name == "search_rm_by_name":
        res = search_rm_by_name(str(args.get("query") or ""))
        return res, not res.get("ok", False)
    if tool_name == "get_rm_dossier":
        res = get_rm_dossier(str(args.get("rm_name_or_id") or ""), args.get("as_of_date"))
        return res, not res.get("ok", False)
    if tool_name == "search_branch_by_name":
        res = search_branch_by_name(str(args.get("query") or ""))
        return res, not res.get("ok", False)
    if tool_name == "describe_oracle_schema":
        res = describe_oracle_schema(str(args.get("table_filter") or ""))
        return res, not res.get("ok", False)
    if tool_name == "run_safe_readonly_sql":
        res = run_safe_readonly_sql(str(args.get("sql") or ""))
        return res, not res.get("ok", False)
    return {"error": "unsupported_tool"}, True


def _dispatch_query_planner(tool_name: str, args: dict[str, Any], _caller: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    from app.mcp.query_planner import (
        build_retrieval_brief,
        decompose_question,
        draft_oracle_sql,
        plan_agent_squad,
    )

    if tool_name == "plan_agent_squad":
        res = plan_agent_squad(
            str(args.get("prompt") or ""),
            allowed_desks=args.get("allowed_desks") if isinstance(args.get("allowed_desks"), list) else None,
            has_cif=bool(args.get("has_cif")),
            recent_questions=args.get("recent_questions") if isinstance(args.get("recent_questions"), list) else None,
        )
        return res, not res.get("ok", False)
    if tool_name == "decompose_question":
        res = decompose_question(
            str(args.get("prompt") or ""),
            str(args.get("dashboard_id") or "customer-360"),
            skill_context=args.get("skill_context") if isinstance(args.get("skill_context"), dict) else None,
            recent_questions=args.get("recent_questions") if isinstance(args.get("recent_questions"), list) else None,
        )
        return res, not res.get("ok", False)
    if tool_name == "build_retrieval_brief":
        res = build_retrieval_brief(
            str(args.get("prompt") or ""),
            str(args.get("dashboard_id") or "customer-360"),
            str(args.get("as_of_date") or ""),
            skill_context=args.get("skill_context") if isinstance(args.get("skill_context"), dict) else None,
            recent_questions=args.get("recent_questions") if isinstance(args.get("recent_questions"), list) else None,
        )
        return res, not res.get("ok", False)
    if tool_name == "draft_oracle_sql":
        res = draft_oracle_sql(
            str(args.get("question") or ""),
            args.get("schema_tables") if isinstance(args.get("schema_tables"), dict) else {},
            str(args.get("as_of_date") or ""),
            skill_context=args.get("skill_context") if isinstance(args.get("skill_context"), dict) else None,
            previous_error=str(args.get("previous_error") or ""),
        )
        return res, not res.get("ok", False)
    return {"error": "unsupported_tool"}, True


def _dispatch_retrieval(tool_name: str, args: dict[str, Any], caller: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    from app.mcp.retrieval_server import (
        get_skill_context,
        hybrid_catalog_retrieve,
        retrieve_latest_oracle_date,
        retrieve_live_context,
    )

    if tool_name == "get_skill_context":
        res = get_skill_context(str(args.get("dashboard_id") or "customer-360"), list(caller.get("roles") or ()))
        return res, not res.get("ok", False)
    if tool_name == "hybrid_catalog_retrieve":
        res = hybrid_catalog_retrieve(
            str(args.get("prompt") or ""),
            str(args.get("dashboard_id") or "customer-360"),
            int(args.get("top_k") or 5),
        )
        return res, not res.get("ok", False)
    if tool_name == "retrieve_live_context":
        res = retrieve_live_context(
            prompt=str(args.get("prompt") or ""),
            dashboard_id=str(args.get("dashboard_id") or "customer-360"),
            as_of_date=args.get("as_of_date"),
            cif=str(args.get("cif") or caller.get("cif") or ""),
            caller=caller,
        )
        return res, not res.get("ok", False)
    if tool_name == "retrieve_latest_oracle_date":
        res = retrieve_latest_oracle_date()
        return res, not res.get("ok", False)
    return {"error": "unsupported_tool"}, True


def _dispatch_verification(tool_name: str, args: dict[str, Any], caller: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    from app.mcp.verification_server import (
        verify_answer_gate,
        verify_context_integrity,
        verify_numeric_grounding,
        verify_sql_safety,
    )

    if tool_name == "verify_sql_safety":
        res = verify_sql_safety(
            str(args.get("sql") or ""),
            schema_tables=args.get("schema_tables") if isinstance(args.get("schema_tables"), dict) else None,
        )
        return res, not res.get("ok", False)
    if tool_name == "verify_numeric_grounding":
        res = verify_numeric_grounding(
            str(args.get("draft_answer") or ""),
            str(args.get("evidence_summary") or ""),
        )
        return res, not res.get("ok", False)
    if tool_name == "verify_context_integrity":
        res = verify_context_integrity(
            dashboard_id=str(args.get("dashboard_id") or caller.get("dashboard_id") or "customer-360"),
            skill_id=str(args.get("skill_id") or caller.get("skill_id") or "customer-360"),
            as_of_date=str(args.get("as_of_date") or caller.get("as_of_date") or ""),
            latest_oracle_date=args.get("latest_oracle_date"),
            connector_mode=str(args.get("connector_mode") or "unknown"),
            row_count=int(args.get("row_count") or 0),
            caller_roles=list(caller.get("roles") or ()),
            has_cif=bool(args.get("has_cif") or caller.get("cif")),
        )
        return res, not res.get("ok", False)
    if tool_name == "verify_answer_gate":
        res = verify_answer_gate(
            question=str(args.get("question") or ""),
            brief=args.get("brief") if isinstance(args.get("brief"), dict) else {},
            connector_mode=str(args.get("connector_mode") or "unknown"),
            row_count=int(args.get("row_count") or 0),
            evidence_summary=str(args.get("evidence_summary") or ""),
            draft_answer=str(args.get("draft_answer") or ""),
            dashboard_id=str(args.get("dashboard_id") or caller.get("dashboard_id") or ""),
            as_of_date=str(args.get("as_of_date") or caller.get("as_of_date") or ""),
            latest_oracle_date=args.get("latest_oracle_date"),
            caller_roles=list(caller.get("roles") or ()),
        )
        return res, not res.get("ok", False)
    return {"error": "unsupported_tool"}, True


def _dispatch_email(tool_name: str, args: dict[str, Any], caller: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    from app.mcp.email_server import (
        email_service_status,
        generate_bundle_report_pdf,
        generate_custom_report_pdf,
        generate_customer_report_pdf,
        send_prepared_email,
    )

    user = str(caller.get("user") or "staff")
    if tool_name == "email_status":
        res = email_service_status()
        return res, False
    if tool_name == "generate_customer_report_pdf":
        cif = str(args.get("cif") or "").strip()
        if not cif or not _can_access_cif(caller, cif):
            return {"ok": False, "error": "forbidden_customer_scope"}, True
        res = generate_customer_report_pdf(
            cif=cif,
            as_of_date=str(args.get("as_of_date") or caller.get("as_of_date") or "2025-12-31"),
            caller_user=user,
        )
        return res, not res.get("ok", False)
    if tool_name == "generate_custom_report_pdf":
        res = generate_custom_report_pdf(
            title=str(args.get("title") or "Banking Analysis Report"),
            situation=str(args.get("situation") or ""),
            sql=str(args.get("sql") or ""),
            rows=args.get("rows") if isinstance(args.get("rows"), list) else [],
            narrative=str(args.get("narrative") or ""),
            as_of_date=str(args.get("as_of_date") or caller.get("as_of_date") or "2025-12-31"),
            caller_user=user,
        )
        return res, not res.get("ok", False)
    if tool_name == "generate_bundle_report_pdf":
        res = generate_bundle_report_pdf(
            title=str(args.get("title") or "Rumango Live Oracle Report Bundle"),
            subtitle=str(args.get("subtitle") or ""),
            bundles=args.get("bundles") if isinstance(args.get("bundles"), list) else [],
            as_of_date=str(args.get("as_of_date") or caller.get("as_of_date") or "2025-12-31"),
            cif=str(args.get("cif") or caller.get("cif") or ""),
            prompt_note=str(args.get("prompt_note") or ""),
            caller_user=user,
        )
        return res, not res.get("ok", False)
    if tool_name == "send_prepared_email":
        res = send_prepared_email(
            to_email=str(args.get("to_email") or ""),
            cc_emails=str(args.get("cc_emails") or ""),
            subject=str(args.get("subject") or ""),
            body=str(args.get("body") or ""),
            report_id=str(args.get("report_id") or ""),
            confirmed=bool(args.get("confirmed")),
            uploaded_pdf_b64=args.get("uploaded_pdf_b64"),
            uploaded_filename=args.get("uploaded_filename"),
            caller_user=user,
        )
        return res, not res.get("ok", False)
    return {"error": "unsupported_tool"}, True


def _dispatch_email_writer(tool_name: str, args: dict[str, Any], caller: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    from app.mcp.email_writer_server import draft_email_content, select_email_reports

    if tool_name == "select_email_reports":
        res = select_email_reports(
            prompt=str(args.get("prompt") or ""),
            allowed_desks=args.get("allowed_desks") if isinstance(args.get("allowed_desks"), list) else [],
            cif=str(args.get("cif") or caller.get("cif") or ""),
            has_last_situation=bool(args.get("has_last_situation")),
            last_situation_title=str(args.get("last_situation_title") or ""),
            recent_questions=args.get("recent_questions") if isinstance(args.get("recent_questions"), list) else [],
        )
        return res, False
    if tool_name == "draft_email_content":
        res = draft_email_content(
            prompt=str(args.get("prompt") or ""),
            topic=str(args.get("topic") or ""),
            recipient=str(args.get("recipient") or ""),
            as_of_date=str(args.get("as_of_date") or caller.get("as_of_date") or "2025-12-31"),
            report_bundles=args.get("report_bundles") if isinstance(args.get("report_bundles"), list) else [],
            cif=str(args.get("cif") or caller.get("cif") or ""),
            tone=str(args.get("tone") or "executive"),
            caller_user=str(caller.get("user") or "staff"),
        )
        return res, False
    return {"error": "unsupported_tool"}, True


def _dispatch_email_verifier(tool_name: str, args: dict[str, Any], _caller: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    from app.mcp.email_verifier_server import verify_email_draft

    if tool_name == "verify_email_draft":
        res = verify_email_draft(
            prompt=str(args.get("prompt") or ""),
            subject=str(args.get("subject") or ""),
            body=str(args.get("body") or ""),
            recipient=str(args.get("recipient") or ""),
            cc_emails=str(args.get("cc_emails") or ""),
            report_bundles=args.get("report_bundles") if isinstance(args.get("report_bundles"), list) else [],
            has_pdf=bool(args.get("has_pdf")),
            pdf_filename=str(args.get("pdf_filename") or ""),
            pdf_size_bytes=int(args.get("pdf_size_bytes") or 0),
            require_recipient=bool(args.get("require_recipient")),
            require_pdf=bool(args.get("require_pdf")),
        )
        return res, False
    return {"error": "unsupported_tool"}, True


_DISPATCHERS = {
    "mcp-reporting": _dispatch_reporting,
    "mcp-credit-risk": _dispatch_credit,
    "mcp-workspace-ui": _dispatch_ui,
    "mcp-compliance-profile": _dispatch_compliance,
    "mcp-oracle-search": _dispatch_oracle_search,
    "mcp-query-planner": _dispatch_query_planner,
    "mcp-retrieval": _dispatch_retrieval,
    "mcp-verification": _dispatch_verification,
    "mcp-email": _dispatch_email,
    "mcp-email-writer": _dispatch_email_writer,
    "mcp-email-verifier": _dispatch_email_verifier,
}


def create_mcp_server(server_name: str | None = None) -> Flask:
    name = server_name or os.environ.get("MCP_SERVER_NAME", "mcp-reporting")
    if name not in MCP_SERVERS:
        raise ValueError(f"Unknown MCP server: {name}")
    if name in {"mcp-reporting", "mcp-oracle-search", "mcp-retrieval", "mcp-verification", "mcp-email"}:
        from app.services.oracle_service import is_oracle_configured

        if not (settings.reporting_backend == "oracle" and is_oracle_configured()):
            settings.reporting_backend = "postgres"
    spec = MCP_SERVERS[name]
    dispatch = _DISPATCHERS[name]
    available_tools = tools_for_server(name)
    tool_names = {t.name for t in available_tools}

    app = Flask(name)
    app.secret_key = settings.flask_secret_key

    @app.get("/health")
    def health():
        payload: dict[str, Any] = {
            "status": "ok",
            "server": name,
            "protocol": MCP_PROTOCOL_VERSION,
            "tools": len(available_tools),
            "read_only": True,
        }
        if name in {"mcp-reporting", "mcp-oracle-search", "mcp-retrieval"}:
            conn = _reporting_connector_status()
            payload["connector"] = conn.get("connector_mode")
            payload["live_oracle_configured"] = conn.get("live_oracle_configured")
        elif name == "mcp-email":
            from app.mcp.email_server import email_service_status

            es = email_service_status()
            payload["connector"] = es.get("delivery_mode")
            payload["smtp_configured"] = es.get("smtp_configured")
            payload["read_only"] = False
        elif name in {"mcp-query-planner", "mcp-verification", "mcp-email-writer", "mcp-email-verifier"}:
            payload["llm_enabled"] = settings.agent_llm_enabled
            payload["planner_model"] = settings.llm_model
            payload["verifier_model"] = settings.llm_answer_model
        return jsonify(payload)

    @app.post("/mcp")
    def mcp_endpoint():
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or body.get("jsonrpc") != "2.0":
            return jsonify(jsonrpc_error(None, -32600, "Invalid JSON-RPC 2.0 request")), 400
        req_id = body.get("id")
        method = body.get("method")
        params = body.get("params") if isinstance(body.get("params"), dict) else {}

        if method == "initialize":
            return jsonify(
                jsonrpc_result(
                    req_id,
                    {
                        "protocolVersion": MCP_PROTOCOL_VERSION,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": name, "version": "2026.12.24.2", "title": spec.title},
                    },
                )
            )
        if method == "ping":
            return jsonify(jsonrpc_result(req_id, {}))
        if method == "notifications/initialized":
            return ("", 204)
        if method == "tools/list":
            return jsonify(jsonrpc_result(req_id, {"tools": [t.as_mcp_tool() for t in available_tools]}))
        if method == "tools/call":
            caller = verify_context(
                _mcp_secret(),
                request.headers.get(CONTEXT_HEADER),
                request.headers.get(SIGNATURE_HEADER),
            )
            if caller is None:
                return jsonify(jsonrpc_error(req_id, -32001, "Missing or invalid signed caller context")), 401
            tool_name = str(params.get("name") or "")
            if tool_name not in tool_names:
                return jsonify(jsonrpc_error(req_id, -32602, f"Unknown tool '{tool_name}' on {name}")), 404
            if not _authorized_for_tool(tool_name, caller):
                return jsonify(
                    jsonrpc_result(
                        req_id,
                        tool_text_content({"error": "forbidden_role", "tool": tool_name}, is_error=True),
                    )
                ), 403
            args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
            try:
                data, is_err = dispatch(tool_name, args, caller)
                return jsonify(jsonrpc_result(req_id, tool_text_content(data, is_error=is_err)))
            except Exception as exc:
                return jsonify(
                    jsonrpc_result(
                        req_id,
                        tool_text_content(
                            {"error": type(exc).__name__, "tool": tool_name},
                            is_error=True,
                        ),
                    )
                )
        return jsonify(jsonrpc_error(req_id, -32601, f"Method not found: {method}")), 404

    return app


app = create_mcp_server() if os.environ.get("MCP_SERVER_NAME") else None
