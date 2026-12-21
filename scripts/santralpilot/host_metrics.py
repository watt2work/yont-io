"""Read aggregate machine counters without process names or external services."""
import os
import plistlib
import re
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

MIB = 1024 ** 2


def output(*args):
    return subprocess.check_output(args, timeout=3, stderr=subprocess.DEVNULL)


def mac_resources():
    vm = output("/usr/bin/vm_stat").decode()
    page = int(re.search(r"page size of (\d+) bytes", vm)[1])
    counts = dict(re.findall(r"^([^:]+):\s+(\d+)", vm, re.M))
    resident = sum(int(counts[k]) for k in ("Pages active", "Pages wired down", "Pages occupied by compressor"))
    values = {
        "ram_used": resident * page,
        "ram_total": int(output("/usr/sbin/sysctl", "-n", "hw.memsize")),
    }
    try:
        devices = plistlib.loads(output("/usr/sbin/ioreg", "-r", "-c", "AGXAccelerator", "-d", "1", "-a"))
        stats = devices[0]["PerformanceStatistics"]
        values.update(gpu_used=stats.get("Alloc system memory"), gpu_pct=stats.get("Device Utilization %"))
    except (OSError, subprocess.SubprocessError, ValueError, IndexError, KeyError):
        pass
    try:
        swap = output("/usr/sbin/sysctl", "-n", "vm.swapusage").decode()
        used = re.search(r"used\s*=\s*([\d.]+)([KMGT])", swap)
        if used:
            values["swap_used"] = round(float(used[1]) * 1024 ** ("KMGT".index(used[2]) + 1))
    except (OSError, subprocess.SubprocessError):
        pass
    return values


def linux_resources():
    mem = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+) kB", Path("/proc/meminfo").read_text(), re.M)}
    values = dict(ram_total=mem["MemTotal"], ram_used=mem["MemTotal"] - mem["MemAvailable"],
                  swap_used=mem["SwapTotal"] - mem["SwapFree"])
    try:
        fields = output("nvidia-smi", "--id=0", "--query-gpu=memory.used,memory.total,utilization.gpu",
                        "--format=csv,noheader,nounits").decode().strip().split(",")
        for key, field, scale in zip(("gpu_used", "gpu_total", "gpu_pct"), fields, (MIB, MIB, 1), strict=False):
            if field.strip().isdigit():
                values[key] = int(field) * scale
    except (OSError, subprocess.SubprocessError):
        pass
    return values


def sample(lane):
    values = mac_resources() if lane == "inference-mac" else linux_resources()
    # Measure aggregate utilization over an interval. A missing counter stays absent.
    try:
        if lane == "inference-mac":
            raw = output("/usr/bin/top", "-l", "2", "-s", "1", "-n", "0").decode()
            values["cpu_pct"] = round(100 - float(re.findall(r"([\d.]+)% idle", raw)[-1]), 1)
        else:
            def ticks():
                return list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))

            first = ticks()
            time.sleep(.5)
            delta = [b - a for a, b in zip(first, ticks(), strict=True)]
            values["cpu_pct"] = round(100 * (1 - (delta[3] + delta[4]) / sum(delta)), 1)
    except (OSError, ValueError, IndexError, ZeroDivisionError, subprocess.SubprocessError):
        pass
    return {**values, "load_1m": round(os.getloadavg()[0], 2)}


@contextmanager
def monitor(client, path, lane):
    stopped = threading.Event()

    def publish():
        while not stopped.is_set():
            start = time.monotonic()
            try:
                client.post(path, json=sample(lane), timeout=4).raise_for_status()
            except (OSError, ValueError, KeyError, AttributeError, subprocess.SubprocessError, httpx.HTTPError):
                pass  # A missing sample leaves a gap. Work leases have their own heartbeat.
            stopped.wait(max(0.5, 5 - (time.monotonic() - start)))

    thread = threading.Thread(target=publish, daemon=True, name="host-telemetry")
    thread.start()
    try:
        yield
    finally:
        stopped.set()
        thread.join(timeout=12)
