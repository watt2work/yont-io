import email
import email.policy
import re
import socketserver
import subprocess
import sys
import threading
from http.cookies import SimpleCookie
from uuid import uuid4

import psycopg
import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo
from yont_io.auth import PILOT_ROLES, ROLES, issue
from yont_io.config import settings
from yont_io.main import app


@pytest.fixture()
def installation(tmp_path, monkeypatch, service_urls, request):
    created = []
    try:
        for base in service_urls:
            name = "yont_io_core_test_" + uuid4().hex
            with psycopg.connect(base, autocommit=True) as db:
                db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
            created.append((base, name))
        pair = [make_conninfo(base, dbname=name) for base, name in created]
        private = tmp_path / "test.pem"
        subprocess.run([sys.executable, "scripts/pilot-keys", str(private)], check=True)
        data = dict(
            database_url=pair[0],
            journal_url=pair[1],
            site_id="hes-a",
            instance_id="yont-io-test",
            mode="pilot",
            seed=getattr(request, "param", True),
            session_secret="t" * 34,
            pilot_password="op" * 16,
            engineer_password="fd" * 16,
            public_origin="http://127.0.0.1:8000",
            artifact_origin="http://localhost:8000",
            signing_key_path=str(private),
            signing_public_key_path=str(private.with_suffix(".pub")),
            web_dist=tmp_path / "dist",
        )
        for attr, value in data.items():
            monkeypatch.setattr(settings, attr, value)
        (settings.web_dist / "scenes").mkdir(parents=True)
        (settings.web_dist / "scenes" / "demo.glb").write_bytes(b"site geometry")
        with TestClient(app, base_url=settings.public_origin) as client:
            yield client
    finally:
        for base, name in reversed(created):
            with psycopg.connect(base, autocommit=True) as db:
                db.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


@pytest.fixture()
def login():
    """`login(client, "operator" | "engineer")`: open a session through `issue()`, no password involved."""

    def open_session(client, user):
        accounts = {
            "operator": ("Saha operatörü", PILOT_ROLES),
            "engineer": ("Saha mühendisi", ROLES),
        }
        name, roles = accounts[user]
        response = issue(JSONResponse({"authenticated": True}), user, name, roles,
                         list(settings.platform_sites) or [settings.site_id])
        cookie = SimpleCookie(response.headers["set-cookie"])[settings.cookie_name]
        client.cookies.set(settings.cookie_name, cookie.value)

    return open_session


class Mailbox:
    """A throwaway SMTP server that keeps every message it receives."""

    def __init__(self):
        self.messages = []
        mailbox = self

        class Handler(socketserver.StreamRequestHandler):
            def reply(self, text):
                self.wfile.write(text.encode() + b"\r\n")

            def handle(self):
                self.reply("220 mailbox ready")
                rcpts = []
                while line := self.rfile.readline():
                    command = line.decode(errors="replace").strip()
                    verb = command.upper()
                    if verb.startswith("RCPT TO"):
                        rcpts.append(command.split(":", 1)[1].strip().strip("<>"))
                    if verb == "DATA":
                        self.reply("354 go ahead")
                        chunks = []
                        while (row := self.rfile.readline()) not in (b".\r\n", b""):
                            chunks.append(row[1:] if row.startswith(b"..") else row)
                        parsed = email.message_from_bytes(b"".join(chunks), policy=email.policy.default)
                        mailbox.messages.append((rcpts, parsed))
                        rcpts = []
                    if verb == "QUIT":
                        self.reply("221 bye")
                        return
                    self.reply("250 ok")

        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def to(self, address):
        return [m for rcpts, m in self.messages if address.lower() in rcpts]

    def code(self, address):
        """The six digit code of the newest message sent to `address`."""
        found = re.search(r"^    (\d{6})\s*$", self.to(address)[-1].get_content(), re.MULTILINE)
        return found.group(1)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture()
def mailbox(monkeypatch):
    box = Mailbox()
    smtp = dict(mail_transport="smtp", smtp_host="127.0.0.1", smtp_port=box.port, smtp_starttls=False,
                gmail_sender="yont_io@example.test", mode="pilot")
    for attr, value in smtp.items():
        monkeypatch.setattr(settings, attr, value)
    yield box
    box.close()


@pytest.fixture()
def methods(installation, mailbox, monkeypatch):
    """The installation with email sign-in enabled and the password pilot switched off."""
    monkeypatch.setattr(settings, "auth_methods", ["email"])
    return installation


@pytest.fixture()
def sign_in(mailbox):
    """`sign_in(client, "a@b.test")`: complete the email code flow and return the session body."""

    def run(client, address):
        assert client.post("/api/v1/session/email/start", json={"email": address}).status_code == 202
        done = client.post("/api/v1/session/email/verify", json={"email": address, "code": mailbox.code(address)})
        assert done.status_code == 200, done.text
        return done.json()

    return run


@pytest.fixture()
def make_user(installation):
    """`make_user(email, roles=, platform_admin=, active=)`: insert a user row and return its subject."""

    def create(address, roles=("operator",), platform_admin=False, active=True):
        subject = "u:" + str(uuid4())
        with psycopg.connect(settings.database_url) as db:
            db.execute(
                """INSERT INTO sw_user(subject,display_name,roles,sites,email,active,platform_admin,
                                       platform_admin_manual) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                (subject, address.split("@")[0], list(roles), [settings.site_id], address, active,
                 platform_admin, platform_admin),
            )
        return subject

    return create
