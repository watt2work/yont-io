"""Signal definitions: what a signal means, revisioned and readable as of any known time."""

from datetime import UTC, datetime

import pytest
from fastapi import HTTPException
from yont_io.auth import Principal
from yont_io.config import settings
from yont_io.domain.api import SignalDefinition, dictionary, record_signal
from yont_io.domain.store import connect

FDE = Principal("fde-1", "FDE", frozenset({"fde"}), frozenset({"hes-a"}))
ANALYST = Principal("reader", "Reader", frozenset({"analyst"}), frozenset({"hes-a"}))


def definition(**changes):
    body = {
        "site_id": "hes-a",
        "equipment_id": "generator-1",
        "signal": "bearing_temperature",
        "revision": 1,
        "kind": "measured",
        "unit": "°C",
        "description_tr": "Yatak sıcaklığı",
        "description_en": "Bearing temperature",
        "normal_low": 20.0,
        "normal_high": 50.0,
        "document": "plants/hes/model.py#catalog (hes-a)",
        "valid_from": datetime(2020, 1, 1, tzinfo=UTC),
    }
    return SignalDefinition(**(body | changes))


def test_signal_definitions_are_revisioned_and_known_at_reproducible(databases, monkeypatch):
    primary, _ = databases
    monkeypatch.setattr(settings, "database_url", primary)

    first = record_signal(definition(), FDE)
    assert first["author"] == "fde-1" and first["revision"] == 1
    with pytest.raises(HTTPException) as stale:
        record_signal(definition(), FDE)
    assert stale.value.status_code == 409
    with connect(primary) as db:
        known = db.execute("SELECT clock_timestamp() AS at").fetchone()["at"]
    record_signal(definition(revision=2, normal_high=55.0), FDE)

    now = dictionary("hes-a", "generator-1", None, None, ANALYST)["signals"]
    assert [(s["signal"], s["revision"], s["normal_high"]) for s in now] == [("bearing_temperature", 2, 55.0)]
    before = dictionary("hes-a", "generator-1", None, known, ANALYST)["signals"]
    assert before[0]["revision"] == 1 and before[0]["normal_high"] == 50.0

    record_signal(
        definition(
            signal="unit_state",
            kind="state",
            unit="state",
            normal_low=None,
            normal_high=None,
            states={"stopped": 0, "running": 2},
        ),
        FDE,
    )
    state = next(
        s
        for s in dictionary("hes-a", "generator-1", None, None, ANALYST)["signals"]
        if s["signal"] == "unit_state"
    )
    assert state["states"] == {"stopped": 0, "running": 2}


def test_signal_definitions_need_fde_and_consistent_kind(databases, monkeypatch):
    primary, _ = databases
    monkeypatch.setattr(settings, "database_url", primary)
    with pytest.raises(HTTPException) as forbidden:
        record_signal(definition(), ANALYST)
    assert forbidden.value.status_code == 403
    for bad in (
        definition(kind="derived"),  # no derivation
        definition(kind="state"),  # no state codes
        definition(normal_low=60.0),  # inverted range
    ):
        with pytest.raises(HTTPException) as invalid:
            record_signal(bad, FDE)
        assert invalid.value.status_code == 422
