"""Private, versioned conversation snapshots for authenticated staff only."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from flask import Blueprint, jsonify, request
from sqlalchemy import String, cast, delete, select, update
from sqlalchemy.orm import defer
from werkzeug.exceptions import RequestEntityTooLarge

from app import auth
from app.config import settings
from app.db.staff_models import SavedConversation
from app.services.customer_repository import parse_iso_date
from app.services.private_profile import IDENTITY_FIELDS
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

conversations = Blueprint("conversations", __name__, url_prefix="/api/conversations")
MAX_WORKSPACE_BYTES = 4 * 1024 * 1024
LINKED_CUSTOMER = re.compile(r"CIF ([A-Za-z0-9-]{1,64})", re.I)


class HistoryError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@conversations.errorhandler(HistoryError)
def _invalid(exc):
    return jsonify(message=str(exc)), exc.status


@conversations.errorhandler(RequestEntityTooLarge)
def _too_large(_exc):
    return jsonify(message="This conversation exceeds 4 MiB. Start a new conversation."), 413


def _payload(allowed: set[str]) -> dict[str, Any]:
    request.max_content_length = MAX_WORKSPACE_BYTES
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.keys() - allowed:
            raise HistoryError("Invalid conversation fields.")
        # Reject non-JSON floats, malformed Unicode and invalid database text.
        encoded = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        if b"\\u0000" in encoded:
            raise HistoryError("Invalid character.")
    except (ValueError, RecursionError) as error:
        raise HistoryError("Invalid conversation data.") from error
    return data


def _owner() -> int:
    user = auth.current_staff()
    if not user or not user.get("id"):
        raise HistoryError("Sign in as a staff member to save conversations.", 401)
    return user["id"]


def _ensure_enabled(demo: bool) -> None:
    if not demo and settings.demo_only:
        raise HistoryError("Only synthetic conversations are available in this workspace.", 403)
    if demo and not settings.developer_fixtures:
        raise HistoryError("Demo mode is disabled.", 403)


def _demo() -> bool:
    demo = request.args.get("demo", "false")
    if demo not in ("true", "false"):
        raise HistoryError("Specify true or false for demo.")
    _ensure_enabled(demo == "true")
    return demo == "true"


def _can_read(row: SavedConversation) -> bool:
    if row.demo:
        return True
    if not auth.can_open_dashboard(row.dashboard_id):
        return False
    if not all(auth.can_open_dashboard(board) for board in row.required_boards or []):
        return False
    return (not row.requires_bank or auth.can_access_report("bank")) and all(
        auth.can_access_customer(cif) for cif in row.cifs
    )


# No contact, identity or credential payload should be persisted through the
# client-editable workspace. Also process historical responses on every read.
# Context references, masked account labels and financial measurements remain
# available under their original customer and dashboard permissions.
_PRIVATE_KEYS = {
    "perpassportno",
    "pernationalid",
    "permobilenumber",
    "hometelephone",
    "peremail",
    "perdtofbirth",
    "pptexpdate",
    "kycdetails",
    "nationalid",
    "nationalidnumber",
    "passport",
    "passportno",
    "passportnumber",
    "dob",
    "dateofbirth",
    "birthdate",
    "address",
    "homeaddress",
    "email",
    "emailaddress",
    "phone",
    "telephone",
    "mobile",
    "mobilenumber",
    "phonenumber",
    "privateprofile",
    "privatedetails",
    "privatefields",
    "password",
    "pin",
    "passcode",
    "otp",
    "cvv",
    "secret",
    "accesstoken",
    "refreshtoken",
}
_PRIVATE_KEYS.update(field.replace("_", "") for field in IDENTITY_FIELDS if field != "name")
_CONTACT = re.compile(
    r"(?i)(?:[\w.+-]{1,96}@[\w.-]{1,140}\.[a-z]{2,24}\b|"
    r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)|"
    r"\b(?:mobile|telephone|phone|passport|national[ _-]?id|dob|pin|password|otp|cvv|"
    r"(?:bank )?account (?:no\.?|number))\s*(?:is\s+|[:=#]\s*|\s+)(?=[\w+./-]*\d)[\w+./-]{3,80})"
)
_TEXT_KEYS = {
    "text",
    "question",
    "prompt",
    "viewprompt",
    "title",
    "label",
    "description",
    "subtitle",
    "summary",
    "note",
    "detail",
    "value",
    "rowsearch",
    "message",
}


def _clean_text(value):
    return _CONTACT.sub("[redacted]", value)


def _clean_workspace(value, field="", level=0):
    if level > 48:
        raise HistoryError("Workspace nesting is too deep.")
    if isinstance(value, list):
        return [_clean_workspace(v, field, level + 1) for v in value]
    if isinstance(value, dict):
        clean = {}
        for key, item in value.items():
            name = re.sub(r"[^a-z0-9]", "", key.lower())
            if name in _PRIVATE_KEYS:
                clean[key] = None
            elif (
                name
                in {
                    "accountno",
                    "cifaccnum",
                    "lonaccno",
                    "accno",
                    "debitacno",
                    "creditacno",
                    "acno",
                    "txnrefno",
                    "borrowerref",
                    "accountref",
                    "accountnumber",
                }
                and item
            ):
                raw = str(item)
                clean[key] = "••••" + raw[-4:] if len(raw) > 4 else "••••"
            else:
                clean[key] = _clean_workspace(item, name, level + 1)
        return clean
    if isinstance(value, str) and field in _TEXT_KEYS:
        return _clean_text(value)
    return value


def _summary(row: SavedConversation) -> dict[str, Any]:
    return {
        "id": row.id,
        "title": _clean_text(row.title),
        "dashboard_id": row.dashboard_id,
        "demo": row.demo,
        "version": row.version,
        "updated_at": (
            row.updated_at if row.updated_at.tzinfo else row.updated_at.replace(tzinfo=UTC)
        ).isoformat(),
    }


def _validate_ids(context: dict, date: str, demo: bool) -> None:
    from app.services.context_resolver import ContextError, resolve_context

    for key in ("cif", "rm_id", "branch_code"):
        if not context.get(key):
            continue
        try:
            data = resolve_context(key, context[key], date, demo=demo)
        except ContextError as error:
            if error.status_code == 503:
                raise HistoryError(
                    "Unable to revalidate the saved context. Try again later.", 503
                ) from error
            raise HistoryError("This saved context is no longer available.", 409) from error
        if not data.get("resolved") or not data.get("verified"):
            raise HistoryError("The saved identifier could not be verified.", 409)
        if key == "cif" and context.get("account_id"):
            accounts = data.get("accounts", [])
            if not any(item.get("account_id") == context["account_id"] for item in accounts):
                raise HistoryError(
                    "The selected account is no longer linked to this customer.", 409
                )


def _check_workspace(row: SavedConversation, workspace: dict) -> None:
    if not isinstance(workspace, dict):
        raise HistoryError("Provide a workspace.")
    context = workspace.get("context", {})
    if (
        not isinstance(context, dict)
        or context.keys()
        - {"cif", "account_id", "masked_account", "rm_id", "branch_code", "currency"}
        or any(not isinstance(value, str) or len(value) > 256 for value in context.values())
    ):
        raise HistoryError("Invalid workspace context.")
    if context.get("account_id") and not context.get("cif"):
        raise HistoryError("Select a customer before an account.")
    try:
        date = parse_iso_date(workspace.get("as_of_date")).isoformat()
    except (ValueError, TypeError) as error:
        raise HistoryError("Invalid reporting date.") from error
    turns = workspace.get("turns", [])
    entries = workspace.get("entries", [])
    if not isinstance(turns, list) or not isinstance(entries, list):
        raise HistoryError("Invalid conversation or widgets.")
    datasets = list(entries)
    assessments = [workspace.get("credit")]
    cifs = set(row.cifs)
    for turn in turns:
        if not isinstance(turn, dict) or not isinstance(turn.get("datasets", []), list):
            raise HistoryError("Invalid conversation turn.")
        datasets.extend(turn.get("datasets", []))
        assessments.append(turn.get("credit"))
        choices = turn.get("choices", [])
        if not isinstance(choices, list) or not all(isinstance(item, dict) for item in choices):
            raise HistoryError("Invalid conversation choices.")
        # A saved manager's customer picker contains CIFs even before selection.
        for choice in choices:
            if choice.get("dashboard_id") == "customer-360":
                match = LINKED_CUSTOMER.fullmatch(str(choice.get("prompt", "")))
                if match:
                    cifs.add(match[1])
    for assessment in assessments:
        if assessment is None:
            continue
        if not isinstance(assessment, dict):
            raise HistoryError("Invalid saved credit assessment.")
        source = assessment.get("source_mode")
        if source in ("SYNTHETIC_DEMO", "LOCAL_SNAPSHOT", "LIVE_EVIDENCE"):
            if row.demo != (source == "SYNTHETIC_DEMO"):
                raise HistoryError("Demo and banking assessments cannot be mixed.")
    # Record authorizations separately from editable card state. Moving the
    # conversation or removing a widget must not discard an earlier grant.
    boards = set(row.required_boards or [])
    needs_bank = False
    if context.get("rm_id"):
        boards.add("rm")
    if row.dashboard_id not in ("customer-360", "all-scope"):
        boards.add(row.dashboard_id)
    if context.get("branch_code") and row.dashboard_id == "customer-360":
        needs_bank = True
    for item in datasets:
        if not isinstance(item, dict):
            raise HistoryError("Invalid saved report.")
        source = item.get("source")
        if source in ("demo", "demo-reporting", "oracle-thin", "postgres-snapshot"):
            if row.demo != (source in ("demo", "demo-reporting")):
                raise HistoryError("Demo and banking reports cannot be mixed.")
        metric = item.get("metric_id") or item.get("id")
        owners = [
            key
            for key, ids in DASHBOARD_ALL_WIDGETS.items()
            if key != "customer-360" and metric in ids
        ]
        if owners:
            boards.add(row.dashboard_id if row.dashboard_id in owners else owners[0])
        elif item.get("scope") in ("bank", "relationship-manager"):
            # Legacy records without a metric identifier need the broader grant.
            needs_bank = True
    if not row.demo:
        row.requires_bank = row.requires_bank or needs_bank
        row.required_boards = sorted(boards)
        if context.get("cif"):
            cifs.add(context["cif"])
        row.cifs = sorted(cifs)
        if not _can_read(row):
            raise HistoryError("You no longer have access to this workspace.", 403)
    if any(context.get(k) for k in ("cif", "rm_id", "branch_code")):
        _validate_ids(context, date, row.demo)
    row.workspace = _clean_workspace(workspace)


def _apply(row: SavedConversation, data: dict) -> None:
    title = data.get("title", row.title)
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 160:
        raise HistoryError("Provide a title between 1 and 160 characters.")
    dashboard = data.get("dashboard_id", row.dashboard_id)
    if not isinstance(dashboard, str) or dashboard not in DASHBOARD_ALL_WIDGETS:
        raise HistoryError("Select a valid dashboard.")
    row.title = _clean_text(title.strip())[:160]
    row.dashboard_id = dashboard
    _check_workspace(row, data.get("workspace", row.workspace))
    row.version += 1
    row.updated_at = datetime.now(UTC)


@conversations.post("/search")
@conversations.get("")
@auth.require_auth()
def list_conversations():
    owner, demo = _owner(), _demo()
    data = _payload({"q"}) if request.method == "POST" else request.args
    if not isinstance(data.get("q", ""), str):
        raise HistoryError("Invalid search text.")
    query = data.get("q", "").strip()[:160]
    if "\x00" in query:
        raise HistoryError("Invalid search text.")
    stmt = select(SavedConversation).where(
        SavedConversation.staff_id == owner,
        SavedConversation.demo == demo,
    )
    if query:
        stmt = stmt.where(
            SavedConversation.title.icontains(query, autoescape=True)
            | cast(SavedConversation.workspace["turns"], String).icontains(query, autoescape=True)
        )
    else:
        stmt = stmt.options(defer(SavedConversation.workspace))
    with auth.staff_transaction() as db:
        rows = db.scalars(
            stmt.order_by(SavedConversation.updated_at.desc()).execution_options(yield_per=16)
        )
        matches = []
        for row in rows:
            if not _can_read(row):
                continue
            summary = _summary(row)
            if query and query.casefold() not in summary["title"].casefold():
                visible = _clean_workspace(row.workspace.get("turns", []))
                if query.casefold() not in json.dumps(visible, ensure_ascii=False).casefold():
                    continue
            matches.append(summary)
        return jsonify(conversations=matches)


@conversations.post("")
@auth.require_auth()
def create_conversation():
    owner = _owner()
    data = _payload({"title", "demo", "dashboard_id", "workspace"})
    requested_mode = _demo() if "demo" in request.args else None
    demo = data.get("demo", requested_mode or False)
    if not isinstance(demo, bool) or (requested_mode is not None and demo != requested_mode):
        raise HistoryError("Invalid demo selection.")
    _ensure_enabled(demo)
    row = SavedConversation(
        id=str(uuid4()), staff_id=owner, demo=demo, version=0, cifs=[], requires_bank=False
    )
    _apply(row, data)
    with auth.staff_transaction() as db:
        db.add(row)
        return jsonify(**_summary(row), workspace=row.workspace), 201


@conversations.route("/<string:conversation_id>", methods=["GET", "PATCH", "DELETE"])
@auth.require_auth()
def conversation(conversation_id: str):
    owner, demo = _owner(), _demo()
    filters = (
        SavedConversation.id == conversation_id,
        SavedConversation.staff_id == owner,
        SavedConversation.demo == demo,
    )
    # Release the staff connection before revalidating identifiers against reporting.
    # A conditional write prevents stale clients overwriting another session's work.
    with auth.staff_transaction() as db:
        row = db.scalar(select(SavedConversation).where(*filters))
        if not row or not _can_read(row):
            raise HistoryError("Conversation not found.", 404)
        db.expunge(row)
    if request.method in {"GET", "HEAD"}:
        _check_workspace(row, row.workspace)
        return jsonify(**_summary(row), workspace=row.workspace)

    data = _payload({"version", "title", "dashboard_id", "workspace"})
    stale = "Conversation changed. Reopen it to see the latest version."
    if type(data.get("version")) is not int or data["version"] != row.version:
        raise HistoryError(stale, 409)
    changes = (*filters, SavedConversation.version == row.version)
    if request.method == "DELETE":
        statement = delete(SavedConversation).where(*changes)
    else:
        _apply(row, data)
        statement = (
            update(SavedConversation)
            .where(*changes)
            .values(
                title=row.title,
                dashboard_id=row.dashboard_id,
                updated_at=row.updated_at,
                version=row.version,
                workspace=row.workspace,
                requires_bank=row.requires_bank,
                required_boards=row.required_boards,
                cifs=row.cifs,
            )
        )
    with auth.staff_transaction() as db:
        if db.execute(statement).rowcount != 1:
            raise HistoryError(stale, 409)
    if request.method == "DELETE":
        return jsonify(deleted=True)
    return jsonify(**_summary(row), workspace=row.workspace)
