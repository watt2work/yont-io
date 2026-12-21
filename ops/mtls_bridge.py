"""Loopback-only mTLS ingestion gateway for the synthetic installation."""

import http.client
import os
import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import UUID

PATHS = {"/api/v1/ingest/measurements", "/api/v1/ingest/reconcile", "/api/v1/ingest/waves"}
SITE = os.getenv("YONT_IO_SITE_ID", "hes-a")
CLIENTS = {f"{SITE}.pg-report", f"{SITE}.opcua-report"}


class IngestProxy(BaseHTTPRequestHandler):
    def do_POST(self):
        names = [
            v for entry in self.connection.getpeercert()["subject"] for k, v in entry if k == "commonName"
        ]
        if len(names) != 1:
            return self.send_error(403)
        worker_request = self.path == "/api/v1/worker/jobs/lease"
        parts = self.path.split("/")
        if len(parts) == 7 and parts[:5] == ["", "api", "v1", "worker", "jobs"] and parts[-1] == "complete":
            try:
                worker_request = str(UUID(parts[5])) == parts[5]
            except ValueError:
                worker_request = False
        if self.path not in PATHS and not worker_request:
            return self.send_error(404)
        allowed = names[0] == f"{SITE}.artifact-worker" if worker_request else names[0] in CLIENTS
        if not allowed:
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
        except (TypeError, ValueError):
            return self.send_error(411)
        if not 0 < size <= 2_000_000:
            return self.send_error(413)
        self.connection.settimeout(15)
        backend = http.client.HTTPConnection(
            "127.0.0.1",
            int(os.getenv("YONT_IO_BACKEND_PORT", 8000)),
            timeout=120 if self.path == "/api/v1/ingest/reconcile" else 20,
        )
        try:
            backend.request(
                "POST",
                self.path,
                body=self.rfile.read(size),
                headers={
                    "Content-Type": "application/json",
                    "X-YONT-IO-Client-CN": names[0],
                    "X-YONT-IO-Proxy-Token": os.environ["YONT_IO_PROXY_TOKEN"],
                },
            )
            response = backend.getresponse()
            body = response.read()
            self.send_response(response.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            self.send_error(502)
        finally:
            backend.close()


if __name__ == "__main__":
    if not os.environ.get("YONT_IO_PROXY_TOKEN"):
        raise SystemExit("Set the matching YONT_IO_PROXY_TOKEN.")
    pki = Path(os.environ["EDGE_PKI"])
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(pki / "ingress.crt", pki / "ingress.key")
    ctx.load_verify_locations(pki / "ca.crt")
    ctx.verify_mode = ssl.CERT_REQUIRED
    httpd = ThreadingHTTPServer(("127.0.0.1", int(os.getenv("EDGE_HTTPS_PORT", 58443))), IngestProxy)
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    httpd.serve_forever()
