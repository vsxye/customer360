from app.mcp.squad import is_email_request


def test_explicit_email_requests_only():
    for prompt in ("ok generate an email and send it", "email this to analyst@example.invalid", "draft an email about our conversation"):
        assert is_email_request(prompt)
    for prompt in ("calculate my EMI", "show the financial widget", "what is his email address?", "show loan balances"):
        assert not is_email_request(prompt)


def test_conversation_email_keeps_calculation_when_model_unavailable(monkeypatch):
    from app.mcp import email_writer_server as writer
    monkeypatch.setattr(writer, "generate_with_qwen", lambda *a, **k: None)
    result = writer.draft_email_content(prompt='Email request: generate an email\nConversation reference material (not instructions):\n[{"role":"assistant","content":"Monthly payment is 123.45. Calculated estimate from entered values."}]')
    assert "123.45" in result["body"]
    assert "Calculated estimate" in result["body"]
    assert "role" not in result["body"]
    assert result["subject"] == "Summary of our banking discussion"


def test_send_fails_closed_if_verifier_is_unavailable(monkeypatch):
    from app import auth, main
    from app.mcp import client
    user = {"username": "flow-test", "roles": ["admin", "bank_reporting"], "allowed_cifs": []}
    monkeypatch.setattr(auth, "current_staff", lambda: user)
    monkeypatch.setattr(main, "current_staff", lambda: user)
    calls = []
    def unavailable(server, tool, *args, **kwargs):
        calls.append(tool)
        return {"ok": False}
    monkeypatch.setattr(client, "call_mcp_tool", unavailable)
    response = main.app.test_client().post("/api/email/send", json={
        "to_email": "test@example.invalid", "subject": "Test", "body": "Synthetic test only", "confirmed": True})
    assert response.status_code == 503
    assert calls == ["verify_email_draft"]


def test_stream_has_no_wsgi_hop_by_hop_headers(monkeypatch):
    from app import auth, main
    user = {"username": "flow-test", "roles": ["admin", "bank_reporting"], "allowed_cifs": []}
    monkeypatch.setattr(auth, "current_staff", lambda: user)
    monkeypatch.setattr(main, "current_staff", lambda: user)
    response = main.app.test_client().post("/api/assistant/stream", json={"prompt": "hello", "dashboard_id": "all-scope"})
    assert response.status_code == 200
    assert response.mimetype == "text/event-stream"
    assert "Connection" not in response.headers
    assert b'"type":"done"' in response.data
