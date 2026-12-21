import hashlib
import json
import re
from pathlib import Path

from yont_io.db import connect

PATH = "/api/v1/artifacts/case-library"
SITE = {"site_id": "hes-a"}
UNIT = {**SITE, "equipment_id": "generator-1"}
PREFIXES = {"gas": ("CCGT", 18), "solar": ("PV", 15), "wind": ("WT", 17), "cfb": ("TC", 12)}


def test_case_cards_are_equipment_scoped_and_can_be_discovered_across_a_site(installation, login):
    client = installation
    assert client.get(PATH, params=UNIT).status_code == 401
    login(client, "operator")
    response = client.get(PATH, params=SITE)
    assert response.status_code == 200
    assert response.json()["collections"] == []  # The installation starts with hydro equipment.
    with connect() as db:
        db.execute("UPDATE sw_asset SET technology='solar' WHERE site_id='hes-a' AND kind='site'")
        db.execute("UPDATE sw_asset SET technology=NULL WHERE (site_id,id)=('hes-a','generator-1')")
        db.execute("""INSERT INTO sw_asset(site_id,id,name,kind,technology,attributes) VALUES
                   ('hes-a','battery','Battery','battery','storage','{}'),
                   ('hes-a','wind','Turbine','generator','wind','{}'),
                   ('hes-a','gas','Gas unit','unit','gas','{}'),
                   ('hes-a','ccgt','Combined cycle','unit','gas','{"plants_model":"gas-ccgt-v1"}')""")
    collections = client.get(PATH, params=SITE).json()["collections"]
    assert {c["technology"]: len(c["cases"]) for c in collections} == {"solar": 15, "wind": 17, "gas": 18}
    solar = client.get(PATH, params=UNIT).json()["collections"]
    assert [c["technology"] for c in solar] == ["solar"]
    assert [c["id"] for c in solar[0]["cases"]] == [f"PV-{i:02}" for i in range(1, 16)]
    for unit in ("battery", "gas"):
        assert client.get(PATH, params={**SITE, "equipment_id": unit}).json()["collections"] == []
    assert client.get(PATH, params={**SITE, "equipment_id": "unregistered"}).status_code == 404
    assert client.get(PATH, params={"site_id": "outside"}).status_code == 403
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['battery'] WHERE subject='operator'")
    assert client.get(PATH, params=SITE).json()["collections"] == []
    assert client.get(PATH, params=UNIT).status_code == 403


def test_case_library_preserves_unique_cases_and_complete_anonymous_bilingual_guidance():
    from yont_io.anomaly_library import cases_for

    fields = {"title", "component", "applicability", "symptom", "signals", "method", "test", "interpretation", "gap", "value"}
    categories = set("performance mechanical thermal electrical control fluid weather instrumentation operations quality".split())
    evidence = set("field_reported team_reported historian_pattern signal_inventory partial_coverage missing_inputs "
                   "event_records quality_review repair_required".split())
    identifying = re.compile(r"https?://|[\w.+-]+@[\w.-]+\.\w+|\b(?:19|20)\d{2}\b|(?:\.pptx|\.xlsx|\.csv)\b", re.I)
    ids = set()
    for technology, (prefix, size) in PREFIXES.items():
        cards = cases_for(technology)
        assert [card["id"] for card in cards] == [f"{prefix}-{i:02}" for i in range(1, size + 1)]
        for card in cards:
            assert set(card) - {"readiness"} == {"id", "category", "evidence", "tr", "en"} and card["id"] not in ids
            ids.add(card["id"])
            assert card["category"] in categories and card["evidence"] in evidence
            for lang in ("tr", "en"):
                content = card[lang]
                assert set(content) - {"chart"} == fields and 2 <= len(content["signals"]) <= 6
                texts = [content[k] for k in set(content) - {"signals"}] + content["signals"]
                assert all(isinstance(t, str) and t.strip() and not identifying.search(t) for t in texts)
            assert card["tr"]["title"] != card["en"]["title"]
    assert len(ids) == 62


def test_source_readiness_is_distinct_from_evidence_and_is_only_shown_where_reported():
    from yont_io.anomaly_library import cases_for

    solar = {c["id"]: c for c in cases_for("solar")}
    wind = {c["id"]: c for c in cases_for("wind")}
    assert (solar["PV-09"]["evidence"], solar["PV-09"]["readiness"]) == ("quality_review", "partial")
    assert solar["PV-01"]["readiness"] == "available" and solar["PV-12"]["readiness"] == "repair"
    assert wind["WT-13"]["readiness"] == "signals_required" and wind["WT-16"]["readiness"] == "records_required"
    assert all("readiness" not in c for c in cases_for("gas"))
    assert "readiness" not in solar["PV-15"] and "readiness" not in wind["WT-17"]


def test_only_cases_with_a_source_chart_have_a_bilingual_qualitative_observation():
    from yont_io.anomaly_library import cases_for

    chart_cases = {
        "CCGT-01", "CCGT-03", "CCGT-04", "CCGT-07", "CCGT-09", "CCGT-10", "CCGT-11", "CCGT-16",
        "PV-06", "PV-12", "WT-01", "TC-01", "TC-02", "TC-03",
    }
    for technology in PREFIXES:
        for card in cases_for(technology):
            for lang in ("tr", "en"):
                assert ("chart" in card[lang]) == (card["id"] in chart_cases)
                if "chart" in card[lang]:
                    assert not re.search(r"\d", card[lang]["chart"])


def test_every_reference_case_has_its_own_small_webp_thumbnail():
    from yont_io.anomaly_library import cases_for
    from yont_io.hydro_cases import case_catalog

    codes = set(case_catalog())
    codes.update(card["id"] for tech in PREFIXES for card in cases_for(tech))
    directory = Path(__file__).resolve().parents[2] / "web/public/case-images"
    assert {p.stem for p in directory.glob("*.webp")} == codes
    captions = json.loads((directory.parents[1] / "src/artifacts/case-illustrations.json").read_text())
    assert set(captions) == codes
    digests = set()
    for code in codes:
        assert set(captions[code]) == {"tr", "en"} and all(captions[code].values())
        image = (directory / (code + ".webp")).read_bytes()
        assert image[:4] == b"RIFF" and image[8:12] == b"WEBP"
        assert 1024 < len(image) <= 96 * 1024
        digests.add(hashlib.sha256(image).hexdigest())
    assert len(digests) == len(codes) == 79


def test_thumbnail_is_served_as_webp_without_an_operating_system_mime_entry(monkeypatch):
    from fastapi.testclient import TestClient
    from yont_io.config import settings
    from yont_io.main import app

    public = Path(__file__).resolve().parents[2] / "web/public"
    monkeypatch.setattr(settings, "web_dist", public)
    monkeypatch.setattr("starlette.responses.guess_type", lambda *_: (None, None))
    response = TestClient(app).get("/case-images/PV-01.webp")
    assert response.status_code == 200 and response.content == (public / "case-images/PV-01.webp").read_bytes()
    assert response.headers["content-type"] == "image/webp"

def test_cfb_reference_shelf_is_site_scoped_and_distinct_from_registered_thermal_units(installation, login, monkeypatch):
    from yont_io.config import settings

    client = installation
    login(client, "operator")
    with connect() as db:
        db.execute("""UPDATE sw_asset SET technology='gas',
            attributes='{"artifact_case_references":["cfb"]}' WHERE site_id='hes-a' AND kind='site'""")
        db.execute("""UPDATE sw_asset SET technology='gas',attributes='{"plants_model":"gas-ccgt-v1"}'
            WHERE (site_id,id)=('hes-a','generator-1')""")
        db.execute("""INSERT INTO sw_asset(site_id,id,name,kind,technology) VALUES
                   ('hes-a','thermal','Unspecified thermal unit','generator','coal'),
                   ('hes-a','battery','Storage','battery','storage')""")

    def collections(params):
        response = client.get(PATH, params=params)
        assert response.status_code == 200
        return {group["technology"]: group for group in response.json()["collections"]}

    monkeypatch.setattr(settings, "fleet_demo", False)
    assert "cfb" not in collections(SITE)
    monkeypatch.setattr(settings, "fleet_demo", True)
    assert len(collections(SITE)["cfb"]["cases"]) == 12
    assert collections(SITE)["cfb"]["reference_only"] is True
    assert set(collections(UNIT)) == {"gas"}
    assert collections({**SITE, "equipment_id": "battery"}) == {}
    assert collections({**SITE, "equipment_id": "thermal"}) == {}
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['generator-1'] WHERE subject='operator'")
    assert "cfb" not in collections(SITE)
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=NULL WHERE subject='operator'")
        db.execute("""UPDATE sw_asset SET attributes='{"plants_model":"solid-fuel-cfb-v1"}'
                      WHERE (site_id,id)=('hes-a','thermal')""")
    monkeypatch.setattr(settings, "fleet_demo", False)
    group = collections({**SITE, "equipment_id": "thermal"})["cfb"]
    assert not group.get("reference_only") and [card["id"] for card in group["cases"]] == [f"TC-{i:02}" for i in range(1, 13)]
    monkeypatch.setattr(settings, "fleet_demo", True)
    assert not collections(SITE)["cfb"].get("reference_only")


def test_solid_fuel_cases_keep_the_three_reported_reviews_distinct_from_historian_evidence():
    from yont_io.anomaly_library import cases_for

    cards = {c["id"]: c for c in cases_for("cfb")}
    reviewed = {key for key,c in cards.items() if c["evidence"] in {"field_reported", "team_reported"}}
    assert reviewed == {"TC-07", "TC-08", "TC-09"}
    assert cards["TC-12"]["evidence"] == "quality_review"
    assert cards["TC-06"]["evidence"] == "event_records"
    assert cards["TC-10"]["evidence"] == "event_records"
