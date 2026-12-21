"""Send three real minute heartbeats then close the primary route and verify remote emergency delivery."""

import argparse
import json
import re
import shutil
import smtplib
import subprocess
import time
import uuid
from datetime import UTC, datetime
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main(host):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", host):
        raise ValueError("supply an authorized SSH host alias")
    remote = ".local/share/yont-io/heartbeat-" + uuid.uuid4().hex
    ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5"]

    def run(*args, **kwargs):
        return subprocess.run(args, check=True, **kwargs)

    docker = shutil.which("docker") or "/Applications/Docker.app/Contents/Resources/bin/docker"
    compose = [docker, "compose", "-f", str(ROOT / "ops/observe/dual-mail.compose.yaml")]
    run(*ssh, host, "umask 077 && mkdir -p " + remote)
    run("scp", "-q", str(ROOT / "ops/observe/remote_mailbox.py"), host + ":" + remote + "/")
    receiver = subprocess.Popen(ssh + [host, "/usr/bin/python3 " + remote + "/remote_mailbox.py 59136"])
    tunnel = subprocess.Popen(
        ssh + ["-N", "-o", "ExitOnForwardFailure=yes", "-L", "127.0.0.1:59135:127.0.0.1:59136", host]
    )
    submitted = []
    try:
        run(*compose, "up", "-d")
        for _ in range(60):
            if subprocess.run(ssh + [host, "test -s " + remote + "/ready"]).returncode == 0:
                try:
                    with smtplib.SMTP("127.0.0.1", 59137, timeout=2) as primary:
                        primary.noop()
                    break
                except OSError:
                    pass
            time.sleep(1)
        start = time.monotonic()
        for tick in range(3):
            time.sleep(max(0, start + 60 * tick - time.monotonic()))
            msg = EmailMessage()
            msg["From"], msg["To"] = "heartbeat@yont-io.test", "watch@yont-io.test"
            msg["Subject"] = "yont.io synthetic minute heartbeat"
            msg["Message-ID"] = "<" + uuid.uuid4().hex + "@primary.yont-io.test>"
            msg.set_content("Synthetic monitoring delivery.")
            with smtplib.SMTP("127.0.0.1", 59137, timeout=5) as primary:
                primary.send_message(msg)
            submitted.append(msg["Message-ID"])
        for _ in range(30):
            seen = run(
                *ssh, host, "cat " + remote + "/heartbeat.ndjson", capture_output=True, text=True
            ).stdout.splitlines()
            if [json.loads(line)["message_id"] for line in seen] == submitted:
                break
            time.sleep(1)
        else:
            raise TimeoutError("remote mailbox did not receive all three primary deliveries")
        tunnel.terminate()
        tunnel.wait(timeout=10)
        run(*compose, "stop", "primary")
        receiver.wait(timeout=240)
        if receiver.returncode:
            raise RuntimeError("secondary monitor exited before recording emergency delivery")
        proof = json.loads(
            run(*ssh, host, "cat " + remote + "/result.json", capture_output=True, text=True).stdout
        )
        deliveries = [datetime.fromisoformat(json.loads(line)["at"]) for line in seen]
        proof.update(
            observed_at=datetime.now(UTC).isoformat(),
            primary="dedicated Postfix instance",
            heartbeat_intervals_seconds=[
                (b - a).total_seconds() for a, b in zip(deliveries, deliveries[1:], strict=False)
            ],
            primary_stopped_and_forwarding_closed=True,
            emergency_transport="independent loopback SMTP relay and simulated on-call mailbox on second physical host",
        )
        assert (
            proof["heartbeat_count"] == 3
            and proof["emergency_relay_accepted"] == proof["oncall_mailbox_received"] == 1
        )
        assert proof["last_heartbeat_to_alert_seconds"] >= 180
        print(json.dumps(proof, indent=2), flush=True)
    finally:
        for process in (tunnel, receiver):
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
        run(*compose, "stop", "primary", stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("authorized_ssh_host")
    main(parser.parse_args().authorized_ssh_host)
