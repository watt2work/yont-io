"""The synthetic battery plant replays the BESS twin's operator cases, so their alarms are already in its history."""

import operator
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[2] / "ops/demo"


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.syspath_prepend(str(DEMO))
    import serve
    import storage

    site = next(site for site in serve.FLEET if site["technology"] == "storage")
    return serve, storage, site


def breaches(storage, rows):
    """Rule name, block and severity of every reading a storage alarm rule would raise."""
    test = {"gt": operator.gt, "lt": operator.lt}
    rules = {(rule["signal"]): rule for rule in storage.RULES}
    return {(rules[row["signal"]]["name"], row["equipment_id"], rules[row["signal"]]["severity"])
            for row in rows if row["signal"] in rules
            and test[rules[row["signal"]]["operator"]](row["value"], rules[row["signal"]]["threshold"])}


def slot_rows(serve, storage, site, scenario):
    """Every reading of the first slot of the schedule that plays this scenario."""
    first = next(n for n, (name, part) in enumerate(storage.SCHEDULE) if name == scenario and part == 0)
    cycles = storage.TRACES["scenarios"][scenario]["cycles"] if scenario != "healthy" else 1
    start = first * serve.CYCLE
    return [row for tick in range(start, start + cycles * serve.CYCLE, serve.PERIOD) for row in serve.readings(site, tick)]


def test_storage_plant_has_the_twins_blocks(demo):
    serve, storage, site = demo
    plant = storage.TRACES["plant"]
    batteries = [unit for unit in site["units"] if unit["kind"] == "battery"]
    assert len(batteries) == plant["blocks"] == 4
    assert all(unit["capacity_mw"] == pytest.approx(plant["blockMW"]) for unit in batteries)
    assets = {asset["id"]: asset for asset in serve.package(site)["assets"]}
    for unit in batteries:
        expected = {signal["name"] for signal in storage.TRACES["signals"]} | set(storage.DAILY_SIGNALS)
        assert set(assets[unit["id"]]["signals"]) == expected


def test_every_case_with_an_alarm_raises_it_on_its_own_block_only(demo):
    serve, storage, site = demo
    expected = {
        "B01": "Modül sıcaklığı yüksek", "B02": "Raf sıcaklığı yüksek", "B03": "Hücre gerilimi düşük",
        "B05": "PCS soğutucu sıcaklığı yüksek", "B06": "Hidrojen algılandı",
    }
    for scenario, rule in expected.items():
        block = f"battery-{storage.TRACES['scenarios'][scenario]['place']['block']}"
        found = breaches(storage, slot_rows(serve, storage, site, scenario))
        assert (rule, block) in {(name, unit) for name, unit, _ in found}, scenario
        assert {unit for _, unit, _ in found} == {block}, scenario
    # The fouled cooling unit raises no alarm: it is found by comparing the blocks, not by a limit.
    assert breaches(storage, slot_rows(serve, storage, site, "B08")) == set()
    assert breaches(storage, slot_rows(serve, storage, site, "healthy")) == set()


def test_the_fouled_cooling_unit_draws_more_than_its_peers(demo):
    serve, storage, site = demo
    rows = slot_rows(serve, storage, site, "B08")
    block = f"battery-{storage.TRACES['scenarios']['B08']['place']['block']}"
    energy = {}
    for row in rows:
        if row["signal"] == "hvac_power":
            energy[row["equipment_id"]] = energy.get(row["equipment_id"], 0) + row["value"]
    peers = [value for unit, value in energy.items() if unit != block]
    assert energy[block] > 1.3 * max(peers)


def test_the_schedule_repeats_and_replays_the_same_values(demo):
    serve, storage, site = demo
    period = len(storage.SCHEDULE) * serve.CYCLE
    # The blocks' case schedule; the block transformers replay the transformer twin's own, longer schedule.
    blocks = {unit["id"] for unit in serve.storage_blocks(site)}

    def played_at(tick):
        return [{**row, "record_id": None, "source_time": None} for row in serve.readings(site, tick) if row["equipment_id"] in blocks]

    for tick in (0, 777 * serve.PERIOD, period - serve.PERIOD):
        assert list(serve.readings(site, tick)) == list(serve.readings(site, tick))
        assert played_at(tick) == played_at(tick + period)
    played = {name for name, _ in storage.SCHEDULE}
    assert played == set(storage.TRACES["scenarios"])


def test_every_batch_signal_has_its_own_uniquely_named_rule(demo):
    """A rule is stored once per (block, name): a name shared by the batch rules would keep only the first."""
    _, storage, _ = demo
    names = [rule["name"] for rule in storage.RULES]
    assert len(set(names)) == len(names)
    for batch, signal in storage.BATCH_SIGNALS.items():
        assert [rule["name"] for rule in storage.RULES if rule["signal"] == signal] == [storage.batch_rule_name(batch)]
