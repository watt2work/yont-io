# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = ["paho-mqtt==2.1.0"]
# ///
"""Publish simulated plant telemetry to yont.io's MQTT ingest and count application receipts.

Write the installation package once (before the API starts, set YONT_IO_PACKAGE_FILE to it):

    uv run --script plants/publish.py package --out ops/.local/plants/hes-a.package.json

Run live, ten simulated seconds per message, in real time (`--speed 60` runs a minute per
second; `--speed 0` backfills as fast as the broker accepts):

    . ops/bin/edge-env
    uv run --script plants/publish.py run --step-seconds 10 --speed 1

The publisher connects as `{site}.{source}` with its own certificate from EDGE_PKI, exactly
like the existing reporting connectors. It never sees the scenario answer key: `--labels`
writes it to a separate, owner-only file for evaluators.
"""

import argparse
import json
import os
import ssl
import sys
import threading
import time
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from plants.cli import write_json  # noqa: E402
from plants.core import run  # noqa: E402
from plants.core.samples import utc  # noqa: E402
from plants.sites import SITES, demo_scenarios, make_plant  # noqa: E402

BATCH = 480  # the relay accepts 1..500 records per message
BATCH_BYTES = 100_000  # the broker's max_packet_size is 131072 (ops/broker/mosquitto.conf)


class Receipts:
    """Counts application receipts (accepted, duplicate, conflict) from the ingest relay."""

    def __init__(self):
        self.results = Counter()
        self.lock = threading.Lock()

    def on_message(self, client, userdata, message):
        try:
            receipts = json.loads(message.payload).get("receipts", [])
        except ValueError:
            return
        with self.lock:
            self.results.update(r.get("result", "unknown") for r in receipts)

    def total(self):
        with self.lock:
            return sum(self.results.values())


def connect(site, source, pki: Path, host, port, receipts: Receipts):
    import paho.mqtt.client as mqtt

    ready = threading.Event()
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id=f"yont-io-{site}-{source}", protocol=mqtt.MQTTv5
    )

    def on_connect(client, userdata, flags, reason, properties):
        if reason.is_failure:
            print(f"broker rejected the session: {reason}", file=sys.stderr)
            return
        client.subscribe(f"yont-io/v1/{site}/receipt/{source}", qos=1)
        ready.set()

    client.on_connect = on_connect
    client.on_message = receipts.on_message
    client.tls_set(
        str(pki / "ca.crt"),
        str(pki / f"{site}.{source}.crt"),
        str(pki / f"{site}.{source}.key"),
        tls_version=ssl.PROTOCOL_TLS_CLIENT,
    )
    client.connect(host, port)
    client.loop_start()
    if not ready.wait(15):
        raise SystemExit("MQTT session was not accepted within 15 s")
    return client


def publish(client, topic, records):
    info = client.publish(topic, json.dumps({"records": records}, ensure_ascii=False), qos=1, retain=False)
    info.wait_for_publish(30)
    if not info.is_published():
        raise SystemExit("broker did not acknowledge a batch within 30 s")


def cmd_package(args):
    plant = make_plant(args.site, datetime.now(UTC), 0)
    write_json(args.out, plant.package(args.source))
    print(f"package written: {args.out}", file=sys.stderr)


def cmd_run(args):
    pki = Path(args.pki or os.environ.get("EDGE_PKI", ""))
    if not (pki / "ca.crt").exists():
        raise SystemExit("EDGE_PKI is not set or has no ca.crt; source ops/bin/edge-env first")
    step = timedelta(seconds=args.step_seconds)
    now = datetime.now(UTC)
    start = utc(args.start) if args.start else now - timedelta(seconds=now.timestamp() % args.step_seconds)
    end = start + timedelta(days=args.days) if args.days else datetime.max.replace(tzinfo=UTC)
    plant = make_plant(args.site, start, args.seed)
    scenarios = demo_scenarios(start, end, args.site) if args.demo_scenarios else []
    epoch = f"sim-{args.site}-seed{args.seed}-{int(start.timestamp())}"
    if args.labels:
        key = {"audience": "evaluator-only", "site_id": args.site, "epoch": epoch, "seed": args.seed}
        write_json(args.labels, key | {"scenarios": [s.label() for s in scenarios]}, private=True)

    receipts = Receipts()
    client = connect(args.site, args.source, pki, args.broker_host, args.broker_port, receipts)
    topic = f"yont-io/v1/{args.site}/in/{args.source}/telemetry"
    wall0, sent, batch, size, current = time.monotonic(), 0, [], 0, None
    print(f"publishing {args.site}/{args.source} epoch={epoch} from {start.isoformat()}", file=sys.stderr)
    try:
        for sample in run(plant, start, end, step, scenarios):
            record = sample.to_yont_io(args.source, epoch)
            record_size = len(json.dumps(record, ensure_ascii=False).encode()) + 1
            if sample.source_time != current:
                current = sample.source_time
                due = wall0 + (current - start).total_seconds() / args.speed if args.speed else 0
                if batch and due > time.monotonic():
                    publish(client, topic, batch)
                    sent, batch, size = sent + len(batch), [], 0
                if due > time.monotonic():
                    time.sleep(due - time.monotonic())
            if batch and (len(batch) >= BATCH or size + record_size > BATCH_BYTES):
                publish(client, topic, batch)
                sent, batch, size = sent + len(batch), [], 0
            batch.append(record)
            size += record_size
        if batch:
            publish(client, topic, batch)
            sent += len(batch)
    except KeyboardInterrupt:
        pass
    deadline = time.monotonic() + args.receipt_wait
    while receipts.total() < sent and time.monotonic() < deadline:
        time.sleep(0.5)
    client.loop_stop()
    client.disconnect()
    print(f"sent {sent} records; receipts {dict(receipts.results)}", file=sys.stderr)
    return 0 if receipts.total() >= sent and not receipts.results.get("conflict") else 1


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("package", "run"):
        p = sub.add_parser(name)
        p.add_argument("--site", choices=SITES, default=os.getenv("YONT_IO_SITE_ID", "hes-a"))
        p.add_argument("--source", default="sim")
    sub.choices["package"].add_argument("--out", type=Path, required=True)
    r = sub.choices["run"]
    r.add_argument("--start", help="ISO time with offset; default: now, aligned to the step")
    r.add_argument(
        "--days", type=float, help="stop after this many simulated days; default: run until Ctrl-C"
    )
    r.add_argument("--step-seconds", type=float, default=10.0)
    r.add_argument(
        "--speed", type=float, default=1.0, help="simulated seconds per wall second; 0 = no pacing"
    )
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--demo-scenarios", action="store_true")
    r.add_argument("--labels", type=Path, help="evaluator-only answer key, outside any agent-readable path")
    r.add_argument("--pki", help="certificate directory; default: EDGE_PKI")
    r.add_argument("--broker-host", default=os.getenv("EDGE_BROKER_HOST", "localhost"))
    r.add_argument("--broker-port", type=int, default=int(os.getenv("EDGE_BROKER_PORT", "58883")))
    r.add_argument("--receipt-wait", type=float, default=30.0, help="seconds to wait for receipts at the end")
    args = parser.parse_args(argv)
    return cmd_package(args) if args.command == "package" else cmd_run(args)


if __name__ == "__main__":
    raise SystemExit(main())
