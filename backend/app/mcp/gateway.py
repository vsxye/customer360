"""Enforced Central MCP Gateway (JSON-RPC 2.0) routing all agent tool calls with full context."""

from __future__ import annotations

import os
import time
from typing import Any

import httpx
from flask import Flask, jsonify, request

from app.config import settings
from app.mcp.protocol import (
    CONTEXT_HEADER,
    MCP_PROTOCOL_VERSION,
    SIGNATURE_HEADER,
    jsonrpc_error,
    jsonrpc_result,
    sign_context,
    tool_text_content,
    verify_context,
)
from app.mcp.registry import MCP_SERVERS, SKILL_REGISTRY, TOOL_REGISTRY

_http = httpx.Client(
    trust_env=False,
    limits=httpx.Limits(max_keepalive_connections=16, max_connections=40),
)
_cooldowns: dict[str, float] = {}


def _secret() -> str:
    return settings.mcp_shared_secret or settings.flask_secret_key


def _downstream_post(
    server_name: str,
    method: str,
    params: dict[str, Any] | None = None,
    *,
    caller_ctx: dict[str, Any] | None = None,
    timeout: float = 35.0,
) -> dict[str, Any]:
    spec = MCP_SERVERS.get(server_name)
    if spec is None:
        return {"ok": False, "status_code": 404, "error": "unknown_mcp_server", "latency_ms": 0}
    if time.monotonic() < _cooldowns.get(server_name, 0):
        return {"ok": False, "status_code": 503, "error": "circuit_open", "latency_ms": 0}

    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if caller_ctx is not None:
        propagated = {**caller_ctx, "gateway_via": "mcp-gateway"}
        enc, sig = sign_context(_secret(), propagated)
        headers[CONTEXT_HEADER] = enc
        headers[SIGNATURE_HEADER] = sig

    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    started = time.perf_counter()
    try:
        res = _http.post(spec.url, headers=headers, json=payload, timeout=timeout)
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        body = res.json() if res.content else {}
        if res.status_code == 403:
            return {"ok": False, "status_code": 403, "body": body, "latency_ms": latency_ms}
        res.raise_for_status()
        _cooldowns.pop(server_name, None)
        return {"ok": True, "status_code": res.status_code, "body": body, "latency_ms": latency_ms}
    except (httpx.TimeoutException, httpx.ConnectError) as exc:
        _cooldowns[server_name] = time.monotonic() + 10.0
        return {
            "ok": False,
            "status_code": 502,
            "error": type(exc).__name__,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
        }
    except Exception as exc:
        return {
            "ok": False,
            "status_code": 502,
            "error": type(exc).__name__,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
        }


def _check_skill_and_role(tool_name: str, caller: dict[str, Any]) -> tuple[bool, str | None]:
    spec = TOOL_REGISTRY.get(tool_name)
    if spec is None:
        return False, "unknown_tool"
    roles = set(caller.get("roles") or ())
    if spec.required_roles and not roles.intersection(spec.required_roles):
        return False, "forbidden_role"
    skill_id = str(caller.get("skill_id") or "").strip()
    if skill_id and skill_id in SKILL_REGISTRY:
        skill = SKILL_REGISTRY[skill_id]
        if spec.server not in skill.servers:
            return False, f"server_not_in_skill:{skill_id}:{spec.server}"
    return True, None


def create_gateway_app() -> Flask:
    app = Flask("mcp-gateway")
    app.secret_key = settings.flask_secret_key

    @app.get("/health")
    def health():
        servers: dict[str, Any] = {}
        for name, spec in MCP_SERVERS.items():
            hurl = spec.url.rsplit("/mcp", 1)[0] + "/health"
            t0 = time.perf_counter()
            try:
                r = _http.get(hurl, timeout=3.0)
                body = r.json() if r.status_code == 200 else {}
                servers[name] = {
                    "healthy": r.status_code == 200 and body.get("status") == "ok",
                    "url": spec.url,
                    "title": spec.title,
                    "trust_boundary": spec.trust_boundary,
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "tools": body.get("tools", 0),
                    "connector": body.get("connector"),
                    "read_only": body.get("read_only", True),
                }
            except Exception as exc:
                servers[name] = {
                    "healthy": False,
                    "url": spec.url,
                    "title": spec.title,
                    "trust_boundary": spec.trust_boundary,
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "error": type(exc).__name__,
                }
        all_ok = all(s["healthy"] for s in servers.values())
        return jsonify(
            {
                "status": "ok" if all_ok else "degraded",
                "server": "mcp-gateway",
                "gateway_enforced": True,
                "protocol": MCP_PROTOCOL_VERSION,
                "all_healthy": all_ok,
                "downstream_count": len(servers),
                "tools": len(TOOL_REGISTRY),
                "skills": len(SKILL_REGISTRY),
                "servers": servers,
            }
        ), (200 if all_ok else 503)

    @app.post("/mcp")
    def mcp_gateway():
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or body.get("jsonrpc") != "2.0":
            return jsonify(jsonrpc_error(None, -32600, "Invalid JSON-RPC 2.0 request")), 400
        req_id = body.get("id")
        method = body.get("method")
        params = body.get("params") if isinstance(body.get("params"), dict) else {}

        if method == "initialize":
            return jsonify(
                jsonrpc_result(
                    req_id,
                    {
                        "protocolVersion": MCP_PROTOCOL_VERSION,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {
                            "name": "mcp-gateway",
                            "version": "2026.12.24.3",
                            "title": "Enforced Central MCP Gateway",
                        },
                    },
                )
            )
        if method == "ping":
            return jsonify(jsonrpc_result(req_id, {"gateway": "mcp-gateway", "downstream": len(MCP_SERVERS)}))
        if method == "notifications/initialized":
            return ("", 204)
        if method == "tools/list":
            target = str(params.get("server") or "").strip()
            tools = [
                {**t.as_mcp_tool(), "server": t.server, "requiredRoles": list(t.required_roles)}
                for t in TOOL_REGISTRY.values()
                if not target or t.server == target
            ]
            return jsonify(jsonrpc_result(req_id, {"tools": tools, "gateway": "mcp-gateway"}))
        if method == "tools/call":
            caller = verify_context(
                _secret(),
                request.headers.get(CONTEXT_HEADER),
                request.headers.get(SIGNATURE_HEADER),
            )
            if caller is None:
                return jsonify(jsonrpc_error(req_id, -32001, "Missing or invalid signed caller context")), 401

            tool_name = str(params.get("name") or "")
            requested_server = str(params.get("server") or "").strip()
            spec = TOOL_REGISTRY.get(tool_name)
            if spec is None:
                return jsonify(
                    jsonrpc_result(
                        req_id,
                        tool_text_content({"error": "unknown_tool", "tool": tool_name}, is_error=True),
                    )
                ), 404
            target_server = spec.server
            if requested_server and requested_server != target_server:
                return jsonify(
                    jsonrpc_result(
                        req_id,
                        tool_text_content(
                            {
                                "error": "server_mismatch",
                                "tool": tool_name,
                                "requested": requested_server,
                                "owner": target_server,
                            },
                            is_error=True,
                        ),
                    )
                ), 400

            allowed, reason = _check_skill_and_role(tool_name, caller)
            if not allowed:
                return jsonify(
                    jsonrpc_result(
                        req_id,
                        tool_text_content(
                            {
                                "error": reason or "forbidden",
                                "tool": tool_name,
                                "server": target_server,
                                "gateway": "mcp-gateway",
                            },
                            is_error=True,
                        ),
                    )
                ), 403

            args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
            timeout = float(params.get("timeout") or 45.0)
            timeout = max(2.0, min(timeout, 90.0))
            downstream = _downstream_post(
                target_server,
                "tools/call",
                {"name": tool_name, "arguments": args},
                caller_ctx=caller,
                timeout=timeout,
            )
            if downstream.get("status_code") == 403:
                return jsonify(downstream["body"]), 403
            if not downstream.get("ok"):
                return jsonify(
                    jsonrpc_result(
                        req_id,
                        tool_text_content(
                            {
                                "error": downstream.get("error") or "downstream_unavailable",
                                "server": target_server,
                                "tool": tool_name,
                                "gateway": "mcp-gateway",
                            },
                            is_error=True,
                        ),
                    )
                )
            dbody = downstream.get("body") or {}
            if "error" in dbody:
                return jsonify(jsonrpc_error(req_id, -32603, dbody["error"].get("message", "downstream_rpc_error")))
            result = dbody.get("result") or {}
            result.setdefault("_gateway", {
                "via": "mcp-gateway",
                "target_server": target_server,
                "target_tool": tool_name,
                "skill_id": caller.get("skill_id") or "",
                "latency_ms": downstream.get("latency_ms", 0),
            })
            return jsonify(jsonrpc_result(req_id, result))

        return jsonify(jsonrpc_error(req_id, -32601, f"Method not found: {method}")), 404

    return app


app = create_gateway_app() if os.environ.get("MCP_SERVER_NAME") == "mcp-gateway" else None
