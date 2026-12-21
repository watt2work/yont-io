"""Local-only, synthetic SantralPilot rehearsal. No public API or arbitrary prompt relay."""
import argparse
import io
import json
import shlex
import subprocess
import sys
import threading
import time
import wave
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server"))
from yont_io.decision_cases import CaseModels, packets, ask as decide  # noqa: E402

approved: dict[str, str] = {}
slot = threading.Lock()
training_slot = threading.Lock()
registry = CaseModels()
samples = registry.samples
classifier = shlex.quote(Path(__file__).with_name("rehearsal_classifier.py").read_text())


def run_classifier(key, operation, digest="", feedback=""):
    start = time.monotonic()
    try:
        request = registry.prepare("preview", key, operation, digest, feedback)
    except LookupError as exc:
        raise ValueError("No current model") from exc
    training = operation == "train"
    command = '"$HOME/.unsloth/studio/unsloth_studio/bin/python" -c ' if training else "python3 -c "
    receipt = json.loads(remote("training-gpu" if training else "inference-mac", command + classifier,
                                json.dumps(request).encode(), timeout=60 if training else 12))
    return registry.accept("preview", key, request, receipt, start)


def train_model(key, previous="", feedback=""):
    return run_classifier(key, "train", previous, feedback)


def infer_model(key, digest):
    return run_classifier(key, "infer", digest)


def remote(host, command, data, timeout=30):
    return subprocess.check_output(
        ["ssh", "-T", "-oBatchMode=yes", "-oConnectTimeout=3", host, command],
        input=data, timeout=timeout, stderr=subprocess.DEVNULL,
    )


def query(body):
    data = remote("inference-mac", "curl -fsS --max-time 24 -H 'Content-Type: application/json' -d @- http://127.0.0.1:18602/v1/chat/completions", json.dumps(body).encode())
    return json.loads(data)["choices"][0]["message"]["content"]


def ask(facts, kind):
    return decide(facts, kind, query)


def review(key):
    packet = packets[key]
    approved.pop(key, None)
    start = time.monotonic()
    choice = ask(packet.facts, key.split("-")[0])
    if choice != packet.expected:
        raise ValueError("The model choice did not pass the evidence check")
    approved[key] = packet.tr
    return {"choice": choice, "tr": packet.tr, "en": packet.en, "ms": round(1000 * (time.monotonic() - start))}


def speech(key):
    data = remote("inference-mac", 'curl -fsS --max-time 25 --unix-socket "$HOME/.local/share/yont-io-report-voice/run/ema.sock" -H "Content-Type: application/json" -d @- http://localhost/speech', json.dumps({"text": approved[key]}).encode())
    with wave.open(io.BytesIO(data)) as audio:
        if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()) != (48000, 1, 2):
            raise ValueError("Invalid EMA format")
        frames = audio.getnframes()
        if not 0 < frames <= 6000000 or len(audio.readframes(frames)) != 2 * frames:
            raise ValueError("Invalid EMA length")
    return data


def sample(host):
    script = Path(__file__).with_name("rehearsal_metrics.py").read_bytes()
    values = json.loads(remote(host, "python3 -", script, timeout=6))
    return {**values, "at": int(time.time() * 1000)}


class Preview(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def list_directory(self, path):
        self.send_error(404)

    def reply(self, data, mime="application/json"):
        payload = json.dumps(data).encode() if mime == "application/json" else data
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.headers.get("Host") != self.server.authority:
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path == "/api/v1/session":
            return self.send_error(401)
        if path == "/api/v1/session/providers":
            return self.reply({"methods": [], "mode": "pilot"})
        if path.startswith("/santralpilot") or path == "/":
            html = (Path(self.directory) / "index.html").read_bytes()
            return self.reply(html.replace(b"<head>", b'<head><meta name="yont-io-rehearsal" content="local">'), "text/html; charset=utf-8")
        return super().do_GET()

    def do_POST(self):
        if (self.headers.get("Host") != self.server.authority or
                self.headers.get("Origin") != "http://" + self.server.authority or
                self.headers.get("X-Rehearsal") != "1" or self.headers.get("Content-Length", "0") != "0"):
            return self.send_error(403)
        try:
            _, prefix, operation, key = self.path.split("/")
            if prefix != "rehearsal":
                return self.send_error(404)
            if operation == "resources" and key in ("training-gpu", "inference-mac"):
                return self.reply(sample(key))
            if operation not in ("review", "speech", "train", "infer") or key not in packets:
                return self.send_error(404)
            if operation == "infer":
                return self.reply(infer_model(key, self.headers.get("X-Model", "")))
            lock = training_slot if operation == "train" else slot
            if not lock.acquire(blocking=False):
                return self.send_error(429)
            try:
                if operation == "train":
                    return self.reply(train_model(key, self.headers.get("X-Model", ""),
                                                  self.headers.get("X-Label", "")))
                if operation == "review":
                    return self.reply(review(key))
                return self.reply(speech(key), "audio/wav")
            finally:
                lock.release()
        except (BrokenPipeError, ConnectionResetError):
            return  # A reset or a changed selection can cancel an outstanding request.
        except (ValueError, OSError, KeyError, IndexError, TypeError, EOFError, wave.Error, subprocess.SubprocessError):
            self.send_error(503)


if __name__ == "__main__":
    from functools import partial

    parser = argparse.ArgumentParser()
    parser.add_argument("dist", type=Path)
    parser.add_argument("--port", type=int, default=5276)
    args = parser.parse_args()
    if not (args.dist / "index.html").is_file() or not (args.dist / "assets").is_dir():
        parser.error("Expected the built web/dist directory")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), partial(Preview, directory=str(args.dist.resolve())))
    server.authority = f"127.0.0.1:{args.port}"
    server.serve_forever()
