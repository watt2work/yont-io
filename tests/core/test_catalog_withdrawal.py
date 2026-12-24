"""Retired content stays out of source releases, public assets, and runtime routes."""

import hashlib
import json
import secrets
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from yont_io.config import settings
from yont_io.db import connect
from yont_io.main import app

ROOT = Path(__file__).resolve().parents[2]


def test_retired_payloads_are_absent():
    removed = [
        "server/yont_io/case_library", "server/yont_io/hydro_data/cases.json",
        "server/yont_io/hydro_data/reference-runs.json", "server/yont_io/hydro_data/stream-reference-models.json",
        "server/yont_io/cfb_data/reference-models.json", "server/yont_io/c01_pilot.py",
        "web/public/case-images", "web/src/artifacts/case-illustrations.json",
        "web/src/artifacts/case-library.ts", "web/src/plants/solar/twin/pvCases.ts",
        "web/src/santralpilot/c01-public-replay.json", "web/src/santralpilot/c01-report-tr.mp3",
        "scripts/santralpilot/fixtures.py",
    ]
    assert not [name for name in removed if (ROOT / name).is_file() or any((ROOT / name).glob("*"))]
    assert "cesme-res" not in (ROOT / "web/dev-mock/contract-mock.ts").read_text().lower()
    topology = json.loads((ROOT / "web/src/topology/catalog.json").read_text())
    assert not {"cfb-worker", "hydro-reference", "anomaly-case-library", "c01-review"} & topology["nodes"].keys()


def test_retired_endpoints_are_not_registered():
    routes = app.openapi()["paths"]
    assert "/api/v1/artifacts" in routes and "/api/v1/events/console" in str(routes)
    retired = ("artifacts/case-library", "hydro-cases", "cfb-monitor", "hydro-monitor",
               "events/hydro-models", "santralpilot/runs", "c01-review", "santralpilot/model-reviews")
    assert not [route for route in routes if any(segment in route for segment in retired)]


def test_old_bookmarks_and_stale_files_cannot_republish_content(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "web_dist", tmp_path)
    (tmp_path / "index.html").write_text("<html>Portal</html>")
    (tmp_path / "case-images").mkdir()
    (tmp_path / "case-images/C01.webp").write_bytes(b"retired")
    client = TestClient(app)
    for route in ("/santralpilot/c01", "/santralpilot/c01/", "/case-images/C01.webp",
                  "/case-images/WT-01.webp", "/hydro-observe/", "/cfb-observe/"):
        response = client.get(route)
        assert response.status_code == 410
        assert "no-store" in response.headers["cache-control"]
        assert b"retired" not in response.content
    for route in ("/api/v1/artifacts/case-library", "/api/v1/hydro-cases", "/health/cfb-monitor",
                  "/health/hydro-monitor", "/api/v1/santralpilot/runs"):
        assert client.get(route).status_code in (404, 405, 410)
    for route in ("/artifacts", "/events", "/twins/battery", "/feedback", "/admin"):
        assert client.get(route).status_code == 200


def test_saved_runs_are_preserved_but_never_read_or_dispatched(installation, login, monkeypatch):
    client = TestClient(app)
    login(client, "engineer")
    owner = client.get("/api/v1/session").json()["subject"]
    ident = uuid4()
    key = secrets.token_hex(24)
    monkeypatch.setattr(settings, "sp_gpu_verifier", hashlib.sha256(key.encode()).hexdigest())
    with connect() as db:
        db.execute("""INSERT INTO sw_sp_run(id,owner,kind,language,worker,state)
                   VALUES (%s,%s,'train','en','training-gpu','queued')""", (ident, owner))
    root = "/api/v1/santralpilot"
    assert client.get(root).json()["runs"] == []
    assert client.get(f"{root}/runs/{ident}").status_code == 404
    response = client.post(root + "/machine/lease", headers={"Authorization": f"Bearer {key}"})
    assert response.status_code == 200 and response.json() is None
    with connect() as db:
        assert db.execute("SELECT state FROM sw_sp_run WHERE id=%s", (ident,)).fetchone()["state"] == "queued"
