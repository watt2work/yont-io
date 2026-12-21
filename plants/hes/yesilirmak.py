"""Yeşilırmak HES (site demo-hes): calibration constants of the Kelkit dam plant.

A fictional 1 x 60 MW storage plant on a real river reach: Kelkit Çayı, river km 20 of the
OSM line, 40.468 N 37.018 E (Niksar, Tokat). Placed on Copernicus GLO-30 and OpenStreetMap:
thalweg 318 m, normal water level 412 m, crest ~440 m long, reservoir ~15 km. The plant itself is not real: in reality this reach
carries the D100 road and the intake of Niksar HES (a 40 MW regulator and canal scheme).

The set starts from the hes-a constants (calibration.py) and overrides what belongs to this
river and this plant; machine behaviour (bearing, vibration, stator) keeps the ABB-calibrated
values. Catchment and river: GLO-90 basin above the dam, Open-Meteo weather 2018-2025,
fitted against EPİAŞ hourly output of Niksar HES (powerPlantId 1259), 4.4 km downstream.
"""

from types import SimpleNamespace

from . import calibration as _base

# --- Catchment above the dam (GLO-90, D8 on a priority-flood DEM; scratchpad basin.py) ---------
# 10,050 km², 323-3254 m, mean 1645 m; centroid 40.19 N 38.60 E. The basin reaches ~250 km east
# of the dam, so it is driven by the basin-mean air (Open-Meteo points at their own heights),
# not by the air at the dam; the dam air is that value moved down by the lapse rate.
NATURE = {
    "LATITUDE": 40.2,
    "WEATHER_ELEVATION": 1644.0,  # m, area-weighted height of the weather points
    "RECORD_TEMPERATURE_COLUMN": "basin_t",
    "CATCHMENT_AREA_KM2": 10050.0,
    "BAND_ELEVATIONS": (516.0, 857.0, 1233.0, 1608.0, 1965.0, 2355.0, 2731.0),
    "BAND_AREAS": (0.007, 0.077, 0.177, 0.37, 0.282, 0.076, 0.011),
    # River water at the dam: driven by the basin air (1644 m, colder than the river's own
    # reach), so a higher base; the Kelkit is groundwater-fed and far below the snow, so the
    # spring water is not near freezing. ASSUMPTION: ~4 °C in winter, ~18 °C in August.
    "WATER_TEMP_BASE": 6.5,
    "WATER_TEMP_PER_AIR": 0.6,
    "MELTWATER_TEMPERATURE": 5.0,
    # Fitted 2026-12-08 (scratchpad catchment_fit.py, evolution strategy): Open-Meteo 2018-2025
    # against EPIAS hourly output of Niksar HES 2019-2025 through a proxy
    # P = 40 MW * min(1, (Q - 1.6) / 96.6) (its residual and design flow, fitted too).
    # Mean flow 52.5 m³/s; monthly output bias within 3.4 MW of 40 MW; 24 h autocorrelation 0.82
    # (0.77). Daily NSE only 0.09 and the yearly means miss by up to 7.7 MW: the Kelkit is
    # regulated upstream (Kılıçkaya and Çamlıgöze dams) and irrigated, which weather cannot explain.
    "RECORD_PRECIPITATION_SCALE": 0.681,
    "PRECIP_GRADIENT": 0.233,
    "SNOW_THRESHOLD": -1.44,
    "MELT_FACTOR_WINTER": 3.76,
    "MELT_SUN_SHARE": 0.449,
    "MELT_DIRECT_SHARE": 0.181,
    "SOIL_FIELD_CAPACITY": 249.0,
    "SOIL_BETA": 1.03,
    "SOIL_ET_LIMIT": 0.926,
    "HAMON_COEFFICIENT": 1.1,
    "UPPER_THRESHOLD": 5.01,
    "K_QUICK": 0.113,
    "K_INTER": 0.0219,
    "PERCOLATION": 0.465,
    "K_BASE": 0.000136,
    "ROUTING_HOURS": 2.19,
    "MELT_FACTOR_SUMMER": 4.85,
    # Generated weather (dates without a record): tables fitted to the same record by simulation
    # (scratchpad weather_fit.py, basin-mean air at 1644 m, precipitation x 0.681). Storm length
    # is fixed at the record's mean wet spell; months match within 0.4 °C and 2 mm.
    "CLIMATE_TEMPERATURE": (-5.1, -4.4, 0.6, 7.6, 11.4, 16.7, 17.8, 20.1, 15.5, 10.4, 3.4, -2.0),
    "CLIMATE_DAILY_RANGE": (6.1, 6.7, 8.5, 11.5, 11.9, 12.0, 13.1, 13.8, 12.3, 10.3, 8.1, 6.1),
    "CLIMATE_STORMS_PER_DAY": (0.96, 0.41, 1.50, 1.29, 1.89, 1.03, 0.21, 0.23, 0.51, 0.72, 0.42, 0.97),
    "CLIMATE_STORM_HOURS": (7.8, 7.3, 6.8, 4.6, 4.2, 3.0, 2.8, 2.8, 3.7, 4.2, 5.9, 6.0),
    "CLIMATE_STORM_INTENSITY": (0.22, 0.21, 0.23, 0.23, 0.29, 0.29, 0.46, 0.34, 0.30, 0.32, 0.32, 0.20),
    "CLIMATE_ANOMALY_SIGMA": 3.36,
    "CLIMATE_ANOMALY_DAYS": 4.16,
}

K = SimpleNamespace(**{name: getattr(_base, name) for name in dir(_base) if name.isupper()})
for _name, _value in NATURE.items():
    setattr(K, _name, _value)

# --- Dam, reservoir and waterway (ASSUMPTION unless noted: a sensible design for the site) ------
# Concrete gravity dam, thalweg 318 m, crest 416 m (98 m high), crest length ~440 m (GLO-30).
# Gated ogee spillway in the dam body: 3 bays x 12 m with radial gates, crest 400 m, gate top
# 413 m; chute on the left bank to a flip bucket ~400 m downstream that throws into a plunge pool in
# the river. Intake tower in the reservoir off the right abutment, sill 385 m; tunnel through the
# abutment, then a steel penstock Ø4.6 m on saddles (~320 m in all) to a surface powerhouse at the
# right-bank toe; open tailrace back to the river. The powerhouse is watertight and the yard,
# transformer and switchyard sit at 343-345 m behind a river wall, above the ~341 m tailwater the
# rating below gives at the spillway design flood (web/src/plants/hydro/yesilirmak/exterior.ts).
DAM = {
    "UNITS": 1,
    "UNIT_RATED_MW": 60.0,
    "DESIGN_FLOW": 75.5,  # m³/s = 60 MW / (rho g 90 m 0.90), yont.io reference.json
    "NORMAL_LEVEL": 412.0,  # m, normal water level (reference.json headwater)
    "MIN_OPERATING_LEVEL": 395.0,  # m, keeps the intake sill 10 m under water
    "FLOOD_LEVEL": 414.5,  # m, maximum flood level with the gates fully open
    "DAM_CREST": 416.0,
    "DAM_THALWEG": 318.0,  # m, GLO-30 bed at the axis
    "INTAKE_SILL": 385.0,
    "TURBINE_SETTING": 315.0,  # m, spiral case centreline (Francis set below tailwater)
    "HEAD_LOSS_AT_DESIGN": 1.7,  # m: rack, intake, ~350 m Ø4.6 penstock (4.5 m/s), valve (reference.json)
    "PRESSURE_TAP_LEVEL": 320.3,  # m, inlet valve gallery: PT-201 reads ~ the net head (yont.io convention)
    "PENSTOCK_LOSS_SHARE": 0.75,  # of the waterway loss, upstream of the pressure tap
    "PENSTOCK_DIAMETER": 4.6,
    # Tailwater: a rock sill in the tailrace holds 320 m at zero flow; up to 1.5 x the design
    # flow the level follows yont.io's reference rating 320 + 0.9 (Q / Qd)^1.35, above it the gorge
    # below the dam rises more slowly (~13 m at a 2,000 m³/s flood). ASSUMPTION.
    "TAILWATER_SILL": 320.0,
    "TAILWATER_RISE": 0.9,
    "TAILWATER_EXPONENT": 1.35,
    "TAILWATER_FLOOD_RISE": 2.0,
    "SPILLWAY_CREST": 400.0,
    "SPILLWAY_BAYS": 3,
    "SPILLWAY_BAY_WIDTH": 12.0,
    "SPILLWAY_GATE_HEIGHT": 13.0,
    "SPILLWAY_FREE_COEFFICIENT": 2.1,  # ogee crest, Q = C B H^1.5 (SI)
    "SPILLWAY_GATE_COEFFICIENT": 0.70,  # radial gate orifice discharge coefficient
    "SPILLWAY_GATE_SPEED": 0.25,  # m/min
    "SPILLWAY_BAY_ORDER": (2, 1, 3),  # middle bay first, then the sides
    "SPILLWAY_LEVEL_TAU": 1800.0,  # s, level error the gate rule removes per this time
    "ENVIRONMENTAL_FLOW": 5.0,  # m³/s, bottom outlet valve; ~10 % of the mean flow (DSİ rule)
    # Level-volume curve of the reservoir (GLO-30 flood fill behind the axis, scratchpad
    # reservoir.py): (level m, area km², volume hm³). 412 m: 5.9 km², 184 hm³, ~15.5 km long.
    "RESERVOIR_CURVE": (
        (318.0, 0.0, 0.0),
        (330.0, 0.01, 0.05),
        (340.0, 0.20, 1.8),
        (350.0, 0.53, 6.0),
        (360.0, 1.09, 14.3),
        (370.0, 1.84, 29.7),
        (380.0, 2.56, 52.0),
        (390.0, 3.41, 81.7),
        (395.0, 3.94, 100.1),
        (400.0, 4.45, 121.2),
        (405.0, 5.08, 145.1),
        (408.0, 5.43, 161.0),
        (410.0, 5.66, 172.1),
        (412.0, 5.89, 183.7),
        (413.0, 6.00, 189.7),
        (415.0, 6.25, 201.9),
        (418.0, 6.60, 221.2),
    ),
    # Operation: the plant runs mostly in a normal band and follows the hourly value of energy
    # inside it; it leaves the band only when the water forces it (a flood: up to full output;
    # a drought: the band minimum in the best hours only). The band is also the operating range
    # yont.io's C01-C17 stream models were fitted on (load 0.67 +- 0.15 of 60 MW, ~90.9 m head),
    # and the river's own mean (52.5 m³/s) gives a load of ~0.68, so it is the natural one.
    # The level is held high (daily/weekly regulation, net head ~90 m); the rule level is the
    # target by month and the operator steers the volume towards it over RULE_DAYS.
    "RULE_LEVEL": (411.0, 411.0, 411.3, 411.8, 412.0, 412.0, 411.8, 411.4, 411.0, 410.8, 410.8, 411.0),
    "RULE_DAYS": 4.0,
    "NORMAL_BAND": (0.55, 0.80),  # of the design flow
    # Licensed dispatch ceiling (share of design flow, ~48.5 MW at full reservoir): yont.io's frozen C01-C17 hydro
    # models were trained on 52-82 % load of this 60 MW unit, so the operator stays in that
    # envelope and spills the flood surplus rather than running the unit above it.
    "DISPATCH_CEILING": 0.77,
    # Layout: powerhouse at the right-bank toe, spillway jet into a plunge pool ~350 m below the
    # tailrace outlet. The tailrace level follows the turbine release (as yont.io's C11/C12
    # relations assume); the spill's backwater at the powerhouse is not modelled.
    "SPILL_TAIL_SHARE": 0.0,
    "SHAPE_AMPLITUDE": 0.6,  # of the hourly value's relative swing passed to the flow
    # Relative value of energy by local hour: mean hourly output of Almus HES (EPİAŞ powerPlantId
    # 642, a dam plant on the Yeşilırmak, 2019-2025, MW): evening peak, morning shoulder, night trough.
    "HOUR_VALUE": (
        6.5,
        6.3,
        5.7,
        5.2,
        4.7,
        4.4,
        4.4,
        4.8,
        6.1,
        7.2,
        7.1,
        7.0,
        5.5,
        5.5,
        6.7,
        7.1,
        7.8,
        8.8,
        9.5,
        9.9,
        9.7,
        9.2,
        8.1,
        7.3,
    ),
    "RESERVOIR_TEMP_TAU_DAYS": 20.0,  # outflow (cooling) water follows the river slowly
    "HYPOLIMNION_TEMPERATURE": 9.0,  # °C, summer water at the intake depth
    "STRATIFIED_SHARE": 0.5,  # of the summer outflow drawn from below the thermocline
    # Machine: a 60 MW vertical Francis with a thrust bearing above the generator. Bearing metal
    # ~54-61 °C over the band (yont.io reference: 41 + 24 x load, hall air only a weak term
    # since the oil coolers run on reservoir water).
    "BEARING_BASE": 39.2,
    "BEARING_TAU_MIN": 45.0,  # thrust bearing metal after a load change (hes-a data: 944, a slower RTD)
    "POWER_K": 1.0,
    # Water-to-wire efficiency, flat around 0.90 over the normal band (yont.io reference 0.90).
    "EFFICIENCY_PEAK": 0.900,
    "EFFICIENCY_PEAK_GATE": 0.70,
    "EFFICIENCY_CURVATURE": 0.12,  # guide vane opening ~ output at the rated head (yont.io reference relation)
    "BEARING_PER_AIR": 0.10,
    "BEARING_PER_GATE": 24.0,
    "STATOR_BASE": 30.0,
    "STATOR_PER_AIR": 0.8,
    "STATOR_PER_LOAD": 32.0,
    "MAINTENANCE_START_DAY": (285,),  # mid-October, low water
    "MAINTENANCE_DAYS": 12.0,
    "FORCED_OUTAGE_PER_YEAR": 3.0,
    "GRID_TRIP_PER_YEAR": 6.0,
    "STARTUP_MINUTES": 6.0,
    "AUXILIARY_FRACTION": 0.008,
}
for _name, _value in DAM.items():
    setattr(K, _name, _value)
