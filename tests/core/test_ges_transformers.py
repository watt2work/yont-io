"""Konya GES's inverter-station transformers replay the transformer twin's traces: their measurements and the twin's
own results (hot spot, ageing, what changed), so the Plants view and the history show every case."""

import math
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[2] / "ops/demo"


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.syspath_prepend(str(DEMO))
    import serve
    import transformer

    site = next(site for site in serve.FLEET if site["id"] == "demo-ges")
    return serve, transformer, site


def station_rows(serve, site, ticks, unit_id):
    unit = next(u for u in site["units"] if u["id"] == unit_id)
    return [row for tick in ticks for row in serve.records(site, unit, serve.unit_readings(site, unit, tick), tick)]


def test_konya_ges_has_station_transformers_that_do_not_rate_the_plant(demo):
    serve, transformer, site = demo
    stations = [u for u in site["units"] if u["kind"] == "transformer"]
    assert [u["id"] for u in stations] == [t["id"] for t in transformer.TRACES["transformers"]]
    assert all(u["connected_to"] == "generator-1" for u in stations)
    assert all(u["attributes"]["rated_kva"] == transformer.TRACES["rating"]["kva"] for u in stations)
    assets = {a["id"]: a for a in serve.package(site)["assets"]}
    # A transformer carries the plant's power; it adds nothing to the plant's rating.
    assert assets["demo-ges"]["capacity_mw"] == 40
    for u in stations:
        assert assets[u["id"]]["signals"] == [s["name"] for s in transformer.TRACES["signals"]]


def test_transformer_load_follows_the_plant(demo):
    """The twin ran on the fleet's own day: the station carries its share of the plant's power, none at night."""
    serve, transformer, site = demo
    generator = next(u for u in site["units"] if u["id"] == "generator-1")
    ticks = range(0, serve.CYCLE, transformer.STEP)
    power = [dict((n, v) for n, v, _ in serve.unit_readings(site, generator, t))["active_power"] for t in ticks]
    for unit_id in ("transformer-1", "transformer-2", "transformer-3"):
        load = {row["source_time"]: row["value"] for row in station_rows(serve, site, ticks, unit_id)
                if row["signal"] == "load_current"}
        current = list(load.values())
        night = [c for t, c in zip(ticks, current, strict=True) if math.sin(math.tau * t / serve.CYCLE) < -0.2]
        assert max(night) < 0.05 * max(current)
        mean_p, mean_c = sum(power) / len(power), sum(current) / len(current)
        cov = sum((p - mean_p) * (c - mean_c) for p, c in zip(power, current, strict=True))
        spread = math.sqrt(sum((p - mean_p) ** 2 for p in power) * sum((c - mean_c) ** 2 for c in current))
        assert cov / spread > 0.95


def test_every_case_plays_and_the_stations_are_out_of_step(demo):
    serve, transformer, site = demo
    names = [s["name"] for s in transformer.TRACES["signals"]]
    length = transformer.LENGTH * transformer.STEP
    verdicts = {}
    for unit_id in ("transformer-1", "transformer-2", "transformer-3"):
        rows = station_rows(serve, site, range(0, length, transformer.STEP), unit_id)
        assert {row["signal"] for row in rows} == set(names)
        assert all(row["unit"] for row in rows)
        verdicts[unit_id] = [row["value"] for row in rows if row["signal"] == "change_verdict"]
        stuck = [row["value"] for row in rows if row["signal"] == "oil_sensor_stuck"]
        # No change, cooling degrading and a drifting sensor all occur; a frozen sensor is flagged.
        assert {0, 2, 3} <= set(verdicts[unit_id])
        assert 1 in stuck
    # At any moment the three stations are in different parts of the schedule.
    assert len({tuple(v[:600]) for v in verdicts.values()}) == 3


def test_a_withheld_twin_value_sends_no_record(demo):
    """While the oil sensor is frozen the twin has no estimate: the channel is left without a sample, not filled."""
    serve, transformer, site = demo
    for unit in transformer.TRACES["transformers"]:
        for step in range(transformer.LENGTH):
            rows = transformer.readings(unit["id"], step * transformer.STEP)
            assert all(value is not None for _, value, _ in rows)


def test_trace_steps_line_up_with_the_fleet_day(demo):
    serve, transformer, _ = demo
    assert transformer.TRACES["cycleS"] == serve.CYCLE
    assert serve.CYCLE % transformer.STEP == 0
    steps_a_day = serve.CYCLE // transformer.STEP
    assert transformer.LENGTH % steps_a_day == 0
    assert all(offset % steps_a_day == 0 for offset in transformer.TRACES["offsets"])


def test_first_start_installs_generation_and_battery_limits_only(demo, monkeypatch):
    from unittest.mock import Mock

    import event_rules

    serve, _, site = demo
    db = Mock()
    db.execute.return_value.fetchone.return_value = {"site_id": site["id"], "instance_id": site["id"]}
    install = Mock()
    monkeypatch.setattr(event_rules, "_install_rule", install)
    event_rules.install_demo_events(db, site, serve.SOURCE, serve.CYCLE)
    assert [(call.args[2], call.args[4]) for call in install.call_args_list] == [
        ("generator-1", "active_power"),
        ("battery-1", "state_of_charge"),
    ]
