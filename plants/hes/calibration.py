"""Calibration constants for the HES plant model.

The plant is a run-of-river derivation scheme: weir and intake, headrace tunnel, forebay,
penstock and a powerhouse with two Francis units. Each block has its own source:

- Plant layout and size: İkizdere Regulator and HEPP (Rize, rehabilitated 2015-2018), from the
  designer's project page (hidrodizayn.com) and the operator's biodiversity action plan.
  The model uses the numbers only, not the plant's name.
- River and operation: the plant's hourly output 2019-2025 (EPİAŞ transparency platform,
  real-time generation, `river` source type). Targets are in PLANT_OUTPUT_TARGETS below.
- Unit machine behaviour: ABB hydropower unit dataset, Zenodo 10.5281/zenodo.5525295 (Ahmed,
  Dagnino, Ding 2019, CC BY 4.0), file Hydropower.csv: one ~1.8 MW unit, 10-minute samples,
  fitted on the 2015 rows with the unit running; the 2016 rows are the reality-check set.

Values marked ASSUMPTION are not in any source and need a site to confirm them.
"""

# --- Plant layout (reference plant) -----------------------------------------------------

UNITS = 2
UNIT_RATED_MW = 12.89  # 25.78 MWm installed over two units
DESIGN_FLOW = 17.80  # m³/s, whole plant (8.9 per unit)
INTAKE_CAPACITY = 1.10 * DESIGN_FLOW  # ASSUMPTION: intake built with 10 % margin
ENVIRONMENTAL_FLOW = 2.8  # m³/s; press report, not an official document. ASSUMPTION until confirmed
WEIR_THALWEG = 630.50  # m, Tyrolean (bottom-intake) weir
WEIR_CREST = 632.00  # ASSUMPTION: low Tyrolean weir, 1.5 m above the thalweg
WEIR_LENGTH = 20.0  # m, ASSUMPTION
WEIR_COEFFICIENT = 1.7  # broad-crested weir, Q = C L h^1.5 (SI)
TUNNEL_LENGTH = 4091.0  # m, free-surface headrace tunnels (754 + 3,337)
TUNNEL_VELOCITY = 2.0  # m/s, ASSUMPTION; gives ~34 min travel time
FOREBAY_ACTIVE_VOLUME = 570.0  # m³
FOREBAY_NORMAL_LEVEL = 626.00  # m, ASSUMPTION (weir minus tunnel fall)
FOREBAY_SPILL_CREST = 626.80  # m, ASSUMPTION
FOREBAY_SPILL_LENGTH = 10.0  # m, ASSUMPTION
TAILWATER_LEVEL = 458.00  # m, ASSUMPTION: gross head 168 m
# Net head ~160 m at design flow is inferred from P = rho g Q H eta (25.78 MW, 17.8 m³/s,
# eta ~0.92); the 8 m tunnel-and-penstock loss at design flow is an ASSUMPTION.
HEAD_LOSS_COEFFICIENT = 8.0 / DESIGN_FLOW**2  # m per (m³/s)²
RATED_NET_HEAD = FOREBAY_NORMAL_LEVEL - TAILWATER_LEVEL - 8.0  # 160 m

# Trash rack of the Tyrolean intake. Gravel and leaves clog it, most during floods; the rack
# loss and the intake capacity follow the clogged fraction. All ASSUMPTION.
RACK_LOSS_CLEAN_CM = 5.0  # head loss across a clean rack at design flow
RACK_DEBRIS_PER_DAY = 0.004  # clogged fraction added per day at mean flow
RACK_DEBRIS_FLOW_EXPONENT = 2.0  # floods bring most of the debris
RACK_SPARE_AREA = 0.3  # the rack passes full capacity until this fraction is clogged
RACK_CLEAN_TRIGGER_CM = 12.0  # automatic cleaning starts above this loss
RACK_CLEAN_HOURS = 1.0
RACK_CLEAN_LEAVES = 0.2  # fraction of the clog left after a cleaning
# Leaf fall: the rack clogs faster in autumn. Bell around the peak day; ASSUMPTION.
RACK_LEAF_FACTOR = 3.0  # extra debris at the peak, relative to the flow-driven rate
RACK_LEAF_PEAK_DAY = 300  # late October
RACK_LEAF_WIDTH_DAYS = 20.0

# --- Weather and catchment --------------------------------------------------------------
# The river is not drawn from statistics: weather (plants/core/weather.py) falls on a
# catchment with snow, soil and groundwater (catchment.py), and the flow at the weir comes out
# of that. Calibrated on real weather (6 Dec 2026):
# - Weather: Open-Meteo hourly archive 2018-2025 (ERA5 family, CC BY 4.0) at the weir and at
#   ten points over the catchment (scriptler/hes_weather_download.py). The generator tables
#   below reproduce its monthly temperature, day/night range, anomaly, precipitation, wet-hour
#   share and wet-spell length (scriptler/hes_weather_fit.py).
# - Catchment: driven hour by hour with that record, the proxy plant matches İkizdere's EPİAŞ
#   hourly output 2019-2025: daily NSE 0.76, monthly mean within 1.6 MW, yearly within 1.5 MW
#   (scriptler/hes_catchment_fit.py). Constants without a local measurement remain ASSUMPTION
#   as a set: they are what the fit found, not measured.
LOCAL_UTC_OFFSET_HOURS = 3
LATITUDE = 40.8
NATURE_STEP_SECONDS = 900.0  # nature's own clock; the plant interpolates in between
SPINUP_DAYS = 400.0  # catchment spin-up before the first reading
SPINUP_STEP_SECONDS = 3 * 3600.0

# Weather at the weir (630 m) for the generator. CLIMATE_TEMPERATURE is the dry-weather mean:
# clouds cool wet hours, so the generated monthly means come out as the record's
# (3.5, 3.7, 6.6, 11.1, 15.0, 18.8, 20.3, 20.9, 18.1, 14.4, 9.8, 5.8 °C). November to March
# are fitted instead on the degree-hours above the snow threshold at 1,600-2,000 m (what melts
# or rains on the winter snow); their means come out 0.1-0.4 °C above the record's.
WEATHER_ELEVATION = 630.0
CLIMATE_TEMPERATURE = (3.9, 3.9, 8.1, 12.8, 15.7, 19.3, 20.4, 21.6, 17.7, 14.6, 9.5, 6.0)
CLIMATE_DAILY_RANGE = (9.4, 8.5, 8.3, 10.6, 10.9, 8.3, 6.8, 6.1, 7.2, 9.3, 9.3, 10.3)
# Synoptic anomaly spread by month (°C): large warm and cold spells in late winter and spring,
# small in summer.
CLIMATE_ANOMALY_SIGMA = (3.9, 4.6, 5.5, 3.8, 4.0, 2.1, 2.5, 2.0, 3.2, 3.3, 3.8, 3.7)
CLIMATE_ANOMALY_DAYS = 2.85
# Cooling of wet hours (°C under full cloud per 10 °C of day range): winter fronts off the
# Black Sea bring mild air, spring showers are cold, summer showers fall in warm afternoons.
CLIMATE_WET_COOLING = (0.3, 3.4, 4.0, 2.4, 1.1, 0.0, 0.0, 0.0, 0.0, 1.6, 0.8, 0.5)
# Storms (catchment-mean precipitation): arrivals per day, mean duration (h), mean intensity
# (mm/h). Long frontal rain in winter, short showers several times a day in summer; about
# 1,450 mm a year, spread evenly over the seasons.
CLIMATE_STORMS_PER_DAY = (0.54, 0.49, 0.96, 1.63, 2.20, 2.65, 1.91, 1.75, 1.92, 0.97, 0.63, 0.84)
CLIMATE_STORM_HOURS = (17.6, 16.6, 14.3, 3.1, 4.7, 4.1, 6.4, 6.0, 4.4, 6.6, 5.7, 7.8)
CLIMATE_STORM_INTENSITY = (0.41, 0.34, 0.44, 0.46, 0.49, 0.47, 0.41, 0.26, 0.55, 0.63, 0.73, 0.45)
# The reanalysis catchment precipitation is scaled by this (orographic under-estimate) when a
# record is replayed (hydrology.recorded_weather); the generator tables already include it.
RECORD_PRECIPITATION_SCALE = 1.143

# Catchment above the weir, delineated on Copernicus GLO-90 (D8 on the filled DEM, outlet at
# the weir as placed from DEM + OSM; scriptler/hes_basin.py): 463 km², 608-3342 m, mean
# 2325 m. Elevation bands 630-1000-1400-...-3000-4000 m: area-weighted mean height and share.
CATCHMENT_AREA_KM2 = 463.0
BAND_ELEVATIONS = (871.0, 1237.0, 1619.0, 2013.0, 2412.0, 2788.0, 3083.0)  # m, band means
BAND_AREAS = (0.011, 0.05, 0.114, 0.185, 0.28, 0.305, 0.055)  # fractions of the catchment
# °C per km, by month: weir air against the catchment points in the record (each downscaled to
# its own height). Shallower in summer.
LAPSE_RATE = (6.1, 6.1, 5.9, 5.8, 5.8, 5.0, 4.6, 4.4, 4.9, 5.5, 6.0, 6.3)
PRECIP_GRADIENT = 0.144  # relative increase per km above the catchment mean
# Snow (HBV): threshold temperature and its rain/snow mixing range, degree-day factors
# (mm per °C per day; larger in summer when the sun adds energy), refreezing, liquid water the
# pack holds, snowfall under-catch correction, and the cap above which snow slides down a band.
SNOW_THRESHOLD = -1.2
SNOW_THRESHOLD_RANGE = 2.0
MELT_FACTOR_WINTER = 3.49
MELT_FACTOR_SUMMER = 4.53
MELT_SUN_SHARE = 0.58  # share of the melt factor that follows the sun over the day
MELT_DIRECT_SHARE = 0.234  # meltwater that runs off over the snow-covered ground, not through the soil
REFREEZE = 0.05
SNOW_WATER_HOLDING = 0.1
SNOWFALL_CORRECTION = 1.0
SNOW_CAP = 2500.0  # mm
# Soil: field capacity (mm), shape of the runoff share, evaporation at the full rate above
# this fraction of field capacity, Hamon potential-evaporation coefficient.
SOIL_FIELD_CAPACITY = 226.0
SOIL_BETA = 2.16
SOIL_ET_LIMIT = 0.82
HAMON_COEFFICIENT = 1.51
# Response stores (mm, rates per hour): quick flow above a threshold, interflow, percolation
# to groundwater and baseflow; routing through two linear reservoirs (hours each).
UPPER_THRESHOLD = 4.87
K_QUICK = 0.222
K_INTER = 0.0115
PERCOLATION = 0.648  # mm/h
K_BASE = 0.00094
LOWER_ZONE_START = 60.0  # mm, before spin-up
ROUTING_HOURS = 1.49
# River water temperature at the intake: follows the air over days, cooled by meltwater.
# ASSUMPTION (typical snow-fed mountain river); no measurement at the reference plant.
WATER_TEMP_BASE = 1.5
WATER_TEMP_PER_AIR = 0.7
WATER_TEMP_LAG_HOURS = 72.0
WATER_TEMP_DIURNAL = 0.08
MELTWATER_TEMPERATURE = 1.0
WATER_TEMP_NOISE_SIGMA = 0.05  # sensor
OUTDOOR_NOISE_SIGMA = 0.1  # sensor

# Powerhouse air (`ambient-1` air_temperature). The machine models above were fitted on the
# ABB unit's indoor air sensor (monthly means ~8-28 °C, daily swing ~2.8 °C); the hall here
# reaches about the same range from the outdoor air: the building delays and damps the outdoor
# swing, the machines add heat with load, and heaters hold a winter minimum. ASSUMPTION.
HALL_TAU_HOURS = 10.0
HALL_GAIN_BASE = 3.0  # °C above outdoor with the units stopped (transformers, auxiliaries, sun)
HALL_GAIN_PER_LOAD = 3.0  # °C more at full plant output
HALL_HEATING_SETPOINT = 10.0
HALL_NOISE_SIGMA = 0.2

# Calibration target: monthly median river flow at the weir (m³/s), from the plant's output
# turned back into river flow (P / 1.40 MW per m³/s + environmental flow), censored at full
# output; Apr-Jun matched on the monthly mean output by simulation.
RIVER_MONTHLY_MEDIAN = (7.8, 6.6, 10.7, 25.3, 33.1, 18.8, 13.1, 10.3, 9.0, 10.7, 8.9, 8.0)

# Plant-output statistics the river and operation layers must reproduce (EPİAŞ 2019-2025,
# 59,952 hours). Checked in tests/plants/test_hes_plant.py.
PLANT_OUTPUT_TARGETS = {
    "capacity_factor": (0.48, 0.58),  # yearly range
    "monthly_mean_mw": (7.2, 6.9, 12.1, 22.0, 25.0, 22.8, 17.8, 11.7, 9.4, 11.2, 9.5, 8.1),
    "autocorrelation": {1: 0.98, 24: 0.91, 168: 0.81},  # hours
    "share_at_full_output": 0.24,  # hours at >= 90 % of capacity
    "share_zero": 0.012,
}

# --- Operation --------------------------------------------------------------------------
# Minimum continuous flow of one unit, as a fraction of its design flow. In dry winters the
# reference plant holds ~5.8 MW (45 % of a unit) for hours, then drops to partial-hour values
# (2.0, 3.3, 4.4 MW) and back: below this flow it runs one unit at its minimum while the water
# stored in the forebay and the free-surface tunnel lasts, stops, and restarts when they refill.
UNIT_MIN_FLOW_FRACTION = 0.45
# Water the plant can draw down in intermittent operation: forebay plus tunnel. ASSUMPTION,
# sized from the winter cycles (hours on, under an hour off).
STORAGE_VOLUME = 6000.0  # m³
STORAGE_DRAWDOWN = 1.5  # m of forebay level between full and empty storage, ASSUMPTION
UNIT_MAX_FLOW_FRACTION = 1.05
SECOND_UNIT_START_MINUTES = 30.0  # available flow must exceed one unit for this long
SECOND_UNIT_STOP_MINUTES = 60.0
SECOND_UNIT_STOP_FRACTION = 0.85  # stop when flow < this fraction of one unit's maximum
AUXILIARY_FRACTION = 0.006  # station service load, between generators and meter. ASSUMPTION
# Unavailability. ASSUMPTION; tuned so that zero-output hours stay near the 1.2 % observed.
FORCED_OUTAGE_PER_YEAR = 4.0  # per unit
FORCED_OUTAGE_HOURS = (2.0, 24.0)
GRID_TRIP_PER_YEAR = 12.0  # whole plant
GRID_TRIP_HOURS = (0.5, 6.0)
MAINTENANCE_DAYS = 10.0  # per unit per year, in the low-flow season
MAINTENANCE_START_DAY = (40, 250)  # unit 1 in February, unit 2 in September
STARTUP_MINUTES = 10.0  # ASSUMPTION: a started unit reports "starting" for this long

# Operating state reported on the `unit_state` signal, so rules and agents read the regime
# directly instead of inferring it from power.
UNIT_STATE = {"stopped": 0, "starting": 1, "running": 2}
RACK_CLEANER_STATE = {"idle": 0, "cleaning": 1}

# --- Unit machine (ABB reference unit) --------------------------------------------------

# Item 8. Power from guide-vane opening and head: P/P_rated = k * gate * (H/H_ref)^1.5.
# Orifice flow Q ~ gate*sqrt(H) times P ~ Q*H. Fit R² 0.94, out-of-year test (2016) R² 0.87.
POWER_K = 1.211
POWER_HEAD_EXPONENT = 1.5
# The 0.051 pu fit residual at the ABB unit is mostly model shape error; the reference plant's
# hourly output is nearly flat when the river is steady (|dP| p50 0.1 MW), so the residual
# unit-level noise is small. ASSUMPTION within that bound.
POWER_NOISE_SIGMA_PU = 0.006
POWER_NOISE_PHI = 0.8

# Items 1 and 2. Bearing metal temperature (°C) follows ambient air, with a ~16 h time constant.
BEARING_BASE = 26.2
BEARING_PER_AIR = 0.60
BEARING_PER_GATE = -3.7  # negative in the data; likely seasonal flow/cooling confounding
BEARING_TAU_MIN = 944.0
BEARING_STOPPED_ABOVE_AIR = 3.0  # ASSUMPTION: a stopped unit cools towards the hall air
BEARING_NOISE_SIGMA = 0.5  # gives the observed ~0.13 °C typical 10-minute step
BEARING_NOISE_PHI = 0.95

# Items 5 and 6. Bearing vibration (mm/s, guide-bearing channel BD011fVb_HGB) against opening.
# It is not linear: it peaks in the part-load band (gate ~0.5-0.7, the usual Francis draft-tube
# vortex zone) and falls again towards full opening, and the scatter is wide only in that band.
# A straight line (0.83 + 2.60*gate, sd 0.31) put the full-load mean at 3.4 mm/s and the
# simulated p99 at 3.39 against 2.79 measured. Knots are the 2015 live rows (sensor not frozen,
# 2,460 rows) grouped by opening: (mean gate, mean vibration, residual sd). Out-of-year (2016)
# RMSE: 0.43 mm/s with this curve, 0.48 with the line.
VIBRATION_CURVE = (
    (0.19, 1.24, 0.12),
    (0.22, 1.33, 0.09),
    (0.37, 1.77, 0.15),
    (0.45, 2.26, 0.28),
    (0.53, 2.46, 0.28),
    (0.69, 2.64, 0.28),  # sd ASSUMPTION: only 30 rows here (sd 0.62); 2016 shows 0.34
    (0.83, 2.34, 0.14),
    (0.98, 1.78, 0.15),
)
VIBRATION_NOISE_PHI = 0.68  # lag-1 autocorrelation of the residual scaled by its band sd
VIBRATION_STOPPED = 0.05  # ASSUMPTION

# Item 12. Stator copper temperature (°C) rises with load.
STATOR_BASE = 16.0
STATOR_PER_AIR = 1.09
STATOR_PER_LOAD = 28.1
STATOR_TAU_MIN = 45.0  # ASSUMPTION: the reference data does not resolve the stator lag
STATOR_NOISE_SIGMA = 0.4
STATOR_NOISE_PHI = 0.9

# Item 9. Small 10-minute steps of the opening (p50 0.006, p95 0.018): the level controller's
# hunting around its set-point.
GATE_RIPPLE_SIGMA = 0.02
GATE_RIPPLE_PHI = 0.9

# Head noise: the inlet-pressure reading moves ±1 % (item 10).
HEAD_NOISE_FRACTION = 0.004
HEAD_NOISE_PHI = 0.98

# Turbine efficiency against opening. Flow is not measured at the reference unit; the
# simulator derives it from power and head and marks those samples as derived.
EFFICIENCY_PEAK = 0.93  # ASSUMPTION
EFFICIENCY_PEAK_GATE = 0.85  # ASSUMPTION
EFFICIENCY_CURVATURE = 0.35  # ASSUMPTION
RHO = 1000.0
GRAVITY = 9.81
