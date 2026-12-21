"""Build a yont.io installation package (assets and sources) from a plant's signal catalog.

yont.io registers equipment and source grants from its installation package
(server/yont_io/install.py, YONT_IO_PACKAGE_FILE). The ingest relay drops a batch whose equipment
is not granted to its source, so the simulator's equipment must be in the package first.
"""

from collections import defaultdict

from .catalog import SignalSpec

# A wind turbine (wtg) is a generating unit; yont.io's portfolio view reads capacity from
# assets of kind "generator".
KINDS = {
    "generator": "generator",
    "turbine": "turbine",
    "wtg": "generator",
    "ambient": "weather",
    "intake": "intake",
    "forebay": "forebay",
    "meter": "meter",
    "well": "well",
    "brine": "brine",
    "condenser": "condenser",
}
NAMES = {
    "generator": "Jeneratör",
    "turbine": "Türbin",
    "wtg": "Rüzgâr türbini",
    "ambient": "Ortam ölçümü",
    "intake": "Regülatör ve su alma",
    "forebay": "Yükleme havuzu",
    "meter": "Santral sayacı",
    "well": "Üretim kuyusu",
    "brine": "Jeotermal akışkan hattı",
    "condenser": "Hava soğutmalı kondenser",
}


def installation_package(
    site_id: str,
    enterprise: str,
    catalog: list[SignalSpec],
    source: str,
    unit_capacity_mw: dict[str, float],
    longitude: float = 36.8530,
    latitude: float = 40.6969,
) -> dict:
    """Assets for the site and every catalog equipment, plus the source's equipment grant.

    The two existing reporting sources keep their original grant (generator-1), so the
    pilot fixtures keep working next to the simulator.
    """
    signals = defaultdict(list)
    for spec in catalog:
        signals[spec.equipment_id].append(spec.signal)
    assets = [
        {
            "id": site_id,
            "name": enterprise,
            "kind": "site",
            "capacity_mw": round(sum(unit_capacity_mw.values()), 3),
            "longitude": longitude,
            "latitude": latitude,
            "signals": [],
        }
    ]
    for i, equipment in enumerate(sorted(signals)):
        prefix, _, number = equipment.rpartition("-")
        assets.append(
            {
                "id": equipment,
                "name": f"{NAMES.get(prefix, prefix)} {number}",
                "kind": KINDS.get(prefix, prefix),
                "capacity_mw": unit_capacity_mw.get(equipment),
                "longitude": round(longitude + 0.0001 * (i + 1), 6),
                "latitude": round(latitude + 0.0001 * (i % 2), 6),
                "signals": sorted(signals[equipment]),
            }
        )
    # The seed package's control panel; Plants and Atlas reference it.
    assets.append(
        {
            "id": "control-1",
            "name": "Kumanda panosu",
            "kind": "panel",
            "longitude": round(longitude + 0.0002, 6),
            "latitude": round(latitude + 0.0002, 6),
            "signals": [],
        }
    )
    return {
        "assets": assets,
        "sources": ["pg-report", "opcua-report", {"id": source, "equipment_ids": sorted(signals)}],
    }
