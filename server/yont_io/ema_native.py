"""Native inference-mac speech service. Run a single worker on the private report socket."""

import io
import os
import sys
import threading
import wave
from array import array
from functools import lru_cache

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response

from .report_audio import MAX_WAV_BYTES, SpeechRequest

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
slot = threading.Lock()


@lru_cache(maxsize=1)
def model():
    # The operator primes the Hub cache during setup. Serving must work offline.
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch
    from ema_lightning import EMA

    torch.set_num_threads(2)
    return EMA(device="cpu")


def wav_bytes(text: str) -> bytes:
    speech = model().say(text)
    if speech.sample_rate != 48000 or not 0 < len(speech.audio) <= (MAX_WAV_BYTES - 44) // 2:
        raise ValueError("Invalid native EMA output")
    samples = array("h", (int(max(-1.0, min(1.0, float(value))) * 32767) for value in speech.audio))
    if sys.byteorder != "little":
        samples.byteswap()
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(speech.sample_rate)
        stream.writeframes(samples.tobytes())
    return output.getvalue()


@app.post("/speech")
def speak(body: SpeechRequest):
    if not slot.acquire(blocking=False):
        raise HTTPException(429, "EMA busy", headers={"Retry-After": "1"})
    try:
        return Response(wav_bytes(body.text), media_type="audio/wav", headers={"Cache-Control": "no-store"})
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        raise HTTPException(503, "EMA unavailable") from error
    finally:
        slot.release()
