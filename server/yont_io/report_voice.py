"""Send an authorized report answer to EMA running natively on inference-mac."""

import asyncio
import os

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from .auth import Principal, get_principal
from .report_audio import DEFAULT_SOCKET, MAX_WAV_BYTES, SpeechRequest, check_wav
from .workspace import at_site

router = APIRouter(prefix="/reports")


@router.post("/speech")
async def speak(body: SpeechRequest, principal: Principal = Depends(get_principal)):
    at_site(principal, None)
    return await synthesize(body)


async def synthesize(body: SpeechRequest):
    path = os.environ.get("YONT_IO_EMA_SOCKET") or str(DEFAULT_SOCKET)
    # Native inference-mac, an SSH forward, or the hosted portal's private worker socket.
    transport = httpx.AsyncHTTPTransport(uds=path)
    try:
        async with asyncio.timeout(30), httpx.AsyncClient(
            transport=transport, timeout=httpx.Timeout(30, connect=2), trust_env=False
        ) as client, client.stream("POST", "http://localhost/speech", json=body.model_dump()) as upstream:
            if upstream.status_code == 429:
                raise HTTPException(429, "EMA ses motoru meşgul.", headers={"Retry-After": "1"})
            upstream.raise_for_status()
            if upstream.headers.get("content-type", "").split(";")[0] != "audio/wav":
                raise ValueError("Expected EMA WAV")
            data = bytearray()
            async for chunk in upstream.aiter_raw(64 * 1024):
                if len(data) + len(chunk) > MAX_WAV_BYTES:
                    raise ValueError("Oversized EMA WAV")
                data.extend(chunk)
        sound = bytes(data)
        check_wav(sound)
    except (httpx.HTTPError, TimeoutError, OSError, ValueError) as error:
        raise HTTPException(503, "EMA ses motoru kullanılamıyor.") from error
    return Response(sound, media_type="audio/wav", headers={"Cache-Control": "no-store"})
