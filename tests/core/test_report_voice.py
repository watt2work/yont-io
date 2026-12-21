import io
import socketserver
import wave
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from yont_io import ema_native, report_voice


def test_ema_audio_is_returned_as_mono_wav(monkeypatch):
    fake = SimpleNamespace(say=lambda text: SimpleNamespace(audio=[-1.0, 0.0, 1.0], sample_rate=48000))
    monkeypatch.setattr(ema_native, "model", lambda: fake)
    with wave.open(io.BytesIO(ema_native.wav_bytes("Merhaba")), "rb") as sound:
        assert sound.getnchannels() == 1
        assert sound.getframerate() == 48000
        assert sound.getnframes() == 3


def test_speech_request_has_a_short_text_limit():
    with pytest.raises(ValidationError):
        report_voice.SpeechRequest(text="a" * 401)


@pytest.fixture
def report_api(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from yont_io.auth import Principal, get_principal
    from yont_io.config import settings

    app = FastAPI()
    app.include_router(report_voice.router, prefix="/api/v1")
    monkeypatch.setattr(settings, "site_id", "demo-hes")
    app.dependency_overrides[get_principal] = lambda: Principal("operator", "Operator", frozenset(), {"demo-hes"})
    with TestClient(app) as client:
        yield client


@pytest.mark.skipif(not hasattr(socketserver, "UnixStreamServer"), reason="Unix-domain transport")
def test_site_speech_round_trip_uses_the_private_socket(report_api, tmp_path, monkeypatch):
    import json
    import threading
    from http.server import BaseHTTPRequestHandler

    monkeypatch.chdir(tmp_path)
    path = "ema.sock"
    monkeypatch.setenv("YONT_IO_EMA_SOCKET", path)
    submitted = []
    wav = io.BytesIO()
    with wave.open(wav, "wb") as out:
        out.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        out.writeframes(b"\x01\x00" * 480)
    sound = wav.getvalue()

    class Native(BaseHTTPRequestHandler):
        def do_POST(self):
            submitted.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.end_headers()
            self.wfile.write(sound)

        def log_message(self, *args):
            pass

    with socketserver.UnixStreamServer(path, Native) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            response = report_api.post("/api/v1/reports/speech", json={"text": "  Rapor hazır. "})
        finally:
            server.shutdown()
            thread.join()
    assert submitted == [("/speech", {"text": "Rapor hazır."})]
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.headers["cache-control"] == "no-store"
    assert response.content == sound


def test_disconnected_mac_returns_unavailable(report_api, tmp_path, monkeypatch):
    monkeypatch.setenv("YONT_IO_EMA_SOCKET", str(tmp_path / "absent"))
    assert report_api.post("/api/v1/reports/speech", json={"text": "Rapor hazır."}).status_code == 503


def test_whitespace_is_not_sent_to_mac(report_api):
    assert report_api.post("/api/v1/reports/speech", json={"text": "   "}).status_code == 422


def test_other_site_cannot_request_audio(report_api, monkeypatch):
    from yont_io.config import settings

    monkeypatch.setattr(settings, "site_id", "demo-res")
    assert report_api.post("/api/v1/reports/speech", json={"text": "Rapor hazır."}).status_code == 403


@pytest.mark.parametrize(("status", "mime", "data", "want"), [
    (429, "application/json", b"{}", 429),
    (500, "text/plain", b"private diagnostic", 503),
    (200, "text/html", b"login page", 503),
    (200, "audio/wav", b"RIFF", 503),
])
def test_upstream_failure_never_becomes_playable_audio(report_api, monkeypatch, status, mime, data, want):
    import httpx

    peer = httpx.MockTransport(lambda request: httpx.Response(status, stream=httpx.ByteStream(data), headers={"Content-Type": mime}))
    monkeypatch.setattr(report_voice.httpx, "AsyncHTTPTransport", lambda *, uds: peer)
    response = report_api.post("/api/v1/reports/speech", json={"text": "Rapor hazır."})
    assert response.status_code == want
    assert response.headers["content-type"] != "audio/wav"
    if want == 429:
        assert response.headers["retry-after"] == "1"


def test_truncated_pcm_is_rejected(monkeypatch):
    from yont_io.report_audio import check_wav

    fake = SimpleNamespace(say=lambda text: SimpleNamespace(audio=[0.0] * 10, sample_rate=48000))
    monkeypatch.setattr(ema_native, "model", lambda: fake)
    with pytest.raises(ValueError):
        check_wav(ema_native.wav_bytes("Merhaba")[:-2])
