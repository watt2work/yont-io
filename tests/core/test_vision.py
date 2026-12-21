from pathlib import Path
from uuid import uuid4

from psycopg.types.json import Jsonb
from yont_io.db import connect

LIBRARY = "/api/v1/vision/displays"


def test_displays_sharing_preferences_and_grants(installation, login):
    c = installation
    login(c, "operator")
    home = c.get(LIBRARY).json()
    assert len(home["displays"]) == 1 and home["can_create"]
    url = LIBRARY + "/" + str(uuid4())
    card = dict(
        id="power",
        title="Power",
        equipment_id="generator-1",
        signal="active_power",
        kind="value",
        x=0,
        y=0,
        w=6,
        h=2,
    )
    body = dict(revision=0, title="Operations", folder="Operations/Shift A", labels=["MW"], cards=[card])
    created = c.put(url, json=body).json()
    assert created["owner"] == "operator" and created["revision"] == 1
    assert c.put(url, json=body).json()["id"] == created["id"]
    assert c.post("/api/v1/vision/folders", json={"folder": "Empty/Folder"}).status_code == 204
    assert "Empty/Folder" in c.get(LIBRARY).json()["folders"]
    assert c.get(LIBRARY, params={"site_id": "other"}).status_code == 403
    login(c, "engineer")
    assert c.get(url).status_code == c.put(url + "/favourite", json={"favourite": True}).status_code == 404
    assert created["id"] not in [d["id"] for d in c.get(LIBRARY).json()["displays"]]
    login(c, "operator")
    update = {**body, "revision": 1, "shared": True}
    assert c.put(url, json=update).json()["revision"] == 2
    assert c.put(url, json=update).status_code == 409
    login(c, "engineer")
    shared = c.get(url).json()
    assert not shared["editable"] and shared["cards"][0]["signal"] == "active_power"
    assert c.put(url, json={**update, "revision": 2}).status_code == 403
    assert c.delete(url, params={"revision": 2}).status_code == 403
    assert c.post(url + "/visit").status_code == 204
    assert c.put(url + "/favourite", json={"favourite": True}).status_code == 204
    assert c.put("/api/v1/vision/start", json={"display_id": created["id"]}).status_code == 204
    assert c.get(LIBRARY).json()["start_id"] == created["id"]
    assert c.get(url).json()["last_opened"] and c.get(url).json()["favourite"]
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['turbine-1'] WHERE subject='engineer'")
    assert c.get(url).json()["cards"] == []
    login(c, "operator")
    assert not c.get(url).json()["favourite"] and c.get(LIBRARY).json()["start_id"] is None
    assert c.put(url, json={**update, "revision": 2, "shared": False}).status_code == 200
    login(c, "engineer")
    assert c.get(url).status_code == 404 and c.get(LIBRARY).json()["start_id"] is None
    login(c, "operator")
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=ARRAY['turbine-1'] WHERE subject='operator'")
    assert not c.get(url).json()["editable"]
    assert c.put(url, json={**update, "cards": [], "revision": 3}).status_code == 403
    with connect() as db:
        db.execute("UPDATE sw_user SET equipment=NULL WHERE subject='operator'")
    assert c.delete(url, params={"revision": 1}).status_code == 409
    assert c.delete(url, params={"revision": 3}).status_code == 204
    assert c.get(url).status_code == 404
    login(c, "engineer")
    assert c.get(LIBRARY).json()["start_id"] is None


def test_upgrade_and_legacy_board_roundtrip(installation, login):
    c = installation
    login(c, "operator")
    old = {
        "title": "Existing",
        "shared": False,
        "time_range": "1h",
        "cards": [
            {
                "id": "one",
                "title": "Power",
                "equipment_id": "generator-1",
                "signal": "active_power",
                "source": None,
            }
        ],
    }
    schema = (Path(__file__).parents[2] / "server/yont_io/migrations/core/0001_baseline.sql").read_text()
    with connect() as db:
        # This fixture owns a fresh disposable database. Exercise the actual pre-library table.
        db.execute("DROP TABLE sw_vision_home,sw_vision_activity,sw_vision")
        db.execute("""CREATE TABLE sw_vision(site_id text,owner text,document jsonb NOT NULL,
                      revision int NOT NULL,PRIMARY KEY(site_id,owner))""")
        db.execute("INSERT INTO sw_vision VALUES('hes-a','operator',%s,5)", (Jsonb(old),))
        db.execute(schema)
        db.execute(schema)
    saved = c.get(LIBRARY).json()["displays"]
    assert len(saved) == 1 and saved[0]["legacy"] and saved[0]["revision"] == 5
    screen = saved[0]
    assert screen["cards"][0]["w"] == 6 and screen["cards"][0]["kind"] == "trend"
    url = LIBRARY + "/" + screen["id"]
    screen["cards"].append(dict(id="note", kind="note", title="Handover", text="Shift A", x=6, y=0, w=6, h=3))
    screen["labels"] = ["shift"]
    assert c.put(url, json=screen).status_code == 200
    legacy = c.get("/api/v1/vision").json()
    assert len(legacy["cards"]) == 1
    assert c.patch("/api/v1/vision", json={**legacy, "title": "Updated"}).status_code == 200
    assert c.get(url).json()["cards"][1]["text"] == "Shift A" and c.get(url).json()["labels"] == ["shift"]
    assert c.delete(url, params={"revision": 7}).status_code == 204
    assert not c.get(LIBRARY).json()["displays"]
