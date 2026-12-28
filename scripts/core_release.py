"""Shared source selection, release manifests and version checks. Never import a peer's code."""

import hashlib
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

from site_policy import check_bytes, check_files, check_path, edition_paths, private_paths

LOCK = "core-release.json"
# Only source code is eligible for promotion. Runtime data, binaries, snapshots, deployment
# credentials and trial catalogs are never transfer candidates.
TREES = ("server/yont_io/", "web/src/", "analytics/src/", "edge/src/")
SUFFIXES = {".py", ".sql", ".rs", ".vue", ".ts", ".css"}
SHARED = {
    "pyproject.toml",
    "scripts/core-sync",
    "scripts/core_release.py",
    "scripts/site_policy.py",
    "scripts/edition-paths.txt",
    "scripts/site-assets.sha256",
    "scripts/verify-site-push",
    "ops/relay.py",
    "ops/db/Dockerfile",
    "ops/db/extensions.sql",
    "analytics/Cargo.toml",
    "analytics/Cargo.lock",
    "edge/Cargo.toml",
    "edge/Cargo.lock",
    "web/vite.config.ts",
    "web/package.json",
    "web/package-lock.json",
    "uv.lock",
}
# Distribution-specific adapters and history are not portable between installations.
LOCAL = {
    "server/yont_io/demo_seed.py",
    "server/yont_io/decision_cases.py",
    "server/yont_io/decision_relay.py",
    "server/yont_io/case_history.py",
    "server/yont_io/model_review.py",
    "server/yont_io/santralpilot.py",
    "server/yont_io/legacy_names.py",
    "server/yont_io/vectors.sql",
    "server/yont_io/release_domains.py",
    "server/yont_io/migrations/core/0008_lane_names.sql",
    "server/yont_io/migrations/domain/0004_yont_io_names.sql",
    "server/yont_io/migrations/notify/0004_yont_io_brand.sql",
    "web/src/login/SantralPilotFilm.vue",
}
PRIVATE = private_paths()
LOCAL.update(edition_paths())
FIXTURES = ("web/src/santralpilot/", "web/src/artifacts/scenarios/")


def shared(path):
    return path in SHARED or (
        path.startswith(TREES)
        and Path(path).suffix in SUFFIXES
        and path not in LOCAL
        and not path.startswith(FIXTURES)
    )


def tracked(root):
    return subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")[:-1]


def check_untracked(root):
    # Newly created modules must be reviewed and staged on both sides before a paired release.
    paths = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=root)
    for name in paths.decode(errors="surrogateescape").split("\0"):
        if shared(name):
            sys.exit(f"Untracked core file in {root.name}: {name!r}. Review and stage new paths separately.")


def files(root):
    check_untracked(root)
    names = tracked(root)
    if not is_demo(root) or "scripts/check-site-bundle" in names:
        check_files(root, names, PRIVATE)
    result = {}
    for name in sorted(filter(shared, names)):
        path = root / name
        if path.resolve() != path or not path.is_file():
            sys.exit(f"Missing or linked core file: {name}")
        if path.stat().st_nlink > 1:
            sys.exit(f"Refusing hard-linked core file: {name}")
        result[name] = path.read_bytes().replace(b"\r\n", b"\n")
        check_path(name, PRIVATE)
        check_bytes(name, result[name])
    return result


def version_number(version):
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version):
        sys.exit("Expected a numeric core version.")
    return tuple(map(int, version.split(".")))


def package_version(code):
    version = tomllib.loads(code["pyproject.toml"].decode())["project"]["version"]
    version_number(version)
    packages = tomllib.loads(code["uv.lock"].decode())["package"]
    locked = [item["version"] for item in packages if item["name"] == "yont-io"]
    runtime = re.findall(r'^CORE_VERSION = "([^"]+)"$', code["server/yont_io/__init__.py"].decode(), re.M)
    if locked != [version] or runtime != [version]:
        sys.exit("Core version mismatch in pyproject.toml, uv.lock or CORE_VERSION.")
    portal = json.loads(code["web/package.json"])["version"]
    lock = json.loads(code["web/package-lock.json"])
    if portal != lock["version"] or portal != lock["packages"][""]["version"]:
        sys.exit("Portal version mismatch in package.json and package-lock.json.")
    return version


def require_forward(previous, current):
    if previous != current and version_number(current["version"]) <= version_number(previous["version"]):
        sys.exit("Changed core sources require a newer version.")


def release(code):
    version = package_version(code)
    digest = hashlib.sha256()
    for name, content in sorted(code.items()):
        digest.update(name.encode() + b"\0" + hashlib.sha256(content).digest())
    return {"version": version, "files": len(code), "sha256": digest.hexdigest()}


def manifest(root):
    path = root / LOCK
    if path.is_symlink() or (path.exists() and path.stat().st_nlink > 1):
        sys.exit("Refusing a linked core manifest.")
    return path


def write_release(root, current):
    manifest(root).write_text(json.dumps(current, indent=2) + "\n")


def verify(root, current):
    if json.loads(manifest(root).read_text()) != current:
        sys.exit(f"Core drift in {root.name}. Review both trees and run scripts/core-sync record PEER.")


def is_demo(root):
    edition = json.loads((root / "web/edition.json").read_text())["demo"]
    if type(edition) is not bool:
        sys.exit("Expected a boolean edition flag.")
    return edition
