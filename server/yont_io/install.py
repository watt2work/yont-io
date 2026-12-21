import json
from pathlib import Path

from psycopg.types.json import Jsonb

from .config import settings
from .db import connect
from .extensions import install as install_extensions
from .migrate import migrate


def initialize_install():
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(700312496)")
        migrate(db, "core")
        db.execute(
            "INSERT INTO sw_install(instance_id,enterprise,site_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
            (settings.instance_id, settings.enterprise, settings.site_id),
        )
        record = db.execute("SELECT instance_id,site_id FROM sw_install").fetchone()
        if (record["instance_id"], record["site_id"]) != (settings.instance_id, settings.site_id):
            raise RuntimeError("This database belongs to another yont.io installation.")
        if settings.platform_sites:
            return
        migrate(db, "site")
        db.execute("INSERT INTO sw_plant_card(site_id) VALUES (%s) ON CONFLICT DO NOTHING", (settings.site_id,))
        from .admin_billing import install_prices
        from .admin_operations import install_jobs
        install_prices(db, settings.site_id)
        install_jobs(db, settings.site_id)
        if settings.package_file:
            package = json.loads(Path(settings.package_file).read_text())
        elif settings.seed:
            package = {
                "assets": [
                    {
                        "id": settings.site_id,
                        "name": settings.enterprise,
                        "kind": "site",
                        "technology": "hydro",
                        "capacity_mw": 60,
                        "longitude": 36.8530,
                        "latitude": 40.6969,
                        "signals": [],
                    },
                    {
                        "id": "generator-1",
                        "name": "Jeneratör 1",
                        "kind": "generator",
                        "technology": "hydro",
                        "capacity_mw": 60,
                        "longitude": 36.8531,
                        "latitude": 40.6970,
                        "signals": ["active_power", "bearing_temperature"],
                    },
                    {
                        "id": "turbine-1",
                        "name": "Türbin 1",
                        "kind": "turbine",
                        "longitude": 36.8528,
                        "latitude": 40.6969,
                        "signals": [],
                    },
                    {
                        "id": "control-1",
                        "name": "Kumanda panosu",
                        "kind": "panel",
                        "longitude": 36.8532,
                        "latitude": 40.6971,
                        "signals": [],
                    },
                ],
                "sources": ["pg-report", "opcua-report"],
            }
        else:
            package = {}
        if db.execute("SELECT 1 FROM pg_extension WHERE extname='vector'").fetchone():
            db.execute(Path(__file__).with_name("vectors.sql").read_text())
        db.execute(
            "INSERT INTO sw_index_profile(site_id,active_dimension) VALUES(%s,1024) ON CONFLICT DO NOTHING",
            (settings.site_id,),
        )
        install_extensions(db)
        for a in package.get("assets", []):
            db.execute(
                """INSERT INTO sw_asset(site_id,id,name,kind,capacity_mw,longitude,latitude,signals,technology,capacity_mwh,connected_to,commissioned,attributes)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (site_id,id) DO UPDATE
                   SET technology=COALESCE(EXCLUDED.technology,sw_asset.technology),
                       signals=sw_asset.signals || ARRAY(
                         SELECT signal FROM unnest(EXCLUDED.signals) WITH ORDINALITY AS incoming(signal,position)
                         WHERE NOT (signal = ANY(sw_asset.signals))
                         GROUP BY signal ORDER BY min(position)),
                       capacity_mwh=COALESCE(EXCLUDED.capacity_mwh,sw_asset.capacity_mwh),
                       connected_to=COALESCE(EXCLUDED.connected_to,sw_asset.connected_to),
                       commissioned=COALESCE(EXCLUDED.commissioned,sw_asset.commissioned),
                       attributes=sw_asset.attributes || EXCLUDED.attributes
                   WHERE (EXCLUDED.technology IS NOT NULL AND EXCLUDED.technology IS DISTINCT FROM sw_asset.technology)
                      OR (EXCLUDED.capacity_mwh IS NOT NULL AND EXCLUDED.capacity_mwh IS DISTINCT FROM sw_asset.capacity_mwh)
                      OR (EXCLUDED.connected_to IS NOT NULL AND EXCLUDED.connected_to IS DISTINCT FROM sw_asset.connected_to)
                      OR (EXCLUDED.commissioned IS NOT NULL AND EXCLUDED.commissioned IS DISTINCT FROM sw_asset.commissioned)
                      OR NOT (sw_asset.attributes @> EXCLUDED.attributes)
                      OR NOT (sw_asset.signals @> EXCLUDED.signals)""",
                (
                    settings.site_id,
                    a["id"],
                    a["name"],
                    a["kind"],
                    a.get("capacity_mw"),
                    a.get("longitude"),
                    a.get("latitude"),
                    a.get("signals", []),
                    a.get("technology"),
                    a.get("capacity_mwh"),
                    a.get("connected_to"),
                    a.get("commissioned"),
                    Jsonb(a.get("attributes", {})),
                ),
            )
        known_assets = {asset["id"] for asset in package.get("assets", [])}
        for item in package.get("sources", []):
            if isinstance(item, str):
                source = item
                # Original HES packages contained only names for the two generator reporting connections.
                equipment = (
                    ["generator-1"]
                    if source in {"pg-report", "opcua-report"} and "generator-1" in known_assets
                    else []
                )
            else:
                source = item["id"]
                equipment = sorted(set(item["equipment_ids"]))
            if not set(equipment) <= known_assets:
                raise ValueError("Source equipment must be registered in this installation package.")
            db.execute(
                """INSERT INTO sw_source(cn,site_id,source_id,equipment_ids) VALUES (%s,%s,%s,%s)
                   ON CONFLICT(site_id,source_id) DO UPDATE SET equipment_ids=EXCLUDED.equipment_ids
                   WHERE sw_source.equipment_ids IS NULL""",
                (f"{settings.site_id}.{source}", settings.site_id, source, equipment),
            )
