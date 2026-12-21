import json
import sys
import unittest
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ops/lab"))
from model_relay import application  # noqa: E402


class ModelRelayTests(unittest.IsolatedAsyncioTestCase):
    async def test_optional_code_model_returns_its_slot_to_the_startup_pair(self):
        loaded = {"embedding", "generation"}
        calls = []
        release_polls = 0

        async def backend(request):
            nonlocal release_polls
            if request.url.path == "/models":
                # The router acknowledges unload before its worker has released the slot.
                if release_polls:
                    release_polls -= 1
                    if not release_polls:
                        loaded.remove("code")
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {
                                "id": name,
                                "status": {
                                    "value": "unloading"
                                    if name == "code" and release_polls
                                    else ("loaded" if name in loaded else "unloaded"),
                                    "preset": "load-on-startup = " + str(name != "code").lower(),
                                },
                            }
                            for name in ("generation", "embedding", "code")
                        ]
                    },
                )
            name = json.loads(request.content)["model"]
            calls.append((request.url.path, name))
            if request.url.path == "/models/load":
                if len(loaded) == 2:
                    loaded.remove("embedding" if "embedding" in loaded else "generation")
                loaded.add(name)
            elif request.url.path == "/models/unload":
                release_polls = 4
            else:
                return httpx.Response(200, stream=httpx.ByteStream(b'{"code":"print(12)"}'))
            return httpx.Response(200, json={"success": True})

        async with (
            httpx.AsyncClient(base_url="http://backend", transport=httpx.MockTransport(backend)) as source,
            httpx.AsyncClient(
                base_url="http://relay", transport=httpx.ASGITransport(app=application(source))
            ) as portal,
        ):
            reply = await portal.post("/v1/chat/completions", json={"model": "code", "messages": []})
            self.assertEqual(reply.json(), {"code": "print(12)"})
            self.assertEqual(loaded, {"embedding", "generation"})
            self.assertEqual(
                calls,
                [
                    ("/models/load", "code"),
                    ("/v1/chat/completions", "code"),
                    ("/models/unload", "code"),
                    ("/models/load", "embedding"),
                ],
            )

    async def test_waits_for_model_and_forwards_inference_once(self):
        calls = []
        states = iter(["unloaded", "loading", "loaded"])

        async def backend(request):
            calls.append((request.method, request.url.path))
            if request.url.path == "/models":
                return httpx.Response(
                    200, json={"data": [{"id": "local", "status": {"value": next(states)}}]}
                )
            if request.url.path == "/models/load":
                self.assertEqual(json.loads(request.content), {"model": "local"})
                return httpx.Response(200, json={"success": True})
            self.assertEqual(json.loads(request.content)["input"], ["example"])
            return httpx.Response(
                200, stream=httpx.ByteStream(b'{"data":[1]}'), headers={"Content-Type": "application/json"}
            )

        async with (
            httpx.AsyncClient(base_url="http://backend", transport=httpx.MockTransport(backend)) as source,
            httpx.AsyncClient(
                base_url="http://relay", transport=httpx.ASGITransport(app=application(source))
            ) as portal,
        ):
            reply = await portal.post("/v1/embeddings", json={"model": "local", "input": ["example"]})
            self.assertEqual(reply.json(), {"data": [1]})
            self.assertEqual(
                calls,
                [
                    ("GET", "/models"),
                    ("POST", "/models/load"),
                    ("GET", "/models"),
                    ("GET", "/models"),
                    ("POST", "/v1/embeddings"),
                ],
            )

    async def test_failed_load_does_not_submit_generation(self):
        calls = []

        async def backend(request):
            calls.append(request.url.path)
            if request.url.path == "/models":
                return httpx.Response(200, json={"data": [{"id": "local", "status": {"value": "unloaded"}}]})
            return httpx.Response(503)

        async with (
            httpx.AsyncClient(base_url="http://backend", transport=httpx.MockTransport(backend)) as source,
            httpx.AsyncClient(
                base_url="http://relay", transport=httpx.ASGITransport(app=application(source))
            ) as portal,
        ):
            reply = await portal.post("/v1/chat/completions", json={"model": "local", "messages": []})
            self.assertEqual(reply.status_code, 503)
            self.assertEqual(calls, ["/models", "/models/load"])
