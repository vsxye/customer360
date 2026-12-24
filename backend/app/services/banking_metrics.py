"""Map dashboard metrics to approved, parameterized Oracle queries."""

from __future__ import annotations

from calendar import monthrange
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from app.services.context_resolver import ContextError, selected_account
from app.services.customer_repository import (
    _cached_oracle_fetch,
    fetch_customer_kpis,
    fetch_customer_profile,
    parse_iso_date,
)
from app.services.dashboard_queries import DASHBOARD_METRICS
from app.services.oracle_service import execute_approved_query, is_reporting_configured
from app.services.private_profile import public_data, public_profile
from app.services.query_registry import APPROVED_QUERY_REGISTRY, REPORT_FOCUS
from app.services.reporting_store import (
    DEMO_LABEL,
    REPORT_SOURCES,
    selected_snapshot,
    source_label,
    using_snapshot,
)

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


def account_kind_for(metric: str) -> str:
    tool = METRICS.get(metric, ("", ""))[1]
    if not getattr(REPORT_FOCUS.get(tool), "account", ""):
        return ""
    loan = tool in {"LOAN_SUMMARY", "CUSTOMER_LOAN_REPAYMENT",
                    "CUSTOMER_CREDIT_HISTORY", "DELINQUENCY_HISTORY"}
    return "loan" if loan else "deposit"


def reporting_params(as_of: date, cif: str, start_date: date | None = None) -> dict:
    def prior_year(years: int) -> date:
        year = max(1, as_of.year - years)
        return as_of.replace(year=year, day=min(as_of.day, monthrange(year, as_of.month)[1]))

    year_start = as_of.replace(month=1, day=1)
    return {
        "cust_no": cif,
        "exec_date": as_of,
        "start_date": start_date or year_start,
        "history_start": start_date or date.min,
        "month_start": start_date or as_of.replace(day=1),
        "year_start": start_date or year_start,
        "year": as_of.year,
        "prior_date": prior_year(1),
        "prior_two_date": prior_year(2),
    }


def metric_results(
    widget_ids: list[str], cif: str, as_of_date: str, *, demo: bool, start_date: date | None = None,
    expanded_rankings: bool = False, rm_id: str = "", account_id: str = "",
    branch_code: str = "", currency: str = "",
):
    if not widget_ids:
        return {}
    as_of = parse_iso_date(as_of_date)
    binds = reporting_params(as_of, cif, start_date)
    binds["rm_id"] = rm_id
    account_number, account_kind = "", ""
    pinned_snapshot = None
    ready = False
    unavailable = "The reporting connection is unavailable. Check the data source and reporting snapshot."
    try:
        pinned_snapshot = selected_snapshot(demo)
        with using_snapshot(pinned_snapshot):
            if account_id and any(wid.startswith("c360-") for wid in widget_ids):
                account_number, account_kind = selected_account(cif, as_of, account_id)
            if rm_id and any(wid.startswith("rm-") for wid in widget_ids):
                if not execute_approved_query("RM_REFERENCE", {"rm_id": rm_id}):
                    raise ContextError("Choose a valid relationship manager ID.")
            if branch_code and not execute_approved_query("BRANCH_NAME", {"branch_code": branch_code}):
                raise ContextError("Choose a valid branch code.")
            ready = is_reporting_configured()
    except ContextError as exc:
        unavailable = str(exc)
    except Exception:
        if demo:
            # Keep legacy demo clients operational without querying banking data.
            if not str(cif).startswith("DEMO-") and cif not in ("", "bank"):
                return {}
            unavailable = "Synthetic Demo Data is unavailable. Check the demo seed."

    def get(wid):
        title, tool = METRICS.get(wid, (wid.partition("-")[-1].replace("-", " ").title() or wid, None))
        metric = DASHBOARD_METRICS.get(wid)
        result = {
            "title": title, "tool": tool, "as_of_date": as_of.isoformat(), "rows": [],
            "scope": metric.scope if metric else "customer",
            "description": metric.description if metric else None,
            "snapshot_at": pinned_snapshot['source_snapshot_at'].isoformat() if pinned_snapshot else None,
            "snapshot_id": pinned_snapshot['run_id'] if pinned_snapshot else None,
            "imported_at": pinned_snapshot['imported_at'].isoformat() if pinned_snapshot else None,
            **({"label": DEMO_LABEL, "demo": True} if demo else {}),
        }
        if not tool:
            return {**result, "source": "unsupported", "message": "No approved query is mapped to this metric."}
        if not ready:
            return {**result, "source": "unavailable", "message": unavailable}
        if result["scope"] == "relationship-manager" and not rm_id:
            return {**result, "source": "unsupported", "message": "Select an RM ID for this report."}

        # Focus is applied to the source rows, before aggregation and ranking.
        # A genuinely customer-wide measure stays explicitly customer-wide.
        filters = {}
        if account_number and result["scope"] == "customer":
            if tool in REPORT_FOCUS and REPORT_FOCUS[tool].account:
                required = account_kind_for(wid)
                if required != account_kind:
                    needed = "loan" if required == "loan" else "deposit account"
                    return {**result, "source": "unsupported",
                            "message": f"Select a {needed} or choose All Customer Accounts."}
                filters["selected_account"] = account_number
                result["scope"] = "account"
            else:
                result["scope_note"] = "Customer-wide, across all linked accounts."
        for dimension, value in (("branch", branch_code), ("currency", currency)):
            if not value:
                continue
            # The approved branch P&L query already restricts its GL inputs to MWK.
            # Never reinterpret a request for another denomination as a conversion.
            if tool == "CFO_BRANCH_PROFIT" and dimension == "currency":
                if value.upper() != "MWK":
                    return {**result, "source": "unsupported",
                            "message": "Branch profitability covers MWK accounts only. Choose MWK to continue."}
                continue
            if not all(getattr(REPORT_FOCUS.get(name), dimension, "") for name in tool.split(" + ")):
                return {**result, "source": "unsupported",
                        "message": f"This report cannot be filtered by {dimension}. Clear that selection to continue."}
            filters["selected_" + dimension] = value

        def query(query_id):
            spec = APPROVED_QUERY_REGISTRY[query_id]
            params = {key: binds[key] for key in spec.required_params}
            params.update(filters)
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
                    "message": ("One or more comparable totals are unavailable. Check loan currency and coverage."
                                if values["net_position"] is None else result.get("scope_note"))}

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
                    ], "message": "One or more product feeds are unavailable." if len(available) < 2 else result.get("scope_note")}

        data = fetch_customer_profile(cif, as_of_date) if wid == "c360-profile" else query(tool)
        if data["source"] not in REPORT_SOURCES:
            return {**result, "source": "unavailable", "message": data["message"]}
        rows = [
            public_profile(row, as_of) if wid == "c360-profile" else public_data(row)
            for row in data["rows"]
        ]
        # Only these two approved projections return a last-four reference.
        # Never show sentinel text or infer a suffix from a longer value here.
        projected_ref = {
            "ceo-large-exposure": "borrower_ref",
            "mkt-dormant-accounts": "account_ref",
        }.get(wid)
        if projected_ref:
            for raw, visible in zip(data["rows"], rows, strict=True):
                suffix = str(raw.get(projected_ref) or "")
                visible[projected_ref] = "••••" + (suffix if len(suffix) == 4 else "")
        if wid == "c360-profile" and data["rows"]:
            from app.services.customer_summary import (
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
        reason = result.get("scope_note")
        if demo and wid == "c360-profile" and rows:
            from app.services.demo_credit import demo_score
            try:
                rows[0].update(demo_score(cif, as_of))
            except Exception:
                return {**result, "source": "unavailable", "message": "Synthetic profile data changed. Retry the query."}
        if not rows and metric and metric.scope == "relationship-manager":
            reason = "No rows for this reporting period and the selected relationship manager."
        limit = APPROVED_QUERY_REGISTRY[tool].max_rows
        if wid == "agb-top-inflow" and expanded_rankings:
            result["title"] = "Deposit Inflow by Branch"
        if wid in {"agb-top-inflow", "agb-branch-deposits"} and not expanded_rankings:
            limit = 10
        if wid == "mkt-dormant-accounts":
            result.update(view="table", primary_measure="balance_lcy")
        if wid in {"rm-best-by-branch", "c360-credit-history"}:
            result["view"] = "table"
            result["primary_measure"] = "deposit_balance_lcy" if wid == 'rm-best-by-branch' else 'od_days'
        if len(rows) >= limit and limit > 1:
            reason = f"Result reached the {limit}-row limit. Coverage may be incomplete."
            result["possibly_truncated"] = True
        return {**result, "tool": data["tool"], "source": source_label(), "snapshot_at": data.get("snapshot_at"), "rows": rows[:limit],
                "message": reason, "row_limit": limit}

    def pinned_get(wid):
        with using_snapshot(pinned_snapshot):
            return get(wid)

    if not ready or len(widget_ids) < 2:
        return {wid: pinned_get(wid) for wid in widget_ids}
    with ThreadPoolExecutor(max_workers=4) as executor:
        return dict(zip(widget_ids, executor.map(pinned_get, widget_ids), strict=True))
