import json

import httpx
import pytest

from app.agents import bootstrap_models
from app.agents.specialists import AGENTS
from app.config import Settings, settings
from app.services import model_service
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS


def test_sign_in_is_default():
    assert Settings.model_fields["auth_enabled"].default is True


def test_offline_mode_does_not_try_to_download():
    def handle(request):
        assert request.method == "GET" and request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": []})

    with httpx.Client(
        base_url="http://ollama:11434", transport=httpx.MockTransport(handle)
    ) as client:
        with pytest.raises(RuntimeError, match="Missing offline model weights"):
            bootstrap_models.bootstrap(client, offline=True)


@pytest.mark.parametrize(
    ("profile", "base", "expected_downloads"),
    [
        ("lite", "qwen2.5:3b", ["qwen2.5:3b", "bge-m3:latest"]),
        ("full", "qwen2.5:7b", ["qwen2.5:7b", "qwen2.5:3b", "bge-m3:latest"]),
    ],
)
def test_bootstrap_checks_inference_after_creating_each_tag(
    monkeypatch, profile, base, expected_downloads
):
    monkeypatch.setenv("AGENT_LLM_ENABLED", "true")
    monkeypatch.setenv("LLM_MODEL", base)
    monkeypatch.setenv("LLM_ANSWER_MODEL", "qwen2.5:3b")
    active = Settings(_env_file=None)
    assert active.model_profile == profile
    for key in ("agent_llm_enabled", "llm_model", "llm_answer_model"):
        monkeypatch.setattr(settings, key, getattr(active, key))
    called, downloads = [], []
    monkeypatch.setattr(bootstrap_models, "verify_catalog", lambda: called.append("vectors"))
    catalog = {a.llm: DASHBOARD_ALL_WIDGETS[board][0] for board, a in AGENTS.items()}

    def server(request):
        path = request.url.path
        if path == "/api/tags":
            return httpx.Response(200, json={"models": []})
        data = json.loads(request.content)
        name = data["model"]
        if path == "/api/pull":
            downloads.append(name)
            return httpx.Response(200, content=b'{"status":"downloading"}\n{"status":"success"}\n')
        if path == "/api/create":
            assert data["from"] == base and name in catalog
            return httpx.Response(200, json={"status": "success"})
        if path == "/api/show":
            return httpx.Response(200, json={"status": "success"})
        assert path == "/v1/chat/completions"
        called.append(name)
        content = (
            "Test explanation"
            if name == settings.llm_answer_model
            else json.dumps({"widget_ids": [catalog[name]]})
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    with httpx.Client(
        base_url="http://ollama:11434", transport=httpx.MockTransport(server)
    ) as client:
        bootstrap_models.bootstrap(client, offline=False)
    assert called == [settings.llm_answer_model, "vectors", *catalog]
    assert downloads == expected_downloads
    for specialist in AGENTS.values():
        info = specialist.info()
        assert info["model_profile"] == profile
        assert info["router_base"] == base
        assert info["answer_model"] == "qwen2.5:3b"
        assert info["embedding_model"] == "bge-m3:latest"
        assert info["language_model"] == specialist.llm


def test_offline_switch_rebuilds_managed_tags_from_the_selected_base(monkeypatch):
    catalog = {a.llm: DASHBOARD_ALL_WIDGETS[board][0] for board, a in AGENTS.items()}
    # A Lite host needs no 7B weights, even if the old specialist names exist.
    installed = {"qwen2.5:3b", "bge-m3:latest", *catalog}
    refreshed = {}
    monkeypatch.setattr(settings, "llm_answer_model", "qwen2.5:3b")
    monkeypatch.setattr(bootstrap_models, "verify_catalog", lambda: None)

    def server(request):
        path = request.url.path
        if path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": tag} for tag in installed]})
        body = json.loads(request.content)
        tag = body["model"]
        assert tag in installed
        if path == "/api/create":
            refreshed[tag] = body["from"]
            return httpx.Response(200, json={"status": "success"})
        if path == "/api/show":
            return httpx.Response(200, json={})
        assert path == "/v1/chat/completions"
        reply = json.dumps({"widget_ids": [catalog[tag]]}) if tag in catalog else "Balance"
        return httpx.Response(200, json={"choices": [{"message": {"content": reply}}]})

    with httpx.Client(
        base_url="http://ollama:11434", transport=httpx.MockTransport(server)
    ) as client:
        monkeypatch.setattr(settings, "llm_model", "qwen2.5:7b")
        with pytest.raises(RuntimeError, match="Missing offline model weights: qwen2.5:7b"):
            bootstrap_models.bootstrap(client, offline=True)
        assert not refreshed
        for base in ("qwen2.5:3b", "qwen2.5:7b", "qwen2.5:3b"):
            installed.add(base)
            monkeypatch.setattr(settings, "llm_model", base)
            refreshed.clear()
            bootstrap_models.bootstrap(client, offline=True)
            assert refreshed == dict.fromkeys(catalog, base)


def test_no_managed_profile_can_overwrite_the_explanation_model(monkeypatch):
    monkeypatch.setattr(settings, "llm_answer_model", AGENTS["credit"].llm)
    with pytest.raises(RuntimeError, match="cannot replace a base model"):
        bootstrap_models.bootstrap(None, offline=True)


def test_external_profile_does_not_claim_a_managed_router(monkeypatch):
    monkeypatch.setattr(settings, "agent_llm_enabled", True)
    monkeypatch.setattr(settings, "agent_llm_models", {"credit": "preprovisioned"})
    info = AGENTS["credit"].info()
    assert info["model_profile"] == "custom"
    assert info["language_model"] == "preprovisioned" and info["router_base"] is None


@pytest.mark.parametrize(
    ("profile", "enabled", "base"),
    [("search", False, "qwen2.5:7b"), ("lite", True, "qwen2.5:3b"), ("full", True, "qwen2.5:7b")],
)
def test_health_and_agent_metadata_respect_optional_inference(monkeypatch, profile, enabled, base):
    from app.main import create_app

    monkeypatch.setattr(settings, "auth_enabled", False)
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "demo_only", False)
    monkeypatch.setattr(settings, "agent_llm_enabled", enabled)
    monkeypatch.setattr(settings, "llm_narrate_enabled", False)
    monkeypatch.setattr(settings, "llm_model", base)
    monkeypatch.setattr(settings, "llm_answer_model", "qwen2.5:3b")
    for dep in ("check_postgres", "check_oracle", "check_redis"):
        monkeypatch.setattr("app.main." + dep, lambda: "ok")
    monkeypatch.setattr("app.main.reporting_status", lambda: {"available": True})
    calls = []
    monkeypatch.setattr(model_service, "check_llm_health", lambda: calls.append("llm") or "ok")
    monkeypatch.setattr(model_service, "check_embedding_health", lambda: calls.append("bge") or "ok")
    client = create_app().test_client()
    services = client.get("/api/health").json["services"]
    assert services["model_profile"] == profile
    assert services["llm"] == (base if enabled else "disabled")
    assert services["embedding"] == ("bge-m3:latest" if enabled else "disabled")
    health = client.get("/api/health/model").json
    assert health["model_profile"] == profile
    assert health["llm"] == health["embedding"] == ("ok" if enabled else "disabled")
    assert calls == (["llm", "bge"] if enabled else [])
    info = client.get("/api/agents").json["agents"][0]
    assert info["model_profile"] == profile
    if not enabled:
        for key in ("router_base", "answer_model", "embedding_model", "language_model"):
            assert info[key] is None


@pytest.mark.parametrize("mode", ["workstation", "production"])
def test_model_details_stay_private_when_signed_out(monkeypatch, mode):
    import secrets

    from app.main import create_app

    monkeypatch.setattr(settings, "app_env", mode)
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "flask_secret_key", secrets.token_hex(32))
    monkeypatch.setattr(settings, "agent_llm_enabled", True)
    client = create_app().test_client()
    assert set(client.get("/api/health").json) == {"status", "release"}
    assert client.get("/api/health/model").status_code == 401
    assert client.get("/api/agents").status_code == 401


def test_zero_embeddings_are_unusable(monkeypatch):
    def server(_req):
        return httpx.Response(200, json={"embeddings": [[0.0] * 1024]})

    with httpx.Client(transport=httpx.MockTransport(server)) as client:
        monkeypatch.setattr(model_service, "_get_client", lambda: client)
        with pytest.raises(ValueError):
            model_service.embed_batch_with_bge(["test"])
