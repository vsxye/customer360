"""Lightweight MCP JSON-RPC 2.0 (2025-03-26) helpers with HMAC-signed caller context."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

MCP_PROTOCOL_VERSION = "2025-03-26"
CONTEXT_HEADER = "X-C360-Context"
SIGNATURE_HEADER = "X-C360-Signature"
MAX_CLOCK_SKEW_SECONDS = 60


def jsonrpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def tool_text_content(payload: dict[str, Any], *, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, default=str, separators=(",", ":"))}],
        "structuredContent": payload,
        "isError": is_error,
    }


def sign_context(secret: str, context: dict[str, Any]) -> tuple[str, str]:
    envelope = {
        "iat": int(time.time()),
        "user": str(context.get("user") or "system"),
        "roles": sorted(set(str(r) for r in (context.get("roles") or ()))),
        "allowed_cifs": sorted(set(str(c) for c in (context.get("allowed_cifs") or ()))),
        "request_id": str(context.get("request_id") or ""),
        "snapshot_id": str(context.get("snapshot_id") or ""),
        "skill_id": str(context.get("skill_id") or ""),
        "dashboard_id": str(context.get("dashboard_id") or ""),
        "as_of_date": str(context.get("as_of_date") or ""),
        "cif": str(context.get("cif") or ""),
        "conversation_summary": str(context.get("conversation_summary") or "")[:400],
        "gateway_via": str(context.get("gateway_via") or ""),
    }
    raw = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    encoded = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).hexdigest()
    return encoded, sig


def verify_context(secret: str, encoded: str | None, sig: str | None) -> dict[str, Any] | None:
    if not secret or not encoded or not sig:
        return None
    expected = hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(encoded.encode("ascii")).decode("utf-8"))
        if not isinstance(data, dict):
            return None
        iat = int(data.get("iat", 0))
        if abs(time.time() - iat) > MAX_CLOCK_SKEW_SECONDS:
            return None
        if not isinstance(data.get("roles"), list) or not isinstance(data.get("allowed_cifs"), list):
            return None
        return data
    except Exception:
        return None
