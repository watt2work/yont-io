"""Route portal HTTP through the private llama.cpp socket, waiting for CPU model changes."""

import argparse
import asyncio
import json
import logging
import re
from contextlib import asynccontextmanager, nullcontext

import httpx
import uvicorn
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse

INFERENCE = {"/v1/embeddings", "/v1/chat/completions", "/v1/completions"}
HOP_HEADERS = {
    b"connection",
    b"keep-alive",
    b"proxy-authenticate",
    b"proxy-authorization",
    b"te",
    b"trailer",
    b"transfer-encoding",
    b"upgrade",
}


def headers_for_peer(headers):
    excluded = HOP_HEADERS | {v.strip().lower().encode() for v in headers.get("connection", "").split(",")}
    return [(name, value) for name, value in headers.raw if name.lower() not in excluded]


async def inventory(client):
    response = await client.get("/models")
    response.raise_for_status()
    return {row["id"]: row["status"] for row in response.json()["data"]}


async def ensure_loaded(client, name, state):
    # The router can finish loading a model while the original inference request is still waiting.
    # Use its explicit load operation, then submit the real inference exactly once.
    async with asyncio.timeout(90):
        while state == "unloading":
            await asyncio.sleep(0.25)
            state = (await inventory(client))[name]["value"]
        if state == "loaded":
            return
        if state != "loading":
            (await client.post("/models/load", json={"model": name})).raise_for_status()
        while (await inventory(client))[name]["value"] != "loaded":
            await asyncio.sleep(0.25)


@asynccontextmanager
async def selected_model(client, name):
    models = await inventory(client)
    if name not in models:
        yield
        return
    preferred = [
        key
        for key, status in models.items()
        if re.search(r"^load-on-startup\s*=\s*true\s*$", status.get("preset", ""), re.MULTILINE)
    ]
    try:
        await ensure_loaded(client, name, models[name]["value"])
        yield
    finally:
        if preferred and name not in preferred:
            # A code model borrows a slot from document search or answer generation.
            try:
                async with asyncio.timeout(120):
                    (await client.post("/models/unload", json={"model": name})).raise_for_status()
                    states = await inventory(client)
                    while states[name]["value"] != "unloaded":
                        await asyncio.sleep(0.25)
                        states = await inventory(client)
                    # A load can evict a previously observed worker. Check the whole pair after each load.
                    while missing := next(
                        (key for key in preferred if states[key]["value"] != "loaded"), None
                    ):
                        await ensure_loaded(client, missing, states[missing]["value"])
                        states = await inventory(client)
            except (httpx.HTTPError, TimeoutError) as exc:
                logging.getLogger("uvicorn.error").warning(
                    "Could not restore startup model pair: %s", type(exc).__name__
                )


def application(client):
    turn = asyncio.Lock()

    async def proxy(scope, receive, send):
        request = Request(scope, receive)
        body = await request.body()
        model = None
        if request.method == "POST" and request.url.path in INFERENCE:
            try:
                payload = json.loads(body)
            except (ValueError, UnicodeDecodeError):
                payload = None
            if isinstance(payload, dict) and isinstance(payload.get("model"), str):
                model = payload["model"]
        # Keep the selected model while its response streams, including when another task arrives.
        async with turn if model else nullcontext():
            path = scope["raw_path"] + (b"?" + scope["query_string"] if scope["query_string"] else b"")
            url = client.base_url.copy_with(raw_path=path)
            response_started = False
            try:
                async with selected_model(client, model) if model else nullcontext():
                    query = client.build_request(
                        request.method, url, content=body, headers=headers_for_peer(request.headers)
                    )
                    upstream = await client.send(query, stream=True)
                    try:
                        response = StreamingResponse(upstream.aiter_raw(), status_code=upstream.status_code)
                        response.raw_headers = headers_for_peer(upstream.headers)
                        response_started = True
                        await response(scope, receive, send)
                    finally:
                        await upstream.aclose()
            except (httpx.HTTPError, TimeoutError) as exc:
                if response_started:
                    raise
                route = (
                    exc.request.url.path
                    if isinstance(exc, httpx.RequestError | httpx.HTTPStatusError)
                    else "model preparation"
                )
                status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
                logging.getLogger("uvicorn.error").warning(
                    "Model gateway %s on %s (upstream status %s)", type(exc).__name__, route, status
                )
                await JSONResponse({"error": "Private model service unavailable"}, status_code=503)(
                    scope, receive, send
                )
                return

    return proxy


async def serve(socket, port):
    async with httpx.AsyncClient(
        base_url="http://localhost",
        transport=httpx.AsyncHTTPTransport(uds=socket),
        timeout=httpx.Timeout(120.0, connect=5.0),
        trust_env=False,
    ) as client:
        config = uvicorn.Config(
            application(client),
            host="127.0.0.1",
            port=port,
            lifespan="off",
            interface="asgi3",
            ws="none",
            access_log=False,
        )
        await uvicorn.Server(config).serve()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18601)
    parser.add_argument("--socket", required=True)
    args = parser.parse_args()
    asyncio.run(serve(args.socket, args.port))
