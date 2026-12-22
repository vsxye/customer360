"""Unified live Customer 360 summary hydrated from verified Oracle queries."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.services.customer_repository import (
    _cached_oracle_fetch,
    fetch_customer_accounts,
    fetch_customer_dataset,
    fetch_customer_kpis,
    fetch_customer_loans,
    fetch_customer_profile,
    parse_iso_date,
)
from app.services.oracle_service import execute_readonly_query, is_oracle_configured
from app.services.redis_cache import cache_get_json, cache_set_json, make_cache_key


def lookup_branch_name(branch_code: str | None) -> str | None:
    if not branch_code or not is_oracle_configured():
        return None
    code = str(branch_code).strip()
    cache_key = make_cache_key("oracle-meta:branch", {"code": code})
    cached = cache_get_json(cache_key)
    if cached is not None:
        return cached.get("value")
    try:
        rows = execute_readonly_query(
            "SELECT MAX(branch_name) AS branch_name FROM dtmas_brn_details_fcubs WHERE branch_code = :branch_code",
            params={"branch_code": code},
            timeout_ms=4000,
            max_rows=1,
        )
        value = str(rows[0]["branch_name"]) if rows and rows[0].get("branch_name") else None
        cache_set_json(cache_key, {"value": value}, ttl=3600)
        return value
    except Exception:
        return None


def lookup_nbs_risk_rating(cust_no: str) -> str | None:
    if not cust_no or not is_oracle_configured():
        return None
    cache_key = make_cache_key("oracle-meta:risk-rating", {"cust_no": cust_no})
    cached = cache_get_json(cache_key)
    if cached is not None:
        return cached.get("value")
    try:
        rows = execute_readonly_query(
            "SELECT MAX(risk_rating) AS risk_rating FROM dtmas_cif_details_fcubs_nbs WHERE cust_no = :cust_no",
            params={"cust_no": cust_no},
            timeout_ms=4000,
            max_rows=1,
        )
        val = rows[0].get("risk_rating") if rows else None
        value = str(val).strip() if val else None
        cache_set_json(cache_key, {"value": value}, ttl=600)
        return value
    except Exception:
        return None


def tenure_years_and_months(created_raw: Any, as_of: date) -> tuple[int | None, int | None]:
    if not created_raw:
        return None, None
    try:
        created = date.fromisoformat(str(created_raw)[:10])
        if created > as_of:
            return 0, 0
        total_months = (as_of.year - created.year) * 12 + (as_of.month - created.month)
        if as_of.day < created.day:
            total_months -= 1
        total_months = max(0, total_months)
        return divmod(total_months, 12)
    except ValueError:
        return None, None


def age_years(dob_raw: Any, as_of: date) -> int | None:
    years, _ = tenure_years_and_months(dob_raw, as_of)
    return years if years is not None and 0 <= years < 130 else None


def _tenure_years(created_raw: Any, as_of: date) -> int | None:
    years, _ = tenure_years_and_months(created_raw, as_of)
    return years


_lookup_branch_name = lookup_branch_name
_lookup_nbs_risk_rating = lookup_nbs_risk_rating


def fetch_customer_summary(cust_no: str, as_of_date: str) -> dict[str, Any]:
    """Unified live Customer 360 payload (Oracle Thin mode when connected, safe fallback otherwise)."""
    as_of = parse_iso_date(as_of_date)
    year_start = as_of.replace(month=1, day=1)

    profile = fetch_customer_profile(cust_no, as_of_date)
    kpis = fetch_customer_kpis(cust_no, as_of_date)
    accounts = fetch_customer_accounts(cust_no, as_of_date)
    loans = fetch_customer_loans(cust_no, as_of_date)
    delinquency = fetch_customer_dataset(cust_no, as_of_date, "delinquency")
    inflow_outflow = fetch_customer_dataset(cust_no, as_of_date, "inflow-outflow")
    channels = fetch_customer_dataset(cust_no, as_of_date, "transaction-channels")
    revenue = _cached_oracle_fetch(
        cust_no,
        as_of_date,
        "dashboard-metric:CUSTOMER_REVENUE",
        "CUSTOMER_REVENUE",
        {"cust_no": cust_no, "start_date": year_start, "exec_date": as_of},
    )

    live = profile.get("source") == "oracle-thin"
    profile_row = dict(profile["rows"][0]) if profile.get("rows") else None
    if profile_row and profile_row.get("cif_branch"):
        bname = _lookup_branch_name(str(profile_row["cif_branch"]))
        if bname:
            profile_row["branch_name"] = bname
    risk_rating = _lookup_nbs_risk_rating(cust_no) if live else None
    if profile_row and risk_rating and not profile_row.get("risk_profile"):
        profile_row["risk_rating"] = risk_rating

    # Compute verified YTD revenue summary from CUSTOMER_REVENUE rows
    credit_int = sum(float(r.get("credit_interest_snapshot_lcy") or 0) for r in revenue.get("rows", []))
    debit_int = sum(float(r.get("debit_interest_snapshot_lcy") or 0) for r in revenue.get("rows", []))
    fees_lcy = sum(float(r.get("fees_lcy") or 0) for r in revenue.get("rows", []))
    net_interest = credit_int - debit_int
    total_revenue = net_interest + fees_lcy

    # Compute verified YTD cash flow summary from INFLOW_OUTFLOW rows matching the reporting year
    cf_rows = [r for r in inflow_outflow.get("rows", []) if str(r.get("cal_year")) == str(as_of.year)]
    inflow_ytd = sum(float(r.get("inflow") or 0) for r in cf_rows)
    outflow_ytd = sum(float(r.get("outflow") or 0) for r in cf_rows)

    # Compute verified digital YTD summary from TRANSACTION_CHANNELS
    ch_rows = channels.get("rows", [])
    digital_ytd = sum(float(r.get("transfer_amount") or 0) for r in ch_rows)
    digital_txns = sum(int(r.get("transaction_count") or 0) for r in ch_rows)

    products = {
        str(r.get("product"))
        for r in [*accounts.get("rows", []), *loans.get("rows", [])]
        if r.get("product")
    }

    return {
        "cust_no": cust_no,
        "as_of_date": as_of_date,
        "source": "oracle-thin" if live else profile.get("source", "mock-fallback"),
        "profile": profile_row,
        "kpis": kpis,
        "accounts": accounts.get("rows", []),
        "loans": loans.get("rows", []),
        "delinquency": delinquency.get("rows", []),
        "metrics": {
            "deposits_total": kpis.get("total_assets"),
            "loans_total": kpis.get("total_liabilities"),
            "net_position": kpis.get("net_position"),
            "total_revenue": round(total_revenue, 2) if revenue.get("rows") else None,
            "interest_earned": round(credit_int, 2) if revenue.get("rows") else None,
            "interest_paid": round(debit_int, 2) if revenue.get("rows") else None,
            "fees_total": round(fees_lcy, 2) if revenue.get("rows") else None,
            "net_interest": round(net_interest, 2) if revenue.get("rows") else None,
            "inflow_ytd": round(inflow_ytd, 2) if cf_rows else None,
            "outflow_ytd": round(outflow_ytd, 2) if cf_rows else None,
            "net_cash_flow": round(inflow_ytd - outflow_ytd, 2) if cf_rows else None,
            "digital_ytd": round(digital_ytd, 2) if ch_rows else None,
            "digital_txns": digital_txns if ch_rows else None,
            "products_count": len(products),
            "accounts_count": len(accounts.get("rows", [])),
            "loans_count": len(loans.get("rows", [])),
            "delinquent_count": len(delinquency.get("rows", [])),
            "tenure_years": _tenure_years(profile_row.get("cif_creation_date") if profile_row else None, as_of),
            "risk_rating": risk_rating,
        },
        "message": None if live else profile.get("message"),
    }
