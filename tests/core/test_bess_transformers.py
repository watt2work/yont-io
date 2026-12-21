"""İç Anadolu BESS's block transformers replay the transformer twin's traces, like Konya GES's station transformers:
each block has its own transformer, loaded by the block's charge and discharge, and the blocks' own replay, daily
records and case limits stay with the batteries."""

import math
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[2] / "ops/demo"


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.syspath_prepend(str(DEMO))
    import serve
    import storage
    import transformer

    site = next(site for site in serve.FLEET if site["id"] == "demo-bess")
    return serve, storage, transformer, site


def unit(site, unit_id):
    return next(u for u in site["units"] if u["id"] == unit_id)


def test_each_block_has_a_transformer_that_does_not_rate_the_plant(demo):
    serve, _, transformer, site = demo
    traces = transformer.SITES["demo-bess"]
    blocks = [u for u in site["units"] if u["kind"] == "battery"]
    trafos = [u for u in site["units"] if u["kind"] == "transformer"]
    assert [u["id"] for u in trafos] == [t["id"] for t in traces["transformers"]]
    assert [u["connected_to"] for u in trafos] == [b["id"] for b in blocks]
    assert all(u["attributes"]["rated_kva"] == traces["rating"]["kva"] == 3150 for u in trafos)
    assets = {a["id"]: a for a in serve.package(site)["assets"]}
    assert assets["demo-bess"]["capacity_mw"] == 10  # four 2.5 MW blocks; a transformer adds nothing
    for u in trafos:
        assert assets[u["id"]]["signals"] == [s["name"] for s in traces["signals"]]


def test_block_transformer_carries_its_block_both_ways(demo):
    """The twin ran on the fleet's own day: the transformer's current follows the block's |power|, two peaks a day."""
    serve, _, transformer, site = demo
    ticks = range(0, serve.CYCLE, transformer.STEP)
    block = unit(site, "battery-1")
    healthy = [serve.records(site, block, serve.storage.block_readings(1, t), t) for t in ticks]
    power = [abs(next(r["value"] for r in rows if r["signal"] == "active_power")) for rows in healthy]
    for k in range(1, 5):
        trafo = unit(site, f"transformer-{k}")
        current = [
            dict((n, v) for n, v, _ in serve.unit_readings(site, trafo, t))["load_current"] for t in ticks
        ]
        mean_p, mean_c = sum(power) / len(power), sum(current) / len(current)
        cov = sum((p - mean_p) * (c - mean_c) for p, c in zip(power, current, strict=True))
        spread = math.sqrt(sum((p - mean_p) ** 2 for p in power) * sum((c - mean_c) ** 2 for c in current))
        assert cov / spread > 0.95
        # 2.5 MW on 3150 kVA at 690 V: about 2.1 kA at the peaks, never above the rated 2.6 kA by much.
        assert 1800 < max(current) < 2700


def test_every_case_plays_and_the_block_transformers_are_out_of_step(demo):
    serve, _, transformer, site = demo
    traces = transformer.SITES["demo-bess"]
    names = [s["name"] for s in traces["signals"]]
    length = len(traces["transformers"][0]["traces"][0])
    verdicts = {}
    for k in range(1, 5):
        trafo = unit(site, f"transformer-{k}")
        rows = [
            r
            for t in range(0, length * transformer.STEP, transformer.STEP)
            for r in serve.records(site, trafo, serve.unit_readings(site, trafo, t), t)
        ]
        assert {row["signal"] for row in rows} == set(names)
        verdicts[k] = [row["value"] for row in rows if row["signal"] == "change_verdict"]
        assert {0, 2, 3} <= set(verdicts[k])
        assert 1 in [row["value"] for row in rows if row["signal"] == "oil_sensor_stuck"]
    assert len({tuple(v[:600]) for v in verdicts.values()}) == 4


def test_konya_ges_still_plays_its_own_station_transformers(demo):
    serve, _, transformer, _ = demo
    ges = next(site for site in serve.FLEET if site["id"] == "demo-ges")
    trafo = unit(ges, "transformer-1")
    assert serve.unit_readings(ges, trafo, 0) == transformer.readings("transformer-1", 0, "demo-ges")
    assert transformer.SITES["demo-ges"]["rating"]["kva"] == 2500


def test_daily_records_and_case_limits_stay_with_the_batteries(demo):
    serve, storage, _, site = demo
    rows = list(serve.daily_history(site, storage.DAILY_START + 2 * storage.DAY))
    assert rows and {r["equipment_id"] for r in rows} == {f"battery-{k}" for k in range(1, 5)}
    for k in range(1, 5):
        battery = unit(site, f"battery-{k}")
        assert serve.unit_readings(site, battery, 0)[:3] == storage.block_readings(k, 0)[:3]
    assert [u["id"] for u in serve.storage_blocks(site)] == [f"battery-{k}" for k in range(1, 5)]
