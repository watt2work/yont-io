"""The storage plant's case setup runs beside the live portal and can never hold it back or stop it."""

import contextlib
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[2] / "ops/demo"


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.syspath_prepend(str(DEMO))
    import serve

    site = next(site for site in serve.FLEET if site["technology"] == "storage")
    return serve, site


def test_a_failing_setup_is_logged_and_never_raised(demo, monkeypatch):
    serve, site = demo

    def broken(*args, **kwargs):
        raise RuntimeError("database refused")

    printed = []
    monkeypatch.setattr(serve, "send", broken)
    monkeypatch.setattr("builtins.print", lambda *args, **kwargs: printed.append(" ".join(map(str, args))))
    serve.storage_setup(site, "postgresql://unused", "http://unused", "token", site["id"])
    assert any("storage setup incomplete after RuntimeError" in line for line in printed)


def test_setup_sends_the_history_first_and_installs_the_limits_over_it(demo, monkeypatch):
    serve, site = demo
    events, batches, installed = [], [], []
    monkeypatch.setattr(serve.psycopg, "connect", lambda dsn: contextlib.nullcontext("db"))

    def install(db, site_, source, since):
        events.append("limits")
        installed.append(since)

    def send(client, url, token, key, rows, live=False):
        events.append("history")
        batches.append(rows)

    monkeypatch.setattr(serve, "install_storage_events", install)
    monkeypatch.setattr(serve, "send", send)
    monkeypatch.setattr(serve.time, "time", lambda: 1_765_000_000)
    serve.storage_setup(site, "postgresql://unused", "http://unused", "token", site["id"])
    # A rule judges only what is stored when it is created: every batch must precede the install, exactly once.
    assert events.count("limits") == 1 and events[-1] == "limits" and events.count("history") == len(batches)
    assert batches and all(0 < len(rows) <= 1000 for rows in batches)
    begun = 1_765_000_000 // serve.PERIOD * serve.PERIOD
    assert installed == [serve.datetime.fromtimestamp(begun - serve.replay_seconds(site), serve.UTC)]
    times = [row["source_time"] for rows in batches for row in rows if row["signal"] == "active_power"]
    first = serve.datetime.fromtimestamp(begun - serve.replay_seconds(site), serve.UTC).isoformat()
    # The live run covers the last synthetic day itself; the setup sends the case schedule before it.
    assert times[0] == first and max(times) < serve.datetime.fromtimestamp(begun - serve.CYCLE, serve.UTC).isoformat()
    daily = sorted(row["source_time"] for rows in batches for row in rows if row["signal"] == "state_of_health")
    assert daily and daily[0].startswith("2025-06-01")


def test_the_live_run_never_waits_for_the_storage_setup():
    source = (DEMO / "serve.py").read_text(encoding="utf-8")
    gateway = source.index('spawn("gateway"')
    # Nothing storage-specific runs in the start-up loop before the gateway opens.
    assert "install_storage_events" not in source[source.index("def run("):gateway]
    assert "daily_history(" not in source[source.index("def run("):gateway]
    assert source.index("storage_setup, args=") > gateway
