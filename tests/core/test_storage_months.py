"""The synthetic battery plant's daily records hold the BESS twin's cases read over months (B04, B07)."""

from datetime import UTC, datetime, timedelta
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


def day_rows(serve, storage, site, until):
    """Every daily record from commissioning up to `until`."""
    return list(serve.daily_history(site, int(until.timestamp())))


def breaching(storage, rows, rule_name):
    """Rows that break any rule named so, or named so plus a batch label (one rule per signal)."""
    rules = {rule["signal"]: rule for rule in storage.RULES if rule["name"] == rule_name or rule["name"].startswith(rule_name + " (MB-")}
    assert rules, rule_name
    def broken(row):
        rule = rules.get(row["signal"])
        if not rule:
            return False
        return row["value"] < rule["threshold"] if rule["operator"] == "lt" else row["value"] > rule["threshold"]
    return [row for row in rows if broken(row)]


def first_breach(storage, rows, rule_name):
    hits = sorted((row["source_time"], row["equipment_id"]) for row in breaching(storage, rows, rule_name))
    return hits[0] if hits else None


def test_daily_records_start_at_commissioning_one_a_day(demo):
    serve, storage, site = demo
    start = datetime.fromisoformat(storage.TRACES["daily"]["start"]).replace(tzinfo=UTC)
    rows = day_rows(serve, storage, site, start + timedelta(days=10, hours=3))
    times = sorted({row["source_time"] for row in rows})
    assert times[0] == start.isoformat() and len(times) == 11
    assert {row["equipment_id"] for row in rows} == {unit["id"] for unit in site["units"] if unit["kind"] == "battery"}
    assert {row["signal"] for row in rows} == set(storage.DAILY_SIGNALS)
    # A day's records are the same however often they are sent.
    assert day_rows(serve, storage, site, start + timedelta(days=10)) == day_rows(serve, storage, site, start + timedelta(days=10))


def test_capacity_fade_alarms_in_the_month_the_case_warns(demo):
    serve, storage, site = demo
    daily = storage.TRACES["daily"]
    start = datetime.fromisoformat(daily["start"]).replace(tzinfo=UTC)
    rows = day_rows(serve, storage, site, start + timedelta(days=30 * 18))
    at, block = first_breach(storage, rows, "Sağlık durumu (SOH) beklenenin altında")
    months = (datetime.fromisoformat(at) - start).days / (365.25 / 12)
    assert daily["sohAlarmMonth"] - 1 <= months <= daily["sohAlarmMonth"] + 0.5
    # The warm block ages first.
    assert block == "battery-3"
    energy = [row["value"] for row in rows if row["signal"] == "daily_discharge_energy" and row["equipment_id"] == block]
    assert energy[-1] < energy[0]


def test_a_flawed_batch_alarms_where_it_fails_and_other_batches_stay_quiet(demo):
    serve, storage, site = demo
    start = datetime.fromisoformat(storage.TRACES["daily"]["start"]).replace(tzinfo=UTC)
    rows = day_rows(serve, storage, site, start + timedelta(days=30 * 18))
    at, block = first_breach(storage, rows, "Aynı partiden modül arızası")
    assert block == "battery-3"
    # The case flags the batch in its ninth or tenth month (2026-03 for a plant commissioned 2025-06).
    assert 8 <= (datetime.fromisoformat(at) - start).days / (365.25 / 12) <= 10
    flagged = {row["signal"] for row in breaching(storage, rows, "Aynı partiden modül arızası")}
    assert flagged == {"failed_modules_mb02"}


def test_the_live_run_adds_one_daily_record_at_midnight(demo):
    serve, storage, site = demo
    midnight = int(datetime(2026, 12, 10, tzinfo=UTC).timestamp())
    names = set(storage.DAILY_SIGNALS)
    assert names <= {row["signal"] for row in serve.readings(site, midnight)}
    assert not names & {row["signal"] for row in serve.readings(site, midnight + serve.PERIOD)}
    # The daily channels never hold back the 15 s replay of the other signals.
    assert not names & set(serve.replayed_signals(site["units"][0], site))
