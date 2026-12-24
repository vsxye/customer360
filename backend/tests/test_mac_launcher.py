"""Run the macOS entry point with command doubles. No real servers or model downloads."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.schemas.assistant import HealthResponse

ROOT = Path(__file__).resolve().parents[2]
RELEASE = HealthResponse.model_fields["release"].default
pytestmark = pytest.mark.skipif(os.name != "posix", reason="Needs Bash and POSIX shell doubles")


@pytest.fixture()
def mac(tmp_path):
    project = tmp_path / "Extracted project"
    tools = tmp_path / "mock"
    logfile = tmp_path / "calls"
    project.mkdir()
    tools.mkdir()
    for name in [
        "setup_and_run.command",
        ".env.example",
        "backend/app/data/retrieval-v3.json.gz",
        "backend/app/agents/intent-models.json.gz",
        "backend/app/agents/scope-models.json.gz",
        "backend/app/db/import_export.py",
        "backend/app/db/laptop_setup.py",
        "backend/app/db/oracle_refresh.py",
        "frontend/package-lock.json",
    ]:
        (project / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copy(ROOT / name, project / name)

    def fake(name, contents):
        program = tools / name
        program.write_text(contents)
        program.chmod(0o700)

    fake(
        "docker",
        r"""#!/bin/sh
set -eu
echo "docker $*" >> "$CALLS"
test -z "${ORACLE_PASSWORD:-}${C360_SOURCE_DSN:-}${COMPOSE_FILE:-}"
case "$*" in
  'context inspect '*) echo "$ENDPOINT" ;;
  'info --format '*) echo linux ;;
  'compose version') ;;
  'image ls '*) if [ "$FAIL" != missing ]; then echo cached; fi ;;
  'volume ls '*) if [ "$FAIL" = volume ]; then echo existing; fi ;;
  'compose --project-name customer360-laptop '*)
    case "$*" in
      *' up '*|*' run '*) case "$*" in *'--pull never'*) ;; *) exit 3 ;; esac ;;
    esac
    case "$*" in
      *'downloader ollama list') ;;
      *'downloader ollama pull '*) test "$FAIL" != pull ;;
      *'ollama list') printf "%s\n" qwen2.5:7b qwen2.5:3b bge-m3:latest
          for desk in customer-360 rm ceo cfo head-of-business marketing credit agency-banking; do
              echo c360-$desk:v1
          done ;;
      *'oracle-reader'*) test "$FAIL" != oracle ;;
      *'app.db.laptop_setup verify') test "$FAIL" != verify ;;
      *'app.db.laptop_role') test "$FAIL" != role ;;
      *'app.agents.bootstrap_models --offline') test "$FAIL" != bootstrap ;;
    esac ;;
  *) exit 4 ;;
esac
""",
    )
    fake(
        "curl",
        r"""#!/bin/sh
set -eu
echo "curl $*" >> "$CALLS"
case "$*" in
  '-q --noproxy * --fail --silent --max-time 10 http://127.0.0.1:'*) ;;
  *) exit 2 ;;
esac
case "$*" in
  *'/api/auth/me')
    enabled=false
    if [ "$FAIL" = auth ]; then enabled=true; fi
    printf '{"auth_enabled":true,"demo_enabled":%s,"demo_only":false,"username":"never-print"}\n' "$enabled" ;;
  *'/api/health')
    if [ "$FAIL" = release ]; then RELEASE=old; fi
    printf '{"status":"ok","release":"%s"}\n' "$RELEASE" ;;
  *) exit 3 ;;
esac
""",
    )
    if sys.platform != "darwin":
        fake(
            "plutil",
            """#!/usr/bin/env python3
import json, sys
assert sys.argv[1] == '-extract' and sys.argv[3:] == ['raw', '-o', '-', '-']
value = json.load(sys.stdin)[sys.argv[2]]
print(value if isinstance(value, str) else json.dumps(value))
""",
        )
    fake("open", '#!/bin/sh\necho "open $*" >> "$CALLS"\n')

    def run(
        *args,
        success=True,
        fail="no",
        inputs="",
        endpoint="unix:///var/run/docker.sock",
        override="",
    ):
        logfile.write_text("")
        result = subprocess.run(
            ["bash", "setup_and_run.command", *args],
            env={
                "PATH": str(tools) + os.pathsep + os.environ["PATH"],
                "HOME": str(tmp_path),
                "TMPDIR": str(tmp_path),
                "CALLS": str(logfile),
                "RELEASE": RELEASE,
                "BASH_COMPAT": "3.2",
                "ENDPOINT": endpoint,
                "DOCKER_HOST": override,
                "ORACLE_PASSWORD": "inherited-secret",
                "C360_SOURCE_DSN": "inherited-source",
                "COMPOSE_FILE": "unwanted-file",
                "FAIL": fail,
            },
            cwd=project,
            input=inputs,
            text=True,
            capture_output=True,
            timeout=90,
        )
        calls = logfile.read_text()
        messages = result.stdout + result.stderr
        for private in ("never-print", "inherited-secret", "inherited-source", "unwanted-file"):
            assert private not in messages + calls
        private_file = project / ".laptop.local"
        if private_file.exists() and not private_file.is_symlink():
            for line in private_file.read_text().splitlines():
                if "=" in line:
                    assert line.split("=", 1)[1] not in messages + calls
        assert (result.returncode == 0) == success, messages + calls
        assert not list(project.glob(".c360-*.????????"))
        assert not list(tmp_path.glob("customer360-laptop-*.lock"))
        return calls

    return project, run


def test_mac_local_and_oracle_checks_do_not_launch_services_or_import(mac):
    root, run = mac
    preflight = run("--check-only")
    assert "config --quiet" in preflight and " up " not in preflight
    assert not (root / ".laptop.local").exists()
    for check in (
        run(inputs="\n"),
        run("--source", "OracleCheck", "--expected-rows", "18100000", "--source-schema", "UNIT"),
    ):
        assert "oracle-reader --check-only" in check
        assert all(
            v not in check
            for v in ("setup prepare", "laptop_role", "ollama", "open -a", "up -d backend")
        )
    assert "--expected-rows 18100000 --source-schema UNIT" in check
    assert not (root / ".laptop-ready.local").exists()


def test_mac_stage_full_import_and_cached_offline_resume(mac):
    root, run = mac
    stage = run("--source", "Stage", "--model-profile", "Full")
    assert "downloader ollama pull qwen2.5:7b" in stage and "bootstrap_models --offline" in stage
    assert not any(item in stage for item in ("oracle-reader", "external-reader", "open -a"))
    settings = root / ".laptop.local"
    assert settings.stat().st_mode & 0o777 == 0o600
    saved = settings.read_bytes()
    assert len(saved.splitlines()) == 3
    assert (root / ".laptop-models.local").read_text() == RELEASE + "-Full"
    live = run("--source", "Oracle", "--expected-rows", "18100000", "--port", "3308")
    assert live.index("oracle-reader --expected-rows 18100000") < live.index("laptop_setup verify")
    assert (
        live.index("laptop_setup verify")
        < live.index("app.db.laptop_role")
        < live.index("backend frontend")
    )
    assert (
        live.index("/api/auth/me")
        < live.index("/api/health")
        < live.index("open -a Safari http://127.0.0.1:3308")
    )
    cached = run("--offline", "--no-browser", inputs="\n")
    assert "seed_catalog" in cached and "/api/health" in cached
    assert all(
        x not in cached
        for x in (
            "pull qwen",
            "downloader",
            " build ",
            "oracle-reader",
            "bootstrap_models",
            "open -a",
        )
    )
    assert saved == settings.read_bytes()
    stop = run("--stop")
    assert stop.endswith(" stop\n") and " open " not in stop and " down " not in stop


def test_mac_lite_and_postgres_use_isolated_models_and_private_prompts(mac):
    _, run = mac
    stage = run(inputs="7\n\n")
    assert "compose.laptop-lite.yml" in stage and "pull qwen2.5:7b" not in stage
    assert "pull qwen2.5:3b" in stage and "pull bge-m3:latest" in stage
    copied = run("--source", "PostgreSQL", "--model-profile", "Search")
    assert "external-reader --prompt-source-dsn" in copied
    assert "stop ollama" in copied and "bootstrap_models" not in copied
    assert "compose.laptop-models" not in run("--source", "Resume", "--offline")


@pytest.mark.parametrize("failure", ["auth", "release", "oracle", "verify", "role"])
def test_mac_never_opens_safari_after_failed_verification(mac, failure):
    root, run = mac
    calls = run("--source", "Oracle", "--model-profile", "Search", success=False, fail=failure)
    assert "open -a" not in calls and not (root / ".laptop-ready.local").exists()
    if failure in ("oracle", "verify", "role"):
        assert "backend frontend" not in calls
    else:
        assert "/api/auth/me" in calls


def test_mac_no_network_or_unintended_data_sources(mac):
    root, run = mac
    for opts in (
        ("--source", "Demo"),
        ("--source", "Oracle", "--offline"),
        ("--port", "3;whoami"),
        ("--source-schema", "SYS;"),
    ):
        assert not run(*opts, success=False)
    assert not run("--check-only", success=False, override="ssh://example.invalid")
    calls = run("--check-only", success=False, endpoint="tcp://example.invalid:2376")
    assert "info --format" not in calls and "compose" not in calls
    assert "config --quiet" not in run("--source", "Stage", fail="volume", success=False)
    assert not (root / ".laptop.local").exists()
    calls = run("--source", "Stage", "--offline", fail="missing", success=False)
    assert all(item not in calls for item in (" pull ", " build ", " up "))


def test_mac_cleanup_and_retry_for_failed_download(mac):
    root, run = mac
    failed = run("--source", "Stage", success=False, fail="pull")
    assert "rm -s -f downloader" in failed and "bootstrap_models" not in failed
    marker = root / ".laptop-models.local"
    assert marker.read_text() == "pending-Lite"
    again = run("--source", "Stage", "--offline")
    assert "bootstrap_models --offline" in again and "downloader" not in again
    assert marker.read_text() == RELEASE + "-Lite"


def test_mac_rejects_linked_or_nonstandard_configuration(mac):
    root, run = mac
    settings = root / ".laptop.local"
    target = root / "untouched"
    target.write_text("unaltered")
    settings.symlink_to(target)
    assert not run("--source", "Resume", success=False)
    assert target.read_text() == "unaltered"
    settings.unlink()
    settings.write_text("UNEXPECTED=$(touch malicious)\n")
    assert "config --quiet" not in run("--source", "Resume", success=False)
    assert not (root / "malicious").exists()
    settings.write_text(
        "".join(
            f"C360_{name}={'a' * 64}\n"
            for name in ("LOCAL_DB_KEY", "LOCAL_SESSION_KEY", "RUNTIME_PASSWORD")
        )
    )
    assert "config --quiet" not in run("--source", "Resume", success=False)
