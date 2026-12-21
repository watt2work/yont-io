# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = ["paho-mqtt==2.1.0"]
# ///
"""Check the real MQTT 5 broker's publish acknowledgements using synthetic probes."""

import os
import ssl
import threading
from pathlib import Path

import paho.mqtt.client as mqtt


def check(source):
    ready, ack = threading.Event(), threading.Event()
    result = []
    pki = Path(os.environ["EDGE_PKI"])
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)

    def on_connect(cl, data, flags, reason, props):
        assert not reason.is_failure, reason
        ready.set()

    def on_publish(cl, data, mid, reason, props):
        result.append(reason.value)
        ack.set()

    client.on_connect, client.on_publish = on_connect, on_publish
    client.tls_set(
        str(pki / "ca.crt"),
        str(pki / f"hes-a.{source}.crt"),
        str(pki / f"hes-a.{source}.key"),
        tls_version=ssl.PROTOCOL_TLS_CLIENT,
    )
    client.connect("localhost", 58883)
    client.loop_start()
    try:
        assert ready.wait(5), "connection timeout"
        other = "opcua-report" if source == "pg-report" else "pg-report"
        for topic, allowed in [
            (f"yont-io/v1/hes-a/in/{source}/telemetry", True),
            (f"yont-io/v1/hes-a/in/{other}/telemetry", False),
            (f"yont-io/v1/hes-a/receipt/{source}", False),
            (f"yont-io/v1/hes-b/in/{source}/telemetry", False),
        ]:
            ack.clear()
            client.publish(topic, b"{}", qos=1)
            assert ack.wait(5), topic
            code = result.pop()
            assert code < 128 if allowed else code == 135, (topic, code)
            print(source, topic, code)
    finally:
        client.disconnect()
        client.loop_stop()


def check_receipt_isolation():
    import queue
    import time
    from uuid import uuid4

    pki = Path(os.environ["EDGE_PKI"])
    nonce = uuid4().hex
    clients = []
    observed = {source: queue.Queue() for source in ("pg-report", "opcua-report")}

    def connect(role, topics=()):
        ready = threading.Event()
        cl = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
        cl.tls_set(
            str(pki / "ca.crt"),
            str(pki / f"hes-a.{role}.crt"),
            str(pki / f"hes-a.{role}.key"),
            tls_version=ssl.PROTOCOL_TLS_CLIENT,
        )

        def connected(client, data, flags, reason, props):
            assert not reason.is_failure
            if topics:
                client.subscribe([(topic, 1) for topic in topics])
            else:
                ready.set()

        def subscribed(client, data, mid, reasons, props):
            ready.set()

        def capture(client, data, message):
            if message.payload == bodies.get(message.topic):
                observed[role].put(message.topic)

        cl.on_connect, cl.on_subscribe, cl.on_message = connected, subscribed, capture
        cl.connect("localhost", 58883)
        clients.append(cl)
        cl.loop_start()
        assert ready.wait(5), role
        return cl

    try:
        topics = {s: f"yont-io/v1/hes-a/receipt/{s}" for s in observed}
        import json

        bodies = {
            topic: json.dumps(
                {
                    "site_id": "hes-a",
                    "source": s,
                    "epoch": nonce,
                    "record_id": "acl-probe",
                    "revision": 1,
                    "digest": "0" * 64,
                    "result": "duplicate",
                }
            ).encode()
            for s, topic in topics.items()
        }
        for source in observed:
            connect(source, list(topics.values()))
        writer = connect("ingest")
        for topic in topics.values():
            writer.publish(topic, bodies[topic], qos=1).wait_for_publish(5)
        for source, messages in observed.items():
            assert messages.get(timeout=5) == topics[source], source
        time.sleep(0.3)
        assert all(q.empty() for q in observed.values()), "cross-source receipt leak"
        print("Both source certificates received only their own receipt topic.")
    finally:
        for cl in clients:
            cl.disconnect()
            cl.loop_stop()


if __name__ == "__main__":
    check("pg-report")
    check("opcua-report")
    check_receipt_isolation()
