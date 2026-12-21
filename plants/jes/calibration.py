"""JES calibration constants.

The plant is a binary geothermal plant: one two-pressure-level ORC unit (n-pentane), both
turbines on one shaft and one generator, with air-cooled condensers (ACC). It is fed by three
self-flowing (artesian) wells with a separator at each wellhead. Each block has its own source,
like the HES and RES models:

- Plant design: Mis-1 GPP (Alaşehir, Manisa; installed 2008; 1 unit, 12.3 MW), state-point
  table of 1 July 2022 at 33 °C air (Case I, ACC only), Şimşek & Güngör Çelik, "Assessing the
  Effect of Cooling Techniques on Performance Improvement of a Binary Geothermal Power Plant by
  Using Exergy-Based Analysis", Processes 13(10):3063, 2025, doi:10.3390/pr13103063 (open
  access). The paper's Case II (evaporative pre-cooling, same air) is an off-design check.
  The model uses the numbers only, not the plant's name.
- Plant output: the same plant's hourly output 2019-2023 (EPİAŞ transparency platform,
  real-time generation, `geothermal` source type, powerPlantId 2327) against the hourly air
  temperature of the site (Open-Meteo archive, 38.42 N 28.41 E, CC BY). 2024-2025 are held out:
  output falls about 25 % and 40 % there (field decline). Targets in PLANT_OUTPUT_TARGETS.
- n-pentane saturation: Antoine constants of the NIST Chemistry WebBook (Osborn & Douslin 1974).

No open SCADA data of a geothermal plant exists at the level of ABB (hydro) or Kelmarsh (wind).
The closest is Paisley, Oregon (DOE GDR submission 912, CC BY 4.0: a 3.1 MW water-cooled R134a
unit, 2-hourly readings and an operator log for 2016); it confirms the signal list of a binary
plant and its operator log names real fault types, but its numbers do not carry over.

Values without a reference measurement are marked ASSUMPTION.
"""

# --- Plant layout (reference plant) -------------------------------------------------------
INSTALLED_MW = 12.3
# The turbine-generator set holds its output near the installed capacity: in cold weather the
# cycle could give more, the governor limits it. EPİAŞ winter hours sit in a narrow band
# (0 °C air: p25 / p50 / p75 = 11.10 / 11.38 / 11.48 MW net), unlike any other temperature.
# The steady cycle fits it at 12.13 MW gross (fit script, step "cycle"), but in the full model
# the brine wander is clipped at the limit only upward, which lowers the winter median; with
# that wander the installed 12.3 MW fits the winter band (step "verify").
GROSS_LIMIT_MW = INSTALLED_MW
WELLS = 3
LOCAL_UTC_OFFSET_HOURS = 3
LATITUDE, LONGITUDE = 38.42, 28.41  # weather point on the Alaşehir plain, not the plant itself

# --- Brine and wells -----------------------------------------------------------------------
# State table point 1: brine at the plant, 154.9 °C, 681 kPa, 209.72 kg/s (755 t/h); text: the
# wells run at 155-160 °C, 7-9 bar, 750-800 t/h together. The separated steam (3.61 kg/s at
# point 9) and the NCG are vented after vaporizer II; the model scales them with the brine.
BRINE_FLOW_DESIGN = 209.72  # kg/s at the plant
BRINE_TEMPERATURE_DESIGN = 154.9  # °C at the plant
BRINE_PRESSURE_DESIGN = 681.0  # kPa at the plant
WELLHEAD_PRESSURE_DESIGN = 8.0  # bar, middle of 7-9
WELLHEAD_TEMPERATURE_RESERVOIR = 159.0  # °C; ASSUMPTION: flowing 157 at design, 2 K lost in the bore
WELLHEAD_TEMPERATURE_LOSS = 2.0  # °C at design flow, grows as the flow falls
PIPELINE_TEMPERATURE_LOSS = 2.1  # °C, wellheads (157) -> plant (154.9)
# Reinjection: preheater outlets 85.9 °C (139.81 kg/s) and 78.8 °C (69.91 kg/s) mix to 83.5 °C;
# 540 kPa before the reinjection pumps. The heat taken from the brine is measured down to it.
REINJECTION_TEMPERATURE_DESIGN = 83.5
BRINE_EXCHANGER_DP_DESIGN = 141.0  # kPa, 681 -> 540 kPa across vaporizers and preheaters
# Exchanger fouling (scaling) raises the brine-side pressure drop: ASSUMPTION, three times the
# fractional loss of heat duty (narrower channels; stibnite in preheaters, Mg-silicate in
# vaporizers are the documented Turkish deposits).
SCALING_DP_GAIN = 3.0
# Wellfield variability. Slow: the field (reservoir pressure, gas content) moves all wells
# together over weeks. Fast: each well's flow wanders over hours. Fit to the residual of the
# plant output after the air temperature (EPİAŞ 2019-2023, ratio to the temperature envelope):
# sd 0.069, autocorrelation 0.85 / 0.64 / 0.63 / 0.52 at 1 / 6 / 24 / 168 h; yearly means
# 8.9-9.9 MW. Tuned in step "verify".
FIELD_SIGMA = 0.045
FIELD_TAU_DAYS = 60.0
WELL_SIGMA = 0.030
WELL_TAU_HOURS = 2.0
BRINE_TEMPERATURE_SIGMA = 0.4  # °C; ASSUMPTION
# Well upsets: a well's flow falls (separator level, gas slug, wellhead valve throttled or shut)
# and comes back. EPİAŞ 2019-2023 shows ~45 dips a year below 80 % of the temperature-expected
# output, median 1 h, and hourly changes stay small (|dP| p99 0.92 MW): the dips are partial
# and gradual, not a whole well (a third of the output) lost at once. The well keeps a random
# 20-70 % of its flow and eases over ~30 minutes. Rate tuned in step "verify".
WELL_UPSETS_PER_YEAR = 25.0  # per well, three wells
WELL_UPSET_REMAINING = (0.2, 0.7)
WELL_UPSET_EASE_MINUTES = 30.0
WELL_UPSET_LOG_MU = 0.0  # ln(hours): median 1 h
WELL_UPSET_LOG_SIGMA = 1.1
WELL_UPSET_MAX_HOURS = 48.0
# Calcite inhibitor and in-bore scaling. Alaşehir wells get a calcite inhibitor below the
# flashing depth (published: ~350 m). The dosing pump runs at a fixed rate and its flow is a
# field record of its own. ASSUMPTION: 5 g of inhibitor per tonne of brine at design, about
# 1.2 L/h per well. Without inhibitor, calcite narrows the bore and the well loses part of its
# deliverability every day (ASSUMPTION: 4 %/day as the default, the flow-drop case draws
# 2-6 %/day); the loss stays after dosing resumes, until the bore is cleaned.
INHIBITOR_DOSING_DESIGN = 1.2  # L/h per well
INHIBITOR_NOISE = 0.02  # relative
BORE_SCALING_PER_DAY = 0.04
BORE_SCALING_MAX = 0.9
# Long-term trend of the brine heat (per year). Zero in the calibration years; the field decline
# seen in 2024-2025 is a scenario, not a default.
BRINE_TREND_PER_YEAR = 0.0

# --- ORC levels (state table, Case I) ------------------------------------------------------
# Level I (high pressure, with recuperator): turbine inlet 131.8 °C / 1141 kPa, 98.69 kg/s,
# exhaust 187 kPa, 6160 kW; condenser I rejects 98.69 x (554.54 - 183.95) = 36,573 kW to
# 4270 kg/s of air (33.5 -> 42 °C); feed pump I 450 kW to 1370 kPa.
# Level II (low pressure): turbine inlet 101.9 °C / 626 kPa, 62.63 kg/s, exhaust 171 kPa,
# 2830 kW; condenser II rejects 62.63 x (559.09 - 177.88) = 23,875 kW to 3202 kg/s of air
# (33.5 -> 40.5 °C); feed pump II 140 kW to 745 kPa.
LEVELS = {
    "hp": {
        "inlet_pressure": 1141.0,
        "inlet_temperature": 131.8,
        "flow": 98.69,
        "work": 6160.0,
        "condensing_pressure": 187.0,
        "heat_rejected": 36573.0,
        "air_flow": 4270.0,
        "pump_kw": 450.0,
        "pump_discharge": 1370.0,
        # Fan count not published: Ormat bays carry three 4.9 m fans of 80-88 m3/s (Don A.
        # Campbell); 4270 kg/s is ~3810 m3/s at the fans, ~79 m3/s each over 8 bays x 2 rows.
        "fans": 48,
    },
    "lp": {
        "inlet_pressure": 626.0,
        "inlet_temperature": 101.9,
        "flow": 62.63,
        "work": 2830.0,
        "condensing_pressure": 171.0,
        "heat_rejected": 23875.0,
        "air_flow": 3202.0,
        "pump_kw": 140.0,
        "pump_discharge": 745.0,
        "fans": 36,  # 3202 kg/s, ~2850 m3/s: 6 bays x 2 rows, ~79 m3/s each
    },
}
DESIGN_AIR = 33.5  # °C, ACC air inlet in the state table
# Turbine expansion: dh = c (1 - (p_c / p_e)^K), K = R / cp of pentane vapour (8.314 / 72.15 /
# 1.95). Checked on Case II (evaporative pre-cooling, condensing 156 / 138 kPa): predicted
# turbine output 10.04 MW against 10.16 MW measured (-1 %), without fitting.
EXPANSION_K = 0.059
# Away from the design pressure ratio the turbine loses efficiency: factor 1 - PEN * ln(p_c /
# p_c,design)^2. Fit to the EPİAŞ temperature envelope (fit script, step "cycle").
OFF_DESIGN_PENALTY = 0.087
# Air side: UA grows with the air flow as m^0.5 when the fans slow down (fin-bank film
# coefficient ~ velocity^0.5). ASSUMPTION on the exponent.
ACC_UA_EXPONENT = 0.5
CP_AIR = 1.006  # kJ/kg K
# Lowest condensing pressure the controller allows; below it the variable-speed fan drives slow
# down (air ~ speed, fan power ~ speed^3; the fan count is not published, the drives are an
# ASSUMPTION: the Paisley binary plant logs a fan speed). Fit to the flattening of the output
# below ~10 °C air (fit script, step "cycle"): 78.9 kPa, 27.9 °C condensing. A
# sub-atmospheric pentane condenser needs a purge for air in-leakage. Fixed-speed fans switched
# on and off fit worse (loss 9.3 against 5.8) and miss the rise of output below 10 °C.
CONDENSING_PRESSURE_MIN = 78.9
FAN_MIN_SPEED = 0.15  # ASSUMPTION
FAN_SLEW_PER_MINUTE = 0.05  # speed change per minute; ASSUMPTION
CONDENSER_TAU_MINUTES = 4.0  # condensing temperature lag; ASSUMPTION
# Parasitic loads (kW). Feed pumps from the state table. Fan power fits to the gap between
# turbine output and the EPİAŞ net (fit script, step "cycle"): ~1.4 MW in all at 33 °C air.
# The rest (reinjection pumps, cooling water, lighting, transformer losses) trades off against
# the fans in that fit, so it is fixed: ASSUMPTION 200 kW (reinjection pumps take 0-5 % of net
# power, CREG 2013 geothermal cost study).
FAN_KW_TOTAL = 628.0  # all 84 fans at full speed, ~7.5 kW each (Don A. Campbell: 9.5-10.2 kW)
OTHER_AUX_KW = 200.0
# ACC inlet air: the condensers draw air that is warmer than the weather station's 2 m air in the
# afternoon (sun on the bundles and the yard, some hot-air recirculation) and follows it with a
# lag. The fit of the output residual by local hour (EPİAŞ 2019-2022) prefers an exponential lag
# of 2 h plus 2 K x the daytime sun curve (sin between 06 and 20 local).
ACC_AIR_LAG_HOURS = 2.0
ACC_SOLAR_GAIN = 2.0

# --- n-pentane saturation (NIST WebBook Antoine; bar, K) -----------------------------------
ANTOINE_A, ANTOINE_B, ANTOINE_C = 3.9892, 1070.617, -40.454

# --- Operation -------------------------------------------------------------------------------
UNIT_STATE = {"stopped": 0, "starting": 1, "running": 2}
WELL_STATE = {"shut": 0, "flowing": 1}
# Plant trips (grid, protection, ORC level or pressure): EPİAŞ 2019-2023 shows 4.2 full stops a
# year, median 3 h, p90 17 h, longest 85 h (hours below 3 % of capacity, start-up included).
TRIPS_PER_YEAR = 4.2
TRIP_LOG_MU = 0.7  # ln(hours): median 2 h stopped
TRIP_LOG_SIGMA = 1.7
TRIP_MAX_HOURS = 96.0
STARTUP_MINUTES = 45.0  # ASSUMPTION: ramp from start to the expected output

# --- Generator (ASSUMPTION) ------------------------------------------------------------------
# No open data of an ORC generator. The constants are the HES generator's (ABB hydro unit,
# Zenodo 5525295) scaled to this plant; they make the signals plausible, not calibrated.
GENERATOR_RATED_MW = 13.0  # ASSUMPTION: above the 12.6 MW gross the cycle reaches at -3 °C air
STATOR_BASE = 16.0
STATOR_PER_AIR = 1.09
STATOR_PER_LOAD = 28.1
STATOR_TAU_MIN = 45.0
STATOR_NOISE_SIGMA = 0.4
BEARING_BASE = 30.0
BEARING_PER_AIR = 0.6
BEARING_PER_LOAD = 6.0
BEARING_TAU_MIN = 120.0
BEARING_NOISE_SIGMA = 0.3
POWER_NOISE_SIGMA_PU = 0.004  # gross output ripple; ASSUMPTION
SENSOR_NOISE = {"pressure_kpa": 1.0, "pressure_bar": 0.03, "temperature": 0.2, "flow_th": 3.0}

# --- Weather generator for the site (Open-Meteo 2019-2025, 38.42 N 28.41 E, 174 m) ----------
# Monthly mean air temperature and mean day/night range; daily-mean anomaly spread by month and
# its persistence (lag-1 0.837 -> e-folding 5.6 days). No precipitation layer: rain matters to
# this plant only through the air temperature, which the record already carries.
CLIMATE_TEMPERATURE = (7.8, 8.3, 11.4, 16.1, 21.5, 26.4, 30.2, 29.8, 25.2, 19.7, 14.7, 10.1)
CLIMATE_DAILY_RANGE = (8.6, 10.0, 11.0, 11.6, 12.6, 12.8, 14.4, 14.0, 13.0, 12.1, 10.4, 8.1)
CLIMATE_ANOMALY_SIGMA = (3.8, 3.8, 4.3, 3.6, 3.8, 3.3, 2.5, 2.0, 2.3, 2.6, 2.8, 2.7)
CLIMATE_ANOMALY_DAYS = 5.6
CLIMATE_WARMEST_LOCAL_HOUR = 16.0

# --- Targets: EPİAŞ hourly output 2019-2023 (44,283 h) --------------------------------------
PLANT_OUTPUT_TARGETS = {
    "p999_mw": 11.6,
    "yearly_mean_mw": (9.87, 9.39, 9.41, 9.70, 8.85),
    "monthly_mean_mw": (10.8, 10.7, 10.5, 9.9, 9.0, 8.7, 7.8, 7.8, 8.6, 9.4, 9.9, 10.1),
    # median output in 1-K bins of the ACC inlet air (lag 2 h, solar 2 K), 2019-2022
    "envelope_mw": {
        0: 11.38,
        5: 11.07,
        10: 10.75,
        15: 10.41,
        20: 9.84,
        25: 9.00,
        30: 8.14,
        35: 7.25,
        40: 6.41,
    },
    "stops_per_year": 4.2,
    "stop_hours_share": 0.0045,
    "dips_per_year": 45.2,  # running hours below 80 % of the envelope at that air, median 1 h
    "abs_dp_mw": (0.16, 0.59, 0.92),  # hourly |dP| p50 / p95 / p99
    "histogram_pct": (0.5, 0.0, 0.0, 0.1, 0.5, 4.2, 12.5, 21.6, 30.0, 30.5),  # 10 % of p99.9
    # running hours: output / envelope - 1; its spread and memory (lag in hours)
    "residual_sd": 0.069,
    "residual_acf": {1: 0.85, 6: 0.64, 24: 0.63, 168: 0.52},
    # held-out years: peak output 9.9 (2024) and 8.3 MW (2025), yearly mean 7.3 and 5.7 MW
}
