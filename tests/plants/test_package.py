from datetime import UTC, datetime

from plants.hes import HesPlant

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def test_package_registers_every_simulated_equipment_for_the_source():
    plant = HesPlant.preset("hes-a", T0)
    package = plant.package("sim")
    assets = {a["id"]: a for a in package["assets"]}
    emitted = {s.equipment_id for s in plant.step(T0, 600)}
    sim = next(s for s in package["sources"] if isinstance(s, dict))
    assert sim == {"id": "sim", "equipment_ids": sorted(emitted)}
    assert emitted | {"hes-a", "control-1"} == set(assets)
    assert assets["hes-a"]["capacity_mw"] == 25.78
    assert assets["generator-1"]["capacity_mw"] == 12.89
    assert {"intake-1", "forebay-1", "meter-1"} <= set(assets)
    # install.py requires every granted equipment to be a package asset
    assert set(sim["equipment_ids"]) <= set(assets)


def test_package_keeps_the_existing_reporting_sources():
    package = HesPlant.preset("hes-a", T0).package("sim")
    assert package["sources"][:2] == ["pg-report", "opcua-report"]
    assert any(a["id"] == "generator-1" for a in package["assets"])
