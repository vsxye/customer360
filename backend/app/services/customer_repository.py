from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any

from app.services.oracle_service import execute_approved_query, is_reporting_configured
from app.services.private_profile import public_profile
from app.services.query_registry import APPROVED_QUERY_REGISTRY
from app.services.redis_cache import cache_get_json, cache_set_json, make_cache_key
from app.services.reporting_store import (
    REPORT_SOURCES,
    snapshot_info,
    source_label,
    uses_postgres,
    using_snapshot,
)

# A bank-level grant can also cover individual borrowers, accounts and named
# managers. Only these reviewed aggregate projections can use shared Redis.
# A new tool or a changed projection bypasses caching until explicitly reviewed.
AGGREGATE_COLUMNS = {
    "CEO_YOY_PNL": "exec_date category amount_lcy",
    "CEO_COST_TO_INCOME": "branch_code branch_name cost_lcy income_lcy cost_to_income_pct",
    "CEO_TOP_FEE_BRANCHES": "branch_code branch_name net_fees_and_commission_lcy",
    "CEO_BOTTOM_FEE_BRANCHES": "branch_code branch_name net_fees_and_commission_lcy",
    "CEO_NPL_BY_SEGMENT": (
        "business_segment currency loan_accounts disbursed_amount nonperforming_amount npl_pct"
    ),
    "CFO_MTD_PNL": "exec_date category movement_lcy daily_change_lcy",
    "CFO_INCOME_COMPOSITION": "category amount_lcy",
    "CFO_BRANCH_PROFIT": "branch_code branch_name income_lcy expense_lcy net_result_lcy",
    "CFO_GL_SUMMARY": "metric unit metric_value",
    "HOB_NET_INTEREST": "business_segment credit_interest debit_interest net_interest",
    "HOB_HNI_DEPOSIT_TREND": "exec_date hni_balance_lcy",
    "HOB_ACTIVE_LOAN_REPAYMENTS": "month_start currency amount_paid",
    "MARKETING_RETAIL_GROWTH": "month_start new_customers",
    "MARKETING_RETAIL_DEPOSIT_MIX": "product balance_lcy share_pct",
    "MARKETING_RETAIL_STATUS": "account_status account_count",
    "MARKETING_RETAIL_DEPOSIT_TREND": "exec_date balance_lcy change_lcy",
    "MARKETING_DORMANT_BY_BRANCH": "branch_code branch_name account_count",
    "CREDIT_NPL_BY_BRANCH": (
        "branch_code branch_name currency loan_accounts disbursed_amount nonperforming_amount npl_pct"
    ),
    "CREDIT_BRANCH_ARREARS": (
        "branch_code branch_name currency principal_arrears interest_arrears "
        "penalty_arrears other_arrears total_arrears"
    ),
    "CREDIT_BRANCH_FINANCED": "branch_code branch_name currency loans_financed financed_amount",
    "AGENCY_TOP_INFLOW_BRANCHES": "branch_code branch_name credit_inflow_lcy transactions",
    "AGENCY_BRANCH_DEPOSIT_RANK": "branch_code branch_name deposit_balance_lcy",
    "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY": (
        "branch_code branch_name currency credit_inflow_lcy transactions"
    ),
}


def _aggregate_key(info, cust_no, resource, tool_name, as_of_date, params):
    spec = APPROVED_QUERY_REGISTRY.get(tool_name)
    if (
        not info
        or not info.get("run_id")
        or cust_no != "bank"
        or tool_name not in AGGREGATE_COLUMNS
        or not spec
        or spec.scope != "bank"
        or resource != f"dashboard-metric:{tool_name}"
        or set(params) - {"selected_branch", "selected_currency"} != set(spec.required_params)
    ):
        return None
    # The previous keyspace included unrestricted raw responses. Never consult it.
    prefix = f"aggregate-v1:{source_label()}:{info['run_id']}:{as_of_date}:{tool_name}"
    return make_cache_key(prefix, params)


def _aggregate_rows(tool_name: str, rows: Any) -> bool:
    columns = set(AGGREGATE_COLUMNS[tool_name].split())
    return (
        isinstance(rows, list)
        and len(rows) <= APPROVED_QUERY_REGISTRY[tool_name].max_rows
        and all(
            isinstance(row, dict)
            and row.keys() == columns
            and all(value is None or type(value) in (str, int, float) for value in row.values())
            for row in rows
        )
    )


def parse_iso_date(raw: str | None) -> date:
    if raw is None or raw == '':
        return date(2025, 12, 31)
    if not isinstance(raw, str):
        raise ValueError('Use an as-of date in YYYY-MM-DD format.')
    parsed = date.fromisoformat(raw)
    if raw != parsed.isoformat():
        raise ValueError("Use an as-of date in YYYY-MM-DD format.")
    return parsed


def _cached_oracle_fetch(
    cust_no: str,
    as_of_date: str,
    resource: str,
    tool_name: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    info = None
    try:
        info = snapshot_info() if uses_postgres() else None
    except Exception:
        return {'source': 'error-fallback', 'tool': tool_name, 'cust_no': cust_no, 'as_of_date': as_of_date,
                'rows': [], 'message': 'Local reporting snapshot is not ready. Run the reporting import.', 'cached': False}
    if not is_reporting_configured():
        return {
            "source": "mock-fallback",
            "tool": tool_name,
            "cust_no": cust_no,
            "as_of_date": as_of_date,
            "rows": [],
            "message": "The reporting connection is not configured.",
            "cached": False,
        }

    key = _aggregate_key(info, cust_no, resource, tool_name, as_of_date, params)
    cached = cache_get_json(key) if key else None
    hit = (
        isinstance(cached, dict)
        and cached.keys() == {"rows"}
        and _aggregate_rows(tool_name, cached["rows"])
    )
    try:
        if hit:
            rows = cached["rows"]
        else:
            with using_snapshot(info):
                rows = execute_approved_query(tool_name, params)
            if key and _aggregate_rows(tool_name, rows):
                ttl = 900 if as_of_date < date.today().isoformat() else None
                cache_set_json(key, {"rows": rows}, ttl=ttl)
        # Rebuild the response envelope from the current trusted request and snapshot.
        return {
            "source": source_label(),
            "snapshot_at": info["source_snapshot_at"].isoformat() if info else None,
            "tool": tool_name,
            "cust_no": cust_no,
            "as_of_date": as_of_date,
            "rows": rows,
            "row_count": len(rows),
            "cached": hit,
        }
    except Exception:
        return {
            "source": "error-fallback",
            "tool": tool_name,
            "cust_no": cust_no,
            "as_of_date": as_of_date,
            "rows": [],
            "message": "Reporting query failed. Check the data source and reporting date.",
            "cached": False,
        }


def fetch_profile_source(cust_no: str, as_of_date: str) -> dict[str, Any]:
    """Internal identity source. Never serialize this response directly."""
    res = _cached_oracle_fetch(
        cust_no,
        as_of_date,
        "profile",
        "CUSTOMER_PROFILE",
        {"cust_no": cust_no},
    )
    if res["source"] in REPORT_SOURCES and not res["rows"]:
        res = _cached_oracle_fetch(
            cust_no, as_of_date, "profile-fcubs", "CUSTOMER_PROFILE_FCUBS", {"cust_no": cust_no},
        )
    return res


def fetch_customer_profile(cust_no: str, as_of_date: str) -> dict[str, Any]:
    result = fetch_profile_source(cust_no, as_of_date)
    as_of = parse_iso_date(as_of_date)
    return {**result, "rows": [public_profile(row, as_of) for row in result["rows"]]}


def fetch_customer_accounts(cust_no: str, as_of_date: str) -> dict[str, Any]:
    return _cached_oracle_fetch(
        cust_no,
        as_of_date,
        "accounts",
        "ACCOUNT_SUMMARY",
        {"cust_no": cust_no, "exec_date": parse_iso_date(as_of_date)},
    )


def fetch_customer_loans(cust_no: str, as_of_date: str) -> dict[str, Any]:
    return _cached_oracle_fetch(
        cust_no,
        as_of_date,
        "loans",
        "LOAN_SUMMARY",
        {"cust_no": cust_no, "exec_date": parse_iso_date(as_of_date)},
    )


def fetch_customer_kpis(cust_no: str, as_of_date: str) -> dict[str, Any]:
    dt = parse_iso_date(as_of_date)
    assets_res = _cached_oracle_fetch(
        cust_no, as_of_date, "assets", "TOTAL_ASSETS", {"cust_no": cust_no, "exec_date": dt}
    )
    liab_res = _cached_oracle_fetch(
        cust_no, as_of_date, "liabilities", "TOTAL_LIABILITIES", {"cust_no": cust_no, "exec_date": dt}
    )
    assets_val = assets_res["rows"][0].get("total_assets") if assets_res["rows"] else None
    liab_val = liab_res["rows"][0].get("total_liabilities") if liab_res["rows"] else None
    return {
        "source": assets_res["source"] if assets_res["source"] == liab_res["source"] else "partial",
        "asset_source": assets_res["source"],
        "liability_source": liab_res["source"],
        "cust_no": cust_no,
        "as_of_date": as_of_date,
        "total_assets": assets_val if assets_res["source"] in REPORT_SOURCES else None,
        "total_liabilities": liab_val if liab_res["source"] in REPORT_SOURCES else None,
        "net_position": (assets_val - liab_val)
        if assets_val is not None and liab_val is not None
        else None,
        "calculated_field": "net_position = total_assets - total_liabilities",
    }


def fetch_customer_dataset(cust_no: str, as_of_date: str, resource: str) -> dict[str, Any]:
    dt = parse_iso_date(as_of_date)
    mapping: dict[str, tuple[str, dict[str, Any]]] = {
        "deposit-history": ("DEPOSIT_HISTORY", {"cust_no": cust_no, "history_start": date.min, "exec_date": dt}),
        "inflow-outflow": ("INFLOW_OUTFLOW", {"cust_no": cust_no, "history_start": date.min, "exec_date": dt}),
        "delinquency": ("DELINQUENCY_HISTORY", {"cust_no": cust_no, "exec_date": dt}),
        "cross-border": ("CROSS_BORDER_TRANSACTIONS", {"cust_no": cust_no, "exec_date": dt}),
        "transaction-channels": ("TRANSACTION_CHANNELS", {"cust_no": cust_no, "start_date": dt.replace(month=1, day=1), "exec_date": dt}),
        "credit-utilisation": ("CREDIT_UTILISATION", {"cust_no": cust_no, "exec_date": dt}),
    }
    tool_name, params = mapping[resource]
    return _cached_oracle_fetch(cust_no, as_of_date, resource, tool_name, params)



def fetch_credit_evidence(cust_no: str, as_of_date: str) -> dict[str, Any]:
    """Call only after customer authorization. Do not cache underwriting evidence."""
    dt = parse_iso_date(as_of_date)
    evidence = {"income": [], "profile_income": [], "nbs_income": [], "application_income": [], "loans": [], "history": [], "flags": [], "as_of_date": as_of_date}
    evidence['source'] = source_label()
    pinned_snapshot = None
    if uses_postgres():
        try:
            pinned_snapshot = snapshot_info()
            evidence['snapshot_at'] = pinned_snapshot['source_snapshot_at'].isoformat()
        except Exception:
            evidence['flags'].append('LOCAL_SNAPSHOT_NOT_READY')
            return evidence
    if not is_reporting_configured():
        evidence["flags"].append("ORACLE_NOT_CONFIGURED")
        return evidence
    requests = (
        ("income", "CREDIT_RECORDED_INCOME", {"cust_no": cust_no}, 2),
        ("profile_income", "CREDIT_PROFILE_INCOME", {"cust_no": cust_no}, 2),
        ("nbs_income", "CREDIT_NBS_PROFILE_INCOME", {"cust_no": cust_no}, 2),
        ("application_income", "CREDIT_APPLICATION_INCOME", {"cust_no": cust_no}, 101),
        ("loans", "CREDIT_LOAN_EVIDENCE", {"cust_no": cust_no, "exec_date": dt}, 101),
        ("history", "CUSTOMER_CREDIT_HISTORY", {"cust_no": cust_no, "start_date": dt.replace(month=1, day=1), "exec_date": dt}, 1000),
    )

    def fetch(spec):
        key, tool, params, cap = spec
        prefix = 'PROFESSIONAL_INCOME' if key == 'income' else key.upper()
        try:
            with using_snapshot(pinned_snapshot):
                rows = execute_approved_query(tool, params)
            if len(rows) >= cap:
                return key, [], prefix + '_AMBIGUOUS_OR_TRUNCATED'
            if not rows:
                return key, [], prefix + '_NO_RECORDS'
            return key, rows, None
        except Exception:
            return key, [], prefix + '_QUERY_FAILED'

    with ThreadPoolExecutor(max_workers=4) as executor:
        for key, rows, flag in executor.map(fetch, requests):
            evidence[key] = rows
            if flag:
                evidence['flags'].append(flag)
    return evidence
