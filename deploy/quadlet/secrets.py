#!/usr/bin/env python3
"""Register independent Podman secrets for one already-rendered pilot."""

import argparse
import json
import os
import subprocess
from pathlib import Path


def call(command):
    subprocess.run(command, stdout=subprocess.DEVNULL, check=True)


def register(instance, name, data):
    ident = instance + "-" + name
    exists = subprocess.run(["podman", "secret", "inspect", ident], capture_output=True, check=False)
    if exists.returncode == 0:
        return
    subprocess.run(["podman", "secret", "create", ident, "-"], input=data, stdout=subprocess.DEVNULL, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=Path)
    args = parser.parse_args()
    installation = args.installation.resolve()
    manifest = json.loads(installation.read_text())
    instance = manifest["instance"]
    os.umask(0o077)
    output = installation.parent / "private"
    output.mkdir(exist_ok=True, mode=0o700)
    if output.stat().st_mode & 0o077:
        raise SystemExit("The pilot private directory must be mode 0700.")
    saved = output / "credentials.json"
    if not saved.exists():
        temporary = saved.with_name("credentials.incoming")
        values = {key: os.urandom(32).hex() for key in (
            "historian-password", "journal-password", "session", "proxy", "operator", "engineer"
        )}
        with temporary.open("x") as file:
            json.dump(values, file)
        temporary.replace(saved)
    values = json.loads(saved.read_text())
    values["historian-dsn"] = f"postgresql://yont_io:{values['historian-password']}@historian/yont_io"
    values["journal-dsn"] = f"postgresql://recorder:{values['journal-password']}@journal/journal"
    for name, value in values.items():
        register(instance, name, value.encode())

    private = output / "release.pem"
    public = output / "release.pub"
    if not private.exists():
        call(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(private)])
    if not public.exists():
        call(["openssl", "pkey", "-in", str(private), "-pubout", "-out", str(public)])
    register(instance, "release-private", private.read_bytes())
    register(instance, "release-public", public.read_bytes())


if __name__ == "__main__":
    main()
