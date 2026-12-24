"""Read effective historian records and sample calibrated, piecewise-linear signals in UTC."""

from itertools import groupby
from math import isfinite

from .dictionary import SENSOR_AT
from .historian import EFFECTIVE, of_series

# Corrections can move a record outside the requested tag or time range.
# Supersession must therefore be checked against the entire record identity.
TAG = "(s.site_id,s.equipment_id,s.source,s.signal)=(%(site)s,%(equipment)s,%(source)s,%(name)s)"
COLUMNS = "s.site_id,s.equipment_id,s.source,s.signal,s.epoch,s.unit,m.source_time,m.value,m.quality,m.revision"
WINDOW = f"""SELECT {COLUMNS},historian_record_id(n.stem,m.seq) AS record_id
    FROM historian_series s JOIN historian_points m ON m.series_id=s.id JOIN historian_names n ON n.id=m.name_id
    WHERE {TAG} AND {EFFECTIVE} AND m.source_time >= %(start)s AND m.source_time < %(end)s"""


def neighbour(where, order):
    return f"""(SELECT {COLUMNS},NULL::text AS record_id FROM historian_series s
        CROSS JOIN LATERAL {of_series(f"{EFFECTIVE} AND {where}", order)} m WHERE {TAG}
        ORDER BY m.source_time {order} FETCH FIRST 1 ROW WITH TIES)"""


RAW = (
    """SELECT source_time AS time,value,unit,quality,epoch,record_id,revision FROM ("""
    + WINDOW
    + """
    ) m ORDER BY source_time,epoch,record_id,revision LIMIT %(limit)s"""
)
# Include every record tied at either boundary, so ambiguous instants remain gaps.
BRACKETED = " UNION ALL ".join(
    [WINDOW, neighbour("m.source_time < %(start)s", "DESC"), neighbour("m.source_time >= %(end)s", "ASC")]
)
CALIBRATED = (
    """SELECT m.source_time AS time,m.quality,
    CASE WHEN d.unit=m.unit THEN m.value*d.scale+d.offset_value
         WHEN m.unit='kW' THEN m.value/1000 ELSE m.value END AS value,
    CASE WHEN d.unit=m.unit THEN d.normalized_unit WHEN m.unit='kW' THEN 'MW' ELSE m.unit END AS unit
    FROM ("""
    + BRACKETED
    + ") m LEFT JOIN LATERAL ("
    + SENSOR_AT.replace("%s", "NULL")
    + """
    ) d ON true ORDER BY m.source_time"""
)


def instants(rows):
    for time, group in groupby(rows, lambda r: r["time"]):
        records = iter(group)
        first = next(records)
        value, unit = first["value"], first["unit"]
        valid = value is not None and isfinite(value) and first["quality"].lower() == "good"
        for other in records:
            valid = valid and (other["value"], other["unit"], other["quality"].lower()) == (
                value,
                unit,
                "good",
            )
        yield time, value if valid else None, unit


def value_at(time, left, right, fallback):
    for point in (left, right):
        if point and point[0] == time:
            return point[1], point[2]
    unit = left[2] if left else right[2] if right else fallback
    if not left or not right or left[1] is None or right[1] is None or left[2] != right[2]:
        return None, unit
    fraction = (time - left[0]) / (right[0] - left[0])
    return left[1] * (1 - fraction) + right[1] * fraction, unit


def resample(rows, start, end, step, mode, unit):
    points = iter(instants(rows))
    left, right = None, next(points, None)
    while start < end:
        while right and right[0] <= start:
            left, right = right, next(points, None)
        stop = start + min(end - start, step)
        value, symbol = value_at(start, left, right, unit)
        if mode == "time_weighted":
            position, initial, average = start, value, 0.0
            valid = initial is not None
            while position < stop:
                boundary = min(stop, right[0]) if right else stop
                final, next_unit = value_at(boundary, left, right, unit)
                valid = valid and final is not None and next_unit == symbol
                if valid:
                    average += (initial * 0.5 + final * 0.5) * ((boundary - position) / (stop - start))
                if right and right[0] == boundary:
                    left, right = right, next(points, None)
                initial, position = final, boundary
            value = average if valid else None
        yield {
            "time": start,
            "value": value,
            "unit": symbol,
            "quality": "good" if value is not None else "missing",
        }
        start = stop
