"""Resolve only structured identifiers. Never trust a client-supplied account/CIF pair."""

from __future__ import annotations

import hmac
import re
from datetime import date

from flask import current_app, has_app_context, jsonify, request

from app.auth import can_access_customer, can_access_report, require_auth
from app.config import settings
from app.services.customer_repository import parse_iso_date
from app.services.oracle_service import execute_approved_query, is_reporting_configured
from app.services.reporting_store import (
    DEMO_LABEL,
    selected_snapshot,
    source_label,
    using_snapshot,
)

NOT_FOUND = "No unique record is available for that identifier."
UNAVAILABLE = "The reporting source is unavailable. Try again after checking the connection."
ID_PATTERN = re.compile(r"(?=.*[0-9])[A-Za-z0-9-]{1,64}")
REFERENCE_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")
ACCOUNT_LIMIT = 200


class ContextError(ValueError):
    """A safe, actionable error that contains no identifiers or driver details."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def account_token(cif: str, number: str, kind: str) -> str:
    # Scope the opaque selector by environment, product and CIF. Authorization
    # and the account mapping are still checked again on every use.
    key = current_app.secret_key if has_app_context() else settings.flask_secret_key
    if isinstance(key, str):
        key = key.encode()
    value = "\x00".join(("account-v1", source_label(), cif, kind, number))
    return hmac.digest(key, value.encode(), "sha256").hex()[:32]


def _linked_accounts(cif, as_of):
    rows = execute_approved_query("CUSTOMER_ACCOUNT_OPTIONS", {"cust_no": cif, "exec_date": as_of})
    if len(rows) > ACCOUNT_LIMIT:
        raise ContextError(
            "More than 200 accounts are linked. Ask a reporting administrator to review the mapping.",
            409,
        )
    linked = {}
    for row in rows:
        number = str(row.get("account_no") or "").strip()
        if not number or number in linked:
            raise ContextError(
                "An account mapping is ambiguous. Please verify the reference data.", 409
            )
        linked[number] = {
            "account_id": account_token(cif, number, row["kind"]),
            "masked_account": "••••" + (number[-4:] if len(number) > 4 else ""),
            **{key: row.get(key) for key in ("kind", "product", "currency", "status")},
        }
    return linked


def _unique_owner(number):
    matches = execute_approved_query("ACCOUNT_CUSTOMER", {"account_no": number})
    if len(matches) != 1 or not matches[0].get("cust_no"):
        raise ContextError(NOT_FOUND, 404)
    return str(matches[0]["cust_no"])


def selected_account(cif: str, as_of: date, account_id: str) -> tuple[str, str]:
    """Resolve a selector inside the pinned snapshot, before dispatch to worker threads."""
    for number, option in _linked_accounts(cif, as_of).items():
        if option["account_id"] == account_id and _unique_owner(number) == cif:
            return number, option["kind"]
    raise ContextError("The selected account is no longer available. Choose another account.", 404)


def _resolve_customer(id_type, identifier, as_of, demo):
    cif = _unique_owner(identifier) if id_type == "account_no" else identifier
    if not ID_PATTERN.fullmatch(cif) or (not demo and not can_access_customer(cif)):
        raise ContextError(NOT_FOUND, 404)
    reference = execute_approved_query("CUSTOMER_REFERENCE", {"cust_no": cif})
    counts = [row["matches"] for row in reference]
    if not any(counts) or any(count > 1 for count in counts):
        raise ContextError(NOT_FOUND, 404)
    accounts = _linked_accounts(cif, as_of)
    data = {"cust_no": cif, "accounts": list(accounts.values())}
    if id_type == "account_no":
        if identifier not in accounts:
            raise ContextError(NOT_FOUND, 404)
        data["account_id"] = accounts[identifier]["account_id"]
    periods = execute_approved_query("CUSTOMER_PERIODS", {"cust_no": cif})
    data["available_periods"] = {
        kind: [str(row["exec_date"])[:10] for row in periods if row["kind"] == kind][:12]
        for kind in ("deposit", "loan")
    }
    return data


def _resolve_reference(id_type, identifier, demo):
    if not demo and not can_access_report(
        "relationship-manager" if id_type == "rm_id" else "branch"
    ):
        raise ContextError("Bank reporting access is required.", 403)
    if id_type == "branch_code":
        branches = execute_approved_query("BRANCH_NAME", {"branch_code": identifier})
        if len(branches) != 1 or not branches[0].get("branch_name"):
            raise ContextError(NOT_FOUND, 404)
        return {"branch_code": identifier, "branch_name": branches[0]["branch_name"]}

    managers = execute_approved_query("RM_REFERENCE", {"rm_id": identifier})
    if len(managers) != 1 or not managers[0].get("rm_name"):
        raise ContextError(NOT_FOUND, 404)
    rows = execute_approved_query("RM_LINKED_CUSTOMERS", {"rm_id": identifier})
    return {
        "rm_id": identifier,
        "rm_name": managers[0]["rm_name"],
        "customers": [
            {"cust_no": row["cust_no"]}
            for row in rows[:ACCOUNT_LIMIT]
            if demo or can_access_customer(str(row["cust_no"]))
        ],
        "truncated": len(rows) > ACCOUNT_LIMIT,
    }


def resolve_context(id_type, identifier, as_of_date=None, demo=False):
    if not isinstance(id_type, str) or id_type not in {"cif", "account_no", "rm_id", "branch_code"}:
        raise ContextError("Choose a CIF, account number, RM ID or branch code.")
    if not isinstance(identifier, str) or type(demo) is not bool:
        raise ContextError("Enter a valid identifier and workspace.")
    if demo and not settings.developer_fixtures:
        raise ContextError("This data source is unavailable.", 403)
    if not demo and settings.demo_only:
        raise ContextError("Only Synthetic Demo Data is available in this workspace.", 403)
    identifier = identifier.strip()
    customer = id_type in {"cif", "account_no"}
    pattern = ID_PATTERN if customer else REFERENCE_PATTERN
    if not pattern.fullmatch(identifier):
        raise ContextError("Enter a valid identifier.")
    try:
        as_of = as_of_date if type(as_of_date) is date else parse_iso_date(as_of_date)
    except (TypeError, ValueError) as exc:
        raise ContextError("Use a valid reporting date in YYYY-MM-DD format.") from exc
    try:
        info = selected_snapshot(demo)
        with using_snapshot(info):
            if not is_reporting_configured():
                raise ContextError(UNAVAILABLE, 503)
            data = (
                _resolve_customer(id_type, identifier, as_of, demo)
                if customer
                else _resolve_reference(id_type, identifier, demo)
            )
            return {
                "resolved": True,
                "verified": True,
                "source": source_label(),
                "demo": demo,
                "as_of_date": as_of.isoformat(),
                **data,
                **({"label": DEMO_LABEL} if demo else {}),
                **({"snapshot_id": info["run_id"]} if info else {}),
            }
    except ContextError:
        raise
    except Exception as exc:
        message = (
            "Synthetic Demo Data is unavailable. Check the demo seed." if demo else UNAVAILABLE
        )
        raise ContextError(message, 503) from exc


resolve_identifier = resolve_context


def init_context_routes(app):
    @app.post("/api/context/resolve")
    @require_auth()
    def context_lookup():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(resolved=False, message="Specify an identifier."), 400
        try:
            result = resolve_context(
                payload.get("id_type"),
                payload.get("identifier"),
                payload.get("as_of_date"),
                payload.get("demo", False),
            )
        except ContextError as exc:
            return jsonify(resolved=False, message=str(exc)), exc.status_code
        response = jsonify(result)
        response.headers["Cache-Control"] = "no-store"
        return response

    if not settings.developer_fixtures:
        return

    @app.post("/api/demo/reset")
    @require_auth(("admin", "demo_admin"))
    def reset_demo():
        if not settings.developer_fixtures:
            return jsonify(message="This data source is unavailable."), 403
        if not settings.auth_enabled:
            return jsonify(message="Sign in as a demo administrator to reset the data."), 403
        from app.db.seed_demo import seed_demo

        try:
            seed_demo(reset=True)
        except Exception:
            return jsonify(message="Demo reset failed. The previous data was preserved."), 503
        return jsonify(reset=True, source="demo-reporting", label=DEMO_LABEL)


def demo_credit_assessment(prompt, history, cif, as_of_date):
    if not settings.developer_fixtures:
        raise ContextError("This data source is unavailable.", 403)
    from app.services.demo_credit import assess_demo

    return assess_demo(prompt, history, cif, as_of_date)
