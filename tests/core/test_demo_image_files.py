"""Developer fixtures must stay available to tests and outside site images."""

import re
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "ops/demo"
SIBLING = re.compile(r"""with_name\(\s*(["'])([^"']+)\1\s*\)""")


def sibling_files():
    return sorted({match[1] for module in DEMO.glob("*.py") for match in SIBLING.findall(module.read_text(encoding="utf-8"))})


def reincluded():
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    return [line[1:].strip() for line in lines if line.startswith("!")]


def test_demo_finds_its_data_files():
    assert {"fleet.json", "storage_traces.json", "transformer_traces.json", "bess_transformer_traces.json"} <= set(sibling_files())


def test_site_image_excludes_demo_payloads():
    allowed = reincluded()
    assert all((DEMO / name).is_file() for name in sibling_files())
    assert not any(fnmatch(f"ops/demo/{name}", pattern) for name in sibling_files() for pattern in allowed)
    image = (ROOT / "Dockerfile").read_text()
    assert "YONT_IO_SITE_ONLY=1" in image
    assert not any(path in image for path in ("ops/demo", "plants/", "reviewSamples.json", "caseEvidence"))
    compose = (ROOT / "compose.yaml").read_text()
    assert 'YONT_IO_SEED: "0"' in compose and 'YONT_IO_FLEET_DEMO: "0"' in compose
    assert "ops/demo" not in compose and "yont-io-fleet" not in compose
