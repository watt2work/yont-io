#!/usr/bin/env python3
"""Build a locked offline dependency layer and verify it before installing on a dedicated worker."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath


def sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sign(tool, public, key, manifest, sig):
    args = [tool, "pkeyutl", "-verify" if public else "-sign", "-rawin"]
    if public:
        args += ["-pubin"]
    args += ["-inkey", str(key), "-in", str(manifest), "-sigfile" if public else "-out", str(sig)]
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)


def inventory(folder):
    paths = sorted(folder.rglob("*"))
    if any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in paths):
        raise ValueError("Dependency layers accept only regular files and directories.")
    return {p.relative_to(folder).as_posix(): sha(p) for p in paths if p.is_file()}


def build(opts, root):
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copyfile(opts.project / name, root / name)
    req = root.parent / "requirements.txt"
    env = {
        **os.environ,
        "UV_OFFLINE": "1",
        "UV_PYTHON_DOWNLOADS": "never",
        "UV_NO_PROGRESS": "1",
        "UV_CACHE_DIR": str(root.parent / "cache"),
    }
    subprocess.run(
        [
            "uv",
            "export",
            "--project",
            str(opts.project),
            "--locked",
            "--no-dev",
            "--no-emit-project",
            "--format",
            "requirements-txt",
            "--output-file",
            str(req),
            "--offline",
            "--python",
            opts.python,
        ],
        check=True,
        env=env,
        stdout=subprocess.DEVNULL,
    )
    packages = root / "packages"
    packages.mkdir()
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--target",
            str(packages),
            "--python-platform",
            "aarch64-unknown-linux-gnu",
            "--python-version",
            "3.12",
            "--no-index",
            "--find-links",
            str(opts.wheels),
            "--no-build",
            "--no-deps",
            "--require-hashes",
            "--link-mode",
            "copy",
            "--offline",
            "-r",
            str(req),
        ],
        check=True,
        env=env,
    )
    files = inventory(root)
    manifest = root / "manifest.json"
    manifest.write_text(
        json.dumps(
            {"format": 1, "platform": "linux/arm64", "python": "3.12", "files": files},
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    )
    sign(opts.openssl, False, opts.key, manifest, root / "manifest.sig")
    opts.output.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(opts.output, "w:gz") as tar:
        for name in sorted([*files, "manifest.json", "manifest.sig"]):
            tar.add(root / name, arcname=name, recursive=False)
    print(sha(manifest))


def install(opts, root):
    total = 0
    with tarfile.open(opts.archive, "r:*") as filesystem:
        for idx, member in enumerate(filesystem):
            path = PurePosixPath(member.name)
            total += member.size
            if (
                idx >= 20000
                or total > 512 * 1024**2
                or member.size < 0
                or not member.isfile()
                or path.is_absolute()
                or ".." in path.parts
                or not path.parts
                or member.name != str(path)
                or (
                    path.parts[0] != "packages"
                    and str(path) not in {"manifest.json", "manifest.sig", "pyproject.toml", "uv.lock"}
                )
            ):
                raise ValueError("Unexpected dependency layer member.")
            dest = root.joinpath(*path.parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as out, filesystem.extractfile(member) as incoming:
                shutil.copyfileobj(incoming, out)
    manifest = root / "manifest.json"
    sign(opts.openssl, True, opts.public_key, manifest, root / "manifest.sig")
    data = json.loads(manifest.read_text())
    ident = sha(manifest)
    actual = inventory(root)
    for key in ("manifest.json", "manifest.sig"):
        del actual[key]
    if data != {"format": 1, "platform": "linux/arm64", "python": "3.12", "files": actual}:
        raise ValueError("Runtime file hash or platform mismatch.")
    (root / "packages").mkdir(exist_ok=True)
    dest = opts.store / ident
    if dest.exists():
        if inventory(dest) != inventory(root):
            raise ValueError("Existing runtime store differs from signed input.")
    else:
        root.rename(dest)
    print(ident)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--openssl", default="openssl")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    for k in ("project", "wheels", "key", "output"):
        b.add_argument("--" + k, type=Path, required=True)
    b.add_argument("--python", default=sys.executable)
    i = sub.add_parser("install")
    i.add_argument("--archive", type=Path, required=True)
    i.add_argument("--public-key", type=Path, required=True)
    i.add_argument("--store", type=Path, default=Path("/opt/yont-io-worker/runtimes"))
    opt = parser.parse_args()
    if opt.command == "install":
        opt.store.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=opt.store if opt.command == "install" else None) as work:
        stage = Path(work) / "layer"
        stage.mkdir()
        (install if opt.command == "install" else build)(opt, stage)
