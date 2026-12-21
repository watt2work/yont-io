"""Import a verified arm64 payload, then optionally generate an offline Compose override file."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

from verify import verify  # noqa: E402


def image_aliases(root):
    aliases = {}
    for row in json.loads((root / "images/index.json").read_text()):
        ref = row["requested_ref"]
        if row["component"] == "app":
            aliases["yont-io-local:0.1.0"] = row["offline_ref"]
        for name in (ref, ref.split("@")[0], row["offline_ref"]):
            aliases[name] = row["offline_ref"]
    return aliases


def override(config, aliases):
    services = {}
    for service, data in config["services"].items():
        ref = data.get("image")
        if not ref:
            raise ValueError("Unmapped build-only service: " + service)
        match = aliases.get(ref) or aliases.get(ref.removeprefix("docker.io/library/"))
        if not match:
            raise ValueError("Missing packaged image for " + service)
        services[service] = {"image": match, "pull_policy": "never"}
    return {"services": services}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--cosign", required=True, type=Path)
    parser.add_argument("--public-key", required=True, type=Path)
    parser.add_argument("--trusted-root", required=True, type=Path)
    parser.add_argument("--engine", choices=("podman", "docker"), default=None)
    parser.add_argument("--compose", action="append", type=Path, default=[])
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--write-override", type=Path)
    args = parser.parse_args()
    root = args.bundle.resolve()
    verify(root, args.cosign, args.public_key, args.trusted_root)
    engine = shutil.which(args.engine) if args.engine else shutil.which("podman") or shutil.which("docker")
    if not engine:
        raise SystemExit("Install or select Podman or Docker CLI")
    load = [engine, "load"]
    if Path(engine).name == "docker":
        load.extend(["--platform", "linux/arm64"])
    for row in json.loads((root / "images/index.json").read_text()):
        archive = root / "images" / (row["component"] + ".oci.tar")
        subprocess.run([*load, "--input", str(archive)], check=True)
        subprocess.run(
            [engine, "image", "inspect", row["offline_ref"]], stdout=subprocess.DEVNULL, check=True
        )
    if args.compose:
        if not args.write_override:
            parser.error("--compose requires --write-override")
        argv = [engine, "compose"]
        if args.env_file:
            argv += ["--env-file", str(args.env_file)]
        for file in args.compose:
            argv += ["-f", str(file)]
        config = json.loads(subprocess.check_output([*argv, "config", "--format", "json"], text=True))
        args.write_override.write_text(json.dumps(override(config, image_aliases(root)), indent=2) + "\n")
