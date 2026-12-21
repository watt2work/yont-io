"""The demo reads data files that sit beside its modules at import time. The image's .dockerignore is an allowlist,
so a file the demo needs but the allowlist does not re-include is missing from the image and the demo never starts."""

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


def test_demo_data_files_reach_the_image():
    allowed = reincluded()
    missing = [
        name for name in sibling_files()
        if not (DEMO / name).is_file() or not any(fnmatch(f"ops/demo/{name}", pattern) for pattern in allowed)
    ]
    assert not missing, f"Not in the demo image (add a ! rule to .dockerignore): {missing}"
