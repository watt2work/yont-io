"""Verify and serve the C01 GGUF package on one Mac loopback slot."""

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path

PROFILE = "(version 1)(allow default)(deny network-outbound)"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--port", type=int, default=18917)
    a = p.parse_args()
    if platform.system() != "Darwin" or not 1024 <= a.port <= 65535:
        raise ValueError("This package requires macOS and an unprivileged loopback port")
    spec = json.loads(a.manifest.read_text())
    paths = {}
    for part in ("base", "adapter", "server"):
        path = (a.manifest.parent / spec[part]["path"]).resolve()
        if digest(path) != spec[part]["sha256"]:
            raise ValueError("Hash changed: " + part)
        paths[part] = str(path)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.execv(
        "/usr/bin/sandbox-exec",
        [
            "sandbox-exec",
            "-p",
            PROFILE,
            paths["server"],
            "--model",
            paths["base"],
            "--lora",
            paths["adapter"],
            "--alias",
            spec["alias"],
            "--host",
            "127.0.0.1",
            "--port",
            str(a.port),
            "--parallel",
            "1",
            "--ctx-size",
            "4096",
            "--gpu-layers",
            "99",
            "--offline",
            "--no-webui",
            "--jinja",
            "--reasoning-budget",
            "0",
        ],
    )


if __name__ == "__main__":
    main()
