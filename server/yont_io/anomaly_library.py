"""Anonymized cases for authorized generating units and configured demo facilities."""

import json
from functools import cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from .auth import Principal, get_principal, require_asset
from .config import settings
from .db import connect
from .workspace import assets_for, at_site

router = APIRouter()
DIRECTORY = Path(__file__).with_name("case_library")
FILES = {"gas": "gas.json", "solar": "solar.json", "wind": "wind.json", "cfb": "solid-fuel.json"}
GENERATORS = {"generator", "generating_unit", "unit"}
CFB_PROFILE = "solid-fuel-cfb-v1"


@cache
def cases_for(technology):
    return json.loads((DIRECTORY / FILES[technology]).read_text(encoding="utf-8"))


def applicable_technology(asset, site_technology):
    kind = asset["kind"]
    if kind in {"site", "battery", "storage"}:
        return None
    attrs = asset["attributes"] or {}
    technology = (asset["technology"] or "").strip() or ("wind" if kind == "wind_turbine" else site_technology)
    generating = kind in GENERATORS or attrs.get("fleet_unit") is True
    profile = attrs.get("plants_model")
    if (settings.fleet_demo and settings.site_id == "demo-termik" and asset["id"] == "cfb-sim-1"
            and kind == "simulator" and technology == "cfb" and attrs.get("synthetic") is True and profile == CFB_PROFILE):
        return "cfb"
    if generating and profile == CFB_PROFILE:
        return "cfb"
    if technology == "wind" and (generating or kind in {"turbine", "wind_turbine"}):
        return "wind"
    if technology == "solar" and generating:
        return "solar"
    if technology == "gas" and generating:
        if profile == "gas-ccgt-v1" or (not profile and settings.fleet_demo):
            return "gas"
    return None


@router.get("/artifacts/case-library")
def library(response: Response, p: Principal = Depends(get_principal), site_id: str | None = None,
            equipment_id: str | None = Query(None, min_length=1, max_length=200)):
    site = at_site(p, site_id)
    if site != settings.site_id:
        raise HTTPException(403, "Cases belong to the selected facility installation.")
    if equipment_id:
        require_asset(p, site, equipment_id)
    with connect() as db:
        inventory = assets_for(db, p, site)
        if equipment_id and not any(row["id"] == equipment_id for row in inventory):
            raise HTTPException(404, "Equipment not found.")
        plant = db.execute("SELECT technology FROM sw_asset WHERE site_id=%s AND id=%s AND kind='site'",
                           (site, site)).fetchone()
    site_scope = equipment_id in (None, site)
    units = inventory if site_scope else [row for row in inventory if row["id"] == equipment_id]
    applicable = [(row, applicable_technology(row, plant["technology"] if plant else None)) for row in units]
    technologies = {technology for _, technology in applicable}
    physical_cfb = any(tech == "cfb" and row["kind"] != "simulator" for row, tech in applicable)
    reference_cfb = False
    if settings.fleet_demo and site_scope:
        facility = next((row for row in inventory if row["id"] == site and row["kind"] == "site"), None)
        references = (facility["attributes"] or {}).get("artifact_case_references") if facility else None
        reference_cfb = isinstance(references, list) and "cfb" in references
    response.headers["Cache-Control"] = "private, no-store"
    return {"site_id": site, "collections": [
        {
            "technology": key,
            "cases": cases_for(key),
            **({"reference_only": site_scope and not physical_cfb} if key == "cfb" else {}),
        }
        for key in FILES if key in technologies or (key == "cfb" and reference_cfb)
    ]}
