"""Structured JSON logging, request ids and the access log.

Every record is one JSON line carrying the request id of the request that produced it. The access log
records method, path (never the query string), status and duration. Sign-in codes, tokens and cookies are
never part of a record: the mailer logs error classes only, query strings are not logged, and the
formatter masks anything that still looks like a credential.
"""

import contextvars
import json
import logging
import re
import sys
import time
from datetime import datetime, timezone
from uuid import uuid4

import psycopg
from psycopg_pool import PoolTimeout, TooManyRequests
from starlette.requests import Request
from starlette.responses import JSONResponse

request_id_var = contextvars.ContextVar("yont_io_request_id", default=None)
REQUEST_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,63}$")
HEADER = "X-Request-ID"
QUIET_PATHS = ("/health/live", "/health/ready")
SECRET_PATHS = re.compile(r"^(/artifact-view/)[^/]+")
SECRET_TEXT = re.compile(
    r"(?i)((?:authorization|cookie|set-cookie|password|passwd|secret|token|code|refresh_token|access_token"
    r"|client_secret)[\"']?\s*[:=]\s*[\"']?(?:bearer\s+)?)[^\s\"',;&}]+"
)
HANDLER_MARK = "_yont_io_json_handler"
access_log = logging.getLogger("yont_io.access")
error_log = logging.getLogger("yont_io.error")


def new_request_id(incoming=None):
    """The caller's id when it is a plain token of 8 to 64 characters, else a fresh one."""
    return incoming if incoming and REQUEST_ID.fullmatch(incoming) else uuid4().hex


def mask(text):
    return SECRET_TEXT.sub(r"\1***", text)


def public_error(exc):
    if isinstance(exc, (PoolTimeout, TooManyRequests)):
        return 503, "Veritabanı bağlantısı zamanında alınamadı."
    if isinstance(exc, psycopg.errors.QueryCanceled):
        return 503, "Sorgu zaman sınırını aştı. Daha kısa bir aralık seçin."
    if isinstance(exc, psycopg.DatabaseError):
        return 500, "Veritabanı işlemi tamamlanamadı."
    return 500, "Beklenmeyen sunucu hatası."


class BodyLimit:
    """ASGI middleware: refuse a request body above its limit before anything parses it.

    A body without a declared length is cut off at the limit, which the framework reports as an unreadable body.
    """

    DEFAULT = 2 * 1024 * 1024
    LIMITS = (
        ("/api/v1/session", 256 * 1024),
        ("/api/v1/santralpilot", 256 * 1024),
        ("/api/v1/explorer/tags/import", 8 * 1024 * 1024),
        ("/api/v1/explorer/alarms/import", 8 * 1024 * 1024),
        ("/api/v1/feedback/blobs/", 16 * 1024 * 1024),  # reads its stream with the same limit
    )

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = next((size for prefix, size in self.LIMITS if scope["path"].startswith(prefix)), self.DEFAULT)
        length = next((value for key, value in scope["headers"] if key == b"content-length"), b"0")
        if not length.isdigit() or len(length) > 12 or int(length) > limit:
            response = JSONResponse({"detail": "İstek çok büyük."}, 413, {"Connection": "close"})
            return await response(scope, receive, send)
        received = 0

        async def limited():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise ValueError("Request body above its limit")
            return message

        await self.app(scope, limited, send)


class JsonFormatter(logging.Formatter):
    """One JSON object per line: time, level, logger, message, request id and any `extra` fields."""

    STANDARD = frozenset(vars(logging.LogRecord("", 0, "", 0, "", (), None))) | {"message", "asctime", "taskName"}

    def format(self, record):
        entry = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": mask(record.getMessage()),
        }
        request_id = request_id_var.get()
        if request_id:
            entry["request_id"] = request_id
        for key, value in record.__dict__.items():
            if key not in self.STANDARD and not key.startswith("_"):
                entry[key] = value if isinstance(value, (int, float, bool, type(None))) else mask(str(value))
        if record.exc_info:
            entry["exc"] = mask(self.formatException(record.exc_info))
        return json.dumps(entry, ensure_ascii=False, default=str)


def configure_logging(level="INFO", stream=None):
    """Install the JSON handler on the root logger (idempotent) and route uvicorn through it."""
    root = logging.getLogger()
    root.handlers = [h for h in root.handlers if not getattr(h, HANDLER_MARK, False)]
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(JsonFormatter())
    setattr(handler, HANDLER_MARK, True)
    root.addHandler(handler)
    root.setLevel(level.upper() if level.upper() in logging._nameToLevel else "INFO")
    for name in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = True
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)  # their INFO lines carry full request URLs
    logging.getLogger("uvicorn.access").disabled = True  # the access log below replaces it (no query strings)


class RequestContext:
    """ASGI middleware: request id in and out, one access log line per request."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        incoming = next((v.decode("latin-1") for k, v in scope["headers"] if k == b"x-request-id"), None)
        request_id = new_request_id(incoming)
        token = request_id_var.set(request_id)
        started, status = time.perf_counter(), 500

        async def send_with_id(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", [])
                message["headers"] = [(k, v) for k, v in message["headers"] if k.lower() != b"x-request-id"]
                message["headers"].append((HEADER.lower().encode(), request_id.encode()))
            await send(message)

        responding = False

        async def tracked(message):
            nonlocal responding
            responding = responding or message["type"] == "http.response.start"
            await send_with_id(message)

        try:
            await self.app(scope, receive, tracked)
        except Exception as exc:
            # Answer here, inside the request context, so the response carries the request id and the traceback
            # is logged with it (Starlette's outer handler would respond without either).
            error_log.exception("unhandled error")
            if responding:
                raise
            error_status, detail = public_error(exc)
            body = json.dumps({"detail": detail}, ensure_ascii=False).encode()
            headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                       (b"cache-control", b"no-store")]
            await send_with_id({"type": "http.response.start", "status": error_status, "headers": headers})
            await send_with_id({"type": "http.response.body", "body": body})
        finally:
            self.log(scope, status, (time.perf_counter() - started) * 1000)
            request_id_var.reset(token)

    @staticmethod
    def log(scope, status, millis):
        from .auth import client_ip  # late: auth imports the settings module this one must not depend on

        path = SECRET_PATHS.sub(r"\1***", scope["path"])
        principal = scope.get("state", {}).get("principal")
        fields = {
            "method": scope["method"],
            "path": path,
            "status": status,
            "duration_ms": round(millis, 1),
            "client": client_ip(Request(scope)),
        }
        if principal is not None:
            fields["subject"] = principal.subject
        level = logging.ERROR if status >= 500 else logging.DEBUG if path in QUIET_PATHS else logging.INFO
        access_log.log(level, "%s %s %s", scope["method"], path, status, extra=fields)
