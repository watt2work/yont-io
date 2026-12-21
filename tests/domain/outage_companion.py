"""Measure operator alarm continuity during the clean backfill with real, simultaneous local AI jobs."""

import argparse
import json
import os
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import paho.mqtt.client as mqtt
import psycopg
from psycopg.rows import dict_row


def run(args):
    site = "hes-a"
    eq = "generator-1"
    source = "pg-report"
    epoch = "alarm-companion-" + uuid4().hex
    pki = Path(os.environ["EDGE_PKI"])
    tls = ssl.create_default_context(cafile=str(pki / "ca.crt"))
    tls.load_cert_chain(pki / f"{site}.{source}.crt", pki / f"{site}.{source}.key")
    api = os.environ["YONT_IO_PUBLIC_ORIGIN"] + "/api/v1"

    ai_passwords = json.loads(args.ai_credentials.read_text()) if args.ai_credentials else {}

    def credentials(who, ai_portal=False):
        if ai_portal and ai_passwords:
            return {"username": who, "password": ai_passwords[who]}
        return {
            "username": who,
            "password": os.environ[
                "YONT_IO_ENGINEER_PASSWORD" if who == "engineer" else "YONT_IO_PILOT_PASSWORD"
            ],
        }

    params = {"site_id": site, "equipment_id": eq}

    def timed():
        return datetime.now(UTC).isoformat()

    def ai():
        observation = "HES-" + epoch[-8:]
        started = timed()
        with httpx.Client(base_url=args.ai + "/api/v1", trust_env=False, timeout=180) as client:
            client.post("session/login", json=credentials("engineer", ai_portal=True)).raise_for_status()
            ids = []
            for title, body, roles in [
                (
                    f"Yatak {observation}",
                    f"Sentetik {observation} için bildirilen güç 48 MW. Bakım ekibi ölçümü doğrular.",
                    [],
                ),
                ("Mühendis eki", "ACCEPT-QA-PRIVATE yalnız mühendis kaydıdır.", ["fde"]),
            ]:
                doc = (
                    client.post(
                        "ai/documents", json={**params, "title": title, "body": body, "allowed_roles": roles}
                    )
                    .raise_for_status()
                    .json()
                )
                ids.append(doc["id"])
            client.post("session/login", json=credentials("operator", ai_portal=True)).raise_for_status()
            q = {
                **params,
                "query": f"{observation} için bildirilen güç kaç MW? Tek cümlede kaynak belgesini belirt.",
                "limit": 3,
            }
            answer = (
                client.post("ai/ask", json={**q, "task": "generate", "language": "tr"})
                .raise_for_status()
                .json()
            )
            cited = {s["id"] for s in answer["sources"]}
            assert ids[0] in cited and ids[1] not in cited and "ACCEPT-QA-PRIVATE" not in answer["draft"]
            return {
                "started_utc": started,
                "finished_utc": timed(),
                "indexed_documents": 2,
                "authorized_citations": len(cited),
                "restricted_document_excluded": True,
                "model": answer["model_revision"],
                "sample_answer": answer["draft"],
            }

    with (
        httpx.Client(base_url=api, trust_env=False, timeout=20) as operator,
        httpx.Client(base_url=api, trust_env=False, timeout=20) as admin,
    ):
        operator.post("session/login", json=credentials("operator")).raise_for_status()
        admin.post("session/login", json=credentials("engineer")).raise_for_status()
        path = "admin/portal/mail"
        rev = admin.get(path).raise_for_status().json()["revision"]
        admin.put(
            path,
            json={
                "recipient": "watch@yont-io.test",
                "enabled": True,
                "subject_template": "{equipment} / {transition}",
                "revision": rev,
            },
        ).raise_for_status()
        if args.wait_for:
            while not args.wait_for.exists():
                time.sleep(0.2)
        start = timed()
        report = {"run_started_utc": start, "source_epoch": epoch}
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(ai)
            publisher = mqtt.Client(
                mqtt.CallbackAPIVersion.VERSION2, client_id="companion-" + epoch[-8:], protocol=mqtt.MQTTv5
            )
            publisher.tls_set_context(tls)
            publisher.connect(os.getenv("EDGE_BROKER_HOST", "localhost"), int(os.environ.get("EDGE_BROKER_PORT", "58883")))
            publisher.loop_start()
            try:
                now = datetime.now(UTC).replace(microsecond=0)
                day = now.date() + timedelta(days=args.day_offset)
                anchor = (
                    now - timedelta(minutes=3)
                    if args.live_clock
                    else datetime.combine(day, datetime.min.time(), UTC).replace(hour=10)
                )

                def sample_time(minute):
                    if args.live_clock and minute == 5:
                        return datetime.now(UTC)
                    return anchor + timedelta(minutes=minute)

                def sample(minute, value):
                    return {
                        **params,
                        "source": source,
                        "epoch": epoch,
                        "record_id": f"T-{minute}",
                        "revision": 1,
                        "signal": "bearing_temperature",
                        "source_time": sample_time(minute).isoformat(),
                        "unit": "°C",
                        "quality": "good",
                        "value": value,
                    }

                def publish(msg):
                    token = publisher.publish(
                        f"yont-io/v1/{site}/in/{source}/telemetry", json.dumps(msg), qos=1
                    )
                    token.wait_for_publish(8)
                    assert token.is_published()

                def find_alarm(until=lambda x: True):
                    deadline = time.monotonic() + 25
                    while time.monotonic() < deadline:
                        events = operator.get("events", params=params).raise_for_status().json()["events"]
                        candidates = [e for e in events if e["evidence"].get("epoch") == epoch]
                        if len(candidates) == 1 and until(candidates[0]):
                            return candidates[0]
                        time.sleep(0.12)
                    raise RuntimeError("Expected committed alarm state was not visible")

                # A normal observation closes any prior episode in the optional reusable local demo.
                publish(sample(0, 70))
                t = time.monotonic()
                publish(sample(3, 86))
                alarm = find_alarm()
                report["new_live_alarm_to_authenticated_operator_seconds"] = round(time.monotonic() - t, 3)
                aid = alarm["alarm_id"]

                def action(what, details):
                    payload = {"site_id": site, "action_id": str(uuid4()), "action": what, "details": details}
                    response = (
                        operator.post("events/" + aid + "/actions", json=payload).raise_for_status().json()
                    )
                    assert response["status"] == "confirmed"

                action("acknowledge", {})
                action("open_case", {"owner": "operator"})
                before = find_alarm(lambda r: r["acknowledged"] and bool(r["case_id"]))
                with httpx.Client(
                    base_url="https://localhost:" + os.environ["EDGE_HTTPS_PORT"],
                    verify=tls,
                    trust_env=False,
                    timeout=30,
                ) as ingress:
                    for expected in ("accepted", "duplicate"):
                        receipt = (
                            ingress.post("/api/v1/ingest/measurements", json={"records": [sample(1, 83)]})
                            .raise_for_status()
                            .json()["receipts"][0]
                        )
                        assert receipt["result"] == expected
                corrected = find_alarm(lambda r: datetime.fromisoformat(r["opened_at"]) == sample_time(1))
                assert (
                    corrected["alarm_id"] == aid
                    and corrected["acknowledged"]
                    and corrected["case_id"] == before["case_id"]
                )
                publish(sample(5, 70))
                restored = find_alarm(lambda r: r["state"] == "normal")
                assert restored["case_id"] == before["case_id"]
                with psycopg.connect(os.environ["YONT_IO_DATABASE_URL"], row_factory=dict_row) as db:
                    events = db.execute(
                        "SELECT kind,seq FROM event_changes WHERE alarm_id=%s ORDER BY seq", (aid,)
                    ).fetchall()
                    out = db.execute(
                        "SELECT e.kind,count(*) AS n FROM event_changes e JOIN sw_mail_delivery d USING(transition_id) WHERE e.alarm_id=%s GROUP BY e.kind",
                        (aid,),
                    ).fetchall()
                assert [r["kind"] for r in events].count("corrected") == 1
                assert {r["kind"]: r["n"] for r in out} == {"opened": 1, "returned_to_normal": 1}
                report.update(
                    {
                        "alarm_id": aid,
                        "first_start": before["opened_at"],
                        "corrected_start": corrected["opened_at"],
                        "terminal_state": restored["state"],
                        "ack_preserved": True,
                        "case_preserved": True,
                        "source_duplicate": "duplicate",
                        "transitions": events,
                        "initial_mail_count": 1,
                        "return_mail_count": 1,
                        "alarm_test_finished_utc": timed(),
                    }
                )
            finally:
                publisher.disconnect()
                publisher.loop_stop()
            try:
                report["local_ai"] = future.result()
            except httpx.HTTPStatusError as exc:
                report["local_ai_error"] = {
                    "http_status": exc.response.status_code,
                    "method": exc.request.method,
                    "path": exc.request.url.path,
                }
    # Bind all reported intervals to the physical recovery process's own timestamps.
    if args.drain:
        while not args.drain.exists():
            time.sleep(0.2)
        drain = json.loads(args.drain.read_text())
        lo, hi = map(datetime.fromisoformat, (drain["start"], drain["end"]))
        for k in ("alarm_test_finished_utc",):
            assert lo <= datetime.fromisoformat(report[k]) <= hi
        if "local_ai" in report:
            assert (
                datetime.fromisoformat(report["local_ai"]["started_utc"]) <= hi
                and datetime.fromisoformat(report["local_ai"]["finished_utc"]) >= lo
            )
        report["replay_interval_utc"] = [lo.isoformat(), hi.isoformat()]
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    if "local_ai_error" in report:
        raise RuntimeError("The model request failed; the alarm observations were saved.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ai", required=True)
    p.add_argument("--ai-credentials", type=Path, help="Separate private credentials for the AI portal")
    p.add_argument(
        "--live-clock", action="store_true", help="Measure a current live alarm with late source evidence"
    )
    p.add_argument("--wait-for", type=Path)
    p.add_argument("--drain", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--day-offset", type=int, default=0)
    run(p.parse_args())
