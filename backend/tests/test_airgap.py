"""Local transfer-kit tests without network access or a Docker daemon."""

import hashlib
import importlib.util
import io
import json
import re
import tarfile
from pathlib import Path

import pytest
import yaml

from app.agents import bootstrap_models
from app.agents.specialists import AGENTS
from app.config import settings

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("airgap", ROOT / "airgap.py")
airgap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(airgap)


def weights(stream, extra=None, corrupt=False, bad_link=None):
    def add(name, payload):
        info = tarfile.TarInfo(name)
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))

    blob = b"synthetic-weight"
    digest = hashlib.sha256(blob).hexdigest()
    descriptor = {"digest": "sha256:" + digest, "size": len(blob)}
    manifest = json.dumps({"config": descriptor, "layers": [descriptor]}).encode()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        archive.addfile(directory("models"))
        archive.addfile(directory("models/blobs"))
        add("models/blobs/sha256-" + digest, b"bad" if corrupt else blob)
        add("models/metadata/sha256-" + digest + ".json", b'{"ollama_version":"0.40.25","kv":{}}')
        manifest_hash = hashlib.sha256(manifest).hexdigest()
        add("models/blobs/sha256-" + manifest_hash, manifest)
        for name in airgap.MANIFESTS:
            if "/c360-" not in name:
                add(name, manifest)
                continue
            link = tarfile.TarInfo(
                name.replace("manifests/registry.ollama.ai", "manifests-v2/ollama.com")
            )
            link.type = tarfile.SYMTYPE
            link.linkname = bad_link or "../../../../blobs/sha256-" + manifest_hash
            archive.addfile(link)
        if extra:
            add(extra, b"refused")


def directory(name):
    header = tarfile.TarInfo(name + "/")
    header.type = tarfile.DIRTYPE
    return header


@pytest.fixture()
def staged(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(airgap, "platform", lambda: "linux/amd64")

    def docker(*args, **kwargs):
        calls.append(args)
        if args[0] == "compose" and "config" in args:
            env = Path(args[args.index("--env-file") + 1]).read_text().splitlines()
            values = dict(line.split("=", 1) for line in env)
            template = Path(args[args.index("-f") + 1]).read_text()
            config = yaml.safe_load(re.sub(r"\$\{(\w+):\?\}", lambda m: values[m[1]], template))
            # Compose config hides services whose profiles are inactive.
            maintenance = config["services"].pop("maintenance")
            assert maintenance["profiles"] == ["maintenance"]
            assert maintenance["networks"] == ["private"]
            assert maintenance["logging"]["driver"] == "none"
            assert maintenance["image"] == config["services"]["backend"]["image"]
            owner = maintenance["environment"]["POSTGRES_DSN"]
            assert owner.startswith("postgresql://customer360:" + values["C360_PASSWORD"] + "@")
            assert values["C360_DATABASE"] == "customer360_bank"
            web = config["services"]["backend"]["environment"]
            assert web["APP_ENV"] == "production" and web["AUTH_ENABLED"] == "true"
            assert web["DEMO_ENABLED"] == web["DEMO_ONLY"] == "false"
            assert values["C360_PASSWORD"] not in json.dumps(web)
            assert web["POSTGRES_DSN"].startswith(
                "postgresql://workspace_user:" + values["C360_RUNTIME_PASSWORD"] + "@"
            )
            return json.dumps(config)
        if args[:2] == ("image", "inspect"):
            return json.dumps(
                [
                    {
                        "Os": "linux",
                        "Architecture": "amd64",
                        "Id": "sha256:" + hashlib.sha256(args[-1].encode()).hexdigest(),
                    }
                ]
            )
        if args[:2] == ("image", "save"):
            Path(args[3]).write_bytes(b"only-five-images")
        if args[0] == "run":
            assert ("--network", "none") == args[
                args.index("--network") : args.index("--network") + 2
            ]
            assert "models,target=/weights" in args[args.index("--mount") + 1]
            if "-cf" in args:
                assert args[-1] == "models" and args[args.index("--mount") + 1].endswith(
                    ",readonly"
                )
                weights(kwargs["stdout"])
            else:
                assert "-xf" in args and kwargs["stdin"].read()
        if args[0] == "build":
            assert not any(
                p.name in {".env", ".demo.local", ".airgap.env", "node_modules", ".venv", ".git"}
                for p in Path(args[-1]).rglob("*")
            )
        return ""

    monkeypatch.setattr(airgap, "docker", docker)
    kit = tmp_path / "kit"
    airgap.export_kit(kit)
    assert {p.name for p in kit.iterdir()} == {*airgap.PAYLOAD, "manifest.json"}
    assert sum(line[0] == "pull" for line in calls) == 3
    assert sum(line[0] == "build" for line in calls) == 2
    # Only the dedicated downloading service sees an outbound network.
    overlay = yaml.safe_load(airgap.STAGE_OVERLAY % "ollama/ollama:staging")
    assert set(overlay["services"]) == {"downloader"}
    loader = overlay["services"]["downloader"]
    assert loader["networks"] == ["downloads"]
    assert loader["volumes"] == ["models:/root/.ollama"]
    assert set(loader["environment"]) == {"OLLAMA_NO_CLOUD"}
    assert {line[-1] for line in calls if line[-3:-1] == ("ollama", "pull")} == set(
        airgap.BASE_MODELS
    )
    after_download = next(
        i for i, line in enumerate(calls) if line[-4:] == ("rm", "-s", "-f", "downloader")
    )
    private_start = next(
        i for i, line in enumerate(calls) if line[-3:] == ("postgres", "redis", "ollama")
    )
    assert after_download < private_start
    assert any(line[-2:] == ("app.agents.bootstrap_models", "--offline") for line in calls)
    assert all("customer360-offline-" not in " ".join(line) for line in calls)
    calls.clear()
    return kit, airgap.sha256(kit / "manifest.json"), calls


def test_install_offline_and_reuse(staged, tmp_path, monkeypatch):
    mode = "bank"
    kit, digest, calls = staged
    folder = tmp_path / "deployment"
    origin = "https://bank.example"
    airgap.install(kit, digest, folder, mode, origin, 3200)
    assert (folder / ".installed").read_text() == mode
    assert (folder / ".airgap.env").stat().st_mode & 0o077 == 0
    assert not (folder / "models.tar").exists()
    assert all(cmd[0] not in {"pull", "build"} for cmd in calls)
    assert any(cmd[:2] == ("image", "load") for cmd in calls)
    assert not any("--volumes" in cmd for cmd in calls)
    commands = [" ".join(cmd) for cmd in calls]
    assert "app.db.demo_setup" not in " ".join(commands)
    assert any("app.agents.bootstrap_models --offline" in line for line in commands)
    assert all(
        " maintenance " in line for line in commands if " run " in line and "compose" in line
    )
    grants = [i for i, line in enumerate(commands) if "app.db.laptop_role" in line]
    assert len(grants) == 1
    assert "app.agents.bootstrap_models" in commands[grants[0] - 1]
    assert commands[grants[0] + 1].endswith("backend frontend")
    assert all("--pull never" in line for line in commands if " run " in line or " up " in line)
    assert all("--no-build" in line for line in commands if " up " in line)
    assert all(airgap.IMPORT not in line for line in commands)
    monkeypatch.setattr(airgap, "ROOT", folder)
    monkeypatch.setattr("sys.argv", ["airgap.py", "staff", "create", "analyst1", "--cif", "100"])
    airgap.main()
    assert calls[-1][-5:] == ("app.db.staff", "create", "analyst1", "--cif", "100")
    monkeypatch.setattr("sys.argv", ["airgap.py", "start"])
    calls.clear()
    airgap.main()
    assert not any("load" in cmd or "pull" in cmd for cmd in calls)
    with pytest.raises(ValueError, match="fresh destination"):
        airgap.install(kit, digest, folder, mode, origin, 3100)


def test_verify_before_docker_changes(staged, tmp_path):
    kit, digest, calls = staged
    with pytest.raises(ValueError, match="trusted digest"):
        airgap.verify(kit, "a" * 64)
    with pytest.raises(ValueError, match="HTTPS"):
        airgap.install(kit, digest, tmp_path / "bank", "bank", "http://localhost", 3200)
    with pytest.raises(ValueError, match="Only staff"):
        airgap.install(kit, digest, tmp_path / "target", "demo", None, 3100)
    (kit / "images.tar").write_bytes(b"modified")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        airgap.install(kit, digest, tmp_path / "target", "bank", "https://bank.example", 3200)
    assert calls == []


def test_existing_volumes_are_untouched(staged, tmp_path, monkeypatch):
    kit, digest, calls = staged

    def existing(*args, **kwargs):
        calls.append(args)
        return "customer360-offline-bank_models" if args[0] == "volume" else ""

    monkeypatch.setattr(airgap, "docker", existing)
    with pytest.raises(ValueError, match="volumes already exist"):
        airgap.install(kit, digest, tmp_path / "target", "bank", "https://bank.example", 3200)
    assert calls == [
        (
            "ps",
            "-a",
            "--quiet",
            "--filter",
            "label=com.docker.compose.project=customer360-offline-bank",
        ),
        ("volume", "ls", "--quiet"),
    ]


@pytest.mark.parametrize("extra", ["id_ed25519", "models/../.demo.local", "models/other", None])
def test_reject_unrelated_or_corrupt_weights(tmp_path, extra):
    archive = tmp_path / "weights.tar"
    with archive.open("wb") as stream:
        weights(stream, extra=extra, corrupt=not extra)
    with pytest.raises(ValueError):
        airgap.check_weights(archive)


@pytest.mark.parametrize(
    "target", ["/private/key", "../../../outside", "../../../../blobs/sha256-" + "a" * 64]
)
def test_reject_arbitrary_or_unresolved_v2_links(tmp_path, target):
    archive = tmp_path / "weights.tar"
    with archive.open("wb") as stream:
        weights(stream, bad_link=target)
    with pytest.raises(ValueError):
        airgap.check_weights(archive)


def test_production_bootstrap_only_offline(monkeypatch):
    assert {a.llm for a in AGENTS.values()} <= airgap.MODELS
    for attr, value in {
        "app_env": "production",
        "demo_enabled": False,
        "demo_only": False,
        "oracle_user": "",
        "oracle_dsn": "",
        "oracle_password": "",
    }.items():
        monkeypatch.setattr(settings, attr, value)
    assert not bootstrap_models.allowed_mode(False)
    assert bootstrap_models.allowed_mode(True)
    monkeypatch.setattr(settings, "oracle_user", "private")
    assert not bootstrap_models.allowed_mode(True)


def test_clean_build_inputs_from_zip(tmp_path, monkeypatch):
    source = tmp_path / "source"
    # Only release inputs, plus a few files that must not enter a Docker build.
    airgap.copy_build_files(source)
    for name in (
        "backend/.env",
        "backend/app/sample.db",
        "backend/app/extra.py",
        "backend/app/db/seed_demo.py",
        "backend/app/db/demo_setup.py",
        "backend/app/services/demo_credit.py",
        "frontend/src/local.ts",
        "frontend/src/.private.ts",
        "frontend/.env",
        "frontend/src/session.json",
    ):
        (source / name).write_text("unrelated")
    monkeypatch.setattr(airgap, "ROOT", source)
    clean = tmp_path / "clean"
    airgap.copy_build_files(clean)
    assert all("unrelated" != p.read_text(errors="ignore") for p in clean.rglob("*") if p.is_file())
    for relative in (
        "backend/app/agents/bootstrap_models.py",
        "backend/app/agents/consensus.py",
        "backend/app/agents/scope_model.py",
        "backend/app/services/query_focus.py",
        "backend/app/services/report_tokens.py",
        "backend/app/services/interface_guide.py",
        "backend/app/data/retrieval-v3.json.gz",
        "backend/app/agents/intent-models.json.gz",
        "backend/app/agents/scope-models.json.gz",
        "frontend/src/App.tsx",
        "frontend/src/components/Specialists.tsx",
        "frontend/src/services/reportDisplay.ts",
    ):
        assert (clean / relative).read_bytes() == (ROOT / relative).read_bytes()


@pytest.mark.parametrize("rule", ["!app/*.py", "!../keys", "!app/.env", "!src/local.local.ts"])
def test_airgap_rejects_unsafe_build_patterns(tmp_path, monkeypatch, rule):
    source = tmp_path / "source"
    airgap.copy_build_files(source)
    with (source / "backend/.dockerignore").open("a") as f:
        f.write(rule + "\n")
    monkeypatch.setattr(airgap, "ROOT", source)
    with pytest.raises(ValueError, match="exact release path"):
        airgap.copy_build_files(tmp_path / "clean")


def test_offline_replaces_existing_profiles_and_rechecks_inference(monkeypatch):
    import httpx

    from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS

    calls = []
    owners = {a.llm: board for board, a in AGENTS.items()}
    monkeypatch.setattr(bootstrap_models, "verify_catalog", lambda: calls.append("vectors"))

    def handler(request):
        route = request.url.path
        if route == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": name} for name in airgap.MODELS]})
        body = json.loads(request.content)
        tag = body["model"]
        if route == "/api/create":
            calls.append(tag)
            assert body["from"] == settings.llm_model
            assert body["system"].startswith(AGENTS[owners[tag]].instruction())
            return httpx.Response(200, json={"status": "success"})
        if route == "/api/show":
            return httpx.Response(200, json={})
        assert route == "/v1/chat/completions"
        reply = (
            "Example"
            if tag == settings.llm_answer_model
            else json.dumps({"widget_ids": [DASHBOARD_ALL_WIDGETS[owners[tag]][0]]})
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": reply}}]})

    with httpx.Client(
        base_url="http://ollama:11434", transport=httpx.MockTransport(handler)
    ) as client:
        bootstrap_models.bootstrap(client, offline=True)
    assert calls == ["vectors", *owners]


def test_bank_refresh_is_separate_and_avoids_credentials_on_command_line(
    staged, tmp_path, monkeypatch
):
    kit, digest, calls = staged
    folder = tmp_path / "bank"
    airgap.install(kit, digest, folder, "bank", "https://bank.example", 3200)
    monkeypatch.setattr(airgap, "ROOT", folder)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("getpass.getpass", lambda _: pytest.fail("Host prompted for credentials"))
    monkeypatch.setattr("sys.argv", ["airgap.py", "refresh"])
    calls.clear()
    airgap.main()
    stop, reader, grants, restart = calls[-4:]
    assert stop[-3:] == ("stop", "frontend", "backend")
    assert reader[-1] == "app.db.oracle_refresh"
    assert "maintenance" in reader and "-T" not in reader
    assert airgap.IMPORT in Path(reader[reader.index("run") - 1]).name
    assert grants[-1] == "app.db.laptop_role" and "maintenance" in grants
    assert not any(airgap.IMPORT in value for value in grants)
    assert "up" in restart and restart[-2:] == ("backend", "frontend")
    assert "ORACLE_" not in (folder / airgap.IMPORT).read_text()
    assert "ORACLE" not in (folder / ".airgap.env").read_text()


@pytest.mark.parametrize("failure", ["app.db.oracle_refresh", "app.db.laptop_role"])
def test_failed_refresh_keeps_api_offline(staged, tmp_path, monkeypatch, failure):
    kit, digest, calls = staged
    folder = tmp_path / "bank"
    airgap.install(kit, digest, folder, "bank", "https://bank.example", 3200)
    monkeypatch.setattr(airgap, "ROOT", folder)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    one_shot = airgap.one_shot

    def attempt(folder, project, module, **kwargs):
        if module == failure:
            raise RuntimeError("Import or role provisioning failed")
        return one_shot(folder, project, module, **kwargs)

    monkeypatch.setattr(airgap, "one_shot", attempt)
    calls.clear()
    with pytest.raises(RuntimeError, match="provisioning failed"):
        airgap.manage(airgap.argparse.Namespace(command="refresh"))
    assert any("stop" in call for call in calls)
    assert not any("up" in call for call in calls)


def test_refuse_changed_compose_or_exposed_settings_before_operator_actions(
    staged, tmp_path, monkeypatch
):
    kit, digest, calls = staged
    folder = tmp_path / "deployment"
    airgap.install(kit, digest, folder, "bank", "https://bank.example", 3200)
    monkeypatch.setattr(airgap, "ROOT", folder)
    args = airgap.argparse.Namespace(command="refresh")
    calls.clear()
    credentials = folder / ".airgap.env"
    credentials.chmod(0o644)
    with pytest.raises(ValueError, match="chmod 600"):
        airgap.manage(args)
    credentials.chmod(0o600)
    saved = credentials.read_text()
    credentials.write_text(saved + "COMPOSE_FILE=unapproved.yml\n")
    with pytest.raises(ValueError, match="Invalid installation settings"):
        airgap.manage(args)
    keys = dict(row.split("=", 1) for row in saved.splitlines())
    for value in [
        saved.replace("workspace_user", "customer360"),
        saved.replace(keys["C360_RUNTIME_PASSWORD"], keys["C360_PASSWORD"]),
    ]:
        credentials.write_text(value)
        with pytest.raises(ValueError, match="Invalid installation settings"):
            airgap.manage(args)
    credentials.write_text(saved)
    for config in (airgap.IMPORT, airgap.RUNTIME):
        path = folder / config
        contents = path.read_text()
        path.write_text(contents + "\n# edited\n")
        with pytest.raises(ValueError, match="Installed file changed"):
            airgap.manage(args)
        path.write_text(contents)
    assert calls == []
