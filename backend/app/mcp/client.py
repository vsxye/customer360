"""Pooled Streamable HTTP MCP client enforcing central mcp-gateway routing + HMAC caller context."""

from __future__ import annotations

import json
import time
from threading import Lock
from typing import Any

import httpx

from app.config import settings
from app.mcp.protocol import CONTEXT_HEADER, MCP_PROTOCOL_VERSION, SIGNATURE_HEADER, sign_context
from app.mcp.registry import MCP_SERVERS

_client: httpx.Client | None = None
_client_lock = Lock()
_cooldowns: dict[str, float] = {}


def _get_client() -> httpx.Client:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = httpx.Client(
                    trust_env=False,
                    limits=httpx.Limits(max_keepalive_connections=16, max_connections=32),
                )
    return _client


def _mcp_secret() -> str:
    return settings.mcp_shared_secret or settings.flask_secret_key


def _endpoint_for(server_name: str) -> tuple[str, str]:
    """Return (target_url, cooldown_key), enforcing mcp-gateway when enabled."""
    if settings.mcp_gateway_enabled:
        return settings.mcp_gateway_url, "mcp-gateway"
    spec = MCP_SERVERS.get(server_name)
    return (spec.url if spec else ""), server_name


def _post_rpc(
    server_name: str,
    method: str,
    params: dict[str, Any] | None = None,
    *,
    caller_ctx: dict[str, Any] | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    url, key = _endpoint_for(server_name)
    if not url:
        return {"ok": False, "server": server_name, "error": "unknown_mcp_server", "latency_ms": 0}
    if time.monotonic() < _cooldowns.get(key, 0):
        return {"ok": False, "server": server_name, "error": "circuit_open", "latency_ms": 0}

    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if caller_ctx is not None:
        encoded, sig = sign_context(_mcp_secret(), caller_ctx)
        headers[CONTEXT_HEADER] = encoded
        headers[SIGNATURE_HEADER] = sig

    rpc_params = dict(params or {})
    if settings.mcp_gateway_enabled:
        rpc_params.setdefault("server", server_name)
        if timeout is not None and method == "tools/call":
            rpc_params["timeout"] = timeout

    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": rpc_params}
    started = time.perf_counter()
    try:
        res = _get_client().post(
            url,
            headers=headers,
            json=payload,
            timeout=timeout if timeout is not None else settings.mcp_timeout_seconds,
        )
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        if res.status_code == 403:
            body = res.json() if res.content else {}
            err_result = (body.get("result") or {}).get("structuredContent") or {}
            return {
                "ok": False,
                "server": server_name,
                "gateway": settings.mcp_gateway_enabled,
                "error": err_result.get("error", "forbidden"),
                "data": err_result,
                "latency_ms": latency_ms,
            }
        res.raise_for_status()
        body = res.json()
        _cooldowns.pop(key, None)
        if "error" in body:
            return {
                "ok": False,
                "server": server_name,
                "gateway": settings.mcp_gateway_enabled,
                "error": body["error"].get("message", "rpc_error"),
                "latency_ms": latency_ms,
            }
        return {
            "ok": True,
            "server": server_name,
            "gateway": settings.mcp_gateway_enabled,
            "result": body.get("result", {}),
            "latency_ms": latency_ms,
        }
    except (httpx.TimeoutException, httpx.ConnectError) as exc:
        _cooldowns[key] = time.monotonic() + 15.0
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        return {
            "ok": False,
            "server": server_name,
            "gateway": settings.mcp_gateway_enabled,
            "error": type(exc).__name__,
            "latency_ms": latency_ms,
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        return {
            "ok": False,
            "server": server_name,
            "gateway": settings.mcp_gateway_enabled,
            "error": type(exc).__name__,
            "latency_ms": latency_ms,
        }


def initialize_mcp_server(server_name: str = "mcp-gateway") -> dict[str, Any]:
    return _post_rpc(
        server_name,
        "initialize",
        {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "customer360-backend", "version": "2026.12.24.3"},
        },
    )


def list_mcp_tools(server_name: str = "") -> dict[str, Any]:
    return _post_rpc(server_name or "mcp-gateway", "tools/list", {})


def call_mcp_tool(
    server_name: str,
    tool_name: str,
    arguments: dict[str, Any] | None = None,
    *,
    caller_ctx: dict[str, Any] | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    resp = _post_rpc(
        server_name,
        "tools/call",
        {"name": tool_name, "arguments": arguments or {}},
        caller_ctx=caller_ctx or {"user": "gateway", "roles": [], "allowed_cifs": []},
        timeout=timeout,
    )
    if not resp["ok"]:
        return resp
    result = resp["result"]
    data = result.get("structuredContent")
    if data is None:
        content = result.get("content") or []
        if content and content[0].get("type") == "text":
            try:
                data = json.loads(content[0]["text"])
            except Exception:
                data = {"text": content[0]["text"]}
        else:
            data = {}
    return {
        "ok": not bool(result.get("isError")),
        "server": server_name,
        "tool": tool_name,
        "gateway": bool(result.get("_gateway") or settings.mcp_gateway_enabled),
        "gateway_meta": result.get("_gateway"),
        "data": data,
        "latency_ms": resp["latency_ms"],
    }


def check_all_mcp_servers() -> dict[str, Any]:
    if settings.mcp_gateway_enabled:
        gw_health = settings.mcp_gateway_url.rsplit("/mcp", 1)[0] + "/health"
        started = time.perf_counter()
        try:
            res = _get_client().get(gw_health, timeout=5.0)
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            body = res.json() if res.content else {}
            return {
                "gateway_enforced": True,
                "gateway_url": settings.mcp_gateway_url,
                "gateway_healthy": res.status_code == 200 and body.get("all_healthy", False),
                "gateway_latency_ms": latency_ms,
                "downstream_count": body.get("downstream_count", len(MCP_SERVERS)),
                "tools": body.get("tools", 0),
                "skills": body.get("skills", 0),
                "all_healthy": bool(body.get("all_healthy", False)),
                "servers": body.get("servers", {}),
            }
        except Exception as exc:
            return {
                "gateway_enforced": True,
                "gateway_url": settings.mcp_gateway_url,
                "gateway_healthy": False,
                "all_healthy": False,
                "error": type(exc).__name__,
                "servers": {},
            }

    statuses: dict[str, Any] = {}
    for name, spec in MCP_SERVERS.items():
        health_url = spec.url.rsplit("/mcp", 1)[0] + "/health"
        started = time.perf_counter()
        try:
            res = _get_client().get(health_url, timeout=3.0)
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            body = res.json() if res.status_code == 200 else {}
            statuses[name] = {
                "healthy": res.status_code == 200 and body.get("status") == "ok",
                "url": spec.url,
                "title": spec.title,
                "trust_boundary": spec.trust_boundary,
                "latency_ms": latency_ms,
                "tools": body.get("tools", 0),
                "connector": body.get("connector"),
                "read_only": body.get("read_only", True),
            }
        except Exception as exc:
            statuses[name] = {
                "healthy": False,
                "url": spec.url,
                "title": spec.title,
                "trust_boundary": spec.trust_boundary,
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "error": type(exc).__name__,
            }
    return {
        "gateway_enforced": False,
        "all_healthy": all(item["healthy"] for item in statuses.values()),
        "servers": statuses,
    }
