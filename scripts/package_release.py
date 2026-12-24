#!/usr/bin/env python3
"""Stage the staff source release from a reviewed Git checkout.

Run python scripts/package_release.py NEW_DIRECTORY. The index selects paths
and executable bits. Contents come from the working tree, so review local
edits and git add new release files first. No checkout, deletion or upload.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = {
    "backend/app/db/demo_setup.py",
    "backend/app/db/seed_demo.py",
    "backend/app/services/demo_credit.py",
}
MODELS = {
    "backend/app/agents/intent-models.json.gz",
    "backend/app/agents/scope-models.json.gz",
    "backend/app/data/retrieval-v3.json.gz",
}


def paths(names: str, pattern: str = "{}") -> set[str]:
    return {pattern.format(name) for name in names.split()}


# Both Docker and the disconnected exporter use the closed build manifests.
# A file can be in the source ZIP and still be absent inside the container.
BUILD_INPUTS = MODELS | paths(
    """
    backend/pyproject.toml backend/uv.lock backend/alembic.ini backend/alembic/env.py
    backend/app/main.py backend/app/auth.py backend/app/config.py
    backend/app/agents/bootstrap_models.py backend/app/agents/deploy.py
    backend/app/db/laptop_setup.py backend/app/db/laptop_role.py backend/app/db/staff.py
    backend/app/db/import_export.py backend/app/db/import_reporting.py
    backend/app/db/oracle_refresh.py backend/app/db/seed_catalog.py
    frontend/package.json frontend/package-lock.json frontend/index.html
    frontend/tsconfig.json frontend/vite.config.ts frontend/nginx.conf
    frontend/src/main.tsx frontend/src/App.tsx
    frontend/public/og-preview.svg frontend/public/rumango-logo.png
    """
)


REQUIRED = MODELS | paths(
    """
    .env.example .gitignore README.md START-HERE.md airgap.py requirements.txt
    setup_and_run.bat setup_and_run.ps1 setup_and_run.command setup_oracle.ps1 windows_engine.ps1
    docker-compose.yml compose.airgap.yml compose.airgap-import.yml
    compose.laptop.yml compose.laptop-import.yml compose.laptop-download.yml
    compose.laptop-lite.yml compose.laptop-models.yml compose.laptop-mcp.yml
    backend/Dockerfile backend/.dockerignore backend/pyproject.toml backend/uv.lock
    backend/alembic.ini backend/requirements.txt backend/app/main.py backend/app/auth.py
    backend/app/config.py backend/app/db/oracle_refresh.py
    backend/training/banking-v3.jsonl.gz backend/training/report-phrases.jsonl.gz
    backend/training/actions.jsonl.gz backend/training/scope-catalog.json
    backend/training/intents.stats.json backend/training/report-phrases.stats.json
    backend/training/scope.stats.json
    frontend/Dockerfile frontend/.dockerignore frontend/package.json frontend/package-lock.json
    frontend/index.html frontend/src/main.tsx frontend/src/App.tsx
    frontend/preview/commands.ts frontend/preview/commands.test.mjs
    scripts/package_release.py
    """
)

# Only public guides, reviewed language data and self-contained checks. Never
# sweep a working directory for *.json, SQL, dumps, generated reports or logs.
EXTRAS = paths(
    """
    AIRGAP.md BANKING_VALIDATION.md FEATURES.md IMPORT.md LOCAL_REPORTING.md MODELS.md
    OFFLINE.md QUERY_GUIDE.md RELEASE_NOTES.md RETRIEVAL.md SECURITY.md VERIFICATION.md
    WORKLOADS.md
    backend/validation/new-wording.json
    backend/validation/production-check.json backend/validation/production-unsupported.json
    backend/validation/desk-regression.json backend/validation/independent.json
    """
)
EXTRAS |= paths(
    """
    audit_false_positives banking_curriculum build_action_corpus build_report_phrases
    discover_core_schema discover_oracle_schema export_scope qlora_10_stage_pipeline
    recheck_scope retrieval_phrases schema_output staff_holdout train_intents train_retrieval
    train_scope verify_20k_queries verify_banking_curriculum verify_banking_language
    verify_language_release verify_million verify_retrieval verify_run_integrity
    verify_staff_matrix
    """,
    "backend/scripts/{}.py",
)
EXTRAS |= paths(
    """
    email_intent action_corpus banking_glossary aggregate_cache airgap banking_language bootstrap_models ceo_evidence
    chart_commands field_alignment evidence_controls mac_launcher model_unavailable package_release private_profile query_focus
    report_phrases report_tokens reporting_boundaries reporting_snapshot review
    risk_review rm_branch_ranking scope_models security_controls specialist_workflows
    staff_requests windows_setup
    """,
    "backend/tests/test_{}.py",
)
EXTRAS |= paths("calculationOutput data operations reportChecks scenarios scorecards", "frontend/tests/{}.test.mjs")


def tracked(root: Path) -> dict[str, str]:
    raw = subprocess.check_output(["git", "ls-files", "--stage", "-z"], cwd=root)
    index = {}
    for item in raw.split(b"\0"):
        if not item:
            continue
        meta, name = item.split(b"\t", 1)
        mode, _, stage = meta.decode("ascii").split()
        if stage != "0":
            raise ValueError("Resolve Git index conflicts before staging a release.")
        index[name.decode("utf-8")] = mode
    return index


def source(root: Path, index: dict[str, str], name: str) -> bytes:
    if index.get(name) not in {"100644", "100755"}:
        raise ValueError(f"Missing tracked file or unsupported Git mode: {name}")
    path = root / name
    if not path.is_file() or path.resolve() != path:
        raise ValueError(f"Missing or linked release file: {name}")
    return path.read_bytes()


def manifest(folder: str, raw: bytes) -> tuple[bytes, set[str]]:
    """Read the same exact runtime allowlists as the offline build."""
    lines = raw.decode().splitlines()
    if not lines or lines[0] != "**":
        raise ValueError(f"Expected a closed {folder}/.dockerignore")
    clean = ["**"]
    files = set()
    for rule in lines[1:]:
        if not rule or rule.startswith("#"):
            clean.append(rule)
            continue
        name = f"{folder}/{rule[1:]}"
        if name in FIXTURES:
            continue
        if (
            not re.fullmatch(r"!(?:[A-Za-z0-9_][A-Za-z0-9_.-]*/)*[A-Za-z0-9_][A-Za-z0-9_.-]*", rule)
            or ".local." in rule.lower()
            or any(p.endswith(".") or PureWindowsPath(p).is_reserved() for p in name.split("/"))
        ):
            raise ValueError(f"Unsafe release path in {folder}/.dockerignore")
        if not (
            name in REQUIRED
            or name
            in {
                "backend/app/data/oracle_schema_snapshot.json",
                "backend/app/services/credit_policy.json",
                "frontend/nginx.conf",
                "frontend/tsconfig.json",
                "frontend/vite.config.ts",
                "frontend/public/og-preview.svg",
                "frontend/public/rumango-logo.png",
            }
            or re.fullmatch(r"backend/(?:app|alembic)/.+\.py", name)
            or re.fullmatch(r"frontend/src/.+\.(?:tsx?|css|webp|otf|png|jpg)", name)
        ):
            raise ValueError(f"Unexpected runtime file: {name}")
        files.add(name)
        clean.append(rule)
    return ("\n".join(clean) + "\n").encode(), files


def check_template(raw: bytes) -> None:
    """Reject local credentials copied into the public environment template."""
    allowed = {
        "POSTGRES_USER": "banking",
        "POSTGRES_PASSWORD": "banking",
        "POSTGRES_URL": "postgresql+psycopg://banking:banking@localhost:5433/banking_ai",
        "POSTGRES_DSN": "postgresql://banking:banking@localhost:5433/banking_ai",
        "REDIS_URL": "redis://localhost:6379/0",
        "ORACLE_USER": "",
        "ORACLE_PASSWORD": "",
        "ORACLE_DSN": "",
        "LLM_API_KEY": "ollama",
        "FLASK_SECRET_KEY": "dev-change-me-in-production",
        "AUTH_ENABLED": "true",
        "DEMO_ENABLED": "false",
        "DEMO_ONLY": "false",
    }
    for line in raw.decode().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition("=")
        if key in allowed:
            if value == allowed[key]:
                continue
        elif not re.search(r"PASS|KEY|SECRET|TOKEN|USER|DSN|URL|CREDENTIAL", key, re.IGNORECASE):
            continue
        raise ValueError("Unexpected credentials or deployment flags in .env.example")


def collect(root: Path, index: dict[str, str]) -> dict[str, bytes]:
    files = REQUIRED | (EXTRAS & index.keys())
    staged = {}
    runtime = set()
    for folder in ("backend", "frontend"):
        path = f"{folder}/.dockerignore"
        staged[path], inputs = manifest(folder, source(root, index, path))
        runtime.update(inputs)
    missing = BUILD_INPUTS - runtime
    if missing:
        raise ValueError("Missing Docker build inputs: " + ", ".join(sorted(missing)))
    files.update(runtime)
    if len({p.casefold() for p in files}) != len(files):
        raise ValueError("Case-insensitive release path collision")
    for name in sorted(files - staged.keys()):
        staged[name] = source(root, index, name)
    # A Windows checkout with core.autocrlf can otherwise break the macOS shebang.
    launcher = "setup_and_run.command"
    staged[launcher] = staged[launcher].replace(b"\r\n", b"\n")
    check_template(staged[".env.example"])
    package = json.loads(staged["frontend/package.json"])
    scripts = package["scripts"]
    scripts.pop("build:offline", None)
    for argument in scripts["test"].split():
        if argument.endswith(".mjs") and f"frontend/{argument}" not in files:
            raise ValueError(f"Missing frontend test: {argument}")
    staged["frontend/package.json"] = (json.dumps(package, indent=2) + "\n").encode()
    for name, data in staged.items():
        if re.search(
            rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{32,}"
            rb"|\bgithub_pat_[A-Za-z0-9_]{50,}|\bsk-[A-Za-z0-9_-]{32,}",
            data,
        ):
            raise ValueError(f"Potential credential in release file: {name}")
    return staged


def stage(root: Path, destination: Path) -> int:
    root = root.resolve()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Choose a new staging directory.")
    if destination.resolve().is_relative_to(root / ".git"):
        raise ValueError("Do not stage inside Git metadata.")
    index = tracked(root)
    payloads = collect(root, index)
    destination.mkdir(parents=True, mode=0o700, exist_ok=False)
    for name, data in sorted(payloads.items()):
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as output:
            output.write(data)
        executable = index[name] == "100755" or name == "setup_and_run.command"
        target.chmod(0o755 if executable else 0o644)
    return len(payloads)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    options = parser.parse_args()
    try:
        count = stage(ROOT, options.destination)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Could not stage release: {exc}\n")
    print(f"Staged {count} staff source files in {options.destination}")
