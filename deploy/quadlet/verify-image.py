"""Fail service startup if the staged app image differs from the pinned Compose content."""

import json
import subprocess
import sys
from pathlib import Path

manifest = json.loads(Path(sys.argv[1]).read_text())
actual = subprocess.check_output(
    ["/usr/bin/podman", "image", "inspect", "--format", "{{.Id}}", manifest["app_image"]], text=True
).strip().removeprefix("sha256:")
if actual != manifest["app_image_id"]:
    raise SystemExit("The staged yont.io application image ID does not match installation.json.")
