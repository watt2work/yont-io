"""JES case: a production well's flow drops. The four causes must leave signatures that the well's
own records tell apart when the low-flow alarm opens (plants/jes/cases.py)."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from plants.jes import JesPlant
from plants.jes import calibration as c
from plants.jes.cases import CAUSES, build, confusion, draw, features, first_look, label, packet

T0 = datetime(2026, 4, 1, tzinfo=UTC)


def value(samples, equipment, signal):
    return next(s.value for s in samples if s.equipment_id == equipment and s.signal == signal)


def quiet_plant(seed=5):
    plant = JesPlant.preset("jes", T0, seed=seed)
    plant.operator.next_trip = T0 + timedelta(days=365)
    for w in plant.wells:
        w.next_upset = T0 + timedelta(days=365)
    return plant


def run_days(plant, days, before=None):
    out = None
    for k in range(int(days * 144)):
        at = T0 + timedelta(minutes=10 * k)
        if before:
            before(plant, at)
        out = plant.step(at, 600)
    return out


@pytest.fixture(scope="module")
def runs():
    return build(24, seed=3)


def test_a_stopped_inhibitor_narrows_only_that_bore():
    clean = run_days(quiet_plant(), 3.5)  # same seed and time: the wander is the same
    plant = quiet_plant()
    plant.wells[1].inhibitor, plant.wells[1].scaling_rate = 0.0, 0.05
    scaled = run_days(plant, 3.5)
    assert value(scaled, "well-2", "inhibitor_dosing") == 0.0
    assert value(clean, "well-2", "inhibitor_dosing") == pytest.approx(c.INHIBITOR_DOSING_DESIGN, rel=0.1)
    assert plant.wells[1].scaling == pytest.approx(0.05 * 3.5, rel=0.01)
    assert value(scaled, "well-2", "flow") < 0.88 * value(clean, "well-2", "flow")
    # a narrower bore delivers less at the same choke: the pressure falls with the flow
    assert value(scaled, "well-2", "wellhead_pressure") < value(clean, "well-2", "wellhead_pressure") - 1.0
    for other in ("well-1", "well-3"):
        assert value(scaled, other, "flow") == pytest.approx(value(clean, other, "flow"), rel=1e-9)
    # the scale stays when dosing resumes
    plant.wells[1].inhibitor = 1.0
    left = plant.wells[1].scaling
    run_days(plant, 0.5)
    assert plant.wells[1].scaling == left


def test_interference_takes_every_well_down_together():
    clean = run_days(quiet_plant(), 0.5)
    plant = quiet_plant()
    plant.interference = 0.25
    hit = run_days(plant, 0.5)
    for k in (1, 2, 3):
        assert value(hit, f"well-{k}", "flow") < 0.85 * value(clean, f"well-{k}", "flow")
        assert value(hit, f"well-{k}", "wellhead_pressure") < value(clean, f"well-{k}", "wellhead_pressure")
    assert value(hit, "brine-1", "supply_flow") < 0.85 * value(clean, "brine-1", "supply_flow")


def test_episodes_are_balanced_and_repeatable():
    drawn = [draw(n, seed=9) for n in range(8)]
    assert [e.cause for e in drawn] == list(CAUSES) * 2
    assert drawn == [draw(n, seed=9) for n in range(8)]
    assert all(0 <= e.lead_hours <= 72 for e in drawn)
    assert all(e.well is None for e in drawn if e.cause == "field")


def test_every_episode_opens_the_alarm_after_its_cause(runs):
    for run in runs:
        assert run.alarm_at is not None, run.episode
        assert run.alarm_at >= run.episode.start, run.episode
        if run.episode.well is not None:
            assert run.alarm_well == run.episode.well


def test_the_first_look_never_names_a_wrong_cause(runs):
    table = confusion(runs)
    for cause, row in table.items():
        wrong = {got: n for got, n in row.items() if got not in (cause, "unresolved")}
        assert not wrong, (cause, row)
    right = sum(row.get(cause, 0) for cause, row in table.items())
    assert right >= 0.9 * len(runs), table


def test_the_wellhead_pressure_is_always_read_first(runs):
    for run in runs:
        cause, trail = first_look(features(run), f"well-{run.alarm_well}")
        assert trail[0] == f"well-{run.alarm_well}/wellhead_pressure"
        if cause in ("choke", "flowmeter"):
            assert trail[1] == "brine-1/supply_flow"


def test_a_meter_fault_leaves_the_brine_flow_and_the_pressure_where_they_were(runs):
    for run in runs:
        f = features(run)
        if run.episode.cause == "flowmeter":
            assert abs(f.plant_flow_change) < 0.06 and f.meter_gap_change > 0.05
        else:
            assert abs(f.meter_gap_change) < 0.05


def test_the_packet_has_the_readings_but_not_the_answer(runs):
    for run in runs:
        p = packet(run)
        text = json.dumps(p)
        for secret in ("cause", "severity", "scaling", "remaining", "interference", run.episode.cause):
            assert secret not in text, secret
        ids = [r["id"] for r in p["readings"]]
        assert len(ids) == len(set(ids)) == 2 * (3 * 4 + 2)
        assert p["alarm"]["equipment_id"] == f"well-{run.alarm_well}"
        assert p["readings"][0]["equipment_id"] == p["alarm"]["equipment_id"]
        onset = -(run.alarm_at - run.episode.start).total_seconds()
        reference_end = p["readings"][0]["time"]
        assert reference_end <= onset
        answer = label(run)
        assert answer["cause"] == run.episode.cause and answer["first_record"].endswith("wellhead_pressure")
