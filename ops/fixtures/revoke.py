"""Verify revocation and restoration for a source that keeps its MQTT connection open."""

import json
import os
import ssl
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
import paho.mqtt.client as mqtt
import psycopg

site = os.environ["YONT_IO_SITE_ID"]
source = "pg-report"
cn = f"{site}.{source}"
epoch = "revocation-" + uuid4().hex
dsn = os.environ["YONT_IO_DATABASE_URL"]
p = Path(os.environ["EDGE_PKI"])
log = Path(os.environ["YONT_IO_TEST_RELAY_LOG"])
assert os.environ["YONT_IO_INSTANCE_ID"].startswith("outage-"), "scratch installation required"


def wait(condition):
    for _ in range(100):
        if condition():
            return
        time.sleep(0.1)
    raise RuntimeError("current-scope verification timed out")


def count(db):
    return db.execute("SELECT count(*) FROM source_records WHERE epoch=%s", (epoch,)).fetchone()[0]


def row(n, equipment="generator-1"):
    return {
        "site_id": site,
        "equipment_id": equipment,
        "source": source,
        "epoch": epoch,
        "record_id": str(n),
        "revision": 1,
        "signal": "scope_probe",
        "source_time": datetime.now(UTC).isoformat(),
        "value": 1.0,
        "quality": "good",
        "unit": "MW",
    }


def send(client, body):
    msg = client.publish(f"yont-io/v1/{site}/in/{source}/telemetry", json.dumps(body), qos=1)
    msg.wait_for_publish(5)
    assert msg.is_published()


def https(name, path, body):
    ctx = ssl.create_default_context(cafile=p / "ca.crt")
    ctx.load_cert_chain(p / f"{name}.crt", p / f"{name}.key")
    with httpx.Client(verify=ctx, trust_env=False) as client:
        return client.post("https://localhost:" + os.environ["EDGE_HTTPS_PORT"] + path, json=body)


def main():
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id="revocation-drill-" + uuid4().hex, protocol=mqtt.MQTTv5
    )
    ctx = ssl.create_default_context(cafile=p / "ca.crt")
    ctx.load_cert_chain(p / f"{cn}.crt", p / f"{cn}.key")
    client.tls_set_context(ctx)
    connacks = []
    client.on_connect = lambda cl, ud, fl, reason, props: connacks.append(reason.value)
    props = mqtt.Properties(mqtt.PacketTypes.CONNECT)
    props.SessionExpiryInterval = 300
    client.connect("localhost", int(os.environ["EDGE_BROKER_PORT"]), clean_start=False, properties=props)
    client.loop_start()
    try:
        with psycopg.connect(dsn, autocommit=True) as db:
            active, allowed = db.execute(
                "SELECT active,equipment_ids FROM sw_source WHERE cn=%s", (cn,)
            ).fetchone()
            assert active and allowed == ["generator-1"]
            rejected = f"scope-revoked site={site} source={source} epoch={epoch}"

            def denied(n):
                wait(lambda: log.read_text().count(rejected) >= n)
                assert count(db) == 1

            send(client, row(1))
            wait(lambda: count(db) == 1)
            db.execute("UPDATE sw_source SET active=false WHERE cn=%s", (cn,))
            try:
                send(client, row(2))
                denied(1)
                db.execute("UPDATE sw_source SET active=true WHERE cn=%s", (cn,))
                send(client, {"records": [row(4), row(5, "generator-other")]})
                denied(2)
                for i, empty in enumerate(([], None), 3):
                    db.execute("UPDATE sw_source SET equipment_ids=%s WHERE cn=%s", (empty, cn))
                    send(client, row(i + 3))
                    denied(i)
                    assert https(cn, "/api/v1/ingest/measurements", row(10 + i)).status_code == 403
            finally:
                db.execute("UPDATE sw_source SET active=true,equipment_ids=%s WHERE cn=%s", (allowed, cn))
            send(client, row(3))
            wait(lambda: count(db) == 2)
            assert https(cn, "/api/v1/ingest/measurements", row(20)).status_code == 200
            if site != "hes-a":
                assert https("hes-a.pg-report", "/api/v1/ingest/measurements", row(21)).status_code == 403
                assert (
                    https(f"{site}.artifact-worker", "/api/v1/ingest/measurements", row(22)).status_code
                    == 403
                )
                assert https(cn, "/api/v1/worker/jobs/lease", {}).status_code == 403
            ids = [
                r[0]
                for r in db.execute(
                    "SELECT record_id FROM source_records WHERE epoch=%s ORDER BY record_id", (epoch,)
                )
            ]
            assert ids == ["1", "20", "3"] and connacks == [0]
            print(
                json.dumps(
                    {
                        "site": site,
                        "positive_before": True,
                        "mqtt_mixed_scope_batch_atomically_denied": True,
                        "mqtt_and_https_null_and_empty_grants_denied": True,
                        "configured_site_https_committed": True,
                        "foreign_site_and_worker_scope_denied": site != "hes-a",
                        "revoked_broker_puback": True,
                        "revoked_centrally_committed": False,
                        "positive_after_restoration": True,
                        "client_connections": len(connacks),
                        "stored_record_ids": ids,
                    }
                )
            )
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
