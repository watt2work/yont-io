"""Run the real loopback mTLS gateway and yont.io application against isolated load-exercise databases."""

import json
import os
import secrets
import socket
import ssl
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

import httpx


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def transport(primary, journal, directory, sources):
    root = Path(__file__).resolve().parents[3]
    pki = Path(os.environ["EDGE_PKI"]).resolve()
    backend_port, ingress_port = free_port(), free_port()
    while ingress_port == backend_port:
        ingress_port = free_port()
    origin = f"http://127.0.0.1:{backend_port}"
    package = directory / "package.json"
    package.write_text(
        json.dumps(
            {
                "assets": [{"id": "generator-1", "name": "Load exercise", "kind": "generator"}],
                "sources": list(sources),
            }
        )
    )
    env = {
        **os.environ,
        "YONT_IO_DATABASE_URL": primary,
        "YONT_IO_JOURNAL_URL": journal,
        "YONT_IO_PACKAGE_FILE": str(package.resolve()),
        "YONT_IO_SITE_ID": "hes-a",
        "YONT_IO_SEED": "0",
        "YONT_IO_MODE": "pilot",
        "YONT_IO_INSTANCE_ID": "load-https",
        "YONT_IO_PROXY_TOKEN": secrets.token_hex(32),
        "YONT_IO_SESSION_SECRET": secrets.token_hex(32),
        "YONT_IO_PILOT_PASSWORD": secrets.token_hex(18),
        "YONT_IO_ENGINEER_PASSWORD": secrets.token_hex(18),
        "YONT_IO_PUBLIC_ORIGIN": origin,
        "YONT_IO_ARTIFACT_ORIGIN": "",
        "YONT_IO_BACKEND_PORT": str(backend_port),
        "EDGE_HTTPS_PORT": str(ingress_port),
        "PYTHONPATH": str(root / "server"),
    }

    def stop(process):
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

    with ExitStack() as stack:
        for name, args in [
            (
                "api",
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "yont_io.main:app",
                    "--port",
                    str(backend_port),
                    "--no-access-log",
                ],
            ),
            ("gateway", [sys.executable, str(root / "ops" / "mtls_bridge.py")]),
        ]:
            log = stack.enter_context((directory / (name + ".log")).open("wb"))
            process = subprocess.Popen(args, env=env, stdout=log, stderr=log, cwd=root)
            stack.callback(stop, process)
        clients = {}
        for source in sources:
            tls = ssl.create_default_context(cafile=str(pki / "ca.crt"))
            tls.load_cert_chain(pki / f"hes-a.{source}.crt", pki / f"hes-a.{source}.key")
            clients[source] = stack.enter_context(
                httpx.Client(
                    base_url=f"https://127.0.0.1:{ingress_port}", verify=tls, timeout=30, trust_env=False
                )
            )
        reader = stack.enter_context(httpx.Client(base_url=origin, trust_env=False, timeout=30))
        for _ in range(150):
            try:
                if reader.get("/health/ready").is_success:
                    break
            except httpx.TransportError:
                pass
            time.sleep(0.1)
        else:
            raise RuntimeError("Isolated yont.io API failed to start")
        response = reader.post(
            "/api/v1/session/login", json={"username": "operator", "password": env["YONT_IO_PILOT_PASSWORD"]}
        )
        response.raise_for_status()
        yield clients, reader
