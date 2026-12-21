"""The hosted portal waits for its child APIs as long as YONT_IO_API_WAIT_SECONDS allows (default 180 s)."""

from pathlib import Path

import httpx
import pytest


class _Alive:
    def poll(self):
        return None


class _NeverReady:
    def get(self, url):
        raise httpx.ConnectError("not up")


def _serve(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "ops/demo"))
    import serve

    return serve


def test_wait_default_is_three_minutes(monkeypatch):
    serve = _serve(monkeypatch)
    assert serve.api_wait_seconds({}) == 180
    assert serve.api_wait_seconds({"YONT_IO_API_WAIT_SECONDS": "bogus"}) == 180
    assert serve.api_wait_seconds({"YONT_IO_API_WAIT_SECONDS": "-5"}) == 180
    assert serve.api_wait_seconds({"YONT_IO_API_WAIT_SECONDS": "45"}) == 45


def test_wait_api_times_out_after_the_configured_budget(monkeypatch):
    serve = _serve(monkeypatch)
    monkeypatch.setenv("YONT_IO_API_WAIT_SECONDS", "0.5")
    with pytest.raises(RuntimeError, match="readiness timed out"):
        serve.wait_api(_NeverReady(), "http://127.0.0.1:1", _Alive())


def test_wait_api_returns_once_ready(monkeypatch):
    serve = _serve(monkeypatch)

    class Ready:
        def get(self, url):
            return httpx.Response(200)

    serve.wait_api(Ready(), "http://127.0.0.1:1", _Alive(), timeout=1)
