from __future__ import annotations

from datetime import date
from typing import Any

from app.services.oracle_service import execute_approved_query, is_oracle_configured
from app.services.redis_cache import cache_get_json, cache_set_json, make_cache_key


def parse_iso_date(raw: str | None) -> date:
    if not raw:
        return date(2025, 12, 31)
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
    cache_key = make_cache_key(f"oracle-v2:{cust_no}:{as_of_date}:{resource}", params)
    cached = cache_get_json(cache_key)
    if cached is not None:
        return {**cached, "cached": True}

    if not is_oracle_configured():
        return {
            "source": "mock-fallback",
            "tool": tool_name,
            "cust_no": cust_no,
            "as_of_date": as_of_date,
            "rows": [],
            "message": "The Oracle connection is not configured.",
            "cached": False,
        }

    try:
        rows = execute_approved_query(tool_name, params)
        payload = {
            "source": "oracle-thin",
            "tool": tool_name,
            "cust_no": cust_no,
            "as_of_date": as_of_date,
            "rows": rows,
            "row_count": len(rows),
            "cached": False,
        }
        ttl = 900 if as_of_date < date.today().isoformat() else None
        cache_set_json(cache_key, payload, ttl=ttl)
        return payload
    except Exception as exc:
        return {
            "source": "error-fallback",
            "tool": tool_name,
            "cust_no": cust_no,
            "as_of_date": as_of_date,
            "rows": [],
            "message": f"Oracle query failed safely ({type(exc).__name__}).",
            "cached": False,
        }


def fetch_customer_profile(cust_no: str, as_of_date: str) -> dict[str, Any]:
    res = _cached_oracle_fetch(
        cust_no,
        as_of_date,
        "profile",
        "CUSTOMER_PROFILE",
        {"cust_no": cust_no},
    )
    if res["source"] == "oracle-thin" and not res["rows"]:
        res = _cached_oracle_fetch(
            cust_no, as_of_date, "profile-fcubs", "CUSTOMER_PROFILE_FCUBS", {"cust_no": cust_no},
        )
    # Mask passport number per spec §9 & §80
    for row in res.get("rows", []):
        pp = row.get("per_passport_no")
        if isinstance(pp, str) and len(pp) > 4:
            row["per_passport_no"] = f"{'*' * (len(pp) - 4)}{pp[-4:]}"
    return res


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
        "total_assets": assets_val if assets_res["source"] == "oracle-thin" else None,
        "total_liabilities": liab_val if liab_res["source"] == "oracle-thin" else None,
        "net_position": (assets_val - liab_val)
        if assets_val is not None and liab_val is not None
        else None,
        "calculated_field": "net_position = total_assets - total_liabilities",
    }


def fetch_customer_dataset(cust_no: str, as_of_date: str, resource: str) -> dict[str, Any]:
    dt = parse_iso_date(as_of_date)
    mapping: dict[str, tuple[str, dict[str, Any]]] = {
        "deposit-history": ("DEPOSIT_HISTORY", {"cust_no": cust_no, "exec_date": dt}),
        "inflow-outflow": ("INFLOW_OUTFLOW", {"cust_no": cust_no, "exec_date": dt}),
        "delinquency": ("DELINQUENCY_HISTORY", {"cust_no": cust_no, "exec_date": dt}),
        "cross-border": ("CROSS_BORDER_TRANSACTIONS", {"cust_no": cust_no, "exec_date": dt}),
        "transaction-channels": ("TRANSACTION_CHANNELS", {"cust_no": cust_no, "year": dt.year, "exec_date": dt}),
        "credit-utilisation": ("CREDIT_UTILISATION", {"cust_no": cust_no, "exec_date": dt}),
    }
    tool_name, params = mapping[resource]
    return _cached_oracle_fetch(cust_no, as_of_date, resource, tool_name, params)
