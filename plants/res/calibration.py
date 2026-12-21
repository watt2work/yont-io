"""RES calibration constants.

The farm is an onshore wind farm of twelve 2 MW-class pitch-regulated, variable-speed
turbines on one grid connection. Each block has its own source, like the HES model:

- Farm layout and size: Turguttepe RES (Muğla, Milas; commissioned 2010; 12 x Vestas
  V90-2.0 MW, 90 m rotor, 24 MW), from TÜREB's plant statistics (Jan 2014, Jul 2021) and
  thewindpower.net. The model uses the numbers only, not the farm's name.
- Wind and operation: the farm's hourly output 2019-2024 (EPİAŞ transparency platform,
  real-time generation, `wind` source type, powerPlantId 1459). Targets are in
  PLANT_OUTPUT_TARGETS below.
- Turbine machine behaviour: Kelmarsh wind farm, six Senvion MM92 turbines (2.05 MW, 92 m
  rotor, 78.5 m hub), UK, 10-minute SCADA and status log for 2017. Cubico Sustainable
  Investments, Zenodo 10.5281/zenodo.16807551 (Kelmarsh_SCADA_2017_3083.zip), CC BY 4.0.
  315,360 rows; 98.9 % of rows carry the signals used here. The MM92 (308 W/m²) and the V90-2.0
  (314 W/m²) have nearly the same specific power, so the per-unit curves carry over.

Values without a reference measurement are marked ASSUMPTION.
"""

# --- Farm layout (reference farm) ---------------------------------------------------------
TURBINES = 12
TURBINE_RATED_MW = 2.0
ROTOR_DIAMETER_M = 90.0
HUB_HEIGHT_M = 80.0  # ASSUMPTION: the usual V90-2.0 tower; not in any source found
# Collection cable and main transformer losses between the turbines and the meter.
# ASSUMPTION, set so that twelve turbines at their ceiling (1.015 pu) give the 24.0 MW maximum
# hour the meter shows; typical onshore range is 1-3 %.
ELECTRICAL_LOSS = 0.015

# --- Wind resource (farm-mean nacelle wind) -----------------------------------------------
# Monthly mean of the farm wind (m/s), Jan-Dec, interpolated between mid-months. Start values
# are the means of a Weibull fitted per month to the wind recovered from the farm's output
# through the power curve (hours between 3 % and 95 % of capacity; below is censored by
# cut-in, above by rated power): 7.38 6.81 6.65 6.09 5.37 5.67 6.89 5.57 5.47 5.13 5.98 6.38.
# Then refitted by simulation (four iterations, two seeds x six years) until the simulated
# monthly mean output matched the data within 0.1 MW (fit script, step 3).
WIND_MONTHLY_MEAN = (8.43, 7.34, 6.85, 6.65, 5.66, 5.55, 7.56, 5.37, 6.14, 4.78, 6.43, 6.78)
# Weibull shape per month from the same fit: July (the etesian wind) is the steadiest.
WIND_MONTHLY_WEIBULL_K = (1.93, 1.87, 1.96, 2.08, 1.98, 2.09, 2.65, 2.17, 2.07, 1.66, 1.71, 2.00)
# Day cycle: wind factor per local hour (0-23) and season, (P_hour / P_mean)^0.5 of the farm's
# mean output profile, normalised to mean 1. Seasons are centred on mid-January, -April, -July
# and -October and interpolated between. The 23:00 hour reads 7-14 % low in every season of
# the EPİAŞ series (a publication artefact, not wind), so it is replaced by its neighbours.
# Summer is the only season with a real cycle: highest at dawn (06-07), lowest at noon.
# fmt: off
WIND_DAY_FACTOR = {
    "DJF": (1.005, 0.999, 1.010, 1.010, 1.010, 1.015, 1.010, 1.015, 1.015, 0.999, 0.978, 0.978,
            0.967, 0.983, 0.983, 0.989, 0.989, 0.999, 1.005, 1.015, 1.015, 1.010, 0.999, 1.002),
    "MAM": (0.971, 0.992, 0.992, 0.999, 1.006, 0.999, 1.006, 1.006, 0.992, 0.964, 0.950, 0.964,
            0.978, 0.999, 1.026, 1.046, 1.052, 1.039, 1.033, 1.026, 1.013, 0.992, 0.978, 0.975),
    "JJA": (1.011, 1.011, 1.025, 1.038, 1.051, 1.065, 1.071, 1.058, 1.032, 0.991, 0.948, 0.911,
            0.888, 0.903, 0.948, 0.991, 1.004, 0.991, 0.962, 0.984, 1.032, 1.045, 1.025, 1.018),
    "SON": (0.996, 0.988, 0.996, 1.004, 1.012, 1.028, 1.044, 1.044, 1.020, 0.996, 0.954, 0.937,
            0.937, 0.946, 0.963, 0.996, 1.004, 1.020, 1.028, 1.044, 1.036, 1.020, 0.996, 0.996),
}
# fmt: on
LOCAL_UTC_OFFSET_HOURS = 3
# Persistence: Gaussianised wind = two independent AR(1) components. Searched on a grid
# (weight 0.4/0.55/0.7, slow 25/48/75 h, fast 10/15/23 h) against the farm's hourly output
# autocorrelation and hourly change; the chosen point gives 0.947 / 0.82 / 0.68 / 0.51 / 0.34
# at 1 / 3 / 6 / 12 / 24 h (data 0.947 / 0.826 / 0.686 / 0.517 / 0.335). The slow time constant
# is set between the 25 h and 48 h grid points because 48 h kept too much 72 h memory (0.17 vs
# 0.09). The Kelmarsh fit was weight 0.394, 2885 / 456 min.
WIND_SLOW_WEIGHT = 0.55
WIND_SLOW_TAU_MIN = 2200.0  # ~1.5 days: weather systems
WIND_FAST_TAU_MIN = 600.0  # 10 h
# Turbine wind vs farm mean: static offset (std of the six turbine means) plus AR(1) deviation.
# Kelmarsh; the reference farm publishes no per-turbine data.
TURBINE_OFFSET_SIGMA = 0.045
TURBINE_DEVIATION_SIGMA = 0.115
TURBINE_DEVIATION_PHI = 0.749  # lag-1 at 10 min

# Farm-output statistics the wind and operation layers must reproduce (EPİAŞ 2019-2024,
# 52,608 hours, all twelve turbines in service). Checked in tests/plants/test_res_plant.py.
PLANT_OUTPUT_TARGETS = {
    "capacity_factor": (0.28, 0.35),  # yearly range on 24 MW
    "monthly_mean_mw": (10.29, 9.20, 8.74, 7.47, 5.62, 6.28, 9.36, 5.97, 5.77, 5.42, 7.20, 8.33),
    "autocorrelation": {1: 0.947, 3: 0.826, 6: 0.686, 12: 0.517, 24: 0.335, 72: 0.092},  # hours
    "histogram_pct": (39.5, 11.9, 8.5, 6.6, 5.3, 4.9, 4.5, 4.8, 6.3, 7.7),  # tenths of 24 MW
    "share_zero": 0.183,  # hours at <= 0.05 MW
    "hourly_change_mw": (0.92, 5.65, 8.82),  # |dP| p50, p95, p99
    "p999_mw": 23.9,
}

# --- Wind direction ---------------------------------------------------------------------------
# ASSUMPTION: the reference farm publishes no wind rose; the inland Aegean is dominated by
# northerly winds (etesians in summer). Spread and persistence are Kelmarsh's.
DIRECTION_MEAN_DEG = 20.0
DIRECTION_SIGMA_DEG = 73.6  # circular std; wrapped-normal sigma equals it
# 10-minute direction change std 7.8° ⇒ AR(1) time constant ≈ 30 h.
DIRECTION_TAU_MIN = 1780.0
VANE_SIGMA_DEG = 3.0  # ASSUMPTION: turbine-to-turbine vane difference
VANE_PHI = 0.6  # ASSUMPTION
# Yaw error (wind direction − nacelle position): std 7.1° above 6 m/s, lag-1 0.64.
YAW_ERROR_SIGMA_DEG = 7.1
YAW_ERROR_PHI = 0.64
YAW_LOW_WIND_EXPONENT = 0.8  # ASSUMPTION: error grows as (6/ws)^0.8 below 6 m/s (overall std 14.6°)

# --- Power curve (median of normal operation, per unit of 2050 kW) ---------------------------
POWER_CURVE = [
    (3.0, 0.0114),
    (3.5, 0.0280),
    (4.0, 0.0498),
    (4.5, 0.0766),
    (5.0, 0.1101),
    (5.5, 0.1518),
    (6.0, 0.2020),
    (6.5, 0.2618),
    (7.0, 0.3308),
    (7.5, 0.4104),
    (8.0, 0.4973),
    (8.5, 0.5905),
    (9.0, 0.6865),
    (9.5, 0.7790),
    (10.0, 0.8593),
    (10.5, 0.9199),
    (11.0, 0.9596),
    (11.5, 0.9825),
    (12.0, 0.9915),
    (12.5, 0.9959),
    (13.0, 0.9985),
    (13.5, 1.0),
]
# The reference farm's V90-2.0 starts at 4 m/s (manufacturer's published value; the MM92 at
# Kelmarsh starts at 3). The later start is what gives the farm its 18 % zero-output hours: with
# 3 m/s the simulated farm had 10 %.
CUT_IN_MS = 4.0
CUT_IN_HYSTERESIS_MS = 0.5  # ASSUMPTION: stops generating below 3.5 m/s
# Storm control: data show partial power at 19.5 m/s and none from 21 m/s.
CUT_OUT_MS = 20.0
CUT_BACK_IN_MS = 18.0  # ASSUMPTION
# Power scatter expressed as an effective-wind error: relative std 4.5 %, lag-1 0.595.
# It reproduces the measured spread of ±0.05 pu at 8–10 m/s and saturation at rated.
POWER_WIND_ERROR_SIGMA = 0.045
POWER_WIND_ERROR_PHI = 0.595
# At rated wind, power holds 2022–2062 kW (p10–p90 at 14 m/s), up to 2081 kW.
RATED_POWER_SIGMA = 0.007
RATED_POWER_MAX = 1.015

# Rotor speed (rpm) and blade pitch (°) along the operating curve.
ROTOR_CURVE = [
    (3.0, 8.14),
    (4.0, 8.36),
    (4.5, 8.87),
    (5.0, 9.32),
    (5.5, 10.07),
    (6.0, 10.91),
    (6.5, 11.79),
    (7.0, 12.65),
    (7.5, 13.48),
    (8.0, 14.20),
    (8.5, 14.70),
    (9.0, 14.98),
    (9.5, 15.10),
    (10.0, 15.13),
    (11.0, 15.16),
]
PITCH_CURVE = [
    (3.0, 1.5),
    (3.5, 1.0),
    (4.0, 0.5),
    (4.5, 0.1),
    (5.0, 0.0),
    (9.0, 0.1),
    (9.5, 0.5),
    (10.0, 1.3),
    (10.5, 2.5),
    (11.0, 3.8),
    (11.5, 5.2),
    (12.0, 6.5),
    (12.5, 7.7),
    (13.0, 8.8),
    (13.5, 9.9),
    (14.0, 10.7),
    (14.5, 11.5),
    (15.0, 12.4),
    (15.5, 13.2),
    (16.0, 14.2),
    (16.5, 14.9),
    (17.0, 15.7),
    (17.5, 16.7),
    (18.0, 17.7),
    (18.5, 18.4),
    (20.0, 20.5),
]
ROTOR_IDLE_RPM = 0.6  # median below cut-in
PITCH_IDLE_DEG = 45.0  # median below cut-in
PITCH_FEATHERED_DEG = 90.0  # storm stop; ASSUMPTION for fault and manual stops
ROTOR_NOISE_RPM = 0.05  # ASSUMPTION
PITCH_NOISE_DEG = 0.2  # ASSUMPTION

# --- Unit states ------------------------------------------------------------------------------
UNIT_STATE = {"stopped": 0, "ready": 1, "generating": 2}

# --- Stops (status log, 2017) -----------------------------------------------------------------
# Turbine stops other than grid loss and battery tests: 65.7 per turbine-year longer than
# 3 min, median 25 min, ~107 stopped hours per turbine-year in total (mean 1.44 h per stop).
# Lognormal with that median and mean: mu=ln(0.415), sigma=1.58 (p90 3.1 h vs measured 2.0 h,
# p99 16 h vs 13 h). Battery tests (50/yr, 2.3 min) are shorter than a step and left out.
STOPS_PER_YEAR = 65.7
STOP_LOG_MU = -0.88
STOP_LOG_SIGMA = 1.58
STOP_MAX_HOURS = 72.0  # ASSUMPTION: cap
# Grid loss stops the whole farm: 17 events in 2017, from 4 minutes to about a day, costing each
# turbine 37.6 h. Lognormal with median 0.5 h and mean 2.2 h.
GRID_LOSS_PER_YEAR = 17.0
GRID_LOSS_LOG_MU = -0.69
GRID_LOSS_LOG_SIGMA = 1.72
GRID_LOSS_MAX_HOURS = 30.0
# Long repairs (gearbox, generator, blade, waiting for a crane): one turbine out for weeks.
# At the reference farm the monthly maximum hour drops by one turbine (~2 MW, to 21.0-21.9 MW)
# in about 9 of 72 months in 2019-2024, and stays at 21.8 MW through all of 2025. ASSUMPTION
# sized from those dips: ~0.1 per turbine-year, lognormal, median 10 days, capped at a year.
MAJOR_REPAIRS_PER_YEAR = 0.1
MAJOR_REPAIR_LOG_MU = 5.48  # ln(240 h)
MAJOR_REPAIR_LOG_SIGMA = 1.0
MAJOR_REPAIR_MAX_HOURS = 8760.0

# --- Temperatures -----------------------------------------------------------------------------
# First-order lag of target = base + amb·T_air + p·P + p2·P² + running·[rotor turning], fitted
# jointly on all six turbines (P in pu). Cooling by wind makes some coefficients negative.
# rmse and acf10 describe the residual. It is split into a fixed per-turbine offset
# (THERMAL_OFFSET_SHARE of the variance) and AR(1) noise with the measured lag-1.
THERMAL = {
    "gearbox_oil_temperature": dict(
        tau_min=180, base=29.197, amb=0.308, p=-1.200, p2=-5.821, running=23.949, rmse=3.00, acf10=0.935
    ),
    "generator_bearing_temperature": dict(
        tau_min=60, base=30.513, amb=0.351, p=3.295, p2=-15.937, running=6.899, rmse=3.86, acf10=0.928
    ),
    "stator_temperature": dict(
        tau_min=90, base=40.139, amb=0.265, p=-31.696, p2=49.221, running=22.060, rmse=4.16, acf10=0.942
    ),
}
THERMAL_OFFSET_SHARE = 0.4  # ASSUMPTION: share of residual variance that is a fixed turbine offset
# The oil cooler holds gearbox oil below ~60 °C on every turbine (p99 59.6, p99.9 59.8, max 59.9).
GEARBOX_OIL_MAX = 59.9

# --- Drivetrain acceleration (mm/s², 10-minute mean) -----------------------------------------
# Median while generating, by power (pu); relative residual std 0.274, lag-1 0.745; per-turbine
# medians differ by about ±10 %. Stopped: median 39, p95 44.
DRIVETRAIN_CURVE = [
    (0.0, 42.0),
    (0.1, 49.0),
    (0.2, 61.5),
    (0.3, 74.8),
    (0.4, 88.7),
    (0.5, 103.5),
    (0.6, 115.4),
    (0.7, 125.5),
    (0.8, 134.3),
    (0.9, 143.4),
    (1.0, 162.2),
]
DRIVETRAIN_REL_SIGMA = 0.274
DRIVETRAIN_REL_PHI = 0.745
DRIVETRAIN_TURBINE_SIGMA = 0.08
DRIVETRAIN_IDLE = 39.0
DRIVETRAIN_IDLE_SIGMA = 2.5

# --- Ambient (nacelle ambient sensor) ---------------------------------------------------------
# ASSUMPTION: the reference farm publishes no temperatures. Inland Aegean climate on a ridge a
# few hundred metres up: about 7 °C in January and 26 °C in July, ~8 °C day/night swing.
# To confirm against the MGM normals of the nearest station. The Kelmarsh sensor read
# 4.5 (Jan) … 17.7 (Jul) °C with a 4.2 °C swing; the thermal fits above keep their
# air-temperature coefficients, and the gearbox oil cooler limit holds in a hotter summer.
AMBIENT = dict(annual_mean=16.5, seasonal_amplitude=9.5, warmest_day=205, daily_swing=8.0)
