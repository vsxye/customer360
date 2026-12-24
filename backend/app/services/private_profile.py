"""Public projection and audited, one-request access to customer identity fields."""

from __future__ import annotations

import hmac
import json
import secrets
from datetime import date

from flask import current_app

from app.db.models import DashboardAuditLog
from app.db.session import SessionLocal

PURPOSES = frozenset({"identity_verification", "customer_service", "compliance"})
PRIVATE_FIELDS = (
    "cust_name",
    "per_mobile_number",
    "per_e_mail",
    "hometelephone",
    "per_dt_of_birth",
    "per_national_id",
    "per_passport_no",
    "ppt_exp_date",
    "per_sex",
)
PRESENCE_FIELDS = {
    "per_e_mail": "has_email",
    "per_mobile_number": "has_mobile",
    "hometelephone": "has_home_phone",
    "per_national_id": "has_national_id",
    "per_passport_no": "has_passport",
}
PUBLIC_FIELDS = {
    "cust_type",
    "business_segment",
    "risk_profile",
    "risk_rating",
    "credit_rating",
    "cif_branch",
    "branch_name",
    "cif_creation_date",
    "age_years",
    "tenure_years",
    "tenure_months",
    "rm_id_masked",
}
# KYC details can be an unrestricted text field. Release only recognized status codes.
KYC_STATUSES = {
    "Y",
    "YES",
    "VERIFIED",
    "COMPLETE",
    "COMPLETED",
    "1",
    "ACTIVE",
    "N",
    "NO",
    "0",
    "PENDING",
    "EXPIRED",
    "INACTIVE",
    "UNVERIFIED",
    "INCOMPLETE",
    "REVIEW",
    "REJECTED",
}
IDENTITY_FIELDS = set(PRIVATE_FIELDS) | {
    "name",
    "customer_name",
    "full_name",
    "first_name",
    "last_name",
    "account_name",
    "email",
    "email_address",
    "e_mail",
    "mobile",
    "mobile_number",
    "phone",
    "phone_number",
    "telephone",
    "home_phone",
    "address",
    "home_address",
    "national_id",
    "passport_no",
    "passport_number",
    "dob",
    "date_of_birth",
    "gender",
    "sex",
    "relationship_mngr",
}
ACCOUNT_FIELDS = {
    "account_no",
    "account_number",
    "cif_acc_num",
    "lon_acc_no",
    "debit_ac_no",
    "txn_ref_no",
    "borrower_ref",
    "account_ref",
}


def _masked(value):
    text = str(value)
    if text.startswith("••••"):
        return text[:8]
    return "••••" + (text[-4:] if len(text) > 4 else "")


def public_data(data):
    """Strip private fields from nested summaries and mask financial references."""
    if isinstance(data, list):
        return [public_data(row) for row in data]
    if not isinstance(data, dict):
        return data
    result = {}
    for key, value in data.items():
        field = key.casefold()
        if field in IDENTITY_FIELDS:
            continue
        if field == "kyc_details" and str(value).strip().upper() not in KYC_STATUSES:
            continue
        if field in ACCOUNT_FIELDS and value is not None:
            result[key] = _masked(value)
        else:
            result[key] = public_data(value)
    return result


def public_profile(raw: dict, as_of: date) -> dict:
    """Allowlist the ordinary profile before it reaches reporting or chat."""
    from app.services.customer_summary import age_years

    result = {key: raw[key] for key in PUBLIC_FIELDS if key in raw}
    for field, flag in PRESENCE_FIELDS.items():
        result[flag] = bool(raw.get(field)) if field in raw else raw.get(flag) is True
    status = str(raw.get("kyc_details") or "").strip().upper()
    if status in KYC_STATUSES:
        result["kyc_details"] = status
    age = age_years(raw.get("per_dt_of_birth"), as_of)
    if age is not None:
        result["age_years"] = age
    if raw.get("rm_id"):
        result["rm_id_masked"] = _masked(raw["rm_id"])
    return result


def record_reveal(staff_id: int, cif: str, as_of: str, purpose: str, source: str) -> str:
    """Commit a metadata-only audit entry before any profile leaves the server."""
    ref = secrets.token_hex(16)
    key = current_app.secret_key
    customer = hmac.digest(
        key.encode() if isinstance(key, str) else key, ("customer/" + cif).encode(), "sha256"
    ).hex()
    metadata = {
        "ref": ref,
        "staff_id": staff_id,
        "mode": "private_profile",
        "purpose": purpose,
        "date": as_of,
        "sources": [source],
    }
    with SessionLocal.begin() as db:
        db.add(
            DashboardAuditLog(
                thread_id=ref,
                dashboard_id="customer-360",
                cif=customer,
                prompt=json.dumps(metadata, separators=(",", ":")),
                matched_widgets="c360-profile",
                used_fallback=False,
            )
        )
    return ref
