import asyncio
import hashlib
import io
import secrets
import wave
from pathlib import Path

import httpx
import pytest

WORKER = "/api/v1/report-voice/worker"


def test_only_worker_routes_go_from_the_public_gateway_to_the_socket(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "ops/demo"))
    from hosted import gateway_config

    config = gateway_config(8000, "localhost:8100", {"demo-hes": "localhost:8101"}, voice_socket="/tmp/ema.sock")
    assert f"@emaWorker path {WORKER}/claim {WORKER}/result/*" in config
    assert "reverse_proxy @emaWorker unix//tmp/ema.sock" in config
    assert "/speech" not in config
    assert "@emaWorker" not in gateway_config(8000, "localhost:8100", {})


@pytest.mark.parametrize(("result", "expected"), [("wav", 200), ("invalid", 503), ("busy", 429), ("offline", 503)])
def test_only_the_enrolled_mac_can_complete_one_active_report(result, expected):
    from yont_io.ema_link import create_app

    token = secrets.token_urlsafe(32)
    app = create_app(hashlib.sha256(token.encode()).hexdigest())
    auth = {"Authorization": "Bearer " + token}
    wav = io.BytesIO()
    with wave.open(wav, "wb") as audio:
        audio.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\x01\x00" * 480)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.post(WORKER + "/claim")).status_code == 401
            assert (await client.post("/speech", json={"text": "Bekle."})).status_code == 503
            claim = asyncio.create_task(client.post(WORKER + "/claim", headers=auth))
            await asyncio.sleep(0)
            speak = asyncio.create_task(client.post("/speech", json={"text": " Rapor hazır. "}))
            item = (await asyncio.wait_for(claim, 2)).json()
            assert item["text"] == "Rapor hazır."
            assert (await client.post("/speech", json={"text": "Bir daha."})).status_code == 429
            path = WORKER + "/result/" + item["id"]
            assert (await client.post(path)).status_code == 401
            data = wav.getvalue() if result == "wav" else b"invalid"
            status = {"busy": 429, "offline": 503}.get(result, 200)
            done = await client.post(path, params={"status": status}, content=data,
                                     headers={**auth, "Content-Type": "audio/wav"})
            assert done.status_code == (422 if result == "invalid" else 204)
            speech = await asyncio.wait_for(speak, 2)
            assert speech.status_code == expected
            if expected == 200:
                assert speech.content == data and speech.headers["cache-control"] == "no-store"
            assert (await client.post(path, headers=auth)).status_code == 404

    asyncio.run(exercise())


def test_expired_request_drops_text_and_rejects_late_result(monkeypatch):
    from yont_io import ema_link

    token = secrets.token_urlsafe(32)
    auth = {"Authorization": "Bearer " + token}
    app = ema_link.create_app(hashlib.sha256(token.encode()).hexdigest())
    monkeypatch.setattr(ema_link, "SPEECH_TIMEOUT", 0.05)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            claim = asyncio.create_task(client.post(WORKER + "/claim", headers=auth))
            await asyncio.sleep(0)
            speech = asyncio.create_task(client.post("/speech", json={"text": "Süre doldu."}))
            job = (await asyncio.wait_for(claim, 2)).json()
            assert (await speech).status_code == 503
            assert (await client.post(WORKER + "/result/" + job["id"], headers=auth)).status_code == 404

    asyncio.run(exercise())
