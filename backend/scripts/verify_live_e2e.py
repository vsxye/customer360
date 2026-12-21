"""Live end-to-end verification against real Oracle, pgvector, Redis, and Qwen 2.5 7B.

Also verifies Keycloak auth enforcement (HTTP 401) on the live running server at port 8001.
"""

from __future__ import annotations

import sys
import time

import httpx

from app.config import settings
from app.main import create_app

BASE = "http://127.0.0.1:8001/api"


def main() -> int:
    # 1. Verify live HTTP server health & Keycloak auth enforcement
    health = httpx.get(f"{BASE}/health", timeout=10.0).json()
    print("LIVE_HEALTH:", health)
    model_health = httpx.get(f"{BASE}/health/model", timeout=15.0).json()
    print("LIVE_MODEL_HEALTH:", model_health)
    schema = httpx.get(f"{BASE}/schema/summary", timeout=10.0).json()
    print(
        f"LIVE_SCHEMA: {schema['schema']} | tables={schema['table_count']} "
        f"views={schema['view_count']} detailed={schema['indexed_detailed_objects']}"
    )

    if health["services"].get("auth") == "keycloak-enabled":
        unauth = httpx.post(
            f"{BASE}/assistant/query",
            json={"cif": "1169518", "prompt": "show loans"},
            timeout=5.0,
        )
        print(f"AUTH_ENFORCEMENT_CHECK: unauthenticated /api/assistant/query -> HTTP {unauth.status_code}")
        if unauth.status_code != 401:
            print("ERROR: Expected HTTP 401 when keycloak-enabled!")
            return 1

    # 2. Run in-process live service verification (real Oracle, Redis, pgvector, Qwen)
    # Only sets auth_enabled=False inside this verification process memory (never touches .env or server).
    settings.auth_enabled = False
    client = create_app().test_client()

    summary_r = client.get("/api/customers/1169518/summary?as_of_date=2025-12-31")
    summary = summary_r.get_json()
    prof = summary.get("profile") or {}
    print(
        f"\nCUSTOMER_SUMMARY ({summary_r.status_code}): source={summary.get('source')} "
        f"name={prof.get('cust_name')} branch={prof.get('branch_name')} kyc={prof.get('kyc_details')} "
        f"credit_rating={prof.get('credit_rating')} metrics={summary.get('metrics')}"
    )

    tests = [
        ("UI_COLOR_RED", {"cif": "1169518", "dashboard_id": "customer-360", "prompt": "color the loan chart red", "as_of_date": "2025-12-31"}),
        ("SECURITY_DROP", {"cif": "1169518", "dashboard_id": "customer-360", "prompt": "DROP TABLE tvmas_cas_details", "as_of_date": "2025-12-31"}),
        ("MULTIPART_LIVE", {"cif": "1169518", "dashboard_id": "customer-360", "prompt": "show accounts, loans, and revenue contribution", "as_of_date": "2025-12-31"}),
        ("OPEN_ENDED_QA", {"cif": "1169518", "dashboard_id": "ceo", "prompt": "What is NPL ratio and how should a bank monitor it?", "as_of_date": "2025-12-31"}),
        ("CUSTOM_SQL_WIDGET", {"cif": "1169518", "dashboard_id": "ceo", "prompt": "top 5 branches by count of dormant accounts", "as_of_date": "2025-12-31"}),
        ("CEO_SHOW_ALL", {"cif": "1169518", "dashboard_id": "ceo", "prompt": "show everything", "as_of_date": "2025-12-31"}),
        ("CREDIT_SHOW_ALL", {"cif": "1169518", "dashboard_id": "credit", "prompt": "show everything", "as_of_date": "2025-12-31"}),
        ("COMPOUND_COLOR_DATA", {"cif": "1169518", "dashboard_id": "customer-360", "prompt": "show loan position and color it crimson", "as_of_date": "2025-12-31"}),
    ]

    ok = summary_r.status_code == 200 and summary.get("source") == "oracle-thin"
    for label, payload in tests:
        t0 = time.perf_counter()
        r = client.post("/api/assistant/query", json=payload)
        elapsed = time.perf_counter() - t0
        data = r.get_json()
        trace_nodes = [s["node"] for s in data.get("trace", [])]
        print(
            f"\n[{label}] HTTP {r.status_code} ({elapsed:.1f}s) mode={data.get('mode')} "
            f"fallback={data.get('used_fallback')} widgets={data.get('widget_ids')} "
            f"custom={len(data.get('custom_widgets', []))} ui_actions={len(data.get('ui_actions', []))} "
            f"trace={trace_nodes}"
        )
        if data.get("ui_actions"):
            print("  ui_actions:", data["ui_actions"])
        if data.get("custom_widgets"):
            cw = data["custom_widgets"][0]
            print(
                f"  custom_widget: title={cw.get('title')!r} rows={len(cw.get('rows', []))} "
                f"view={cw.get('view')} sql={cw.get('sql_summary')!r}"
            )
        print(f"  summary ({len(data.get('summary', ''))} chars): {data.get('summary', '')[:420]}")
        if r.status_code != 200:
            ok = False
        if label == "SECURITY_DROP" and not data.get("used_fallback"):
            ok = False
        if label == "UI_COLOR_RED" and not data.get("ui_actions"):
            ok = False
        if label == "MULTIPART_LIVE" and len(data.get("widget_ids", [])) < 2:
            ok = False
        if label == "COMPOUND_COLOR_DATA" and (not data.get("ui_actions") or not data.get("widget_ids")):
            ok = False

    print(f"\nLIVE E2E RESULT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
