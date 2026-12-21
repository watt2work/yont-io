#!/usr/bin/env python3
"""Execute one certified job inside gVisor. Invoked on the dedicated Linux worker."""

import json
import os
import re
import selectors
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

MAX_OUTPUT = 1024 * 1024
ROOTFS = Path("/opt/yont-io-worker/rootfs")
ENTRY = Path("/opt/yont-io-worker/entry.py")
RUNSC = "/usr/local/bin/runsc"
STATE = "/run/yont-io-runsc"


def run(job):
    if not ROOTFS.is_dir() or not ENTRY.is_file() or not Path(RUNSC).is_file():
        raise ValueError("Worker image is incomplete.")
    with tempfile.TemporaryDirectory(prefix="yont-io-job-") as temp:
        bundle = Path(temp)
        prog = bundle / "task.py"
        prog.write_text(job["source"])
        prog.chmod(0o444)
        inputs = bundle / "input.json"
        inputs.write_text(json.dumps(job["input"], allow_nan=False))
        if inputs.stat().st_size > 3 * MAX_OUTPUT or prog.stat().st_size > 250000:
            raise ValueError("Input budget exceeded.")
        spec = {
            "ociVersion": "1.0.2",
            "root": {"path": str(ROOTFS), "readonly": True},
            "process": {
                "terminal": False,
                "user": {"uid": 65534, "gid": 65534},
                "args": ["/usr/local/bin/python3", "-I", "-B", "/job/entry.py"],
                "cwd": "/job",
                "env": ["PATH=/usr/local/bin:/usr/bin:/bin", "LANG=C.UTF-8", "HOME=/tmp"],
                "noNewPrivileges": True,
                "capabilities": {
                    k: [] for k in ("bounding", "effective", "inheritable", "permitted", "ambient")
                },
                "rlimits": [
                    {"type": "RLIMIT_NOFILE", "hard": 64, "soft": 64},
                    {"type": "RLIMIT_CPU", "hard": 9, "soft": 8},
                    {"type": "RLIMIT_FSIZE", "hard": MAX_OUTPUT, "soft": MAX_OUTPUT},
                ],
            },
            "hostname": "artifact",
            "mounts": [
                {
                    "destination": "/proc",
                    "type": "proc",
                    "source": "proc",
                    "options": ["nosuid", "noexec", "nodev"],
                },
                {
                    "destination": "/dev",
                    "type": "tmpfs",
                    "source": "tmpfs",
                    "options": ["nosuid", "noexec", "size=1024k"],
                },
                {
                    "destination": "/tmp",
                    "type": "tmpfs",
                    "source": "tmpfs",
                    "options": ["nosuid", "noexec", "nodev", "size=8m", "mode=1777"],
                },
                *[
                    {
                        "destination": f"/job/{name}",
                        "type": "bind",
                        "source": str(path),
                        "options": ["bind", "ro", "nodev", "nosuid", "noexec"],
                    }
                    for name, path in (("entry.py", ENTRY), ("task.py", prog))
                ],
            ],
            "linux": {
                "namespaces": [{"type": k} for k in ("pid", "ipc", "uts", "mount", "network")],
                "resources": {
                    "memory": {"limit": 268435456},
                    "cpu": {"period": 100000, "quota": 100000},
                    "pids": {"limit": 64},
                },
            },
        }
        if runtime_digest := job.get("runtime_digest"):
            if not re.fullmatch(r"[0-9a-f]{64}", runtime_digest):
                raise ValueError("Invalid runtime identifier.")
            deps = Path("/opt/yont-io-worker/runtimes") / runtime_digest / "packages"
            if not deps.is_dir() or deps.is_symlink():
                raise ValueError("Signed runtime must be installed by the offline release operator.")
            spec["mounts"].append(
                {
                    "destination": "/job/deps",
                    "type": "bind",
                    "source": str(deps),
                    "options": ["rbind", "ro", "nodev", "nosuid", "noexec"],
                }
            )
        (bundle / "config.json").write_text(json.dumps(spec))
        ident = "yont-io-" + uuid4().hex
        base = [RUNSC, "--root=" + STATE, "--platform=systrap", "--network=none", "--ignore-cgroups=true"]
        use_scope = os.environ.get("YONT_IO_WORKER_SYSTEMD_SCOPE") == "1"
        systemd_mode = ["--scope"] if use_scope else ["--pipe", "--wait", "--service-type=exec"]
        unit = ident + (".scope" if use_scope else ".service")
        cmd = [
            "systemd-run",
            "--quiet",
            *systemd_mode,
            "--collect",
            "--unit=" + unit,
            "--property=MemoryMax=256M",
            "--property=MemorySwapMax=0",
            "--property=CPUQuota=100%",
            "--property=TasksMax=128",
            "--property=RuntimeMaxSec=10s",
            *base,
            "run",
            "--bundle",
            str(bundle),
            ident,
        ]
        with inputs.open("rb") as stdin:
            child = subprocess.Popen(cmd, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            start = time.monotonic()
            output = bytearray()
            errors = bytearray()
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(child.stdout, selectors.EVENT_READ, output)
                    selector.register(child.stderr, selectors.EVENT_READ, errors)
                    while selector.get_map():
                        if time.monotonic() - start > 11:
                            raise ValueError("Time budget exceeded.")
                        for key, _ in selector.select(0.1):
                            part = os.read(key.fileobj.fileno(), 32768)
                            if not part:
                                selector.unregister(key.fileobj)
                            else:
                                key.data.extend(part)
                                if len(output) + len(errors) > MAX_OUTPUT:
                                    raise ValueError("Output budget exceeded.")
                if child.wait(timeout=1):
                    # Detailed runtime diagnostics stay on the operator-controlled worker.
                    print(bytes(errors[:4096]).decode(errors="replace"), file=sys.stderr)
                    raise ValueError("The sandboxed function failed.")
                data = json.loads(output)
                if not isinstance(data, dict):
                    raise ValueError("Expected a JSON object.")
                return data
            finally:
                if child.poll() is None:
                    subprocess.run(["systemctl", "kill", "--signal=KILL", unit], capture_output=True)
                    child.kill()
                    child.wait()
                subprocess.run([*base, "delete", "--force", ident], capture_output=True, timeout=5)


if __name__ == "__main__":
    try:
        print(json.dumps(run(json.load(sys.stdin)), allow_nan=False))
    except Exception as err:
        print(str(err), file=sys.stderr)
        sys.exit(1)
