#!/usr/bin/env python3
"""Render a private, single-site yont.io pilot for the system Podman Quadlet generator."""

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_HISTORIAN = "local/yont-io-historian:17.12-ts2.32.1"
JOURNAL = "docker.io/library/postgres:17.12-bookworm@sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7"
GATEWAY = "docker.io/library/caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0"
PACKAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/@-]{0,255}")
PREFIX = re.compile(r"[a-z][a-z0-9-]{1,27}")
IMAGE_ID = re.compile(r"(?:sha256:)?[a-f0-9]{64}")
APP_LIMITS = "ReadOnly=true\nNoNewPrivileges=true\nDropCapability=all\nTmpfs=/tmp:rw,size=64m,mode=1777"


def write(path, text):
    temporary = path.with_name(path.name + ".incoming")
    temporary.write_text(text.rstrip() + "\n")
    temporary.replace(path)


def unit(description, body, after=(), requires=(), install=False):
    init = ["[Unit]", f"Description={description}"]
    if after:
        init.append("After=" + " ".join(after))
    if requires:
        init.append("Requires=" + " ".join(requires))
    if install:
        init.extend(["StartLimitIntervalSec=240", "StartLimitBurst=30"])
    out = "\n".join(init) + "\n\n" + body
    if install:
        out += "\n\n[Service]\nRestart=on-failure\nRestartSec=3s\nTimeoutStartSec=120s"
        out += "\n\n[Install]\nWantedBy=multi-user.target"
    return out


def mount_secret(prefix, key, target):
    return f"Secret={prefix}-{key},type=mount,target={target},uid=65532,gid=65532,mode=0400"


def env_secret(prefix, key, target):
    return f"Secret={prefix}-{key},type=env,target={target}"


def render(args):
    prefix = args.instance
    output = args.output.resolve()
    config = args.config_dir.resolve() if args.config_dir else output / "config"
    for path in (output, config):
        if not re.fullmatch(r"/[A-Za-z0-9_./-]+", str(path)):
            raise ValueError("Use a path without whitespace, quoting or systemd specifiers.")
    units = output / "units"
    units.mkdir(parents=True, exist_ok=True)
    config.mkdir(parents=True, exist_ok=True, mode=0o750)

    def create(name, payload):
        write(units / f"{prefix}-{name}", payload)

    for suffix in ("data", "audit", "portal", "published"):
        properties = "[Network]\nDriver=bridge\nNetworkName=" + prefix + "-" + suffix
        if suffix != "published":
            properties += "\nInternal=true"
        create(f"{suffix}.network", unit(f"yont.io {prefix} {suffix} network", properties))
    for suffix in ("historian", "journal", "waves", "copies"):
        create(f"{suffix}.volume", unit(f"yont.io {prefix} {suffix} storage",
                                       "[Volume]\nVolumeName=" + prefix + "-" + suffix))
    for suffix, image, username, database, network in (
        ("historian", args.historian_image, "yont_io", "yont_io", "data"),
        ("journal", args.journal_image, "recorder", "journal", "audit"),
    ):
        create(f"{suffix}.container", unit(f"yont.io {prefix} {suffix}", f"""[Container]
Image={image}
Pull=never
ContainerName={prefix}-{suffix}
Network={prefix}-{network}.network
NetworkAlias={suffix}
Volume={prefix}-{suffix}.volume:/var/lib/postgresql/data:Z
Environment=POSTGRES_USER={username}
Environment=POSTGRES_DB={database}
{env_secret(prefix, suffix + '-password', 'POSTGRES_PASSWORD')}
HealthCmd=pg_isready -U {username} -d {database}
HealthInterval=3s
HealthTimeout=4s
HealthRetries=30""", install=True))

    write(config / "portal.env", f"""YONT_IO_MODE=pilot
YONT_IO_SEED=0
YONT_IO_SITE_ONLY=1
YONT_IO_ENTERPRISE=yont.io {args.site.upper()}
YONT_IO_INSTANCE_ID={prefix}
YONT_IO_SITE_ID={args.site}
YONT_IO_PUBLIC_ORIGIN=http://127.0.0.1:{args.port}
YONT_IO_ARTIFACT_ORIGIN=http://localhost:{args.port}
YONT_IO_SIGNING_KEY_FILE=/run/secrets/release.pem
YONT_IO_SIGNING_PUBLIC_KEY_FILE=/run/secrets/release.pub
YONT_IO_WAVE_ROOT=/var/lib/yont-io/waves
YONT_IO_WAVE_COPY_ROOT=/var/lib/yont-io/copy""")
    write(config / "Caddyfile", (ROOT.parent / "Caddyfile").read_text())
    write(config / "verify-image.py", (ROOT / "verify-image.py").read_text())
    prerequisites = (f"{prefix}-historian.service", f"{prefix}-journal.service")
    target = args.app_image_id.removeprefix("sha256:")
    create("portal.container", unit(f"yont.io {prefix} portal", f"""[Container]
Image={args.app_image}
Pull=never
ContainerName={prefix}-portal
Network={prefix}-data.network
Network={prefix}-audit.network
Network={prefix}-portal.network
NetworkAlias=portal
EnvironmentFile={config}/portal.env
{env_secret(prefix, 'historian-dsn', 'YONT_IO_DATABASE_URL')}
{env_secret(prefix, 'journal-dsn', 'YONT_IO_JOURNAL_URL')}
{env_secret(prefix, 'session', 'YONT_IO_SESSION_SECRET')}
{env_secret(prefix, 'proxy', 'YONT_IO_PROXY_TOKEN')}
{env_secret(prefix, 'operator', 'YONT_IO_PILOT_PASSWORD')}
{env_secret(prefix, 'engineer', 'YONT_IO_ENGINEER_PASSWORD')}
{mount_secret(prefix, 'release-private', 'release.pem')}
{mount_secret(prefix, 'release-public', 'release.pub')}
User=65532
Group=65532
{APP_LIMITS}
Volume={prefix}-waves.volume:/var/lib/yont-io/waves:Z,U
Volume={prefix}-copies.volume:/var/lib/yont-io/copy:Z,U
HealthCmd=/opt/yont-io/.venv/bin/python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready',timeout=3)"
HealthInterval=4s
HealthTimeout=5s
HealthRetries=35""", after=prerequisites, requires=prerequisites, install=True)
        .replace("Restart=on-failure", f"ExecStartPre=/usr/bin/python3 {config}/verify-image.py {output}/installation.json\nRestart=on-failure"))

    create("gateway.container", unit(f"yont.io {prefix} loopback gateway", f"""[Container]
Image={args.gateway_image}
Pull=never
ContainerName={prefix}-gateway
Network={prefix}-portal.network
Network={prefix}-published.network
PublishPort=127.0.0.1:{args.port}:8080
Volume={config}/Caddyfile:/etc/caddy/Caddyfile:ro,Z""", after=(f"{prefix}-portal.service",),
                                    requires=(f"{prefix}-portal.service",), install=True))
    write(output / "installation.json", json.dumps({
        "instance": prefix, "site": args.site, "port": args.port,
        "app_image": args.app_image, "app_image_id": target,
        "historian_image": args.historian_image, "journal_image": args.journal_image,
        "gateway_image": args.gateway_image, "config_dir": str(config),
    }, indent=2))
    return units


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", required=True)
    parser.add_argument("--site", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--app-image", required=True)
    parser.add_argument("--app-image-id", required=True)
    parser.add_argument("--historian-image", default=DEFAULT_HISTORIAN)
    parser.add_argument("--journal-image", default=JOURNAL)
    parser.add_argument("--gateway-image", default=GATEWAY)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--config-dir", type=Path)
    args = parser.parse_args()
    if not PREFIX.fullmatch(args.instance) or not PREFIX.fullmatch(args.site) or not 1024 <= args.port <= 65535:
        parser.error("Invalid instance/site identifier or loopback port.")
    images = (args.app_image, args.historian_image, args.journal_image, args.gateway_image)
    if not all(PACKAGE_NAME.fullmatch(image) for image in images) or not IMAGE_ID.fullmatch(args.app_image_id):
        parser.error("Invalid image reference or SHA-256 image ID.")
    print(render(args))


if __name__ == "__main__":
    main()
