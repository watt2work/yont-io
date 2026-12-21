"""Autocorrelated noise. Real plant residuals drift slowly; they are not independent per sample."""

import math
import random


class AR1:
    """Stationary first-order autoregressive process with a fixed standard deviation.

    `phi_ref` is the lag-1 autocorrelation measured at `ref_seconds` spacing. Stepping with a
    different `dt` rescales it as phi_ref ** (dt / ref_seconds), so the same physical memory is
    kept whether the simulator runs at 1 s or 10 min.
    """

    def __init__(self, rng: random.Random, sigma: float, phi_ref: float, ref_seconds: float = 600.0):
        if sigma < 0 or not 0 <= phi_ref < 1 or ref_seconds <= 0:
            raise ValueError("sigma >= 0, 0 <= phi_ref < 1 and ref_seconds > 0 are required")
        self.rng = rng
        self.sigma = sigma
        self.phi_ref = phi_ref
        self.ref_seconds = ref_seconds
        self.value = rng.gauss(0.0, sigma)
        self._dt = None  # phi and the innovation scale for the last step size
        self._phi = self._scale = 0.0

    def step(self, dt: float) -> float:
        if dt != self._dt:
            self._phi = self.phi_ref ** (dt / self.ref_seconds)
            self._scale = math.sqrt(1.0 - self._phi * self._phi)
            self._dt = dt
        self.value = self._phi * self.value + self._scale * self.rng.gauss(0.0, self.sigma)
        return self.value
