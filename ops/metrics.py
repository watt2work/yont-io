"""Loopback Prometheus readings for the synthetic sources awaiting delivery receipts."""

import hashlib
import os
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def pending_temperatures():
    runtime = os.getenv("NORMAL_EDGE_RUNTIME")
    if not runtime or not (Path(runtime) / "serve-temperature").is_file():
        return 0
    # Only the inference-mac temperature installation requires the PostgreSQL reader.
    import psycopg

    try:
        with psycopg.connect(
            os.environ["EDGE_REPORT_DSN"],
            sslmode="verify-full",
            sslrootcert=os.environ["EDGE_REPORT_CA"],
            connect_timeout=2,
            options="-c statement_timeout=1000",
        ) as reader:
            return reader.execute(
                "SELECT count(*) FROM yont_io_temperature_report WHERE NOT delivered"
            ).fetchone()[0]
    except (psycopg.Error, KeyError):
        return None


class Metrics(BaseHTTPRequestHandler):
    server_version = "yont.io-Metrics/" + hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

    def do_GET(self):
        if self.path != "/metrics":
            return self.send_error(404)
        lines = []
        try:
            thermal = pending_temperatures()
            uri = Path(os.environ["EDGE_SPOOL"]).resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
                db.execute("BEGIN")
                for source in ("pg-report", "opcua-report"):
                    (failures,) = db.execute(
                        "SELECT count(*) FROM scan_failure WHERE source=?", (source,)
                    ).fetchone()
                    lines.append(f'yont_io_edge_scan_failures_total{{source="{source}"}} {failures}')
                    for state in ("pending", "replay", "conflict"):
                        (count,) = db.execute(
                            "SELECT count(*) FROM message WHERE source=? AND state=?", (source, state)
                        ).fetchone()
                        if source == "pg-report" and state == "pending":
                            count = "NaN" if thermal is None else count + thermal
                        lines.append(f'yont_io_edge_records{{source="{source}",state="{state}"}} {count}')
                    for status in ("verified", "unverified"):
                        (count,) = db.execute(
                            "SELECT count(*) FROM snapshot WHERE source=? AND status=?", (source, status)
                        ).fetchone()
                        lines.append(f'yont_io_edge_snapshots{{source="{source}",status="{status}"}} {count}')
        except (sqlite3.Error, OSError):
            return self.send_error(503)
        body = ("\n".join(lines) + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(os.getenv("EDGE_METRICS_PORT", 59108))), Metrics).serve_forever()
