"""Attach correlated OTLP spans and structured Vector logs to a real yont.io HTTP request."""

import asyncio
import json
import secrets
import time

import httpx
from yont_io.main import app as application


async def app(scope, receive, send):
    if scope["type"] != "http":
        return await application(scope, receive, send)
    started = time.time_ns()
    trace_id = secrets.token_hex(16)
    span_id = secrets.token_hex(8)
    method = scope["method"]
    status = 500

    async def send_traced(message):
        nonlocal status
        if message["type"] == "http.response.start":
            status = message["status"]
            message = {
                **message,
                "headers": [*message.get("headers", []), (b"x-yont-io-trace-id", trace_id.encode())],
            }
        await send(message)

    try:
        await application(scope, receive, send_traced)
    finally:
        end = time.time_ns()
        resource = {"attributes": [{"key": "service.name", "value": {"stringValue": "yont-io-api"}}]}
        # Retain route templates and response codes only. Bodies, query strings and credentials stay local.
        route = getattr(scope.get("route"), "path", None) or "(unmatched)"
        span = {
            "traceId": trace_id,
            "spanId": span_id,
            "name": f"{method} {route}",
            "kind": 2,
            "startTimeUnixNano": str(started),
            "endTimeUnixNano": str(end),
            "status": {"code": 2 if status >= 500 else 1},
            "attributes": [{"key": "http.response.status_code", "value": {"intValue": str(status)}}],
        }
        event = {
            "trace_id": trace_id,
            "span_id": span_id,
            "route": route,
            "method": method,
            "status": status,
            "duration_ns": end - started,
            "message": "yont.io HTTP request",
        }
        async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
            results = await asyncio.gather(
                client.post(
                    "http://127.0.0.1:59318/v1/traces",
                    json={
                        "resourceSpans": [
                            {
                                "resource": resource,
                                "scopeSpans": [{"scope": {"name": "yont_io.http"}, "spans": [span]}],
                            }
                        ]
                    },
                ),
                client.post("http://127.0.0.1:59808", json=event),
                return_exceptions=True,
            )
            if any(isinstance(r, Exception) or not r.is_success for r in results):
                print(json.dumps({"telemetry_export_failure": True, "trace_id": trace_id}), flush=True)
