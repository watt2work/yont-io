"""The self-hosted distribution does not contain live demo inputs."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_site_image_excludes_demo_payloads():
    assert not (ROOT / "ops/demo/fleet.json").exists()
    assert not (ROOT / "server/yont_io/demo_seed.py").exists()
    assert not (ROOT / "web/src/santralpilot/reviewSamples.json").exists()
    assert json.loads((ROOT / "web/edition.json").read_text()) == {"demo": False}
    image = (ROOT / "Dockerfile").read_text()
    assert "YONT_IO_SITE_ONLY=1" in image
    assert not any(path in image for path in ("ops/demo", "plants/", "reviewSamples.json", "caseEvidence"))
    compose = (ROOT / "compose.yaml").read_text()
    assert 'YONT_IO_SEED: "0"' in compose and 'YONT_IO_FLEET_DEMO: "0"' in compose
    assert "ops/demo" not in compose and "yont-io-fleet" not in compose


def test_standalone_python_has_no_test_provider():
    code = """
from yont_io.config import settings
assert settings.site_only and settings.synthetic
try:
    settings.validate()
except ValueError as error:
    assert 'synthetic' in str(error)
else:
    raise AssertionError('Synthetic startup was accepted')
"""
    env = dict(os.environ, PYTHONPATH=str(ROOT / "server"), YONT_IO_SITE_ONLY="0", YONT_IO_SEED="1")
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, check=True)
