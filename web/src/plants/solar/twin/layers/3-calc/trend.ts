// Layer 3 · Calculation. A trend through daily values and when it reaches a limit. The slope is Theil–Sen: the median
// of the slopes between every pair of days, so a few odd days (a humid morning, a cloudy day) do not pull it. How sure
// the trend is comes from how many of those pair slopes agree in sign. Every number here is an assumption of this
// project, to be checked against real histories.

/** A trend says when it reaches its limit only if it is this sure, and only this far ahead. */
export const TREND_MIN_DAYS = 7
export const AGREE_HIGH = 0.8, AGREE_MEDIUM = 0.65
export const HORIZON_DAYS = 60

export type Confidence = 'high' | 'medium' | 'low'

export type Forecast = {
  /** Change a day: in the value's unit, or as a share (−0.04 = 4 % less a day) for a trend read on a log scale. */
  perDay: number
  /** The trend's value on the last day. */
  now: number
  /** Days from the last day until the trend reaches the limit; null when it is not heading there, or not within
   *  `HORIZON_DAYS`, or not sure enough to say. 0 when it is already past. */
  days: number | null
  confidence: Confidence
  /** Days with a value. */
  points: number
}

const median = (values: number[]) => {
  const sorted = [...values].sort((a, b) => a - b)
  const mid = sorted.length >> 1
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

/** Theil–Sen line through the points that have a value, and the share of pair slopes that agree with its sign. */
export function theilSen(xs: readonly number[], ys: readonly number[]) {
  const points = xs.map((x, k) => [x, ys[k]] as const).filter(([x, y]) => Number.isFinite(x) && Number.isFinite(y))
  const slopes: number[] = []
  for (let a = 0; a < points.length; a++) {
    for (let b = a + 1; b < points.length; b++) if (points[b][0] !== points[a][0]) slopes.push((points[b][1] - points[a][1]) / (points[b][0] - points[a][0]))
  }
  if (!slopes.length) return { slope: 0, intercept: points[0]?.[1] ?? Number.NaN, agree: 0, points: points.length }
  const slope = median(slopes)
  const intercept = median(points.map(([x, y]) => y - slope * x))
  const sign = Math.sign(slope)
  const agree = sign === 0 ? 0 : slopes.filter((value) => Math.sign(value) === sign).length / slopes.length
  return { slope, intercept, agree, points: points.length }
}

/** When the daily values reach `limit`, going `up` or down. With `log`, the trend is read on a log scale: a value that
 *  loses the same share each day (insulation does) is a straight line there. A change smaller than `least` a day (in
 *  `perDay`'s terms) is no trend: a flat series with a little noise must not read as heading anywhere. */
export function forecast(values: readonly number[], limit: number, direction: 'up' | 'down', { log = false, least = 0 } = {}): Forecast {
  const xs = values.map((_, k) => k)
  const ys = values.map((value) => (log ? (value > 0 ? Math.log(value) : Number.NaN) : value))
  const line = theilSen(xs, ys)
  const last = values.length - 1
  const at = line.intercept + line.slope * last
  const now = log ? Math.exp(at) : at
  const perDay = log ? Math.exp(line.slope) - 1 : line.slope
  const confidence: Confidence =
    line.points >= 10 && line.agree >= AGREE_HIGH ? 'high' : line.points >= TREND_MIN_DAYS && line.agree >= AGREE_MEDIUM ? 'medium' : 'low'
  const target = log ? Math.log(limit) : limit
  const past = direction === 'up' ? at >= target : at <= target
  const heading = (direction === 'up' ? line.slope > 0 : line.slope < 0) && Math.abs(perDay) >= least
  let days: number | null = null
  if (past) days = 0
  else if (heading && confidence !== 'low') {
    const ahead = (target - at) / line.slope
    days = ahead <= HORIZON_DAYS ? ahead : null
  }
  return { perDay, now, days, confidence, points: line.points }
}
