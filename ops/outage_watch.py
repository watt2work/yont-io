"""Measure TCP reachability of the dedicated broker during the synthetic outage."""

import json
import os
import socket
import time
from datetime import UTC, datetime
from pathlib import Path

if __name__ == "__main__":
    base = Path(os.getenv("YONT_IO_OUTAGE_DIR", "ops/.local/outage"))
    while True:
        try:
            with socket.create_connection(
                (os.getenv("EDGE_BROKER_HOST", "127.0.0.1"), int(os.getenv("EDGE_BROKER_PORT", "59883"))), timeout=2
            ):
                online = True
        except OSError:
            online = False
        print(json.dumps({"at": datetime.now(UTC).isoformat(), "broker_online": online}), flush=True)
        if online and (base / "broker-restarted.txt").exists():
            break
        time.sleep(5)
