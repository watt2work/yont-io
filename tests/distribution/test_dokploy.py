"""The hosted manifest is derived from the local stack without carrying local secrets."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

RENDER = Path(__file__).resolve().parents[2] / "scripts" / "render-dokploy"


def render(host):
    return subprocess.run(
        [sys.executable, str(RENDER), "ghcr.io/example/twins", "--hostname", host],
        capture_output=True,
        text=True,
        env={**os.environ, "SESSION_KEY": "local-session-sentinel"},
    )


def test_hosted_fleet_has_no_host_bind_or_embedded_passwords():
    result = render("twins.example")
    assert result.returncode == 0, result.stderr
    manifest = result.stdout
    assert "local-session-sentinel" not in manifest
    assert "ports:" not in manifest
    assert "    build:" not in manifest and manifest.count("    x-build:") == 2
    assert manifest.count("image: ghcr.io/example/twins-portal:main") == 2
    assert "image: ghcr.io/example/twins-historian:main" in manifest
    assert manifest.count("https://twins.example") == 2
    assert "grafana" not in manifest and "prometheus" not in manifest
    assert 'YONT_IO_SESSION_SECRET: "${SESSION_KEY:?}"' in manifest
    assert "@yont-io-historian/yont_io" in manifest and "@yont-io-journal/journal" in manifest


@pytest.mark.parametrize("host", ["http://twins.example", "user@host.example", "a.b\nnetwork: all"])
def test_hosted_fleet_rejects_non_hostnames(host):
    result = render(host)
    assert result.returncode != 0 and not result.stdout
