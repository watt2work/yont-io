"""Serve the standalone plant viewer on 127.0.0.1 without exposing the rest of the repository.

    uv run --locked python -m plants.viewer.serve --data .local/plants/viewer --port 8765

Only three trees are served: the viewer itself (/), three.js from plants/viewer/node_modules (/three/, pinned in package.json)
and the data directory with scenes and telemetry (/data/). Answer keys never go into the
data directory; the viewer shows what yont.io would receive, nothing more.

/live?site=hes-a streams the simulator as server-sent events: each tick a `clock` event
{"t": simulated unix time, "speed": s} and then the tick's samples,
[{"e": equipment, "s": signal, "v": value, "u": unit}]. Each connection runs its own plant,
warmed up six hours at the publisher's 10 s step so the units are past start-up and the
machines at working temperature. `start=YYYY-MM-DD` starts the plant at that date instead of
now. POST /live/speed {"speed": s} sets simulated seconds per real second (1..3600) for every
open stream: weather, snow and river can be watched over days in minutes.

Agents drive the open viewer through a relay (commands: static/commands.json, run by api.js):

    POST /agent/command  {"command": "go_to", "args": {"viewpoint": "console"}, "timeout": 20}
                         -> {"ok": true, "result": ...} once the viewer has run it
                            (503 when no viewer is open, 504 when it does not answer in time)
    GET  /agent/stream   the viewer's side: commands as server-sent events
    POST /agent/result   the viewer's side: {"id": ..., "ok": ..., "result" | "error": ...}
    GET  /agent/status   {"viewers": n}

The newest open viewer takes the commands. Requests must be application/json, which a web page
of another origin cannot send without a CORS preflight this server never grants.
"""

import argparse
import functools
import http.server
import itertools
import json
import queue
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

WARM_UP = timedelta(hours=6)  # simulated before the stream starts; bearings heat over hours
WARM_STEP = 10.0  # s, the publisher's step

ROOT = Path(__file__).resolve().parents[2]
MAX_COMMAND = 64 * 1024  # bytes of a command body
MAX_RESULT = 24 * 1024 * 1024  # a screenshot as a data URL
MAX_SPEED = 3600.0  # simulated seconds per real second: an hour a second
LIVE = {"speed": 1.0}  # shared by every open /live stream, set by POST /live/speed


class Relay:
    """Commands from agents to the open viewer and the viewer's answers back."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.viewers: list[queue.Queue] = []  # newest last
        self.waiting: dict[int, tuple[threading.Event, dict]] = {}
        self.ids = itertools.count(1)

    def attach(self) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        with self.lock:
            self.viewers.append(q)
        return q

    def detach(self, q: queue.Queue) -> None:
        with self.lock:
            if q in self.viewers:
                self.viewers.remove(q)

    def send(self, command: str, args: dict, timeout: float) -> tuple[int, dict]:
        with self.lock:
            if not self.viewers:
                return 503, {"ok": False, "error": "no viewer is open (open the viewer page first)"}
            target = self.viewers[-1]
            cid = next(self.ids)
            done, box = threading.Event(), {}
            self.waiting[cid] = (done, box)
        target.put({"id": cid, "command": command, "args": args})
        answered = done.wait(timeout)
        with self.lock:
            self.waiting.pop(cid, None)
        if not answered:
            return 504, {"ok": False, "error": f"the viewer did not answer within {timeout:g} s"}
        return 200, box

    def answer(self, reply: dict) -> bool:
        with self.lock:
            entry = self.waiting.get(reply.get("id"))
        if not entry:
            return False
        done, box = entry
        box.update({k: reply[k] for k in ("ok", "result", "error") if k in reply})
        done.set()
        return True


RELAY = Relay()


class Handler(http.server.SimpleHTTPRequestHandler):
    mounts: dict[str, Path] = {}

    def translate_path(self, path: str) -> str:
        path = path.split("?", 1)[0].split("#", 1)[0]
        for prefix, base in sorted(self.mounts.items(), key=lambda kv: -len(kv[0])):
            if path == prefix.rstrip("/") or path.startswith(prefix):
                relative = path[len(prefix) :].lstrip("/")
                target = (base / relative).resolve()
                if target != base and base not in target.parents:
                    return str(base / "__forbidden__")
                return str(target)
        return str(ROOT / "plants" / "viewer" / "__missing__")

    def _json(self, status: int, body: dict) -> None:
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self, limit: int) -> dict | None:
        if self.headers.get_content_type() != "application/json":
            self._json(415, {"ok": False, "error": "send application/json"})
            return None
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= limit:
            self._json(413, {"ok": False, "error": "body missing or too large"})
            return None
        try:
            body = json.loads(self.rfile.read(length))
        except ValueError:
            self._json(400, {"ok": False, "error": "not JSON"})
            return None
        if not isinstance(body, dict):
            self._json(400, {"ok": False, "error": "send a JSON object"})
            return None
        return body

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == "/agent/command":
            body = self._body(MAX_COMMAND)
            if body is None:
                return None
            command, args = body.get("command"), body.get("args") or {}
            if not isinstance(command, str) or not isinstance(args, dict):
                return self._json(400, {"ok": False, "error": "need command (string) and args (object)"})
            timeout = min(max(float(body.get("timeout") or 20.0), 1.0), 120.0)
            return self._json(*RELAY.send(command, args, timeout))
        if path == "/live/speed":
            body = self._body(MAX_COMMAND)
            if body is None:
                return None
            try:
                speed = float(body.get("speed"))
            except (TypeError, ValueError):
                return self._json(400, {"ok": False, "error": "need speed (number)"})
            LIVE["speed"] = min(max(speed, 1.0), MAX_SPEED)
            return self._json(200, {"ok": True, "speed": LIVE["speed"]})
        if path == "/agent/result":
            body = self._body(MAX_RESULT)
            if body is None:
                return None
            return self._json(200 if RELAY.answer(body) else 404, {"ok": True})
        return self.send_error(404)

    def _stream_commands(self):
        q = RELAY.attach()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        try:
            while True:
                try:
                    item = q.get(timeout=15.0)
                except queue.Empty:
                    self.wfile.write(b": keep-alive\n\n")  # notices a closed page
                else:
                    self.wfile.write(b"data: " + json.dumps(item, ensure_ascii=False).encode() + b"\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return None
        finally:
            RELAY.detach(q)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/agent/stream":
            return self._stream_commands()
        if url.path == "/agent/status":
            return self._json(200, {"viewers": len(RELAY.viewers)})
        if url.path != "/live":
            return super().do_GET()
        from ..sites import SITES, make_plant  # the simulator only loads when a stream is asked for

        query = parse_qs(url.query)
        site = query.get("site", [""])[0]
        if site not in SITES:
            return self.send_error(404, "unknown site")
        now = datetime.now(UTC)
        try:
            start = datetime.fromisoformat(query["start"][0]).replace(tzinfo=UTC) if "start" in query else now
        except ValueError:
            return self.send_error(400, "start: YYYY-MM-DD")
        plant = make_plant(site, start - WARM_UP, seed=int(now.timestamp()) % 1000)
        steps = int(WARM_UP.total_seconds() / WARM_STEP)
        for k in range(steps):
            plant.step(start - (steps - k) * timedelta(seconds=WARM_STEP), WARM_STEP)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        sim = start
        try:
            while True:
                tick = time.monotonic()
                speed = LIVE["speed"]
                period = 1.0 if speed <= 1.0 else 0.25  # faster than real time: four updates a second
                sim += timedelta(seconds=speed * period)
                samples = plant.step(sim, speed * period)
                batch = [
                    {"e": x.equipment_id, "s": x.signal, "v": x.value, "u": x.unit}
                    for x in samples
                    if x.value is not None
                ]
                clock = json.dumps({"t": sim.timestamp(), "speed": speed}, separators=(",", ":"))
                self.wfile.write(b"event: clock\ndata: " + clock.encode() + b"\n\n")
                self.wfile.write(b"data: " + json.dumps(batch, separators=(",", ":")).encode() + b"\n\n")
                self.wfile.flush()
                time.sleep(max(0.0, period - (time.monotonic() - tick)))
        except (BrokenPipeError, ConnectionResetError):
            return None

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--data", type=Path, default=ROOT / ".local" / "plants" / "viewer")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    Handler.mounts = {
        "/three/": (ROOT / "plants" / "viewer" / "node_modules" / "three").resolve(),
        "/data/": args.data.resolve(),
        "/": (ROOT / "plants" / "viewer" / "static").resolve(),
    }
    Handler.extensions_map = {
        **Handler.extensions_map,
        ".js": "text/javascript",
        ".glb": "model/gltf-binary",
        ".ktx2": "image/ktx2",
        ".wasm": "application/wasm",
        ".hdr": "application/octet-stream",
    }
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), functools.partial(Handler))
    print(f"viewer on http://127.0.0.1:{args.port}/ (data: {args.data})", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
