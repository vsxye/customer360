"""Staff source staging checks with a private temporary Git index and no remote."""

import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from app import config
from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/package_release.py"
spec = importlib.util.spec_from_file_location("package_release", SCRIPT)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def test_extracted_staff_app_rejects_fixture_flags(monkeypatch):
    monkeypatch.setattr(config, "_FIXTURES_INSTALLED", False)
    monkeypatch.setattr(config.settings, "app_env", "development")
    monkeypatch.setattr(config.settings, "demo_enabled", True)
    assert not config.settings.developer_fixtures
    with pytest.raises(RuntimeError, match="DEMO_ENABLED=false"):
        create_app()


def test_runtime_manifest_and_offline_models_are_complete():
    files = set()
    for folder in ("backend", "frontend"):
        clean, inputs = release.manifest(folder, (ROOT / folder / ".dockerignore").read_bytes())
        files.update(inputs)
        assert all((ROOT / path).is_file() for path in inputs)
        assert b"seed_demo.py" not in clean and b"demo_credit.py" not in clean
    assert release.BUILD_INPUTS <= files and not release.FIXTURES.intersection(files)


@pytest.mark.parametrize(
    "rule",
    ["!../local.py", "!app/db/*.py", "!app/.env", "!app/data/raw.json", "!app/secret.local.py"],
)
def test_bad_build_allowlists_fail_closed(rule):
    with pytest.raises(ValueError):
        release.manifest("backend", f"**\n{rule}\n".encode())


@pytest.fixture
def expected_release():
    files = set(release.REQUIRED)
    for folder in ("backend", "frontend"):
        _, inputs = release.manifest(folder, (ROOT / folder / ".dockerignore").read_bytes())
        files.update(inputs)
    package = json.loads((ROOT / "frontend/package.json").read_text())
    files.update(
        f"frontend/{arg}" for arg in package["scripts"]["test"].split() if arg.endswith(".mjs")
    )
    return files


@pytest.fixture
def checkout(tmp_path, monkeypatch, expected_release):
    if not shutil.which("git"):
        pytest.skip("Git is required to stage a source release")
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(key, raising=False)
    repo = tmp_path / "checkout"
    repo.mkdir()
    subprocess.run(["git", "init", "--quiet"], cwd=repo, check=True)
    for path in (
        expected_release
        | release.FIXTURES
        | {
            ".env",
            "backend/.env",
            "backend/training/private.json",
            "frontend/preview/adapter.ts",
            "compose.demo.yml",
            "compose.models.yml",
            "private.sql",
            "demo.bat",
            "staff.pem",
        }
    ):
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"")
    for name in (
        ".env.example",
        "frontend/package.json",
        "backend/.dockerignore",
        "frontend/.dockerignore",
    ):
        shutil.copyfile(ROOT / name, repo / name)
    (repo / "setup_and_run.command").write_bytes(b"#!/bin/bash\r\nexit 0\r\n")
    subprocess.run(["git", "add", "--force", "."], cwd=repo, check=True)
    (repo / "OFFLINE.md").write_text("untracked")
    return repo


def test_staff_package_copies_only_reviewed_paths(checkout, tmp_path, expected_release):
    target = tmp_path / "staged release"
    assert release.stage(checkout, target) == len(expected_release)
    files = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
    assert files == expected_release
    assert (target / "setup_and_run.command").read_bytes() == b"#!/bin/bash\nexit 0\n"
    assert (checkout / "setup_and_run.command").read_bytes().startswith(b"#!/bin/bash\r\n")
    assert (
        "build:offline" not in json.loads((target / "frontend/package.json").read_text())["scripts"]
    )
    if os.name == "posix":
        assert os.access(target / "setup_and_run.command", os.X_OK)
    with pytest.raises(FileExistsError):
        release.stage(checkout, target)
    assert (target / "setup_and_run.command").exists()


@pytest.mark.parametrize(
    ("folder", "entry"),
    [
        ("backend", "uv.lock"),
        ("frontend", "package-lock.json"),
        ("backend", "app/db/laptop_role.py"),
    ],
)
def test_required_container_files_must_be_in_build_context(checkout, tmp_path, folder, entry):
    manifest = checkout / folder / ".dockerignore"
    manifest.write_text(manifest.read_text().replace("!" + entry + "\n", ""))
    assert (checkout / folder / entry).is_file()
    with pytest.raises(ValueError, match="Missing Docker build inputs"):
        release.stage(checkout, tmp_path / "staged")
    assert not (tmp_path / "staged").exists()


def test_private_template_is_refused_before_creating_destination(checkout, tmp_path):
    target = tmp_path / "staged"
    with (checkout / ".env.example").open("a") as out:
        out.write("\nORACLE_PASSWORD=unexpected\n")
    with pytest.raises(ValueError, match="credentials"):
        release.stage(checkout, target)
    assert not target.exists()


@pytest.mark.skipif(os.name == "nt", reason="A link may require administrator permissions")
def test_link_cannot_replace_a_tracked_source(checkout, tmp_path):
    path = checkout / "README.md"
    path.unlink()
    path.symlink_to(checkout / ".env")
    with pytest.raises(ValueError, match="linked"):
        release.stage(checkout, tmp_path / "staged")
