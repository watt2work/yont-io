"""Installed read-only inside the isolated CPython filesystem."""

import importlib.util
import json
import sys
from pathlib import Path

if Path("/job/deps").is_dir():
    sys.path.append("/job/deps")

module = importlib.util.spec_from_file_location("yont_io_extension", "/job/task.py")
extension = importlib.util.module_from_spec(module)
module.loader.exec_module(extension)
value = extension.run(json.load(sys.stdin))
if not isinstance(value, dict):
    raise ValueError("The result must be a JSON object.")
print(json.dumps(value, allow_nan=False, separators=(",", ":")))
