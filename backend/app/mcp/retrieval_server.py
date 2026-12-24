"""Dedicated Retrieval MCP server: skill context bundles, hybrid pgvector catalog, and live Oracle context."""

from __future__ import annotations

import time
from datetime import date
from typing import Any

from app.mcp.registry import SKILL_REGISTRY, TOOL_REGISTRY

_LATEST_DATE_CACHE: dict[str, Any] = {"value": None, "ts": 0.0}
_LATEST_DATE_TTL_SECONDS = 300.0
_SPECIALISTS_CACHE: dict[str, Any] | None = None


def _get_specialists() -> dict[str, Any]:
    global _SPECIALISTS_CACHE
    if _SPECIALISTS_CACHE is None:
        from app.agents.specialists import deploy

        _SPECIALISTS_CACHE = deploy()
    return _SPECIALISTS_CACHE


def retrieve_latest_oracle_date() -> dict[str, Any]:
    """Query live Oracle for the latest full reporting date (never guess a stale/future date)."""
    now = time.monotonic()
    if _LATEST_DATE_CACHE["value"] and (now - _LATEST_DATE_CACHE["ts"]) < _LATEST_DATE_TTL_SECONDS:
        return {"ok": True, "latest_date": _LATEST_DATE_CACHE["value"], "source": "oracle-live-cached"}

    from app.services.oracle_service import execute_readonly_query, is_oracle_configured

    if not is_oracle_configured():
        return {"ok": False, "error": "oracle_not_configured", "latest_date": None}

    rows = execute_readonly_query(
        """
        SELECT TO_CHAR(MAX(exec_date), 'YYYY-MM-DD') AS latest_date
        FROM (
          SELECT exec_date
          FROM tvmas_cl_details
          WHERE exec_date <= SYSDATE
          GROUP BY exec_date
          HAVING COUNT(*) > 100
        )
        """,
        {},
        timeout_ms=10000,
        max_rows=1,
    )
    latest = (rows[0] if rows else {}).get("latest_date")
    if latest and isinstance(latest, str):
        _LATEST_DATE_CACHE["value"] = latest
        _LATEST_DATE_CACHE["ts"] = now
        return {"ok": True, "latest_date": latest, "source": "oracle-live"}
    return {"ok": False, "error": "no_full_reporting_date", "latest_date": None}


def get_skill_context(dashboard_id: str, caller_roles: list[str] | None = None) -> dict[str, Any]:
    """Return full specialist skill definition, allowed MCP servers, tools, and catalog metrics."""
    skill_id = dashboard_id if dashboard_id in SKILL_REGISTRY else "customer-360"
    skill = SKILL_REGISTRY[skill_id]
    role_set = set(caller_roles or ())

    tools = []
    for tname in skill.primary_tools:
        spec = TOOL_REGISTRY.get(tname)
        if spec is None:
            continue
        authorized = (not spec.required_roles) or bool(role_set.intersection(spec.required_roles))
        tools.append(
            {
                "name": spec.name,
                "server": spec.server,
                "description": spec.description,
                "scope": spec.scope,
                "authorized": authorized,
            }
        )

    from app.services.banking_metrics import metric_catalog
    from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

    catalog = metric_catalog()
    reports = [
        {"id": wid, "title": catalog[wid]["title"], "scope": catalog[wid]["scope"]}
        for wid in DASHBOARD_ALL_WIDGETS.get(skill_id, ())
        if wid in catalog
    ]
    latest = retrieve_latest_oracle_date()
    return {
        "ok": True,
        "skill": {
            "id": skill.id,
            "name": skill.name,
            "mission": skill.mission,
            "servers": list(skill.servers),
            "introspection_focus": skill.introspection_focus,
        },
        "tools": tools,
        "authorized_tool_count": sum(1 for t in tools if t["authorized"]),
        "total_tool_count": len(tools),
        "approved_reports": reports,
        "latest_oracle_date": latest.get("latest_date"),
    }


def hybrid_catalog_retrieve(prompt: str, dashboard_id: str, top_k: int = 5) -> dict[str, Any]:
    """Retrieve matching report specs using the specialist RRF/lexical model + pgvector embeddings."""
    desk = dashboard_id if dashboard_id in SKILL_REGISTRY else "customer-360"
    top_k = max(1, min(int(top_k or 5), 10))
    lexical_hits: list[dict[str, Any]] = []
    try:
        specialist = _get_specialists().get(desk)
        if specialist is not None:
            ranked = specialist.catalog_rank(prompt, [])
            lexical_hits = [{"widget_id": wid, "score": round(float(score), 4)} for wid, score in ranked[:top_k]]
    except Exception:
        lexical_hits = []

    vector_hits: list[dict[str, Any]] = []
    vector_mode = "unavailable"
    try:
        from app.services.model_service import embed_with_bge
        from app.db.session import get_engine
        from sqlalchemy import text

        vec = embed_with_bge(prompt, timeout=15.0)
        engine = get_engine()
        if vec and engine is not None:
            vec_literal = "[" + ",".join(f"{float(x):.6f}" for x in vec) + "]"
            with engine.connect() as conn:
                conn.exec_driver_sql("SET TRANSACTION READ ONLY")
                rows = conn.execute(
                    text(
                        """
                        SELECT widget_id, title, 1 - (embedding <=> CAST(:v AS vector)) AS similarity
                        FROM query_catalog_embeddings
                        WHERE dashboard_id = :d AND embedding IS NOT NULL
                        ORDER BY embedding <=> CAST(:v AS vector)
                        LIMIT :k
                        """
                    ),
                    {"v": vec_literal, "d": desk, "k": top_k},
                ).mappings().all()
            vector_hits = [
                {
                    "widget_id": str(r["widget_id"]),
                    "title": str(r["title"]),
                    "similarity": round(float(r["similarity"]), 4),
                }
                for r in rows
            ]
            vector_mode = "pgvector+bge-m3"
    except Exception:
        vector_mode = "lexical-only"

    # Reciprocal rank fusion over lexical + vector hits
    scores: dict[str, float] = {}
    for rank, hit in enumerate(lexical_hits, 1):
        wid = hit["widget_id"]
        scores[wid] = scores.get(wid, 0.0) + 1.0 / (60.0 + rank)
    for rank, hit in enumerate(vector_hits, 1):
        wid = hit["widget_id"]
        scores[wid] = scores.get(wid, 0.0) + 1.0 / (60.0 + rank)
    fused = [
        {"widget_id": wid, "rrf_score": round(score, 6)}
        for wid, score in sorted(scores.items(), key=lambda kv: -kv[1])[:top_k]
    ]
    return {
        "ok": True,
        "dashboard_id": desk,
        "retrieval_mode": vector_mode,
        "lexical_hits": lexical_hits,
        "vector_hits": vector_hits,
        "fused": fused,
    }


def retrieve_live_context(
    *,
    prompt: str,
    dashboard_id: str,
    as_of_date: str | None = None,
    cif: str = "",
    caller: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble a complete grounded live-Oracle context bundle for any specialist agent."""
    from app.mcp.oracle_search import describe_oracle_schema, search_branch_by_name, search_rm_by_name
    from app.services.customer_repository import fetch_credit_evidence, parse_iso_date

    caller = caller or {}
    roles = list(caller.get("roles") or ())
    skill_bundle = get_skill_context(dashboard_id, roles)
    latest_date = skill_bundle.get("latest_oracle_date")
    effective_date = as_of_date or latest_date or date.today().isoformat()
    date_adjusted = False
    if latest_date and effective_date > latest_date:
        effective_date = latest_date
        date_adjusted = True

    catalog_hits = hybrid_catalog_retrieve(prompt, dashboard_id, top_k=5)
    schema = describe_oracle_schema("")

    bundle: dict[str, Any] = {
        "ok": True,
        "source": "oracle-live",
        "dashboard_id": dashboard_id,
        "requested_date": as_of_date,
        "effective_date": effective_date,
        "latest_oracle_date": latest_date,
        "date_adjusted": date_adjusted,
        "skill": skill_bundle["skill"],
        "tools": skill_bundle["tools"],
        "approved_reports": skill_bundle["approved_reports"],
        "catalog_hits": catalog_hits["fused"],
        "retrieval_mode": catalog_hits["retrieval_mode"],
        "schema_table_count": len((schema.get("tables") or {})),
        "customer_context": None,
        "rm_candidates": [],
        "branch_candidates": [],
    }

    if cif and ("customer_360_all" in roles or cif in set(caller.get("allowed_cifs") or ())):
        try:
            ev = fetch_credit_evidence(cif, parse_iso_date(effective_date).isoformat())
            bundle["customer_context"] = {
                "cif_checked": True,
                "as_of_date": effective_date,
                "source": ev.get("source"),
                "loan_count": len(ev.get("loans") or []),
                "income_sources_found": [
                    k for k in ("income", "profile_income", "nbs_income", "application_income")
                    if ev.get(k)
                ],
                "flags": ev.get("flags") or [],
            }
        except Exception as exc:
            bundle["customer_context"] = {"cif_checked": False, "error": type(exc).__name__}

    low = (prompt or "").lower()
    if dashboard_id == "rm" or any(tok in low for tok in ("rm ", "relationship manager", "manager")):
        try:
            rm_q = prompt.strip()
            for prefix in ("tell me about ", "who is ", "find ", "search "):
                if low.startswith(prefix):
                    rm_q = rm_q[len(prefix):].strip(" ?.!,'\"")
                    break
            if 2 <= len(rm_q) <= 45:
                rm_res = search_rm_by_name(rm_q)
                if rm_res.get("ok"):
                    bundle["rm_candidates"] = (rm_res.get("matches") or [])[:5]
        except Exception:
            pass

    if "branch" in low:
        try:
            import re
            if m := re.search(r"(?i)\bbranch\s+(?:named|called)?\s*([A-Za-z][A-Za-z0-9 -]{2,30})", prompt):
                br_res = search_branch_by_name(m.group(1).strip())
                if br_res.get("ok"):
                    bundle["branch_candidates"] = (br_res.get("matches") or [])[:5]
        except Exception:
            pass

    return bundle
