# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = ["paho-mqtt==2.1.0"]
# ///
"""Send a pair of synthetic temperature samples and witness the same alarm opening and closing."""

import json
import os
import queue
import ssl
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import paho.mqtt.client as mqtt

pki = Path(os.environ["EDGE_PKI"])
epoch = "alarm-probe-" + str(uuid4())
received = queue.Queue()


def connect(role, topic):
    ready = threading.Event()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
    client.tls_set(
        pki / "ca.crt",
        pki / f"hes-a.{role}.crt",
        pki / f"hes-a.{role}.key",
        tls_version=ssl.PROTOCOL_TLS_CLIENT,
    )

    def on_connect(cl, data, flags, reason, props):
        assert not reason.is_failure
        cl.subscribe(topic, 1)

    def on_subscribe(cl, data, mid, reasons, props):
        assert all(not r.is_failure for r in reasons)
        ready.set()

    client.on_connect, client.on_subscribe = on_connect, on_subscribe

    def on_message(client, data, msg):
        packet = json.loads(msg.payload)
        for item in packet.get("receipts", [packet]):
            received.put(item)

    client.on_message = on_message
    client.connect("localhost", 58883)
    client.loop_start()
    assert ready.wait(5)
    return client


def wait(predicate):
    import time

    until = time.monotonic() + 15
    while True:
        remaining = until - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("expected MQTT evidence")
        item = received.get(timeout=remaining)
        if predicate(item):
            return item


if __name__ == "__main__":
    source = connect("pg-report", "yont-io/v1/hes-a/receipt/pg-report")
    reader = connect("maintenance", "yont-io/v1/hes-a/out/alarms/generator-1")
    try:
        start = datetime.now(UTC)
        changes = []
        for index, (value, kind) in enumerate([(68.0, None), (88.0, "opened"), (68.0, "returned_to_normal")]):
            body = {
                "site_id": "hes-a",
                "equipment_id": "generator-1",
                "source": "pg-report",
                "epoch": epoch,
                "record_id": str(index),
                "revision": 1,
                "signal": "bearing_temperature",
                "source_time": (start + timedelta(seconds=index)).isoformat(),
                "value": value,
                "unit": "°C",
                "quality": "good",
            }
            source.publish("yont-io/v1/hes-a/in/pg-report/telemetry", json.dumps(body), qos=1).wait_for_publish(
                5
            )
            if kind is None:
                wait(
                    lambda m: (
                        m.get("epoch") == epoch
                        and m.get("record_id") == "0"
                        and m.get("result") == "accepted"
                    )
                )
                continue
            event = wait(
                lambda m, expected=kind: (
                    m.get("kind") == expected and m.get("payload", {}).get("epoch") == epoch
                )
            )
            changes.append(event)
        assert changes[0]["alarm_id"] == changes[1]["alarm_id"]
        assert changes[1]["seq"] > changes[0]["seq"]
        print(
            json.dumps(
                {
                    "alarm_id": changes[0]["alarm_id"],
                    "transitions": [c["kind"] for c in changes],
                    "sequence": [c["seq"] for c in changes],
                }
            )
        )
    finally:
        for client in [source, reader]:
            client.disconnect()
            client.loop_stop()
