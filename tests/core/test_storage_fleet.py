"""The synthetic fleet has a battery storage plant of its own, beside the generating plants."""

from pathlib import Path


def test_storage_plant_is_rated_by_its_batteries_and_reports_charge(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "ops/demo"))
    from serve import CYCLE, FLEET, package, readings

    storage = next(site for site in FLEET if site["technology"] == "storage")
    assets = {asset["id"]: asset for asset in package(storage)["assets"]}
    plant = assets[storage["id"]]
    batteries = [asset for asset in assets.values() if asset["kind"] == "battery"]
    assert batteries and all(asset["technology"] == "storage" and asset["capacity_mwh"] > 0 for asset in batteries)
    # A plant without generators is rated by the power its batteries can deliver.
    assert plant["capacity_mw"] == sum(asset["capacity_mw"] for asset in batteries) > 0
    for battery in batteries:
        assert {"active_power", "state_of_charge", "rack_temperature"} <= set(battery["signals"])

    # The block transformers report their twin's channels; the blocks report the BESS twin's.
    rows = [row for tick in range(0, CYCLE, 60) for row in readings(storage, tick) if row["equipment_id"].startswith("battery-")]
    charge = [row["value"] for row in rows if row["signal"] == "state_of_charge"]
    power = [row["value"] for row in rows if row["signal"] == "active_power"]
    assert all(0 <= value <= 100 for value in charge)
    assert min(power) < 0 < max(power)
    # Beside power, charge and rack temperature, each block reports what the BESS twin's operator cases read.
    from storage import SIGNALS

    assert {row["signal"] for row in rows} == {name for name, _ in SIGNALS}
