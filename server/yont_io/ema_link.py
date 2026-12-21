"""Hand one authorized report at a time to the outbound inference-mac worker."""

import asyncio
import hashlib
import hmac
import os
import time
from dataclasses import dataclass
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response

from .report_audio import MAX_WAV_BYTES, SpeechRequest, check_wav

WORKER_PATH = "/api/v1/report-voice/worker"
POLL_TIMEOUT = 15
SPEECH_TIMEOUT = 27


@dataclass
class Job:
    id: str
    text: str
    reply: asyncio.Future[Response]
    claimed: bool = False


def create_app(verifier: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    available = asyncio.Event()
    active: Job | None = None
    last_poll: float | None = None

    async def authenticate(request: Request):
        scheme, _, key = request.headers.get("authorization", "").partition(" ")
        digest = hashlib.sha256(key.encode()).hexdigest()
        if scheme.lower() != "bearer" or not key or not hmac.compare_digest(digest, verifier):
            raise HTTPException(401)

    # Only the facility APIs can reach this path through the private socket.
    @app.post("/speech")
    async def speech(body: SpeechRequest):
        nonlocal active
        if active is not None:
            raise HTTPException(429, headers={"Retry-After": "1"})
        if last_poll is None or time.monotonic() - last_poll > 2 * POLL_TIMEOUT:
            raise HTTPException(503)
        active = Job(uuid4().hex, body.text, asyncio.get_running_loop().create_future())
        available.set()
        try:
            return await asyncio.wait_for(active.reply, SPEECH_TIMEOUT)
        except TimeoutError as error:
            raise HTTPException(503) from error
        finally:
            active = None
            available.clear()

    @app.post(WORKER_PATH + "/claim", dependencies=[Depends(authenticate)])
    async def claim():
        nonlocal last_poll
        last_poll = time.monotonic()
        try:
            await asyncio.wait_for(available.wait(), POLL_TIMEOUT)
        except TimeoutError:
            return Response(status_code=204)
        if active is None or active.claimed:
            return Response(status_code=204)
        active.claimed = True
        available.clear()
        return {"id": active.id, "text": active.text}

    @app.post(WORKER_PATH + "/result/{job_id}", dependencies=[Depends(authenticate)])
    async def result(job_id: str, request: Request, status: int = 200):
        job = active
        if job is None or job.id != job_id or not job.claimed or job.reply.done():
            raise HTTPException(404)
        if status in (429, 503):
            job.reply.set_result(Response(status_code=status))
            return Response(status_code=204)
        data = bytearray()
        try:
            if status != 200 or request.headers.get("content-type") != "audio/wav":
                raise ValueError("Expected WAV")
            async for chunk in request.stream():
                if len(data) + len(chunk) > MAX_WAV_BYTES:
                    raise ValueError("Oversized WAV")
                data.extend(chunk)
            sound = bytes(data)
            check_wav(sound)
        except ValueError as error:
            if not job.reply.done():
                job.reply.set_result(Response(status_code=503))
            raise HTTPException(422) from error
        if job.reply.done():
            raise HTTPException(404)
        job.reply.set_result(Response(sound, media_type="audio/wav", headers={"Cache-Control": "no-store"}))
        return Response(status_code=204)

    return app


app = create_app(os.environ.get("YONT_IO_EMA_MAC_VERIFIER", ""))
