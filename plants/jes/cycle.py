"""Reduced physics of one pressure level of an n-pentane ORC with an air-cooled condenser.

Each level is a turbine between its vaporizer and its own condenser section. The model keeps
what a SCADA sees and what the plant's output reacts to:

- Heat in follows the brine: the working-fluid flow scales with the brine heat (`heat`, 1 at
  design) and the vaporizer pressure slides with it (fixed turbine nozzles).
- Turbine: dh = c (1 - (p_c / p_e)^K), K = R / cp of pentane vapour, with an efficiency loss
  away from the design pressure ratio.
- Condenser: the heat that the turbine does not convert goes to the air;
  Q = eps m_air cp (T_c - T_air), eps = 1 - exp(-NTU), and the condensing temperature sets the
  pressure through the pentane saturation curve. The fans have variable-speed drives: slower
  fans move less air (air ~ speed, fan power ~ speed^3) but give a higher NTU (UA ~ m_air^0.5);
  fouling lowers the NTU. In cold weather the drives slow down to hold the minimum condensing
  pressure.

The steady state of a level is solved by a few fixed-point steps warm-started from the last
one; the condensing temperature then lags it by a few minutes. Constants:
plants/jes/calibration.py.
"""

import math

from . import calibration as c


def saturation_pressure(t: float) -> float:
    """n-pentane saturation pressure (kPa) at `t` °C."""
    return 100.0 * 10 ** (c.ANTOINE_A - c.ANTOINE_B / (t + 273.15 + c.ANTOINE_C))


def saturation_temperature(p: float) -> float:
    """n-pentane saturation temperature (°C) at `p` kPa."""
    return c.ANTOINE_B / (c.ANTOINE_A - math.log10(p / 100.0)) - c.ANTOINE_C - 273.15


class Level:
    """One ORC pressure level: vaporizer pressure, turbine, condenser section and its fans."""

    def __init__(self, name: str, design: dict, design_air: float = c.DESIGN_AIR):
        self.name = name
        self.d = design
        self.fans = design["fans"]
        self.p_cd = design["condensing_pressure"]
        self.t_cd = saturation_temperature(self.p_cd)
        eps = design["heat_rejected"] / (design["air_flow"] * c.CP_AIR * (self.t_cd - design_air))
        self.ntu = -math.log(1.0 - eps)
        self.f_design = 1.0 - (self.p_cd / design["inlet_pressure"]) ** c.EXPANSION_K
        self.heat_in = design["heat_rejected"] + design["work"]  # kW at design
        # fan power at full speed: the plant total shared by the design air flow of each section
        total_air = sum(d["air_flow"] for d in c.LEVELS.values())
        self.fan_kw_full = c.FAN_KW_TOTAL * design["air_flow"] / total_air
        # state
        self.in_service = self.fans  # fans available (a tripped fan leaves service)
        self.speed = 1.0  # common speed of the variable-speed fan drives, 0..1
        self.t_c = self.t_cd  # condensing temperature, lagged
        self._t_eq = self.t_cd  # last steady-state solution (warm start)

    def inlet_pressure(self, heat: float) -> float:
        return self.d["inlet_pressure"] * max(heat, 0.05)

    def work(self, p_c: float, heat: float) -> float:
        """Turbine output (kW) at condensing pressure `p_c` and heat fraction `heat`."""
        if heat <= 0.0:
            return 0.0
        p_e = self.inlet_pressure(heat)
        if p_c >= p_e:
            return 0.0
        r = math.log(p_c / self.p_cd)
        shape = (1.0 - (p_c / p_e) ** c.EXPANSION_K) / self.f_design
        return max(0.0, self.d["work"] * heat * shape * (1.0 - c.OFF_DESIGN_PENALTY * r * r))

    def equilibrium(self, t_air: float, air_share: float, heat: float, fouling: float = 0.0) -> float:
        """Steady condensing temperature (°C) when the fans move `air_share` of the design air."""
        if heat <= 0.0:
            return t_air
        share = max(air_share, 0.03)  # a stopped bank still passes some natural draft
        m_cp = self.d["air_flow"] * share * c.CP_AIR
        ntu = self.ntu * share ** (-c.ACC_UA_EXPONENT) * max(0.05, 1.0 - fouling)
        eps = 1.0 - math.exp(-ntu)
        t = max(self._t_eq, t_air + 1.0)
        for _ in range(5):
            q = self.heat_in * heat - self.work(saturation_pressure(t), heat)
            t = t_air + q / (eps * m_cp)
        return t

    def speed_needed(self, t_air: float, heat: float, fouling: float, p_min: float) -> float:
        """Highest fan speed (0..1) that keeps the condensing pressure at or above `p_min`."""
        service = self.in_service / self.fans
        if service <= 0.0 or saturation_pressure(self.equilibrium(t_air, service, heat, fouling)) >= p_min:
            return 1.0
        lo, hi = c.FAN_MIN_SPEED, 1.0
        if saturation_pressure(self.equilibrium(t_air, lo * service, heat, fouling)) < p_min:
            return lo
        for _ in range(10):
            mid = 0.5 * (lo + hi)
            if saturation_pressure(self.equilibrium(t_air, mid * service, heat, fouling)) >= p_min:
                lo = mid
            else:
                hi = mid
        return lo

    def step(self, dt: float, t_air: float, heat: float, fouling: float) -> dict:
        """Advance the level by `dt` s. The fan drives move the speed toward the one that holds
        the minimum condensing pressure, at a limited rate."""
        if heat > 0.0:
            target = self.speed_needed(t_air, heat, fouling, c.CONDENSING_PRESSURE_MIN)
            slew = c.FAN_SLEW_PER_MINUTE * dt / 60.0
            self.speed += max(-slew, min(slew, target - self.speed))
        else:
            self.speed = 0.0
        share = self.speed * self.in_service / self.fans
        self._t_eq = self.equilibrium(t_air, share, heat, fouling) if heat > 0 else t_air
        a = 1.0 - math.exp(-dt / (60.0 * c.CONDENSER_TAU_MINUTES))
        self.t_c += a * (self._t_eq - self.t_c)
        p_c = saturation_pressure(self.t_c)
        work = self.work(p_c, heat)
        running = self.in_service if self.speed > 0 else 0
        return {
            "condensing_pressure": p_c,
            "condensing_temperature": self.t_c,
            "inlet_pressure": self.inlet_pressure(heat) if heat > 0 else saturation_pressure(t_air),
            "inlet_temperature": saturation_temperature(self.inlet_pressure(heat)) if heat > 0 else t_air,
            "fans_running": running,
            "fan_speed": self.speed,
            "fan_kw": self.fan_kw_full * (self.in_service / self.fans) * self.speed**3,
            "work_kw": work,
            "pump_kw": self.d["pump_kw"] * heat,
            "flow": self.d["flow"] * heat,
        }
