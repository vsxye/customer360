"""Run the Windows entry point in PowerShell with Docker calls recorded, no external system."""

import os
import shutil
import subprocess
import warnings
from pathlib import Path

import pytest
import yaml

from app.db import import_export, oracle_refresh
from app.schemas.assistant import HealthResponse

ROOT = Path(__file__).resolve().parents[2]


def test_release_and_staff_only_flags_agree_across_deployment_paths():
    version = HealthResponse.model_fields["release"].default
    for filename in ("compose.laptop.yml", "compose.airgap.yml", "docker-compose.yml"):
        services = yaml.safe_load((ROOT / filename).read_text())["services"]
        env = services["backend"]["environment"]
        assert env["AUTH_ENABLED"] == "true"
        assert env["DEMO_ENABLED"] == env["DEMO_ONLY"] == "false"
        if filename != "docker-compose.yml":
            for key in ("frontend", "backend", "maintenance"):
                assert services[key]["image"].endswith(":" + version)
    imports = yaml.safe_load((ROOT / "compose.laptop-import.yml").read_text())["services"]
    for name in ("local-reader", "external-reader", "oracle-reader"):
        assert imports[name]["image"].endswith(":" + version)
    for file in ("setup_and_run.ps1", "setup_oracle.ps1"):
        script = (ROOT / file).read_text()
        assert version in script and "demo.ps1" not in script and "app.db.seed_demo" not in script
        assert "intent-models.json.gz" in script and "scope-models.json.gz" in script


def test_imports_and_ordinary_runtime_have_separate_networks():
    stack = yaml.safe_load((ROOT / "compose.laptop.yml").read_text())
    assert stack["networks"]["private"]["internal"]
    services = stack["services"]
    for service in ["redis", "postgres", "backend"]:
        assert services[service]["networks"] == ["private"] and "ports" not in services[service]
    assert services["frontend"]["ports"][0].startswith("127.0.0.1:")
    backend = services["backend"]["environment"]
    assert backend["AUTH_ENABLED"] == "true" and backend["APP_ENV"] == "workstation"
    assert not any(backend.get("ORACLE_" + i) for i in ["USER", "DSN", "PASSWORD"])
    assert backend["DEMO_ENABLED"] == "false"
    imports = yaml.safe_load((ROOT / "compose.laptop-import.yml").read_text())
    assert imports["networks"]["restore"]["internal"]
    assert imports["services"]["restore"]["networks"] == ["restore"]
    assert imports["services"]["oracle-reader"]["entrypoint"][-1] == "app.db.oracle_refresh"
    assert "env_file" not in imports["services"]["oracle-reader"]
    assert yaml.safe_load((ROOT / "compose.laptop-models.yml").read_text())["services"]["ollama"][
        "networks"
    ] == ["private"]


def test_private_web_login_never_inherits_maintenance_password_or_reader_settings():
    for filename, owner, key in (
        ("compose.laptop.yml", "appowner", "C360_LOCAL_DB_KEY"),
        ("compose.airgap.yml", "customer360", "C360_PASSWORD"),
    ):
        services = yaml.safe_load((ROOT / filename).read_text())["services"]
        web = services["backend"]["environment"]
        job = services["maintenance"]
        assert job["profiles"] == ["maintenance"]
        assert job["restart"] == "no"
        assert job["networks"] == ["private"]
        assert job["environment"]["POSTGRES_DSN"].startswith("postgresql://" + owner + ":")
        assert key in job["environment"]["POSTGRES_DSN"]
        assert key not in str(services["backend"])
        assert "C360_RUNTIME_PASSWORD" not in web
        assert (
            "workspace_user:" in web["POSTGRES_DSN"] or "C360_RUNTIME_USER" in web["POSTGRES_DSN"]
        )
        assert "C360_RUNTIME_PASSWORD" in web["POSTGRES_DSN"]
        assert (
            web["POSTGRES_DSN"].replace("postgresql:", "postgresql+psycopg:") == web["POSTGRES_URL"]
        )
        assert "env_file" not in services["backend"]
        assert not any(v for k, v in web.items() if k.startswith("ORACLE_"))


def test_offline_router_and_bootstrap_share_private_endpoints_and_volumes():
    for filename in ("compose.laptop-models.yml", "compose.airgap.yml"):
        services = yaml.safe_load((ROOT / filename).read_text())["services"]
        web = services["backend"]["environment"]
        job = services["maintenance"]["environment"]
        for env in [web, job]:
            assert env["LLM_BASE_URL"] == "http://ollama:11434/v1"
            assert env["EMBEDDING_BASE_URL"] == "http://ollama:11434/api/embed"
            assert env["LLM_MODEL"] == "qwen2.5:7b"
            assert env["LLM_ANSWER_MODEL"] == "qwen2.5:3b"
            assert env["EMBEDDING_MODEL"] == "bge-m3:latest"
        assert services["ollama"]["environment"]["OLLAMA_NO_CLOUD"] == "1"
        assert services["ollama"]["networks"] == ["private"]
        if filename == "compose.laptop-models.yml":
            downloader = yaml.safe_load((ROOT / "compose.laptop-download.yml").read_text())[
                "services"
            ]["downloader"]
            assert downloader["networks"] == ["provision"]
            assert (
                downloader["volumes"]
                == services["ollama"]["volumes"]
                == ["local_models:/root/.ollama"]
            )
    lite = yaml.safe_load((ROOT / "compose.laptop-lite.yml").read_text())["services"]
    for name in ("backend", "maintenance"):
        env = lite[name]["environment"]
        assert env["LLM_MODEL"] == env["LLM_ANSWER_MODEL"] == "qwen2.5:3b"


@pytest.mark.parametrize("fails", [True, False])
def test_private_oracle_prompt_is_one_shot(monkeypatch, capsys, fails):
    settings = oracle_refresh.settings
    for key, value in dict(
        reporting_backend="postgres",
        demo_enabled=False,
        demo_only=False,
        oracle_password="",
        oracle_user="",
        oracle_dsn="",
    ).items():
        monkeypatch.setattr(settings, key, value)
    answers = iter(["example.invalid:1521/UNIT", "unit_user", "unit_value", "TEST_OWNER"])
    monkeypatch.setattr(oracle_refresh, "_private_input", lambda _: next(answers))

    def copy(owner, expected_rows, check_only):
        assert not check_only
        assert (owner, expected_rows) == ("TEST_OWNER", 18100000)
        assert (settings.oracle_user, settings.oracle_password) == ("unit_user", "unit_value")
        if fails:
            raise RuntimeError("ORA-01017 unit_value unit_user")

    monkeypatch.setattr(oracle_refresh, "import_snapshot", copy)
    if fails:
        with pytest.raises(SystemExit, match="ORA-01017") as failure:
            oracle_refresh.refresh(expected_rows=18100000)
        assert "unit_value" not in str(failure.value)
    else:
        oracle_refresh.refresh(expected_rows=18100000)
    assert not any([settings.oracle_user, settings.oracle_password, settings.oracle_dsn])
    lines = capsys.readouterr()
    assert "unit_value" not in lines.out + lines.err


@pytest.mark.parametrize("can_hide", [True, False])
def test_postgres_import_private_entry(monkeypatch, capsys, can_hide):
    # A terminal that cannot turn off echo must fail before connecting.
    attempt = []
    value = "postgresql://fictional_user:private_test_value@example.invalid/unit"

    def hidden(prompt):
        if not can_hide:
            warnings.warn("No hidden input", import_export.getpass.GetPassWarning, stacklevel=1)
        return value

    def fail(dsn, **kwargs):
        attempt.append(dsn)
        raise RuntimeError(f"simulated driver error {dsn}")

    monkeypatch.setattr(import_export.getpass, "getpass", hidden)
    monkeypatch.setattr(import_export, "import_export", fail)
    monkeypatch.setattr(
        "sys.argv", ["app.db.import_export", "--from-postgres", "--prompt-source-dsn"]
    )
    assert import_export.main() == 1
    assert attempt == ([value] if can_hide else [])
    lines = capsys.readouterr()
    assert "private_test_value" not in lines.out + lines.err


@pytest.fixture()
def windows(tmp_path):
    pwsh = shutil.which("pwsh")
    if not pwsh or os.name != "posix":
        pytest.skip("PowerShell and a POSIX command double are required")
    home = tmp_path / "Extracted project"
    home.mkdir()
    for file in [
        "setup_and_run.ps1",
        "setup_oracle.ps1",
        "windows_engine.ps1",
        ".env.example",
        "backend/app/data/retrieval-v3.json.gz",
        "backend/app/agents/intent-models.json.gz",
        "backend/app/agents/scope-models.json.gz",
        "backend/app/db/import_export.py",
        "backend/app/db/laptop_setup.py",
        "backend/app/db/oracle_refresh.py",
        "frontend/package-lock.json",
    ]:
        (home / file).parent.mkdir(exist_ok=True, parents=True)
        shutil.copy(ROOT / file, home / file)
    docker = tmp_path / "docker"
    docker.write_text("""#!/bin/sh
set -eu
echo "$*" >> "$HOME/calls"
case "$*" in
    'info --format '*) echo linux ;;
    'context inspect '*) echo "$ENDPOINT" ;;
    'compose version'|'volume ls '*) ;;
    'compose config --format json')
        if [ "$FAIL" = "parse" ]; then
            echo 'invalid-secret-configuration' >&2
            echo 'invalid-secret-configuration'
        else
            echo '{"services":{"backend":{"environment":{"ORACLE_DSN":"prior-unit-address"}}}}'
        fi ;;
    'inspect banking-flask-langgraph '*) exit 1 ;;
    'compose up '*postgres*redis) exit 7 ;;
    'image ls '*) echo cached ;;
    'exec -u postgres '*pg_isready*) exit 0 ;;
    'exec -u postgres '*pg_restore*) [ "$FAIL" != "restore" ] ;;
    'stop c360-restore-'*) ;;
    'compose --project-name customer360-laptop '*)
        test -z "${ORACLE_PASSWORD:-}${COMPOSE_FILE:-}${COMPOSE_PROFILES:-}"
        case "$*" in
          *' run '*|*' up '*) case "$*" in *'--pull never'*) ;; *) exit 3 ;; esac ;;
        esac
        case "$*" in
          *oracle-reader*) [ "$FAIL" != "oracle" ] ;;
          *app.agents.bootstrap_models*) [ "$FAIL" != "bootstrap" ] ;;
          *local-reader*) [ -n "$C360_SOURCE_DSN" ] ;;
          *'ollama list'*) printf 'qwen2.5:7b foo\\nqwen2.5:3b bar\\nbge-m3:latest foo\\n'; for board in customer-360 rm ceo cfo head-of-business marketing credit agency-banking; do echo c360-$board:v1; done ;;
        esac ;;
    *) exit 4 ;;
esac
""")
    docker.chmod(0o700)
    calls = tmp_path / "calls"

    def run(
        *args,
        success=True,
        fail="no",
        endpoint="npipe:////./pipe/dockerDesktopLinuxEngine",
        override="",
        inputs="",
        prefix="",
        message="",
    ):
        calls.write_text("")
        result = subprocess.run(
            [
                pwsh,
                "-NoProfile",
                "-NonInteractive" if not inputs else "-NoLogo",
                "-Command",
                prefix
                + "function Invoke-RestMethod { return @{auth_enabled=$true;demo_enabled=$false;demo_only=$false;release='2026.12.24.2'} }; & ./setup_and_run.ps1 -NoBrowser "
                + " ".join(args)
                + ";if (-not $?) { exit 1 };exit $LASTEXITCODE",
            ],
            cwd=home,
            env={
                **os.environ,
                "HOME": str(tmp_path),
                "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
                "DOCKER_HOST": override,
                "ENDPOINT": endpoint,
                "FAIL": fail,
                "ORACLE_PASSWORD": "unit-private-secret",
                "COMPOSE_FILE": "unapproved-override.yml",
                "COMPOSE_PROFILES": "maintenance",
            },
            input=inputs,
            text=True,
            capture_output=True,
            timeout=90,
        )
        assert (result.returncode == 0) == success, result.stdout + result.stderr
        log = calls.read_text()
        assert "postgresql://" not in log
        assert message in result.stdout + result.stderr
        for private in (
            "unit-private-user",
            "unit-private-secret",
            "unit-private-address",
            "prior-unit-address",
            "invalid-secret-configuration",
        ):
            assert private not in result.stdout + result.stderr + log
        return log

    return home, run


def test_private_legacy_inputs_and_permissions(windows):
    folder, run = windows
    root_env = folder / ".env"
    root_env.write_text("LOCAL_SETTING=keep\n")
    root_env.chmod(0o644)
    prefix = """
    function Read-Host([string]$Prompt,[switch]$AsSecureString) {
        if (-not $AsSecureString) { throw 'Expected hidden input.' }
        $value = if ($Prompt -match 'username') { 'unit-private-user' }
                 elseif ($Prompt -match 'password') { 'unit-private-secret' }
                 else { 'unit-private-address' }
        return ConvertTo-SecureString $value -AsPlainText -Force
    };
    """
    # Stop at the mocked database startup. The private values must never
    # appear in either output channel, the DSN prompt or a Docker argument.
    log = run("-Source Legacy", prefix=prefix, success=False, message="in plain text")
    assert "postgres redis" in log
    saved = folder / "backend/.env"
    assert "FLASK_SECRET_KEY=" in saved.read_text()
    assert "ORACLE_PASSWORD=unit-private-secret" in saved.read_text()
    assert "ORACLE_USER=unit-private-user" in saved.read_text()
    assert "ORACLE_DSN=unit-private-address" in saved.read_text()
    assert root_env.read_text() == "LOCAL_SETTING=keep\n"
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in [root_env, saved])
    assert not list(folder.rglob(".c360-*.local"))
    assert "compose config" in run("-Source Legacy -CheckOnly", fail="parse", success=False)


def test_settings_reject_symlinks_before_reading_or_writing(windows):
    folder, run = windows
    retained = folder / "untouched"
    retained.write_text("untouched")
    (folder / "backend/.env").symlink_to(retained)
    assert not run("-Source Legacy", success=False, message="restrict local settings")
    (folder / ".laptop.local").symlink_to(retained)
    assert "config --quiet" not in run(
        "-Source Stage", success=False, message="restrict local settings"
    )
    assert retained.read_text() == "untouched"


@pytest.mark.parametrize("options", ["-CheckOnly", "-Source Oracle", "-Source Legacy -CheckOnly"])
def test_incomplete_package_stops_before_docker_or_oracle(windows, options):
    folder, run = windows
    path = folder / "backend/app/agents/intent-models.json.gz"
    path.unlink()
    assert not run(options, success=False)
    assert not (folder / ".laptop.local").exists()


def test_keyboard_returns_to_menu_without_running_path_program(windows):
    folder, run = windows
    # The POSIX test double offers a lookalike on PATH. Windows is absent,
    # so choice 9 must fall back to the menu without executing that file.
    fake = folder.parent / "osk.exe"
    fake.write_text('#!/bin/sh\necho ran > "$HOME/lookalike-ran"\n')
    fake.chmod(0o700)
    calls = run(inputs="9\n8\n")
    assert "oracle-reader --check-only" in calls
    assert "laptop_setup prepare" not in calls
    assert not (folder.parent / "lookalike-ran").exists()
    assert not (folder / ".laptop-ready.local").exists()
    assert not (folder / ".laptop-models.local").exists()


def test_named_pipe_host_and_context_must_be_local(windows):
    folder, run = windows
    remote = "npipe:////example.invalid/pipe/docker_engine"
    for source in ({"endpoint": remote}, {"override": remote}):
        log = run("-Source OracleCheck", success=False, **source)
        assert "info --format" not in log
        assert "oracle-reader" not in log and "config --quiet" not in log
        assert not (folder / ".laptop.local").exists()
    assert "config --quiet" in run("-CheckOnly", endpoint="unix:///var/run/docker.sock")


def test_windows_private_settings_validation_and_upgrade(windows):
    folder, run = windows
    settings = folder / ".laptop.local"
    run("-Source Stage -ModelProfile Search")
    db, session, runtime = settings.read_text().splitlines()
    for invalid in (
        db,
        "ORACLE_PASSWORD=unit-private-secret",
        runtime.split("=")[0] + "=" + db.split("=")[1],
    ):
        settings.write_text("\n".join([db, session, invalid]))
        assert "config --quiet" not in run("-Source Resume", success=False)
        assert "config --quiet" not in run("-Stop", success=False)
    # A prerequisite check cannot hand the invalid file to Compose.
    assert "--env-file .env.example" in run("-CheckOnly")
    settings.write_text("\n".join([db, session]))
    run("-Source Resume -Offline")
    lines = settings.read_text().splitlines()
    assert lines[:2] == [db, session] and len(lines) == 3
    assert lines[-1].startswith("C360_RUNTIME_PASSWORD=")
    assert settings.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("marker", [".laptop-models.local", ".laptop-ready.local"])
def test_windows_rejects_linked_model_and_ready_markers(windows, marker):
    folder, run = windows
    target = folder / "untouched"
    target.write_text("untouched")
    (folder / marker).symlink_to(target)
    assert not run("-Source Stage", success=False, message="restrict local settings")
    assert target.read_text() == "untouched"


def test_windows_oracle_resume_and_model_isolation(windows):
    folder, run = windows
    assert "config --quiet" in run("-CheckOnly")
    assert not (folder / ".laptop.local").exists()
    prep = run("-Source Stage")
    assert "laptop_setup prepare" in prep and "oracle-reader" not in prep
    assert "compose.laptop-lite.yml" in prep and "bootstrap_models --offline" in prep
    assert (folder / ".laptop-models.local").read_text().endswith("-Lite")
    assert "laptop_setup verify" not in prep and not (folder / ".laptop-ready.local").exists()
    calls = run("-Source Oracle -ExpectedRows 18100000 -WithModels")
    assert "compose.laptop-lite.yml" not in calls
    assert (folder / ".laptop-models.local").read_text().endswith("-Full")
    assert "oracle-reader --expected-rows 18100000" in calls
    assert "bootstrap_models --offline" in calls
    assert calls.index("app.db.laptop_setup verify") < calls.index("app.db.laptop_role")
    assert "maintenance /app/" in calls
    assert (
        calls.index("rm -s -f downloader")
        < calls.index("oracle-reader")
        < calls.index("laptop_setup verify")
    )
    assert len((folder / ".laptop.local").read_text().splitlines()) == 3
    saved = (folder / ".laptop.local").read_bytes()
    assert (folder / ".laptop.local").stat().st_mode & 0o777 == 0o600
    calls = run("-Source Resume -Offline")
    assert all(
        x not in calls
        for x in ["oracle-reader", " pull ", "downloader", "external-reader", " build "]
    )
    assert saved == (folder / ".laptop.local").read_bytes()
    assert "bootstrap_models" not in calls
    calls = run("-Source Resume")
    assert "downloader" not in calls and "bootstrap_models" not in calls


def test_windows_dump_failure_and_existing_source(windows):
    folder, run = windows
    (folder / "source copy.dump").write_bytes(b"command double")
    for fails in [True, False]:
        calls = run(
            "-DumpPath 'source copy.dump'", success=not fails, fail="restore" if fails else "no"
        )
        assert ":/input/export:ro" in calls and "stop c360-restore-" in calls
        assert ("local-reader" in calls) != fails
    assert "external-reader --prompt-source-dsn" in run("-Source PostgreSQL")
    calls = run("-Source Oracle", fail="oracle", success=False)
    assert "laptop_setup verify" not in calls and "down -v" not in calls
    assert "oracle-reader" not in run(
        "-Source Oracle", success=False, endpoint="tcp://example.invalid:2376"
    )
    assert "oracle-reader" not in run("-Source Oracle -Offline", success=False)


def test_oracle_check_and_lightweight_profile(windows):
    folder, run = windows
    log = run("-Source OracleCheck -SourceSchema FINANCE")
    assert "oracle-reader --check-only --source-schema FINANCE" in log
    assert all(
        x not in log
        for x in ("app.db.laptop_setup", "frontend", "redis", "app.db.laptop_role", "ollama")
    )
    assert not (folder / ".laptop-ready.local").exists()
    assert not (folder / ".laptop-models.local").exists()
    lite = run("-Source Stage -ModelProfile Lite")
    assert "compose.laptop-lite.yml" in lite and "bootstrap_models --offline" in lite
    assert "oracle-reader" not in lite
    cached = run("-Source Resume -Offline")
    assert (
        "compose.laptop-lite.yml" in cached
        and "downloader" not in cached
        and "app.db.seed_catalog" in cached
    )
    search = run("-Source Resume -ModelProfile Search")
    assert "stop ollama" in search and "bootstrap_models" not in search
    assert "compose.laptop-models" not in run("-Source Resume -Offline")


def test_excluded_source_and_conflicting_model_flags_fail_before_docker(windows):
    _, run = windows
    assert not run("-Source Demo", success=False)
    assert not run("-Source Oracle -ModelProfile Search -WithModels", success=False)


def test_fresh_menu_defaults_to_read_only_oracle_check(windows):
    folder, run = windows
    check = run(inputs="\n\n")
    assert "oracle-reader --check-only" in check
    assert "app.db.laptop_setup" not in check and "bootstrap_models" not in check
    assert not (folder / ".laptop-ready.local").exists()


def test_local_only_preflight_and_explicit_oracle_full(windows):
    folder, run = windows
    check = run(inputs="5\n\n")
    assert "config --quiet" in check and "oracle-reader" not in check and " up " not in check
    assert not (folder / ".laptop.local").exists()
    full = run(inputs="2\n3\n")
    assert "bootstrap_models --offline" in full and "compose.laptop-lite.yml" not in full
    assert "oracle-reader --check-only" not in full and full.count("oracle-reader") == 1
    assert full.index("oracle-reader") < full.index("laptop_setup verify")
    assert "oracle-reader" not in run(inputs="\n")


def test_company_menu_defaults_to_local_qwen_and_keeps_choice(windows):
    folder, run = windows
    stage = run(inputs="7\n\n\n")
    assert "compose.laptop-lite.yml" in stage and "bootstrap_models --offline" in stage
    assert not any(x in stage for x in ("oracle-reader", "external-reader", "demo"))
    assert (folder / ".laptop-models.local").read_text().endswith("-Lite")
    check = run(inputs="8\n\n")
    assert "oracle-reader --check-only" in check
    assert "app.db.laptop_setup" not in check and "bootstrap_models" not in check
    start = run("-Source Oracle")
    assert "compose.laptop-lite.yml" in start and "oracle-reader" in start
    assert "downloader" not in start
    assert "compose.laptop-lite.yml" in run("-Source Resume -Offline")


def test_explicit_search_avoids_model_server_on_first_install(windows):
    folder, run = windows
    stage = run("-Source Stage -ModelProfile Search")
    assert all(x not in stage for x in ("compose.laptop-models", "ollama", "bootstrap_models"))
    assert (folder / ".laptop-models.local").read_text().endswith("-Search")
    assert "compose.laptop-models" not in run("-Source Resume -Offline")


def test_interrupted_profile_switch_invalidates_old_tags(windows):
    folder, run = windows
    run("-Source Stage -ModelProfile Lite")
    failed = run("-Source Resume -ModelProfile Full -Offline", fail="bootstrap", success=False)
    assert failed.index("stop frontend backend") < failed.index("bootstrap_models --offline")
    assert "never backend frontend" not in failed
    marker = folder / ".laptop-models.local"
    assert marker.read_text() == "pending-Full"
    # All tags appear installed, but a failed bootstrap cannot prove their base.
    retried = run("-Source Resume -Offline")
    assert "bootstrap_models --offline" in retried and "compose.laptop-lite.yml" not in retried
    assert marker.read_text() == "2026.12.24.2-Full"
    assert "bootstrap_models" not in run("-Source Resume -Offline")
