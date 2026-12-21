"""The synthetic fleet's geothermal plant publishes the plant model's signals on its generator."""

from pathlib import Path

import pytest


@pytest.fixture
def fleet(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "ops/demo"))
    import geothermal
    import serve

    geothermal.LIVE.__init__()  # a fresh plant per test
    return serve, geothermal


def test_geothermal_plant_is_one_generator_carrying_every_plant_signal(fleet):
    serve, geothermal = fleet
    site = next(site for site in serve.FLEET if site["technology"] == "geothermal")
    assets = {asset["id"]: asset for asset in serve.package(site)["assets"]}
    assert assets[site["id"]]["capacity_mw"] == pytest.approx(12.3)
    generator = assets["generator-1"]
    assert generator["signals"] == list(geothermal.SIGNALS)
    assert {"active_power", "well_1_flow", "reinjection_temperature", "condenser_1_fan_speed"} <= set(
        generator["signals"]
    )

    tick = 1_765_000_000 // serve.PERIOD * serve.PERIOD
    rows = [row for t in range(tick, tick + 60, serve.PERIOD) for row in serve.readings(site, t)]
    assert {row["signal"] for row in rows} == set(geothermal.SIGNALS)
    assert all(row["equipment_id"] == "generator-1" and row["site_id"] == site["id"] for row in rows)
    power = [row["value"] for row in rows if row["signal"] == "active_power"]
    assert all(0 <= value <= 12.6 for value in power)
    # One batch of history stays within the ingest API's 1,000-record limit.
    assert len(geothermal.SIGNALS) * min(240, 1000 // len(geothermal.SIGNALS)) <= 1000


def test_geothermal_readings_repeat_after_a_restart(fleet):
    _, geothermal = fleet
    tick = 1_765_000_000 // geothermal.PERIOD * geothermal.PERIOD
    first = geothermal.LIVE.readings(tick)
    geothermal.LIVE.__init__()
    assert geothermal.LIVE.readings(tick) == first
    # An earlier tick than the kept frames starts that day again, it does not fail.
    assert geothermal.LIVE.readings(tick - 2 * 86400)


def test_geothermal_demo_alarm_has_a_threshold():
    import ast

    source = (Path(__file__).resolve().parents[2] / "ops/demo/event_rules.py").read_text()
    factors = next(
        ast.literal_eval(node.value)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "capacity_factor"
    )
    assert "geothermal" in factors


def test_geothermal_atlas_exterior_sits_on_the_scene_origin(fleet):
    """Atlas places the site GLB at the catalogue point, so both must name the same plant centre."""
    import json
    import struct

    from plants.jes.site import ANCHOR

    serve, _ = fleet
    site = next(site for site in serve.FLEET if site["technology"] == "geothermal")
    assets = {asset["id"]: asset for asset in serve.package(site)["assets"]}
    assert assets[site["id"]]["attributes"]["atlas_exterior"] == "gediz-jes"
    lon, lat = site["coordinates"]
    assert (lat, lon) == ANCHOR["jes"]
    glb = (Path(__file__).resolve().parents[2] / "web/public/plants/geothermal/gediz/site.glb").read_bytes()
    length = struct.unpack_from("<I", glb, 12)[0]
    geo = json.loads(glb[20 : 20 + length])["scenes"][0]["extras"]["geo"]
    assert tuple(geo["origin"]) == ANCHOR["jes"]
