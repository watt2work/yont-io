"""Loopback-only secondary mailbox, watchdog, emergency relay and sink for the two-host rehearsal."""

import argparse
import json
import os
import smtplib
import threading
import time
import uuid
from datetime import datetime, timezone
from email import message_from_bytes
from email.message import EmailMessage
from pathlib import Path

import asyncore
import smtpd

# The isolated macOS receiver uses /usr/bin/python3 3.9 and its stdlib SMTP server.
HEARTBEAT = "watch@yont-io.test"
ONCALL = "oncall@yont-io.test"
ROOT = Path(__file__).resolve().parent


def utc():
    return datetime.now(timezone.utc).isoformat()


def persist(label, payload):
    with (ROOT / (label + ".ndjson")).open("a") as handle:
        handle.write(json.dumps(payload) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


class Mailbox(smtpd.SMTPServer):
    def __init__(self, role, port):
        self.role = role
        self.port = port
        self.socket_map = {}
        self.last = None
        self.count = 0
        super().__init__(("127.0.0.1", port), None, data_size_limit=65536, map=self.socket_map)

    def process_message(self, peer, mailfrom, rcpttos, data, **kwargs):
        allowed = HEARTBEAT if self.role == "heartbeat" else ONCALL
        if rcpttos != [allowed]:
            return "550 synthetic mailbox recipient only"
        msg = message_from_bytes(data)
        if self.role == "emergency":
            try:
                with smtplib.SMTP("127.0.0.1", self.port + 1, timeout=3) as sink:
                    sink.sendmail(mailfrom, rcpttos, data)
            except OSError:
                return "451 secondary capture unavailable"
        self.count += 1
        self.last = time.monotonic()
        persist(self.role, {"at": utc(), "message_id": msg["Message-ID"], "count": self.count})
        return None

    def run(self):
        asyncore.loop(timeout=0.1, map=self.socket_map)


def run(port):
    inbox = Mailbox("heartbeat", port)
    emergency = Mailbox("emergency", port + 1)
    sink = Mailbox("oncall", port + 2)
    for mailbox in (inbox, emergency, sink):
        threading.Thread(target=mailbox.run, daemon=True).start()
    (ROOT / "ready").write_text(utc())
    until = time.monotonic() + 600
    while time.monotonic() < until:
        time.sleep(0.25)
        if inbox.count < 3 or time.monotonic() - inbox.last < 180:
            continue
        last = inbox.last
        msg = EmailMessage()
        msg["From"] = "watchdog@yont-io.test"
        msg["To"] = ONCALL
        msg["Subject"] = "Three one-minute yont.io heartbeat deliveries missed"
        msg["Message-ID"] = "<" + uuid.uuid4().hex + "@secondary.yont-io.test>"
        msg.set_content("The isolated secondary mailbox missed three expected minute deliveries.")
        with smtplib.SMTP("127.0.0.1", port + 1, timeout=3) as relay:
            relay.send_message(msg)
        proof = {
            "last_heartbeat_to_alert_seconds": time.monotonic() - last,
            "heartbeat_count": inbox.count,
            "miss_threshold_seconds": 180,
            "emergency_relay_accepted": emergency.count,
            "oncall_mailbox_received": sink.count,
            "separate_watchdog_host": True,
        }
        (ROOT / "result.json").write_text(json.dumps(proof, indent=2) + "\n")
        return
    raise TimeoutError("insufficient primary mailbox deliveries")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("port", type=int)
    run(parser.parse_args().port)
