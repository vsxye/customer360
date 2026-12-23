"""Map dashboard metrics to approved, parameterized Oracle queries."""

from __future__ import annotations

from calendar import monthrange
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from app.config import settings
from app.services.customer_repository import (
    _cached_oracle_fetch,
    fetch_customer_kpis,
    fetch_customer_profile,
    parse_iso_date,
)
from app.services.dashboard_queries import DASHBOARD_METRICS
from app.services.oracle_service import is_reporting_configured
from app.services.query_registry import APPROVED_QUERY_REGISTRY
from app.services.reporting_store import REPORT_SOURCES, snapshot_info, source_label, using_snapshot

METRICS = {
    "c360-accounts": ("Accounts and balances", "ACCOUNT_SUMMARY"),
    "c360-month-end": ("Month-end balances", "DEPOSIT_HISTORY"),
    "c360-loan-position": ("Loan position", "LOAN_SUMMARY"),
    "c360-txn-volume": ("Monthly cash flow", "INFLOW_OUTFLOW"),
    "c360-digital-channels": ("Transaction channels", "TRANSACTION_CHANNELS"),
    "c360-delinquency": ("Loan delinquency", "DELINQUENCY_HISTORY"),
    "c360-cross-border": ("Cross-border transfers", "CROSS_BORDER_TRANSACTIONS"),
    "c360-credit-utilisation": ("Credit utilisation", "CREDIT_UTILISATION"),
    "c360-last-30": ("30-day cash flow", "RECENT_CASH_FLOW"),
    "c360-products": ("Deposit and loan products held", "ACCOUNT_SUMMARY + LOAN_SUMMARY"),
    "c360-profile": ("Customer profile", "CUSTOMER_PROFILE"),
    "c360-net-position": ("Net position", "TOTAL_ASSETS + TOTAL_LIABILITIES"),
    **{wid: (metric.title, metric.tool) for wid, metric in DASHBOARD_METRICS.items()},
}
PROFILE_FIELDS = (
    "cust_type", "business_segment", "risk_profile", "risk_rating", "credit_rating",
    "cif_branch", "branch_name", "cif_creation_date", "kyc_details",
    "tenure_years", "tenure_months", "age_years", "per_sex", "relationship_mngr",
)
ACCOUNT_FIELDS = {"account_no", "cif_acc_num", "lon_acc_no", "debit_ac_no", "txn_ref_no", "borrower_ref"}


def metric_catalog():
    return {
        wid: {
            "title": title,
            "tool": tool,
            "scope": DASHBOARD_METRICS[wid].scope if wid in DASHBOARD_METRICS else "customer",
            "description": DASHBOARD_METRICS[wid].description if wid in DASHBOARD_METRICS else None,
        }
        for wid, (title, tool) in METRICS.items()
    }


def reporting_params(as_of: date, cif: str, start_date: date | None = None) -> dict:
    def prior_year(years: int) -> date:
        year = max(1, as_of.year - years)
        return as_of.replace(year=year, day=min(as_of.day, monthrange(year, as_of.month)[1]))

    year_start = as_of.replace(month=1, day=1)
    return {
        "cust_no": cif,
        "exec_date": as_of,
        "start_date": start_date or year_start,
        "month_start": start_date or as_of.replace(day=1),
        "year_start": start_date or year_start,
        "year": as_of.year,
        "prior_date": prior_year(1),
        "prior_two_date": prior_year(2),
    }


def metric_results(
    widget_ids: list[str], cif: str, as_of_date: str, *, demo: bool, start_date: date | None = None,
    expanded_rankings: bool = False,
):
    if demo:
        return {}
    as_of = parse_iso_date(as_of_date)
    binds = reporting_params(as_of, cif, start_date)
    ready = is_reporting_configured()
    try:
        pinned_snapshot = snapshot_info() if settings.reporting_backend == 'postgres' else None
    except Exception:
        pinned_snapshot = None

    def get(wid):
        title, tool = METRICS.get(wid, (wid.split("-", 1)[1].replace("-", " ").title(), None))
        metric = DASHBOARD_METRICS.get(wid)
        result = {
            "title": title, "tool": tool, "as_of_date": as_of.isoformat(), "rows": [],
            "scope": metric.scope if metric else "customer",
            "description": metric.description if metric else None,
            "snapshot_at": pinned_snapshot['source_snapshot_at'].isoformat() if pinned_snapshot else None,
        }
        if not tool:
            return {**result, "source": "unsupported", "message": "No approved Oracle query is mapped to this metric."}
        if not ready:
            return {**result, "source": "unavailable", "message": "The Oracle connection is not configured."}

        def query(query_id):
            spec = APPROVED_QUERY_REGISTRY[query_id]
            params = {key: binds[key] for key in spec.required_params}
            return _cached_oracle_fetch(
                "bank" if spec.scope == "bank" else cif, as_of_date,
                f"dashboard-metric:{query_id}", query_id, params,
            )

        if wid == "c360-net-position":
            kpis = fetch_customer_kpis(cif, as_of_date)
            values = {name: kpis[name] for name in ("total_assets", "total_liabilities", "net_position")}
            source = source_label() if kpis["source"] in REPORT_SOURCES else kpis["source"]
            return {**result, "source": source,
                    "rows": [values] if any(v is not None for v in values.values()) else [],
                    "message": "One or more totals are unavailable." if source not in REPORT_SOURCES else None}

        if wid == "c360-products":
            sources = [query("ACCOUNT_SUMMARY"), query("LOAN_SUMMARY")]
            available = [data for data in sources if data["source"] in REPORT_SOURCES]
            products = {
                (row.get("product"), row.get("product_category"))
                for data in available for row in data["rows"] if row.get("product")
            }
            return {**result, "source": source_label() if len(available) == 2 else "partial" if available else "unavailable",
                    "rows": [
                        {"product": product, "category": category}
                        for product, category in sorted(products, key=str)
                    ], "message": "One or more product feeds are unavailable." if len(available) < 2 else None}

        data = fetch_customer_profile(cif, as_of_date) if wid == "c360-profile" else query(tool)
        if data["source"] not in REPORT_SOURCES:
            return {**result, "source": "unavailable", "message": data["message"]}
        rows = [
            {
                k: ("••••" + str(v)[-4:] if k in ACCOUNT_FIELDS and v is not None else v)
                for k, v in row.items()
                if wid != "c360-profile" or k in PROFILE_FIELDS
            }
            for row in data["rows"]
        ]
        if wid == "c360-profile" and data["rows"]:
            from app.services.customer_summary import (
                age_years,
                lookup_branch_name,
                lookup_nbs_risk_rating,
                tenure_years_and_months,
            )

            raw_profile = data["rows"][0]
            enriched = rows[0]
            if raw_profile.get("cif_branch"):
                branch_name = lookup_branch_name(str(raw_profile["cif_branch"]))
                if branch_name:
                    enriched["branch_name"] = branch_name
            if not raw_profile.get("risk_profile"):
                risk_rating = lookup_nbs_risk_rating(cif)
                if risk_rating:
                    enriched["risk_rating"] = risk_rating
            t_years, t_months = tenure_years_and_months(raw_profile.get("cif_creation_date"), as_of)
            if t_years is not None:
                enriched["tenure_years"] = t_years
                enriched["tenure_months"] = t_months
            age_val = age_years(raw_profile.get("per_dt_of_birth"), as_of)
            if age_val is not None:
                enriched["age_years"] = age_val
            if raw_profile.get("rm_id"):
                enriched["rm_id_masked"] = "••••" + str(raw_profile["rm_id"])[-4:]
            enriched["has_email"] = bool(raw_profile.get("per_e_mail"))
            enriched["has_mobile"] = bool(raw_profile.get("per_mobile_number"))
            enriched["has_home_phone"] = bool(raw_profile.get("hometelephone"))
            enriched["has_national_id"] = bool(raw_profile.get("per_national_id"))
            enriched["has_passport"] = bool(raw_profile.get("per_passport_no"))
        reason = None
        if not rows and metric and metric.scope == "relationship-manager":
            reason = "No rows for this reporting period and the selected customer's relationship manager."
        limit = APPROVED_QUERY_REGISTRY[tool].max_rows
        if wid == "agb-top-inflow":
            if expanded_rankings:
                result["title"] = "Deposit Inflow by Branch"
            else:
                limit = 10
        if wid in {"rm-best-by-branch", "c360-credit-history"}:
            result["view"] = "table"
            result["primary_measure"] = "deposit_balance_lcy" if wid == 'rm-best-by-branch' else 'od_days'
            if len(rows) >= limit:
                reason = f"Result reached the {limit}-row limit; coverage may be incomplete."
        return {**result, "tool": data["tool"], "source": source_label(), "snapshot_at": data.get("snapshot_at"), "rows": rows[:limit],
                "message": reason, "row_limit": limit}

    def pinned_get(wid):
        with using_snapshot(pinned_snapshot):
            return get(wid)

    if not ready or len(widget_ids) < 2:
        return {wid: pinned_get(wid) for wid in widget_ids}
    with ThreadPoolExecutor(max_workers=4) as executor:
        return dict(zip(widget_ids, executor.map(pinned_get, widget_ids), strict=True))
