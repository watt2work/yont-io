"""Append Alertmanager delivery evidence to a private local exercise log."""

import json
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/alerts":
            return self.send_error(404)
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size < 200000:
            return self.send_error(413)
        data = json.loads(self.rfile.read(size))
        with Path("ops/.local/outage/alerts.ndjson").open("a") as f:
            f.write(json.dumps({"observed_at": datetime.now(UTC).isoformat(), "notice": data}) + "\n")
        self.send_response(200)
        self.end_headers()


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 59109), Handler).serve_forever()
