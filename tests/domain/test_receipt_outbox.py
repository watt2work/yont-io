"""The relay's queue: an answer stays until the broker has confirmed it, and only then disappears."""

import json
import runpy
import sys
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from yont_io.config import settings
from yont_io.domain.store import connect, digest

from tests.domain.test_ingest_semantics import batch, row, single

both = pytest.mark.parametrize("send", [single, batch])
OUTBOX = "SELECT record_id,status FROM receipt_outbox ORDER BY status,record_id"


class Broker:
    def __init__(self, acks):
        self.acks, self.sent, self.serial, self.refuse = acks, [], count(1), False

    def publish(self, topic, payload, **kwargs):
        body = json.loads(payload)
        self.sent += body.get("receipts", [body])
        mid = next(self.serial)
        self.acks[mid] = SimpleNamespace(is_failure=self.refuse)
        return SimpleNamespace(mid=mid, wait_for_publish=lambda timeout: None, is_published=lambda: True)


@pytest.fixture()
def relay(databases, monkeypatch):
    monkeypatch.setenv("YONT_IO_DATABASE_URL", databases[0])
    monkeypatch.setenv("EDGE_PKI", "unused")
    monkeypatch.setenv("YONT_IO_SITE_ID", "hes-a")
    monkeypatch.setattr(sys, "argv", ["relay.py", "ingest"])
    paho = MagicMock()
    for name in ("paho", "paho.mqtt", "paho.mqtt.client"):
        monkeypatch.setitem(sys.modules, name, paho)
    module = runpy.run_path(str(Path(__file__).resolve().parents[2] / "ops/relay.py"))
    broker = Broker(module["PUBACK"])
    return SimpleNamespace(url=databases[0], broker=broker, dispatch=lambda: module["dispatch"](broker))


def drain(relay):
    return [relay.dispatch() for _ in range(3)]


@both
def test_an_answer_leaves_the_outbox_only_after_the_brokers_acknowledgement(relay, send):
    a, b = row("a"), row("b")
    with connect(relay.url) as db:
        send(db, [a, b])
    relay.broker.refuse = True
    with pytest.raises(RuntimeError, match="broker refused"):
        drain(relay)
    with connect(relay.url) as db:
        assert len(db.execute(OUTBOX).fetchall()) == 2
    relay.broker.refuse = False
    relay.broker.sent.clear()
    drain(relay)
    expected = [{**{k: r[k] for k in ("site_id", "source", "epoch", "record_id", "revision")}, "digest": digest(r),
                 "result": "accepted"} for r in (a, b)]
    assert relay.broker.sent == expected
    with connect(relay.url) as db:
        assert db.execute(OUTBOX).fetchall() == []
        delivered = db.execute("SELECT status,pending FROM measurement_receipts").fetchall()
        assert delivered == [{"status": "accepted", "pending": False}] * 2
        # The source never saw the answer and sends the record again: it gets the same answer again.
        assert send(db, [a])[0]["result"] == "duplicate"
        assert send(db, [{**b, "value": 1.0}])[0]["result"] == "conflict"
    relay.broker.sent.clear()
    drain(relay)
    assert relay.broker.sent == [expected[0], {**expected[1], "digest": digest({**b, "value": 1.0}), "result": "conflict"}]
    assert drain(relay) == [False] * 3


@both
def test_a_repeat_during_delivery_is_answered_again(relay, send):
    """The repeat waits for the delivery in progress and queues a new answer instead of vanishing with the old one."""
    from threading import Thread

    with connect(relay.url) as db:
        send(db, [row("a")])
    threads = []
    publish = relay.broker.publish

    def slow(topic, payload, **kwargs):
        def repeat():
            with connect(relay.url) as db:
                send(db, [row("a")])

        threads.append(Thread(target=repeat))
        threads[-1].start()
        threads[-1].join(1)
        assert threads[-1].is_alive(), "the repeat has to wait for the delivery"
        return publish(topic, payload, **kwargs)

    relay.broker.publish = slow
    drain(SimpleNamespace(dispatch=lambda: relay.dispatch() if not threads else None))
    threads[0].join(20)
    with connect(relay.url) as db:
        assert db.execute(OUTBOX).fetchall() == [{"record_id": "a", "status": "accepted"}]


@both
def test_an_installation_without_a_relay_queues_nothing(databases, send, monkeypatch):
    monkeypatch.setattr(settings, "receipt_outbox", False)
    with connect(databases[0]) as db:
        assert [r["result"] for r in send(db, [row("a"), row("b")])] == ["accepted"] * 2
        assert send(db, [row("a")])[0]["result"] == "duplicate"
        assert send(db, [row("a", value=0.5)])[0]["result"] == "conflict"
        assert db.execute(OUTBOX).fetchall() == []


def test_the_relay_refuses_to_run_without_its_outbox(relay, monkeypatch):
    monkeypatch.setattr(settings, "receipt_outbox", False)
    with pytest.raises(SystemExit, match="YONT_IO_RECEIPT_OUTBOX"):
        runpy.run_path(str(Path(__file__).resolve().parents[2] / "ops/relay.py"), run_name="__main__")


def test_the_relay_waits_for_a_historian_that_is_still_being_copied(relay, monkeypatch):
    from yont_io.domain import upgrade

    monkeypatch.setattr(upgrade, "switched", lambda db: False)
    with pytest.raises(SystemExit, match="carried over"):
        runpy.run_path(str(Path(__file__).resolve().parents[2] / "ops/relay.py"), run_name="__main__")


def test_outbox_setting_is_on_unless_switched_off(monkeypatch):
    from yont_io.config import Settings

    monkeypatch.delenv("YONT_IO_RECEIPT_OUTBOX", raising=False)
    assert Settings().receipt_outbox
    monkeypatch.setenv("YONT_IO_RECEIPT_OUTBOX", "0")
    assert not Settings().receipt_outbox
    compose = (Path(__file__).resolve().parents[2] / "compose.yaml").read_text(encoding="utf-8")
    assert 'YONT_IO_RECEIPT_OUTBOX: "${YONT_IO_RECEIPT_OUTBOX:-0}"' in compose
