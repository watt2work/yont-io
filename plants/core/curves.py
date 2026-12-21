"""Measured curves as tables of (x, y) knots, read by linear interpolation."""

import bisect


def interp(table: list[tuple[float, float]], x: float) -> float:
    """Piecewise-linear value of `table` at `x`; flat beyond the first and last knot."""
    xs = [p[0] for p in table]
    if x <= xs[0]:
        return table[0][1]
    if x >= xs[-1]:
        return table[-1][1]
    i = bisect.bisect_right(xs, x)
    (x0, y0), (x1, y1) = table[i - 1], table[i]
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
