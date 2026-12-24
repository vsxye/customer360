#!/usr/bin/env python3
"""Build, verify and operate Customer 360 without registry or model downloads at the destination."""

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
KIT_FORMAT = 3
RUNTIME = "compose.airgap.yml"
IMPORT = "compose.airgap-import.yml"
TOOLS = ("airgap.py", RUNTIME, IMPORT, "AIRGAP.md")
PAYLOAD = (*TOOLS, "images.tar", "models.tar")
SPECIALISTS = (
    "customer-360",
    "rm",
    "ceo",
    "cfo",
    "head-of-business",
    "marketing",
    "credit",
    "agency-banking",
)
BASE_MODELS = ("qwen2.5:7b", "qwen2.5:3b", "bge-m3:latest")
MODELS = {*BASE_MODELS, *(f"c360-{key}:v1" for key in SPECIALISTS)}
MANIFESTS = {
    "models/manifests/registry.ollama.ai/library/" + tag.replace(":", "/") for tag in MODELS
}
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
# Connected staging uses a separate service with only the disposable weights
# volume. It has no private network or database credentials.
STAGE_OVERLAY = """services:
  downloader:
    image: %s
    pull_policy: never
    environment:
      OLLAMA_NO_CLOUD: "1"
    volumes: [models:/root/.ollama]
    networks: [downloads]
    healthcheck:
      test: ["CMD", "ollama", "list"]
      interval: 3s
      timeout: 5s
      retries: 60
networks:
  downloads: {}
"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def docker(*args, capture=False, **io):
    # Shell credentials and Compose profile/project overrides have no place in this deployment.
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "C360_", "ORACLE_"))
    }
    if capture:
        io["stdout"] = subprocess.PIPE
    result = subprocess.run(["docker", *args], check=True, env=env, **io)
    if capture:
        return result.stdout.decode().strip()


def platform():
    require(sys.platform.startswith("linux"), "Use a Linux host with a local Docker Engine.")
    for socket in (
        os.getenv("DOCKER_HOST", "unix:///var/run/docker.sock"),
        docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}", capture=True),
    ):
        require(socket.startswith("unix:///"), "Select the local Docker socket.")
    docker("compose", "version")
    info = docker("info", "--format", "{{.OSType}}/{{.Architecture}}", capture=True)
    require(info.startswith("linux/"), "Docker needs Linux containers.")
    return info.replace("x86_64", "amd64").replace("aarch64", "arm64")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_weights(path):
    """Accept only expected tags and their blobs, across both Ollama registry layouts."""
    # Ollama 0.40 can store pulled legacy manifests and created v2 profiles together.
    # A v2 tag is a relative link to a manifest blob, never a free-form filesystem link.
    roots = ("models/manifests/registry.ollama.ai", "models/manifests-v2/ollama.com")
    approved = {f"{root}/library/{tag.replace(':', '/')}": tag for root in roots for tag in MODELS}
    dirs = {"models/blobs", "models/metadata"}
    for item in approved:
        dirs.update(p.as_posix() for p in Path(item).parents if p != Path("."))
    blobs, references, manifests = {}, {}, {}
    seen, metadata = set(), set()
    with tarfile.open(path, "r:") as tar:
        for member in tar:
            name = member.name.rstrip("/")
            require(name not in seen, "Duplicate model archive path.")
            seen.add(name)
            if member.isdir():
                require(name in dirs, "Unexpected model directory.")
                continue
            regular = member.isfile() and not member.issparse()
            if name in approved:
                tag = approved[name]
                require(tag not in manifests, "Ambiguous model tag.")
                if member.issym():
                    require(
                        name.startswith("models/manifests-v2/")
                        and re.fullmatch(r"(?:\.\./){4}blobs/sha256-[a-f0-9]{64}", member.linkname),
                        "Unexpected model link.",
                    )
                    manifests[tag] = "sha256:" + member.linkname[-64:]
                else:
                    require(regular, "Unexpected manifest entry.")
                    manifests[tag] = member
                continue
            require(regular, "Unexpected archive entry.")
            if re.fullmatch(r"models/metadata/sha256-[a-f0-9]{64}\.json", name):
                require(member.size <= 1024**2, "Unexpected metadata size.")
                info = json.load(tar.extractfile(member))
                require(
                    isinstance(info, dict)
                    and set(info) <= {"ollama_version", "kv", "omitted"}
                    and isinstance(info.get("kv"), dict),
                    "Unexpected Ollama model metadata.",
                )
                metadata.add("sha256:" + name[-69:-5])
                continue
            require(
                re.fullmatch(r"models/blobs/sha256-[0-9a-f]{64}", name),
                "Unexpected file in weight archive.",
            )
            actual = hashlib.file_digest(tar.extractfile(member), "sha256").hexdigest()
            require(actual == name[-64:], "Weight blob checksum failed.")
            blobs["sha256:" + actual] = member
        require(
            set(manifests) == MODELS,
            "Expected three base models and all eight specialist profiles.",
        )
        for manifest in manifests.values():
            if isinstance(manifest, str):
                require(manifest in blobs, "Missing v2 manifest blob.")
                references[manifest] = blobs[manifest].size
                manifest = blobs[manifest]
            require(manifest.size <= 1024**2, "Unexpected manifest size.")
            data = json.load(tar.extractfile(manifest))
            require(data["layers"], "Model has no weight layers.")
            for layer in [data["config"], *data["layers"]]:
                digest, size = layer["digest"], layer["size"]
                require(
                    DIGEST.fullmatch(digest) and isinstance(size, int) and size >= 0,
                    "Invalid model layer metadata.",
                )
                require(
                    references.setdefault(digest, size) == size,
                    "Conflicting layer sizes.",
                )
    require(
        {digest: member.size for digest, member in blobs.items()} == references
        and metadata <= set(blobs),
        "Missing or unrelated model data.",
    )


def verify(kit, digest):
    require(
        kit.is_dir() and {p.name for p in kit.iterdir()} == {*PAYLOAD, "manifest.json"},
        "Use only the unmodified transfer directory.",
    )
    for name in (*PAYLOAD, "manifest.json"):
        file = kit / name
        require(
            file.is_file() and not file.is_symlink(),
            f"Expected a regular file: {name}.",
        )
    manifest = kit / "manifest.json"
    require(
        sha256(manifest) == digest.lower(),
        "Manifest SHA-256 does not match the trusted digest.",
    )
    data = json.loads(manifest.read_text())
    require(
        data["format"] == KIT_FORMAT and set(data["files"]) == set(PAYLOAD),
        "Unexpected kit format. Stage a fresh bank-only kit.",
    )
    for name in PAYLOAD:
        print(f"Verifying {name}", flush=True)
        require(sha256(kit / name) == data["files"][name], f"SHA-256 mismatch for {name}.")
    check_weights(kit / "models.tar")
    require(
        set(data["models"]) == MODELS and len(data["images"]) == 5,
        "Incomplete release manifest.",
    )
    require(all(DIGEST.fullmatch(d) for d in data["images"].values()), "Invalid image ID.")
    return data


def compose(folder, project, *args, overlay=None, **kwargs):
    flags = [
        "--project-name",
        project,
        "--env-file",
        str(folder / ".airgap.env"),
        "-f",
        str(folder / RUNTIME),
    ]
    if overlay:
        flags += ["-f", str(folder / overlay)]
    return docker("compose", *flags, *args, **kwargs)


def one_shot(folder, project, *args, interactive=False, **kwargs):
    flags = [] if interactive else ["-T"]
    return compose(
        folder,
        project,
        "run",
        "--rm",
        "--no-deps",
        "--pull",
        "never",
        *flags,
        "maintenance",
        "/app/.venv/bin/python",
        "-m",
        *args,
        **kwargs,
    )


def up(folder, project, *services, **kwargs):
    compose(
        folder,
        project,
        "up",
        "-d",
        "--wait",
        "--no-build",
        "--pull",
        "never",
        *services,
        **kwargs,
    )


def origin_for(mode, origin, port):
    require(1 <= port <= 65535, "Choose an available port from 1 to 65535.")
    require(mode == "bank", "Only staff deployments are supported.")
    require(
        origin and re.fullmatch(r"https://[a-zA-Z0-9][a-zA-Z0-9.-]*(?::[0-9]{1,5})?", origin),
        "Supply the bank HTTPS reverse-proxy origin, e.g. https://customer360.bank.example",
    )
    require(urlsplit(origin).port != 0, "Invalid HTTPS origin.")
    return origin


def configure(folder, mode, origin, port):
    owner_key = secrets.token_hex(32)
    settings = {
        "C360_DATABASE": "customer360_" + mode,
        "C360_PASSWORD": owner_key,
        "C360_RUNTIME_USER": "workspace_user",
        "C360_RUNTIME_PASSWORD": secrets.token_hex(32),
        "C360_SESSION": secrets.token_hex(48),
        "C360_ORIGIN": origin_for(mode, origin, port),
        "C360_PORT": port,
    }
    with (folder / ".airgap.env").open("x") as output:
        os.fchmod(output.fileno(), 0o600)
        for key, value in settings.items():
            output.write(f"{key}={value}\n")


def copy_build_files(destination):
    """Build clean contexts from the release. Never send a working tree to Docker."""
    # Use the same closed allowlists in a checkout and in an extracted source ZIP.
    # A broad *.py or *.ts scan could send locally added code, settings or test data.
    fixed = set()
    for folder in ("backend", "frontend"):
        manifest = ROOT / folder / ".dockerignore"
        require(
            manifest.is_file() and manifest.resolve() == manifest,
            f"Missing or linked build allowlist for {folder}.",
        )
        rules = manifest.read_text(encoding="utf-8").splitlines()
        require(
            rules and rules[0] == "**",
            f"Expected a closed build allowlist for {folder}.",
        )
        fixed.update({f"{folder}/Dockerfile", f"{folder}/.dockerignore"})
        for rule in rules[1:]:
            if not rule or rule.startswith("#"):
                continue
            require(
                re.fullmatch(r"!(?:[A-Za-z0-9_][A-Za-z0-9_.-]*/)*[A-Za-z0-9_][A-Za-z0-9_.-]*", rule)
                and ".local." not in rule,
                f"Expected an exact release path in {folder}/.dockerignore.",
            )
            fixed.add(f"{folder}/{rule[1:]}")
    # A developer checkout may include optional fixtures. Never stage those
    # in the production backend image, even when its source tree contains them.
    fixed.difference_update(
        {
            "backend/app/db/demo_setup.py",
            "backend/app/db/seed_demo.py",
            "backend/app/services/demo_credit.py",
        }
    )
    require(
        {
            "backend/app/data/retrieval-v3.json.gz",
            "backend/app/agents/intent-models.json.gz",
            "backend/app/agents/scope-models.json.gz",
        }
        <= fixed,
        "All offline routing models must be included in the backend build.",
    )
    for name in sorted(fixed):
        file = ROOT / name
        require(
            file.is_file() and file.resolve() == file,
            f"Missing release source or symlink: {name}",
        )
        target = destination / name
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(file, target)


def images(folder, project):
    config = json.loads(compose(folder, project, "config", "--format", "json", capture=True))
    services = config["services"]
    require(
        set(services) == {"postgres", "redis", "ollama", "frontend", "backend"},
        "Unexpected service list.",
    )
    require(
        all(
            service["pull_policy"] == "never" and "build" not in service
            for service in services.values()
        ),
        "Offline Compose must use local images only.",
    )
    return {key: service["image"] for key, service in services.items()}


def image_id(name, architecture):
    spec = json.loads(docker("image", "inspect", name, capture=True))[0]
    require(
        f"{spec['Os']}/{spec['Architecture']}" == architecture,
        f"Unexpected platform for {name}.",
    )
    return spec["Id"]


def transfer_weights(folder, project, export, backend_image):
    # The Debian API image includes GNU tar for large files and Ollama v2
    # manifest links. The helper has no network, database or host-home mount.
    volume = project + "_models"
    mount = f"type=volume,source={volume},target=/weights"
    if export:
        mount += ",readonly"
    else:
        docker(
            "volume",
            "create",
            "--label",
            "com.docker.compose.project=" + project,
            "--label",
            "com.docker.compose.volume=models",
            volume,
        )
    with (folder / "models.tar").open("xb" if export else "rb") as stream:
        io = {"stdout": stream} if export else {"stdin": stream}
        docker(
            "run",
            "--rm",
            "-i",
            "--pull",
            "never",
            "--network",
            "none",
            "--read-only",
            "--mount",
            mount,
            "--entrypoint",
            "tar",
            backend_image,
            "-C",
            "/weights",
            *["-cf", "-", "models"] if export else ["-xf", "-"],
            **io,
        )


def export_kit(output):
    architecture = platform()
    require(not output.exists(), "Choose an unused output directory.")
    project = "customer360-stage-" + secrets.token_hex(12)
    with tempfile.TemporaryDirectory(prefix="c360-build-") as tmp:
        build = Path(tmp)
        copy_build_files(build)
        shutil.copyfile(ROOT / RUNTIME, build / RUNTIME)
        configure(build, "bank", "https://staging.invalid", 3200)
        overlay = "stage.yml"
        tags = images(build, project)
        (build / overlay).write_text(STAGE_OVERLAY % tags["ollama"])
        for service, name in tags.items():
            if service in ("frontend", "backend"):
                docker("build", "--tag", name, str(build / service))
            else:
                docker("pull", name)
        ids = {name: image_id(name, architecture) for name in tags.values()}
        # Acquire the base weights before creating the private staging services.
        # Build and verify the profiles under the destination's offline restrictions.
        try:
            up(build, project, "downloader", overlay=overlay)
            for model in BASE_MODELS:
                compose(
                    build,
                    project,
                    "exec",
                    "-T",
                    "downloader",
                    "ollama",
                    "pull",
                    model,
                    overlay=overlay,
                )
            compose(build, project, "rm", "-s", "-f", "downloader", overlay=overlay)
            up(build, project, "postgres", "redis", "ollama", overlay=overlay)
            one_shot(build, project, "alembic", "upgrade", "head", overlay=overlay)
            one_shot(
                build,
                project,
                "app.agents.bootstrap_models",
                "--offline",
                overlay=overlay,
            )
            compose(build, project, "stop", "ollama", overlay=overlay)
            output.mkdir(mode=0o700)
            transfer_weights(output, project, True, tags["backend"])
        finally:
            compose(build, project, "down", "--volumes", overlay=overlay)
    check_weights(output / "models.tar")
    docker("image", "save", "--output", str(output / "images.tar"), *ids)
    for name in TOOLS:
        shutil.copyfile(ROOT / name, output / name)
    manifest = {
        "format": KIT_FORMAT,
        "platform": architecture,
        "images": ids,
        "models": sorted(MODELS),
        "files": {name: sha256(output / name) for name in PAYLOAD},
    }
    path = output / "manifest.json"
    path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    print(f"Transfer {output} and record this manifest SHA-256 separately:\n{sha256(path)}")


def project_for(mode):
    require(mode == "bank", "Only staff deployments are supported.")
    return "customer360-offline-bank"


def install(kit, digest, folder, mode, origin, port):
    origin_for(mode, origin, port)
    require(
        not folder.exists(),
        "Choose a fresh destination. Use start to resume an existing installation.",
    )
    require(not folder.is_relative_to(kit), "Leave the transfer directory read-only.")
    manifest = verify(kit, digest)
    architecture = platform()
    require(
        architecture == manifest["platform"],
        "Target does not match the staged Docker platform.",
    )
    project = project_for(mode)
    require(
        not docker(
            "ps",
            "-a",
            "--quiet",
            "--filter",
            f"label=com.docker.compose.project={project}",
            capture=True,
        ),
        "A deployment already exists. Use its own startup command.",
    )
    existing = set(docker("volume", "ls", "--quiet", capture=True).splitlines())
    require(
        not {project + "_models", project + "_data"} & existing,
        "Destination volumes already exist. Refusing to overwrite them.",
    )
    for image, expected in manifest["images"].items():
        if docker("image", "ls", "--quiet", image, capture=True):
            require(
                image_id(image, architecture) == expected,
                f"Local image tag conflicts with {image}. Use a clean Docker engine.",
            )
    folder.mkdir(mode=0o700)
    for name in (*TOOLS, "manifest.json"):
        shutil.copyfile(kit / name, folder / name)
    configure(folder, mode, origin, port)
    tags = images(folder, project)
    require(
        set(tags.values()) == set(manifest["images"]),
        "Runtime image list does not match the kit.",
    )
    docker("image", "load", "--input", str(kit / "images.tar"))
    for image, expected in manifest["images"].items():
        require(
            image_id(image, architecture) == expected,
            f"Loaded image mismatch for {image}.",
        )
    transfer_weights(kit, project, False, tags["backend"])
    (folder / ".installed").write_text(mode)
    print(
        f"Installed to {folder}. Use python3 airgap.py start from there to retry initialization.",
        flush=True,
    )
    start(folder, mode)


def start(folder, mode):
    project = project_for(mode)
    config = json.loads(compose(folder, project, "config", "--format", "json", capture=True))
    services = config["services"]
    env = services["backend"]["environment"]
    owner_key = services["postgres"]["environment"]["POSTGRES_PASSWORD"]
    require(
        env["DEMO_ONLY"] == env["DEMO_ENABLED"] == "false"
        and env["APP_ENV"] == "production"
        and env["AUTH_ENABLED"] == "true"
        and env["AGENT_LLM_ENABLED"] == "true"
        and env["POSTGRES_DSN"].startswith("postgresql://workspace_user:")
        and env["POSTGRES_DSN"].endswith("@postgres:5432/customer360_" + mode)
        and env["POSTGRES_URL"]
        == env["POSTGRES_DSN"].replace("postgresql://", "postgresql+psycopg://", 1)
        and all(owner_key not in value for value in env.values())
        and all(
            set(services[k]["networks"]) == {"private"}
            for k in ("postgres", "redis", "backend", "ollama")
        )
        and config["networks"]["private"]["internal"],
        "Invalid offline deployment configuration.",
    )
    # Keep the previous API offline until migrations, model and grant checks pass.
    compose(folder, project, "stop", "frontend", "backend")
    up(folder, project, "postgres", "redis", "ollama")
    one_shot(folder, project, "alembic", "upgrade", "head")
    one_shot(folder, project, "app.agents.bootstrap_models", "--offline")
    one_shot(folder, project, "app.db.laptop_role")
    up(folder, project, "backend", "frontend")
    print(f"Application ready for {env['CORS_ORIGINS']}.")
    print(
        "Configure the bank TLS proxy, provision staff and import approved reporting data. See AIRGAP.md."
    )


def installed_release(folder, mode):
    """Detect local configuration drift before loading Compose or prompting for credentials."""
    manifest = json.loads((folder / "manifest.json").read_text())
    for name in ("airgap.py", RUNTIME, IMPORT):
        path = folder / name
        require(
            path.is_file() and not path.is_symlink() and sha256(path) == manifest["files"][name],
            f"Installed file changed. Restore {name} from the verified kit.",
        )
    env = folder / ".airgap.env"
    require(
        env.is_file() and not env.is_symlink() and not env.stat().st_mode & 0o077,
        "Keep .airgap.env private to the deployment operator (chmod 600).",
    )
    pairs = [line.partition("=") for line in env.read_text().splitlines()]
    values = {key: value for key, sep, value in pairs if sep}
    require(
        len(pairs) == len(values) == 7
        and values.get("C360_DATABASE") == "customer360_bank"
        and re.fullmatch("[a-f0-9]{64}", values.get("C360_PASSWORD", ""))
        and values.get("C360_RUNTIME_USER") == "workspace_user"
        and re.fullmatch("[a-f0-9]{64}", values.get("C360_RUNTIME_PASSWORD", ""))
        and values["C360_RUNTIME_PASSWORD"] != values["C360_PASSWORD"]
        and re.fullmatch("[a-f0-9]{96}", values.get("C360_SESSION", ""))
        and re.fullmatch("[1-9][0-9]{0,4}", values.get("C360_PORT", ""))
        and "C360_ORIGIN" in values,
        "Invalid installation settings. Restore the matching .airgap.env file.",
    )
    origin = values["C360_ORIGIN"]
    require(
        origin == origin_for(mode, origin, int(values["C360_PORT"])),
        "Invalid deployment origin.",
    )
    return manifest


def manage(args):
    mode = (ROOT / ".installed").read_text()
    require(mode == "bank", "Invalid installation marker.")
    manifest = installed_release(ROOT, mode)
    architecture = platform()
    project = project_for(mode)
    # A changed image tag must not silently switch an installed bank to another release.
    if args.command in {"staff", "refresh", "start"}:
        require(manifest["platform"] == architecture, "Installed Docker platform changed.")
        for name, expected in manifest["images"].items():
            require(
                image_id(name, architecture) == expected,
                f"Installed image changed: {name}.",
            )
    if args.command == "start":
        start(ROOT, mode)
    elif args.command in {"stop", "status"}:
        compose(ROOT, project, "stop" if args.command == "stop" else "ps")
    elif args.command == "staff":
        require(
            "--password-stdin" not in args.staff_args,
            "Use the private password prompt.",
        )
        one_shot(ROOT, project, "app.db.staff", *args.staff_args, interactive=True)
    elif args.command == "refresh":
        require(
            mode == "bank" and sys.stdin.isatty(),
            "Use an interactive bank terminal for approved imports.",
        )
        # No active web requests may observe a new generation before its grants.
        # The isolated reader uses the terminal directly. Credentials never enter
        # the Docker environment or command line.
        compose(ROOT, project, "stop", "frontend", "backend")
        one_shot(ROOT, project, "app.db.oracle_refresh", overlay=IMPORT, interactive=True)
        one_shot(ROOT, project, "app.db.laptop_role")
        up(ROOT, project, "backend", "frontend")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("export", help="Build the full kit on a connected staging host")
    pack.add_argument("kit", type=Path)
    for name in ("verify", "install"):
        command = commands.add_parser(name)
        command.add_argument("kit", type=Path)
        command.add_argument(
            "--digest",
            required=True,
            help="Trusted manifest SHA-256 recorded at export",
        )
        if name == "install":
            command.add_argument(
                "--mode", choices=("bank",), default="bank", help=argparse.SUPPRESS
            )
            command.add_argument("--into", type=Path, required=True)
            command.add_argument(
                "--origin",
                required=True,
                help="Required HTTPS origin for bank deployments",
            )
            command.add_argument("--port", type=int, default=3200)
    for name in ("start", "stop", "status", "refresh"):
        commands.add_parser(name)
    commands.add_parser("staff").add_argument("staff_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        if args.command == "export":
            export_kit(args.kit.resolve())
        elif args.command == "verify":
            data = verify(args.kit.resolve(), args.digest)
            print("Verified all files and model layers for " + data["platform"] + ".")
        elif args.command == "install":
            install(
                args.kit.resolve(),
                args.digest,
                args.into.resolve(),
                args.mode,
                args.origin,
                args.port,
            )
        else:
            require(
                (ROOT / ".installed").is_file(),
                "Run this command from the installed directory.",
            )
            manage(args)
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        tarfile.TarError,
        subprocess.CalledProcessError,
        EOFError,
    ) as exc:
        parser.exit(1, f"Operation stopped. {exc}\n")


if __name__ == "__main__":
    main()
