"""Exercise silent-tail repair through the local mTLS broker, authenticated HTTP API and a separate consumer DB."""
import json
import os
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from yont_io.domain.store import connect
from yont_io.domain.subscriber import follow, mqtt_wake, reconcile_once

ROOT=Path(__file__).resolve().parents[2]


class Hints(threading.Event):
    """The loss fixture drops notifications locally after the authorized stream reaches its baseline."""
    blocked=False
    dropped=0
    def set(self):
        if self.blocked:
            self.dropped+=1
        else:
            super().set()


def run():
    site,equipment="hes-a","generator-1"
    base=os.environ["YONT_IO_JOURNAL_URL"]
    name="yont_io_subscriber_probe_"+uuid4().hex
    with psycopg.connect(base,autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    url=make_conninfo(base,dbname=name)
    stop,hints=threading.Event(),Hints()
    try:
        with httpx.Client(base_url=os.getenv("YONT_IO_TEST_API","http://127.0.0.1:58100"),timeout=10,trust_env=False) as client:
            login=client.post("/api/v1/session/login",json={"username":"operator","password":os.environ["YONT_IO_PILOT_PASSWORD"]})
            login.raise_for_status()
            with mqtt_wake("localhost",58883,Path(os.environ["EDGE_PKI"]),site,equipment,"domain-probe-"+uuid4().hex,hints):
                if not hints.wait(6):
                    raise RuntimeError("MQTT subscription connection timeout")
                baseline=reconcile_once(client,url,site,equipment)
                hints.clear()
                hints.blocked=True
                worker_errors=[]
                def subscriber():
                    try:
                        follow(client,url,site,equipment,hints,stop)
                    except Exception as exc:
                        worker_errors.append(type(exc).__name__)
                thread=threading.Thread(target=subscriber)
                thread.start()
                try:
                    # Ensure the first checkpoint finished before emitting the missing publications.
                    time.sleep(0.5)
                    probe=subprocess.run([sys.executable,str(ROOT/"ops/test_alarm_path.py")],capture_output=True,text=True,check=True,timeout=40)
                    seen=client.get(f"/api/v1/events/streams/{equipment}/checkpoint",params={"site_id":site})
                    seen.raise_for_status()
                    target=seen.json()["seq"]
                    lost_at=time.monotonic()
                    if target<=baseline or not hints.dropped:
                        raise RuntimeError("No new durable event or MQTT hint")
                    with connect(url) as db:
                        before=db.execute("SELECT seq FROM subscriber_state").fetchone()["seq"]
                    if before!=baseline:
                        raise RuntimeError("Missing transition was already applied")
                    while time.monotonic()-lost_at<70:
                        with connect(url) as db:
                            cursor=db.execute("SELECT * FROM subscriber_state").fetchone()
                        if cursor["seq"]>=target:
                            break
                        if worker_errors:
                            raise RuntimeError(str(worker_errors))
                        time.sleep(0.25)
                    else:
                        raise RuntimeError("The periodic repair missed its deadline")
                    eid=json.loads(probe.stdout)["alarm_id"]
                    alarm=cursor["state"]["events"][eid]
                    if alarm["state"]!="normal":
                        raise RuntimeError("Consumer state differs from the final return-to-normal")
                    return {"checked_at":datetime.now(UTC).isoformat(),"baseline":baseline,"source_final_seq":target,"consumer_final_seq":cursor["seq"],
                            "withheld_mqtt_wake_hints":hints.dropped,"state_after_repair":alarm["state"],
                            "poll_interval_seconds":60,"observed_wait_after_last_publish_seconds":round(time.monotonic()-lost_at,3),
                            "transport":"MQTT 5 QoS1 mTLS, local yont.io HTTP cookie session, independent PostgreSQL consumer"}
                finally:
                    stop.set()
                    hints.blocked=False
                    hints.set()
                    thread.join(10)
    finally:
        with psycopg.connect(base,autocommit=True) as db:
            db.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
