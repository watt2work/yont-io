"""Run over SSH on either workstation. Return aggregate counters only."""
import json
import platform
import plistlib
import re
import subprocess
import time
from pathlib import Path


def output(*args):
    return subprocess.check_output(args, timeout=3)


def cpu_ticks():
    return list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))


if platform.system() == "Darwin":
    stats = output("/usr/bin/vm_stat").decode()
    counts = dict(re.findall(r"^([^:]+):\s+(\d+)", stats, re.M))
    size = int(re.search(r"page size of (\d+) bytes", stats)[1])
    used = sum(int(counts[k]) for k in ("Pages active", "Pages wired down", "Pages occupied by compressor"))
    total = int(output("/usr/sbin/sysctl", "-n", "hw.memsize"))
    raw = output("/usr/bin/top", "-l", "2", "-s", "1", "-n", "0").decode()
    idle = float(re.findall(r"([\d.]+)% idle", raw)[-1])
    values = dict(cpu=round(100-idle, 1), ram=used*size, total=total)
    devices = plistlib.loads(output("/usr/sbin/ioreg", "-r", "-c", "AGXAccelerator", "-d", "1", "-a"))
    if devices:
        gpu = devices[0].get("PerformanceStatistics", {})
        values.update(gpu=gpu.get("Device Utilization %"), graphics=gpu.get("Alloc system memory"))
else:
    start = cpu_ticks()
    time.sleep(.5)
    diff = [b-a for a, b in zip(start, cpu_ticks(), strict=True)]
    mem = {k: int(v)*1024 for k, v in re.findall(r"^(\w+):\s+(\d+) kB", Path("/proc/meminfo").read_text(), re.M)}
    values = dict(cpu=round(100*(1-(diff[3]+diff[4])/sum(diff)), 1), ram=mem["MemTotal"]-mem["MemAvailable"],
                  total=mem["MemTotal"])
    try:
        row = output("nvidia-smi", "--id=0", "--query-gpu=utilization.gpu,memory.used,memory.total",
                     "--format=csv,noheader,nounits").decode()
        percent, allocated, capacity = map(int, row.split(","))
        values.update(gpu=percent, graphics=allocated*2**20, vram=capacity*2**20)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
print(json.dumps(values))
