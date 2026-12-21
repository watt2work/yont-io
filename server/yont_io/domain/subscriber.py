"""Authenticated Events subscriber. Wake on MQTT connect/message or the 60-second reconciliation timer."""

import argparse
import signal
import ssl
import threading
from contextlib import contextmanager, nullcontext
from pathlib import Path
from urllib.parse import quote

import httpx
import psycopg

from ..config import settings
from .store import Jsonb, connect


def reconcile_once(client, database_url, site, equipment, page_size=100):
    base = "/api/v1/events/streams/" + quote(equipment, safe="")

    def fetch(path, **params):
        res = client.get(base + "/" + path, params={"site_id": site, **params})
        res.raise_for_status()
        return res.json()

    def load_snapshot(db):
        snap = fetch("snapshot")
        checkpoint = snap["checkpoint"]
        if (checkpoint["site_id"], checkpoint["equipment_id"]) != (site, equipment):
            raise ValueError("Unexpected snapshot identity")
        state = {
            "events": {a["alarm_id"]: a for a in snap["events"]},
            "cases": {c["case_id"]: c for c in snap["cases"]},
        }
        db.execute(
            """INSERT INTO subscriber_state VALUES (%s,%s,%s,%s,%s,true) ON CONFLICT (site_id,equipment_id)
            DO UPDATE SET generation=excluded.generation,seq=excluded.seq,state=excluded.state,history_gap=true""",
            (site, equipment, checkpoint["generation"], checkpoint["seq"], Jsonb(state)),
        )
        return checkpoint["seq"]

    checkpoint = fetch("checkpoint")
    if (checkpoint["site_id"], checkpoint["equipment_id"]) != (site, equipment):
        raise ValueError("Unexpected checkpoint identity")
    with connect(database_url) as db:
        db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("subscriber:" + site + ":" + equipment,)
        )
        db.execute("""CREATE TABLE IF NOT EXISTS subscriber_state(site_id text,equipment_id text,generation uuid,
            seq bigint,state jsonb NOT NULL, history_gap boolean NOT NULL,PRIMARY KEY(site_id,equipment_id))""")
        db.execute("""CREATE TABLE IF NOT EXISTS subscriber_applied(transition_id uuid PRIMARY KEY,
            site_id text,equipment_id text,generation uuid,seq bigint)""")
        cursor = db.execute(
            "SELECT * FROM subscriber_state WHERE site_id=%s AND equipment_id=%s FOR UPDATE",
            (site, equipment),
        ).fetchone()
        if (cursor and str(cursor["generation"]) != checkpoint["generation"]) or (
            not cursor and checkpoint.get("baseline_snapshot")
        ):
            return load_snapshot(db)
        after = cursor["seq"] if cursor else 0
        state = cursor["state"] if cursor else {"events": {}, "cases": {}}
        through = checkpoint["seq"]
        while after < through:
            try:
                page = fetch(
                    "changes",
                    after=after,
                    through=through,
                    generation=checkpoint["generation"],
                    limit=page_size,
                )
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (409, 410):
                    return load_snapshot(db)
                raise
            if not page["changes"]:
                return load_snapshot(db)
            for change in page["changes"]:
                if (change["site_id"], change["equipment_id"], change["generation"], change["seq"]) != (
                    site,
                    equipment,
                    checkpoint["generation"],
                    after + 1,
                ):
                    raise ValueError("Unexpected transition sequence")
                after = change["seq"]
                projection = change["payload"].get("projection")
                if not projection:
                    return load_snapshot(db)
                applied = db.execute(
                    "INSERT INTO subscriber_applied VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING seq",
                    (change["transition_id"], site, equipment, change["generation"], after),
                ).fetchone()
                if applied:
                    alarm = projection["alarm"]
                    state["events"][alarm["alarm_id"]] = alarm
                    case = projection["case"]
                    if case:
                        state["cases"][case["case_id"]] = case
        db.execute(
            """INSERT INTO subscriber_state VALUES (%s,%s,%s,%s,%s,false) ON CONFLICT (site_id,equipment_id)
            DO UPDATE SET seq=excluded.seq,state=excluded.state""",
            (site, equipment, checkpoint["generation"], after, Jsonb(state)),
        )
        return after


def follow(client, database_url, site, equipment, wake: threading.Event, stop: threading.Event, interval=60):
    while not stop.is_set():
        wake.clear()
        try:
            reconcile_once(client, database_url, site, equipment)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (401, 403):
                raise
            if exc.response.status_code < 500:
                raise
        except (httpx.TransportError, psycopg.OperationalError):
            pass
        wake.wait(interval)


@contextmanager
def mqtt_wake(host, port, pki, site, equipment, client_id, wake):
    import paho.mqtt.client as mqtt
    from paho.mqtt.packettypes import PacketTypes
    from paho.mqtt.properties import Properties

    topic = f"yont-io/v1/{site}/out/alarms/{equipment}"
    peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id, protocol=mqtt.MQTTv5)
    peer.tls_set(
        pki / "ca.crt",
        pki / f"{site}.maintenance.crt",
        pki / f"{site}.maintenance.key",
        tls_version=ssl.PROTOCOL_TLS_CLIENT,
    )

    def connected(client, userdata, flags, reason, properties):
        if not reason.is_failure:
            client.subscribe(topic, qos=1)
            wake.set()

    def message(client, userdata, msg):
        if msg.topic == topic and msg.qos == 1 and not msg.retain:
            wake.set()

    peer.on_connect = connected
    peer.on_message = message
    properties = Properties(PacketTypes.CONNECT)
    properties.SessionExpiryInterval = 300
    peer.connect_async(host, port, keepalive=30, clean_start=False, properties=properties)
    peer.loop_start()
    try:
        yield
    finally:
        peer.disconnect()
        peer.loop_stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--site", required=True)
    parser.add_argument("--equipment", required=True)
    parser.add_argument(
        "--cookie-file", type=Path, required=True, help="Session Cookie header value (owner-readable file)"
    )
    parser.add_argument("--mqtt-host")
    parser.add_argument("--mqtt-port", type=int, default=8883)
    parser.add_argument("--pki", type=Path)
    parser.add_argument("--client-id", help="Stable unique consumer identity for a persistent MQTT 5 session")
    args = parser.parse_args()
    if args.mqtt_host and not (args.pki and args.client_id):
        parser.error("MQTT requires --pki and --client-id")
    wake, stop = threading.Event(), threading.Event()

    def halt(signum, frame):
        stop.set()
        wake.set()

    signal.signal(signal.SIGINT, halt)
    signal.signal(signal.SIGTERM, halt)
    broker = (
        mqtt_wake(args.mqtt_host, args.mqtt_port, args.pki, args.site, args.equipment, args.client_id, wake)
        if args.mqtt_host
        else nullcontext()
    )
    with (
        httpx.Client(base_url=args.origin, headers={"Cookie": args.cookie_file.read_text().strip()}) as http,
        broker,
    ):
        if not settings.subscriber_url:
            raise SystemExit("YONT_IO_SUBSCRIBER_URL is not set.")
        follow(http, settings.subscriber_url, args.site, args.equipment, wake, stop)
