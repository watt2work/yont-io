from datetime import UTC, datetime, timedelta

import httpx
import pytest
from yont_io.config import settings
from yont_io.db import connect
from yont_io.domain.batch import ingest_batch
from yont_io.domain.dictionary import save_sensor
from yont_io.domain.store import ingest, initialize


def test_tag_query_modes_and_grants(installation, login):
    client = installation
    login(client, "operator")
    start = datetime(2040, 1, 1, tzinfo=UTC)
    tag = dict(
        site_id="hes-a",
        equipment_id="generator-1",
        source="pg-report",
        signal="DP_A%!",
        epoch="test",
        revision=1,
        unit="kW",
        withdrawn=False,
    )
    with connect() as db:
        for sec, value, quality in [
            (0, 0, "good"),
            (3, 12000, "good"),
            (10, 12000, "good"),
            (15, 8000, "bad"),
        ]:
            ingest(
                db,
                {
                    **tag,
                    "source_time": (start + timedelta(seconds=sec)).isoformat(),
                    "record_id": str(sec),
                    "value": value,
                    "quality": quality,
                },
            )
        db.execute("UPDATE explorer_tags SET descriptor='Output power' WHERE name='DP_A%!'")
    search = "/api/v1/dataport/tags"

    def lookup(text, mode):
        return client.post(
            search,
            json={
                "filters": {
                    "name": {"text": text, "mode": mode},
                    "descriptor": {"text": "put pow", "mode": "contains"},
                }
            },
        ).json()

    for text, mode in [
        ("dp_a%!", "exact"),
        ("_a", "contains"),
        ("D?_A", "starts"),
        ("A%!", "ends"),
        ("*%!", "exact"),
    ]:
        match = lookup(text, mode)
        assert match["database"] and [row["name"] for row in match["tags"]] == ["DP_A%!"]
    assert not lookup("DPXA%!", "exact")["tags"]
    match = lookup("DP_A%!", "exact")["tags"][0]
    assert match["unit"] == "kW"
    query = dict(
        tags=[match["id"]],
        start=(start + timedelta(seconds=2)).isoformat(),
        end=(start + timedelta(seconds=12)).isoformat(),
        interval="5s",
    )
    url = "/api/v1/dataport/query"

    def read(mode, **options):
        response = client.post(url, json={**query, "mode": mode, **options})
        assert response.is_success, response.text
        return response.json()["series"][0]["rows"]

    raw = read("raw")
    assert [(row["record_id"], row["value"], row["unit"]) for row in raw] == [
        ("3", 12000, "kW"),
        ("10", 12000, "kW"),
    ]
    interpolated = read("interpolated")
    assert [(r["value"], r["unit"]) for r in interpolated] == [(8, "MW"), (12, "MW")]
    weighted = read("time_weighted")
    assert weighted[0]["value"] == pytest.approx(11.6)
    assert weighted[1]["value"] is None and weighted[1]["quality"] == "missing"
    partial = read("time_weighted", end=(start + timedelta(seconds=9)).isoformat())
    assert partial[-1]["value"] == 12
    # A corrected record moved out of the window and a withdrawal must supersede older versions.
    with connect() as db:
        ingest(
            db,
            {
                **tag,
                "source_time": (start + timedelta(seconds=30)).isoformat(),
                "record_id": "3",
                "revision": 2,
                "value": 9000,
                "quality": "good",
            },
        )
        ingest(
            db,
            {
                **tag,
                "source_time": (start + timedelta(seconds=10)).isoformat(),
                "record_id": "10",
                "revision": 2,
                "withdrawn": True,
                "value": None,
                "quality": "bad",
            },
        )
    assert read("raw") == []
    assert client.post(url, json={**query, "mode": "interpolated", "interval": "0m"}).status_code == 422
    assert (
        client.post(url, json={**query, "mode": "interpolated", "end": "2050-01-01T00:00:00Z"}).status_code
        == 422
    )
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['control-1'] WHERE subject='operator'")
    assert not lookup("*", "exact")["tags"]
    assert client.post(url, json={**query, "mode": "raw"}).status_code == 403


def test_search_library_sharing_and_personal_format(installation, login):
    c = installation
    base = "/api/v1/session/dataport"
    login(c, "engineer")
    for visibility in ["personal", "shared"]:
        body = dict(
            name=visibility,
            visibility=visibility,
            site="hes-a",
            filters={"name": {"text": "power*", "mode": "starts"}},
        )
        saved = c.post(base + "/searches", json=body)
        assert saved.status_code == 201
        if visibility == "shared":
            shared_id = saved.json()["id"]
        assert c.post(base + "/searches", json=body).status_code == 409
    assert c.post(base + "/searches", json={**body, "site": "other"}).status_code == 403
    assert c.put(base + "/preferences", json={"date_format": "MM/DD/YYYY"}).is_success
    login(c, "operator")
    library = c.get(base).json()
    assert library["date_format"] == "locale"
    assert [(s["name"], s["mine"], s["filters"]["name"]["mode"]) for s in library["searches"]] == [
        ("shared", False, "starts")
    ]
    assert c.delete(base + "/searches/" + shared_id).status_code == 404
    login(c, "engineer")
    assert c.get(base).json()["date_format"] == "MM/DD/YYYY"
    assert len(c.get(base).json()["searches"]) == 2
    assert c.delete(base + "/searches/" + shared_id).status_code == 204


def test_platform_library_checks_each_facility_before_listing_or_saving(installation, login, monkeypatch):
    base = "/api/v1/session/dataport"
    peers = {site: "http://" + site for site in ("demo-hes", "demo-ges", "demo-res")}
    monkeypatch.setattr(settings, "platform_sites", {site: site.upper() for site in peers})
    monkeypatch.setattr(settings, "platform_peers", peers)
    denied = set()

    def peer_session(request):
        assert request.url.path == "/api/v1/session"
        assert settings.cookie_name + "=" in request.headers.get("cookie", "")
        site = request.url.host
        if site == "demo-res":
            return httpx.Response(503)
        return httpx.Response(403 if site in denied else 200, json={"site_id": site})

    client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: client(transport=httpx.MockTransport(peer_session), **kw))
    login(installation, "operator")
    response = installation.get(base)
    assert response.status_code == 200, response.text
    assert response.json() == {"date_format": "locale", "searches": []}
    for site in ("demo-hes", "demo-ges"):
        saved = installation.post(base + "/searches", json={"name": site, "visibility": "personal", "site": site})
        assert saved.status_code == 201, saved.text
    denied.add("demo-ges")
    assert [item["site"] for item in installation.get(base).json()["searches"]] == ["demo-hes"]
    for site in ("demo-ges", "demo-res"):
        response = installation.post(base + "/searches", json={"name": "new", "visibility": "shared", "site": site})
        assert response.status_code == 403


def test_catalog_pages_remain_stable_and_derived_filters_match(installation, login):
    c = installation
    login(c, "operator")
    with connect() as db:
        db.execute("""INSERT INTO explorer_tags(site_id,equipment_id,source,name,instrument_tag,eng_units)
                      SELECT 'hes-a','generator-1','pg-report','test_'||n,'meter-'||n,'MW'
                      FROM generate_series(10,75) n""")
    url = "/api/v1/dataport/tags"
    query = {
        "filters": {"name": {"text": "test_", "mode": "starts"}, "unit": {"text": "MW", "mode": "exact"}}
    }
    first = c.post(url, json=query).json()
    assert first["more"] and len(first["tags"]) == 50
    with connect() as db:
        db.execute("""INSERT INTO explorer_tags(site_id,equipment_id,source,name,eng_units)
                      VALUES('hes-a','generator-1','pg-report','test_00','MW')""")
    cursor = {k: first["tags"][-1][k] for k in ("id", "name", "equipment_id", "source")}
    second = c.post(url, json={**query, "after": cursor}).json()
    assert not second["more"] and len(second["tags"]) == 16
    assert len({t["id"] for t in first["tags"] + second["tags"]}) == 66
    query["filters"]["instrument_tag"] = {"text": "meter-7?", "mode": "exact"}
    assert len(c.post(url, json=query).json()["tags"]) == 6


def test_catalog_upgrade_keeps_metadata_and_indexes_existing_tags(installation, login):
    client = installation
    login(client, "operator")
    start = datetime(2040, 1, 1, tzinfo=UTC)
    with connect() as db:
        meter = {
            "sensor_id": "test-meter",
            "unit": "m",
            "normalized_unit": "m",
            "scale": 1,
            "offset_value": 0,
            "document": "test",
            "valid_from": start,
            "valid_until": None,
        }
        save_sensor(db, "hes-a", "generator-1", "legacy_sensor", "pg-report", "assignment", 1, meter, "test")
        ingest_batch(
            db,
            [
                {
                    "site_id": "hes-a",
                    "source": "pg-report",
                    "epoch": "bulk",
                    "revision": 1,
                    "record_id": "water",
                    "equipment_id": "generator-1",
                    "signal": "legacy_level",
                    "source_time": start.isoformat(),
                    "value": 2.5,
                    "unit": "m",
                    "quality": "good",
                }
            ],
        )
        assert (
            db.execute("DELETE FROM explorer_tags WHERE name IN ('legacy_sensor','legacy_level')").rowcount
            == 2
        )
        existing = db.execute("""UPDATE explorer_tags SET descriptor='Calibrated power' WHERE
                                  name='active_power' AND source='pg-report' RETURNING id""").fetchone()["id"]
        db.execute("DELETE FROM domain_seeds WHERE version='tag-catalog-v1'")
    initialize(settings.database_url, settings.journal_url, "hes-a")
    query = {"filters": {"name": {"text": "legacy_", "mode": "starts"}}}
    url = "/api/v1/dataport/tags"
    rows = client.post(url, json=query).json()["tags"]
    assert {row["name"] for row in rows} == {"legacy_sensor", "legacy_level"}
    initialize(settings.database_url, settings.journal_url, "hes-a")
    assert client.post(url, json=query).json()["tags"] == rows
    known = client.post(url, json={"filters": {"descriptor": {"text": "Calibrated power", "mode": "exact"}}})
    assert [row["id"] for row in known.json()["tags"]] == [str(existing)]
