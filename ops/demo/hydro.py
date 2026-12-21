"""Hydraulic reference channels for the existing, replay-stable fleet power meter."""
import json
import math
from datetime import UTC, datetime
from pathlib import Path

from psycopg.rows import dict_row
from yont_io.domain.dictionary import save_sensor


REFERENCE = json.loads((Path(__file__).resolve().parents[2] / "web/src/plants/hydro/reference.json").read_text())
SENSORS = REFERENCE["sensors"]


def install_hydro_tags(db, site, source):
    """Register the demo instruments in the same versioned dictionary as the facility API."""
    with db.cursor(row_factory=dict_row) as cur:
        for unit in site["units"]:
            if unit.get("technology", site["technology"]) != "hydro":
                continue
            scope = (site["id"], unit["id"], source)
            existing = {row["signal"] for row in cur.execute(
                "SELECT DISTINCT signal FROM sensor_versions WHERE (site_id,equipment_id,source)=(%s,%s,%s)", scope)}
            for signal, instrument in SENSORS.items():
                if signal in existing:
                    continue
                tag, symbol = instrument["tag"], instrument["unit"]
                spec = {"sensor_id": tag, "unit": symbol, "normalized_unit": symbol, "scale": 1,
                        "offset_value": 0, "document": "fleet-demo/hydro-reference-v1/" + tag,
                        "valid_from": datetime(1970, 1, 1, tzinfo=UTC), "valid_until": None}
                save_sensor(cur, site["id"], unit["id"], signal, source, tag, 1, spec, "fleet-demo")


def hydro_readings(capacity, load, phase):
    r = REFERENCE
    mw_per_flow_head = r["density"] * r["gravity"] * r["efficiency"] / 1e6
    design_flow = capacity / (mw_per_flow_head * r["designHead"])
    level = r["headwater"] + 1.05 * math.sin(phase - 0.35)
    spill = design_flow * max(0, level - r["crest"]) ** 1.5

    def heads(flow):
        tail = r["tailwater"] + r["tailwaterRise"] * ((flow + spill) / design_flow) ** 1.35
        return tail, level - tail - r["lossAtDesignFlow"] * (flow / design_flow) ** 2

    # Infer the discharge that yields the historical MW at this head and efficiency.
    low, high = 0.0, design_flow * 1.1
    for _ in range(32):
        flow = (low + high) / 2
        if mw_per_flow_head * flow * heads(flow)[1] < capacity * load:
            low = flow
        else:
            high = flow
    flow = (low + high) / 2
    tail, head = heads(flow)
    flow_at_full_gate = design_flow * math.sqrt((level - r["tailwater"]) / (r["headwater"] - r["tailwater"]))
    values = {
        "headwater_level": level, "turbine_flow": flow, "net_head": head,
        "penstock_pressure": r["density"] * r["gravity"] * head / 1e5,
        "guide_vane_position": 100 * flow / flow_at_full_gate,
        "bearing_temperature": 40 + 24 * load + 1.2 * math.sin(phase - 0.7),
        "tailwater_level": tail, "spillway_flow": spill,
    }
    return [(signal, value, SENSORS[signal]["unit"]) for signal, value in values.items()]
