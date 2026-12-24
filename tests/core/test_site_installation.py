"""The unconfigured site owns no facilities, telemetry, sources or trials."""
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from yont_io.config import settings
from yont_io.db import connect
from yont_io.domain import initialize
from yont_io.extensions import CORE_VERSION
from yont_io.install import initialize_install
from yont_io.main import app
from yont_io.workspace import MODULES

ROOT = Path(__file__).resolve().parents[2]


def test_one_core_release():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    release = json.loads((ROOT / "core-release.json").read_text())
    assert version == release["version"] == app.version == CORE_VERSION
    assert {module["version"] for module in MODULES.values()} == {version}
    subprocess.run([sys.executable, "scripts/core-sync", "check"], check=True)


@pytest.mark.parametrize("installation", [False], indirect=True)
def test_clean_site_restarts_empty(installation, login):
    login(installation, "engineer")
    assert installation.get("/api/v1/session/providers").json()["synthetic"] is False
    session = installation.get("/api/v1/session").json()
    assert session["sites"] == [] and session["site_id"] is None and not session["synthetic"]
    assert installation.get("/api/v1/santralpilot").status_code == 404
    assert installation.get("/health/ready").json()["distribution"] == "site"
    assert installation.get("/health/fleet").status_code == 404
    initialize_install()
    initialize(settings.database_url, settings.journal_url, settings.site_id)
    with connect() as db:
        for table in ("sw_asset", "sw_source", "sw_plant_card", "explorer_tags", "signal_versions",
                      "measurements", "alarms", "sw_sp_run"):
            assert db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone() is None, table


@pytest.mark.parametrize("flag", ["seed", "fleet_demo"])
def test_site_rejects_synthetic_startup(monkeypatch, flag):
    monkeypatch.setattr(settings, "site_only", True)
    monkeypatch.setattr(settings, flag, True)
    with pytest.raises(ValueError, match="synthetic"):
        settings.validate()


@pytest.mark.parametrize("installation", [False], indirect=True)
def test_site_uses_only_an_explicit_package(installation, login, tmp_path, monkeypatch):
    package = tmp_path / "installation.json"
    package.write_text(json.dumps({
        "assets": [
            {"id": settings.site_id, "kind": "site", "name": "Local"},
            {"id": "meter", "kind": "generator", "name": "Meter", "signals": ["active_power"]},
        ],
        "sources": [{"id": "reporting", "equipment_ids": ["meter"]}],
    }))
    monkeypatch.setattr(settings, "package_file", str(package))
    initialize_install()
    initialize_install()
    monkeypatch.setattr(settings, "package_file", "")
    initialize_install()
    login(installation, "engineer")
    session = installation.get("/api/v1/session").json()
    assert session["site_id"] == settings.site_id and not session["synthetic"]
    assets = installation.get("/api/v1/assets").json()["assets"]
    assert {item["id"] for item in assets} == {settings.site_id, "meter"}
    with connect() as db:
        sources = db.execute("SELECT source_id, equipment_ids FROM sw_source").fetchall()
        assert sources == [{"source_id": "reporting", "equipment_ids": ["meter"]}]
        assert db.execute("SELECT 1 FROM measurements LIMIT 1").fetchone() is None
        assert db.execute("SELECT count(*) AS count FROM sw_plant_card").fetchone()["count"] == 1
