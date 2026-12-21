"""Check that the real restored portal exposes the expected alarm, case, explorer and protected 3D scene."""

import os
import socket
import subprocess
import sys
import time

import httpx


def authenticated(recovered, journal, instance, alarm, example):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(32)
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        env = dict(
            os.environ,
            YONT_IO_MODE="pilot",
            YONT_IO_PUBLIC_ORIGIN=origin,
            YONT_IO_DATABASE_URL=recovered,
            YONT_IO_JOURNAL_URL=journal,
            YONT_IO_INSTANCE_ID=instance,
            YONT_IO_SEED="1",
            PYTHONPATH="server",
        )
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "yont_io.main:app",
                "--fd",
                str(listener.fileno()),
                "--no-access-log",
            ],
            pass_fds=(listener.fileno(),),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        try:
            with httpx.Client(base_url=origin, trust_env=False, timeout=3) as client:
                deadline = time.monotonic() + 60
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        raise RuntimeError("Restored API exited before readiness")
                    try:
                        if client.get("/health/ready").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.15)
                else:
                    raise RuntimeError("Restored API readiness timeout")
                assert client.get("/scenes/powerhouse-r1.glb").status_code == 401
                client.post(
                    "/api/v1/session/login",
                    json={"username": "operator", "password": os.environ["YONT_IO_PILOT_PASSWORD"]},
                ).raise_for_status()
                result = (
                    client.get("/api/v1/events", params={"site_id": "hes-a", "equipment_id": "generator-1"})
                    .raise_for_status()
                    .json()
                )
                recovered_alarm = next(x for x in result["events"] if x["alarm_id"] == str(alarm))
                assert recovered_alarm["acknowledged"] and recovered_alarm["case_id"]
                assert client.get("/").raise_for_status().headers["content-type"].startswith("text/html")
                assert client.get("/scenes/powerhouse-r1.glb").raise_for_status().content[:4] == b"glTF"
                data = (
                    client.post(
                        "/api/v1/series/query",
                        json={
                            "site_id": "hes-a",
                            "equipment_id": "generator-1",
                            "source": example["source"],
                            "signal": example["signal"],
                            "start": example["source_time"],
                            "limit": 5,
                        },
                    )
                    .raise_for_status()
                    .json()
                )
                assert any(
                    x["epoch"] == example["epoch"] and x["record_id"] == example["record_id"]
                    for x in data["samples"]
                )
            return {
                "authenticated_events_http": 200,
                "case_and_ack_visible": True,
                "protected_glb_http": 200,
                "portal_html_http": 200,
                "source_replay_visible": True,
            }
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
