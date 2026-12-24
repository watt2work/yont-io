# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = ["paho-mqtt==2.1.0","psycopg[binary]>=3.2,<4","fastapi>=0.121,<1","authlib>=1.6,<2","itsdangerous>=2.2,<3","httpx>=0.28,<1"]
# ///
"""MQTT 5 ingress and transactional outbox dispatch for one isolated installation."""

import json
import logging
import os
import ssl
import sys
import threading
import time
from datetime import UTC, datetime
from itertools import cycle
from pathlib import Path

import paho.mqtt.client as mqtt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from yont_io.config import settings
from yont_io.domain.api import Measurement
from yont_io.domain.batch import ingest_batch
from yont_io.domain.store import connect, ingest
from yont_io.domain.upgrade import switched

SITE = os.getenv("YONT_IO_SITE_ID", "hes-a")
# "sim" is the synthetic plant publisher (plants/publish.py). The broker ACL and the sw_source
# registration still decide which equipment each source may report.
SOURCES = {"pg-report", "opcua-report", "sim"}
DSN = os.environ["YONT_IO_DATABASE_URL"]
PKI = Path(os.environ["EDGE_PKI"])
ROLE = sys.argv[1]
assert ROLE in {"ingest", "events"}
READY = threading.Event()


def on_connect(client, userdata, flags, reason, properties):
    if reason.is_failure:
        logging.error("broker rejected session %s", reason)
        return
    if userdata == "rx":
        client.subscribe(f"yont-io/v1/{SITE}/in/+/telemetry", qos=1)
    else:
        READY.set()


def on_message(client, userdata, message):
    try:
        _, _, site, _, source, _ = message.topic.split("/")
        body = json.loads(message.payload)
        records = body.get("records", [body])
        if (
            not isinstance(records, list)
            or not 1 <= len(records) <= 500
            or message.retain
            or message.qos != 1
        ):
            raise ValueError("invalid source batch or delivery")
        equipment = set()
        for record in records:
            checked = Measurement.model_validate(record)
            if (site, source) != (checked.site_id, checked.source) or site != SITE or source not in SOURCES:
                raise ValueError("topic/payload source mismatch")
            equipment.add(checked.equipment_id)
    except (ValueError, TypeError, AttributeError) as exc:
        logging.error("rejected malformed measurement: %s", type(exc).__name__)
    else:
        try:
            with connect(DSN) as db:
                # Hold the same registration row through commit, serializing writes with scope revocation.
                registration = db.execute(
                    """SELECT active,equipment_ids FROM sw_source WHERE cn=%s AND site_id=%s AND source_id=%s FOR SHARE""",
                    (f"{site}.{source}", site, source),
                ).fetchone()
                if (
                    not registration
                    or not registration["active"]
                    or not equipment.issubset(registration["equipment_ids"] or [])
                ):
                    logging.warning("scope-revoked site=%s source=%s epoch=%s", site, source, checked.epoch)
                    client.ack(message.mid, message.qos)
                    return
                if len(records) == 1:
                    ingest(db, records[0])
                else:
                    ingest_batch(db, records)
        except Exception:
            logging.exception("database transaction failed; broker will redeliver on restart")
            os._exit(1)
        # This optional acceptance observation runs after the database context commits.
        if (log := os.getenv("YONT_IO_MQTT_COMMIT_OBSERVATIONS")) and records[0].get(
            "epoch"
        ) == "outage-live-v1":
            at = datetime.now(UTC).isoformat()
            try:
                with open(log, "a", encoding="utf-8") as output:
                    output.write(
                        json.dumps(
                            {
                                "source": source,
                                "first": records[0]["record_id"],
                                "rows": len(records),
                                "commit_observed": at,
                            }
                        )
                        + "\n"
                    )
            except OSError:
                logging.exception("commit observation unavailable")
    client.ack(message.mid, message.qos)


def receipt_packets(rows):
    # The signed field client accepts 10 KiB MQTT frames. Reserve room for the topic and MQTT headers.
    packet_limit = 8 * 1024
    prefix, suffix = b'{"receipts":[', b"]}"
    packed = []
    size = len(prefix) + len(suffix)
    for row in rows:
        body = json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode()
        if len(body) + len(prefix) + len(suffix) > packet_limit:
            raise ValueError("single application receipt exceeds MQTT source limit")
        if packed and size + 1 + len(body) > packet_limit:
            yield prefix + b",".join(packed) + suffix if len(packed) > 1 else packed[0]
            packed.clear()
            size = len(prefix) + len(suffix)
        size += len(body) + bool(packed)
        packed.append(body)
    if packed:
        yield prefix + b",".join(packed) + suffix if len(packed) > 1 else packed[0]


def dispatch(client):
    # Never mark delivered until the broker has positively acknowledged QoS 1.
    # Replays after process failure reuse durable measurement/transition identities.
    with connect(DSN) as db:
        if ROLE == "ingest":
            rows = db.execute(
                """SELECT ctid::text AS tuple_id,site_id,source,epoch,record_id,revision,digest,status AS result
                FROM receipt_outbox WHERE site_id=%s AND source=%s
                ORDER BY epoch,record_id,revision,digest LIMIT 200 FOR UPDATE SKIP LOCKED""",
                (SITE, next(SOURCE_TURN)),
            ).fetchall()
            if not rows:
                return False
            tids = [r.pop("tuple_id") for r in rows]
            packets = receipt_packets(rows)
            topic = f"yont-io/v1/{SITE}/receipt/{rows[0]['source']}"
        else:
            row = db.execute(
                """SELECT e.* FROM event_outbox o JOIN event_changes e USING(transition_id)
                WHERE o.site_id=%s AND o.equipment_id='generator-1' AND o.status='pending'
                ORDER BY e.seq LIMIT 1 FOR UPDATE OF o SKIP LOCKED""",
                (SITE,),
            ).fetchone()
            if not row:
                return False
            packets = [json.dumps(row, default=str)]
            topic = f"yont-io/v1/{SITE}/out/alarms/{row['equipment_id']}"
        for payload in packets:
            info = client.publish(topic, payload, qos=1, retain=False)
            info.wait_for_publish(10)
            if not info.is_published():
                raise TimeoutError("broker publish timeout")
            with ACK_LOCK:
                reason = PUBACK.pop(info.mid, None)
            if reason is None or reason.is_failure:
                raise RuntimeError("broker refused publish")
        if ROLE == "ingest":
            # The rows are locked since they were read, so their addresses still hold. A record repeated
            # meanwhile waits for this transaction and then queues a new answer.
            db.execute("DELETE FROM receipt_outbox WHERE ctid=ANY(%s::tid[])", (tids,))
        else:
            db.execute(
                "UPDATE event_outbox SET status='sent' WHERE transition_id=%s", (row["transition_id"],)
            )
        return True


SOURCE_TURN = cycle(sorted(SOURCES))
ACK_LOCK = threading.Lock()
PUBACK = {}


def on_publish(client, userdata, mid, reason, properties):
    with ACK_LOCK:
        PUBACK[mid] = reason


def new_client(direction):
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"yont-io-{SITE}-{ROLE}-{direction}",
        protocol=mqtt.MQTTv5,
        manual_ack=True,
        userdata=direction,
    )
    client.on_connect = on_connect
    if direction == "tx":
        client.on_publish = on_publish
        client.on_disconnect = lambda *_: READY.clear()
    else:
        client.on_message = on_message

        def subscribed(client, userdata, mid, reasons, props):
            if all(not r.is_failure for r in reasons) and os.getenv("YONT_IO_RELAY_READY_FILE"):
                Path(os.environ["YONT_IO_RELAY_READY_FILE"]).touch()

        client.on_subscribe = subscribed
    client.tls_set(
        str(PKI / "ca.crt"),
        str(PKI / f"{SITE}.{ROLE}.crt"),
        str(PKI / f"{SITE}.{ROLE}.key"),
        tls_version=ssl.PROTOCOL_TLS_CLIENT,
    )
    props = mqtt.Properties(mqtt.PacketTypes.CONNECT)
    props.SessionExpiryInterval = 86400
    client.connect_async(
        os.getenv("EDGE_BROKER_HOST", "localhost"),
        int(os.getenv("EDGE_BROKER_PORT", 58883)),
        clean_start=False,
        properties=props,
    )
    client.reconnect_delay_set(1, 3)
    client.loop_start()
    return client


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if ROLE == "ingest" and not settings.receipt_outbox:
        sys.exit("The relay delivers the receipts that YONT_IO_RECEIPT_OUTBOX=0 switches off.")
    if ROLE == "ingest":
        with connect(DSN) as db:
            # Between `upgrade copy` and `upgrade finish` the new tables exist but are not the historian yet.
            if not switched(db):
                sys.exit("This historian has not been carried over yet; see docs/historian-upgrade.md.")
    clients = [new_client("tx")]
    if ROLE == "ingest":
        clients.append(new_client("rx"))
    try:
        while True:
            if READY.wait(2) and not dispatch(clients[0]):
                time.sleep(0.08)
    finally:
        for client in clients:
            client.disconnect()
            client.loop_stop()
