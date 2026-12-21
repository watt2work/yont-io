"""Background loops survive unexpected errors, and recovery stops promptly on shutdown."""

import asyncio
import threading
import time
from contextlib import contextmanager

from yont_io import admin_operations, feedback_fde, study_worker
from yont_io.db import connect


def survives(loop, module, target, monkeypatch):
    """Fail the first call, stop on the second; return how many calls the loop made."""
    calls = []
    stop = {}

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("unexpected failure")
        stop["event"].set()
        return False

    async def drive():
        stop["event"] = asyncio.Event()
        await asyncio.wait_for(getattr(module, loop)(stop["event"]), 5)

    monkeypatch.setattr(module, target, flaky)
    monkeypatch.setattr(module, "IDLE_SECONDS", 0.01, raising=False)
    asyncio.run(drive())
    return calls


def test_scheduler_keeps_running_after_an_unexpected_error(monkeypatch):
    assert len(survives("scheduler", admin_operations, "run_due", monkeypatch)) == 2


def test_study_worker_keeps_running_after_an_unexpected_error(monkeypatch):
    assert len(survives("run", study_worker, "process_next", monkeypatch)) == 2


def test_failed_job_is_logged_not_raised(installation, monkeypatch):
    def broken(db, site):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(admin_operations, "refresh_prices", broken)
    with connect() as db:
        result = admin_operations.run_job(db, "hes-a", "pricing-import")
    assert result["state"] == "failed" and "secret" not in result["detail"]


def fake_sessions(monkeypatch, count):
    class Result:
        def fetchall(self):
            return [{"id": i} for i in range(count)]

    class Db:
        def execute(self, *args):
            return Result()

    @contextmanager
    def connection():
        yield Db()

    monkeypatch.setattr(feedback_fde, "connect", connection)


def test_resume_stops_when_asked(monkeypatch):
    fake_sessions(monkeypatch, 5)
    done = []
    stop = threading.Event()

    def generate(sid, *args):
        done.append(sid)
        stop.set()

    monkeypatch.setattr(feedback_fde, "generate", generate)
    feedback_fde.resume(stop)
    assert done == [0]


def test_resume_stops_within_its_time_bound(monkeypatch):
    fake_sessions(monkeypatch, 50)
    done = []

    def generate(sid, *args):
        done.append(sid)
        time.sleep(0.05)

    monkeypatch.setattr(feedback_fde, "generate", generate)
    began = time.monotonic()
    feedback_fde.resume(time_limit=0.12)
    assert time.monotonic() - began < 1 and 1 <= len(done) < 50
