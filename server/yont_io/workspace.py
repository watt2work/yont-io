import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from psycopg.types.json import Jsonb

from . import CORE_VERSION
from .auth import Principal, get_principal, require_asset, require_site
from .config import settings
from .db import connect

router = APIRouter()
module_names = [
    "Map",
    "Atlas",
    "Plants",
    "Explorer",
    "Dataport",
    "Reports",
    "Trend",
    "Events",
    "Vision",
    "Artifacts",
    "Feedback",
]
MODULES = {
    name.lower(): {
        "id": name.lower(),
        "name": "yont.io " + name,
        "route": "/" + name.lower(),
        "version": CORE_VERSION,
        "core": CORE_VERSION.rsplit(".", 1)[0],
        "permission": "site:read",
    }
    for name in module_names
}


def at_site(p, site):
    site = site or settings.site_id
    require_site(p, site)
    return site


def audit(db, p, site, module, action, detail=None):
    db.execute(
        "INSERT INTO sw_audit(subject,site_id,module,action,detail) VALUES(%s,%s,%s,%s,%s)",
        (p.subject, site, module, action, Jsonb(detail or {})),
    )


def allowed_asset(db, p, site, asset):
    require_asset(p, site, asset)
    if not db.execute("SELECT 1 FROM sw_asset WHERE site_id=%s AND id=%s", (site, asset)).fetchone():
        raise HTTPException(404, "Ekipman bulunamadı.")


def visible_asset(row, principal):
    if row and principal.equipment_ids is not None and row["connected_to"] not in principal.equipment_ids:
        row["connected_to"] = None
    return row


def assets_for(db, p, site):
    rows = db.execute(
        """SELECT * FROM sw_asset WHERE site_id=%s AND (%s::text[] IS NULL OR id=ANY(%s))
                  ORDER BY CASE WHEN kind='generator' THEN 0 ELSE 1 END,id""",
        (site, None if p.equipment_ids is None else list(p.equipment_ids), list(p.equipment_ids or [])),
    ).fetchall()
    return [visible_asset(row, p) for row in rows]


@router.get("/assets")
def assets(site_id: str | None = None, p: Principal = Depends(get_principal)):
    with connect() as db:
        return {"assets": assets_for(db, p, at_site(p, site_id))}


@router.get("/assets/{asset_id}")
def asset(asset_id: str, site_id: str | None = None, p: Principal = Depends(get_principal)):
    site = at_site(p, site_id)
    with connect() as db:
        allowed_asset(db, p, site, asset_id)
        return visible_asset(db.execute("SELECT * FROM sw_asset WHERE site_id=%s AND id=%s", (site, asset_id)).fetchone(), p)


@router.get("/atlas/exterior")
def atlas_exterior(site_id: str, p: Principal = Depends(get_principal)):
    site = at_site(p, site_id)
    if site != settings.site_id or not settings.package_file:
        raise HTTPException(404)
    with connect() as db:
        rows = db.execute("SELECT id,kind,attributes FROM sw_asset WHERE site_id=%s", (site,)).fetchall()
    if p.equipment_ids is not None and any(row["id"] not in p.equipment_ids for row in rows):
        raise HTTPException(403)
    name = next((row["attributes"].get("atlas_model") for row in rows if row["kind"] == "site"), None)
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,100}\.glb", name):
        raise HTTPException(404)
    directory = Path(settings.package_file).resolve().parent / "scenes"
    model = (directory / name).resolve()
    if model.parent != directory or not model.is_file():
        raise HTTPException(404)
    return FileResponse(model, media_type="model/gltf-binary", headers={"Cache-Control": "private, no-store"})


@router.get("/modules")
def modules(p: Principal = Depends(get_principal)):
    from .extensions import active_modules

    if not p.sites:
        return {"modules": []}
    site = at_site(p, None)
    with connect() as db:
        prefs = db.execute("SELECT preferences FROM sw_install").fetchone()["preferences"]
        installed = active_modules(db, MODULES, site)
    ordered = list(dict.fromkeys([*prefs.get("module_order", list(MODULES)), *installed]))
    return {
        "modules": [installed[k] for k in ordered if k in installed and k not in prefs.get("disabled", [])]
    }


@router.post("/activity/{module}")
def activity(module: str, site_id: str | None = None, p: Principal = Depends(get_principal)):
    from .extensions import active_modules

    site = at_site(p, site_id)
    with connect() as db:
        prefs = db.execute("SELECT preferences FROM sw_install").fetchone()["preferences"]
        if module not in active_modules(db, MODULES, site) or module in prefs.get("disabled", []):
            raise HTTPException(404)
        audit(db, p, site, module, "open")
    return {"recorded": True}
