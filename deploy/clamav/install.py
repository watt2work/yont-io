"""Install the checksum-pinned upstream ClamAV engine in yont.io's Linux images."""

import argparse
import grp
import hashlib
import os
import pwd
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

VERSION = "1.4.7"
PACKAGES = {
    "arm64": ("aarch64", "5b2cc6dc1b33847736fa86bb1293afc462241cdecbb6a9f64b434dd90b1ac214"),
    "amd64": ("x86_64", "3bbb8ac72e9f9238d51ec6d52d8c34ab78967061ce6d15908fcbe4c4fb2bea3a"),
}


def verify(package: Path, expected: str) -> None:
    with package.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise SystemExit("ClamAV package SHA-256 mismatch")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--download", action="store_true", help="Fetch the release package before installing")
    args = parser.parse_args()
    # The enrolled facility image has a restricted PATH. dpkg also requires the system admin directories.
    os.environ["PATH"] += ":/usr/sbin:/sbin"
    arch = subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip()
    if arch not in PACKAGES:
        raise SystemExit(f"No pinned ClamAV package for {arch}")
    upstream_arch, digest = PACKAGES[arch]
    if args.download:
        name = f"clamav-{VERSION}.linux.{upstream_arch}.deb"
        url = f"https://github.com/Cisco-Talos/clamav/releases/download/clamav-{VERSION}/{name}"
        with tempfile.TemporaryDirectory(dir=args.package.parent) as tmp:
            pending = Path(tmp) / name
            with urllib.request.urlopen(url, timeout=90) as release, pending.open("wb") as output:
                shutil.copyfileobj(release, output)
            verify(pending, digest)
            pending.replace(args.package)
    else:
        verify(args.package, digest)
    # The upstream package bundles a development-only static archive alongside the runtime libraries.
    subprocess.run(["dpkg", "--path-exclude=/usr/local/lib/libclamav_rust.a", "--install", args.package], check=True)
    subprocess.run(["ldconfig"], check=True)
    # Keep the owner of the persistent FreshClam volume across upgrades from Debian's packages.
    try:
        grp.getgrnam("clamav")
    except KeyError:
        subprocess.run(["groupadd", "--system", "--gid", "102", "clamav"], check=True)
    try:
        owner = pwd.getpwnam("clamav")
    except KeyError:
        subprocess.run(["useradd", "--system", "--uid", "100", "--gid", "clamav", "--no-create-home",
                        "--home-dir", "/var/lib/clamav", "--shell", "/usr/sbin/nologin", "clamav"], check=True)
        owner = pwd.getpwnam("clamav")
    if (owner.pw_uid, owner.pw_gid, grp.getgrnam("clamav").gr_gid) != (100, 102, 102):
        raise SystemExit("The signature volume requires clamav UID 100 and GID 102")
    subprocess.run(["install", "-d", "-m", "0755", "-o", "clamav", "-g", "clamav", "/var/lib/clamav"], check=True)
    shutil.copyfile(Path(__file__).with_name("freshclam.conf"), "/usr/local/etc/freshclam.conf")
    # clamscan uses the upstream compiled-in directory, independently of freshclam.conf.
    default_database = Path("/usr/local/share/clamav")
    if default_database.resolve() != Path("/var/lib/clamav"):
        default_database.symlink_to("/var/lib/clamav", target_is_directory=True)
    for command in ("clamscan", "freshclam"):
        version = subprocess.check_output([command, "--version"], text=True).strip().split("/")[0]
        if version != f"ClamAV {VERSION}":
            raise SystemExit(f"Unexpected {command} version: {version}")


if __name__ == "__main__":
    main()
