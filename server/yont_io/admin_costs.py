"""Calendar-period accounting. Missing measurements propagate to their corresponding totals."""

from calendar import monthrange
from collections import defaultdict
from datetime import UTC, date, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query

from .admin_analytics import DayUnit, Period, bucket, midnight, window
from .admin_billing import changes, seat_list
from .admin_development import User, dev_scope
from .db import connect

router = APIRouter(prefix="/admin")
ZERO = Decimal(0)
MILLION = Decimal(1000000)


def total(values):
    values = list(values)
    return None if None in values else sum(values, ZERO)


def difference(a, b):
    return None if a is None or b is None else a - b


def charges(seats, history, prices, start, end):
    by_owner = defaultdict(list)
    days = defaultdict(list)
    monthly = []
    intervals = defaultdict(list)
    for c in history:
        intervals[c["seat_id"]].append(c)
    for seat in seats:

        def rate(day, seat=seat):
            if seat["contract_usd"] is not None:
                return seat["contract_usd"]
            eligible = [
                r
                for r in prices
                if r["name"] == seat["plan"] and r["kind"] == "plan" and r["effective"] <= day
            ]
            return max(eligible, key=lambda r: r["effective"])["monthly_usd"] if eligible else None

        last = min(end, seat["ends_on"] or end)
        day = max(start, seat["starts_on"])
        if day <= end <= last:
            monthly.append(rate(end))
        while day <= last:
            price = rate(day)
            daily = None if price is None else price / monthrange(day.year, day.month)[1]
            days[day].append(daily)
            a, b = midnight(day), midnight(day) + timedelta(days=1)
            unassigned = Decimal(86400)
            for c in intervals[seat["id"]]:
                lo, hi = max(a, c["at"]), min(b, c["until"] or b)
                if hi > lo and c["subject"]:
                    seconds = Decimal(str((hi - lo).total_seconds()))
                    by_owner[c["subject"]].append(None if daily is None else daily * seconds / 86400)
                    unassigned -= seconds
            if unassigned > 0:
                by_owner[None].append(None if daily is None else daily * unassigned / 86400)
            day += timedelta(days=1)
    return {k: total(v) for k, v in days.items()}, {k: total(v) for k, v in by_owner.items()}, total(monthly)


def metrics(records):
    return {
        "sessions": len(records),
        "tokens": total(r["tokens"] for r in records),
        "input_tokens": total(r["input_tokens"] for r in records),
        "output_tokens": total(r["output_tokens"] for r in records),
        "cost": total(r["token_cost"] for r in records),
        "ai_seconds": total(r["ai_seconds"] for r in records),
        "unpriced": sum(r["token_cost"] is None for r in records),
    }


def grouped(records, key):
    groups = defaultdict(list)
    for r in records:
        groups[r[key]].append(r)
    return [{"key": k, **metrics(rows)} for k, rows in sorted(groups.items(), key=lambda x: str(x[0]))]


SESSIONS = """
 SELECT s.id,s.owner,s.started_at,coalesce(m.module,b.module,f.module,'general') module,
 coalesce(r.model_id,m.model) model,coalesce(m.billing,CASE WHEN s.tool='local' THEN 'local' END) billing,
 CASE WHEN r.session_id IS NULL THEN m.input_tokens ELSE u.inp END input_tokens,
 CASE WHEN r.session_id IS NULL THEN m.output_tokens ELSE u.out END output_tokens,
 CASE WHEN r.session_id IS NULL THEN m.ai_seconds ELSE u.seconds END ai_seconds,m.added,m.removed,s.cost,s.currency,
 CASE WHEN r.currency='USD' THEN r.input_price END input_price,CASE WHEN r.currency='USD' THEN r.output_price END output_price,
 true fde,EXISTS(SELECT 1 FROM sw_merged_pr pr WHERE pr.session_id=s.id AND pr.added IS NOT NULL AND pr.removed IS NOT NULL) pr_lines
 FROM sw_ai_session s LEFT JOIN sw_ai_measure m ON m.session_id=s.id LEFT JOIN sw_dev_batch b ON b.session_id=s.id
 LEFT JOIN sw_feedback f ON f.id=s.feedback_id LEFT JOIN sw_feedback_run r ON r.session_id=s.id
 LEFT JOIN LATERAL (SELECT CASE WHEN count(*)=count(input_tokens) THEN sum(input_tokens) END inp,
 CASE WHEN count(*)=count(output_tokens) THEN sum(output_tokens) END out,
 CASE WHEN count(*)=count(ai_seconds) THEN sum(ai_seconds) END seconds FROM sw_feedback_usage WHERE session_id=s.id) u ON true
 WHERE s.site_id=%(site)s AND s.started_at >= %(left)s AND s.started_at < %(right)s
 UNION ALL SELECT id,owner,started_at,module,model,'local',input_tokens,output_tokens,ai_seconds,0,0,NULL,NULL,NULL,NULL,false,false
 FROM sw_model_call WHERE site_id=%(site)s AND started_at >= %(left)s AND started_at < %(right)s
"""


@router.get("/costs")
def costs(
    p: User,
    period: Period = "monthly",
    unit: DayUnit = "day",
    start: date | None = None,
    end: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 12,
):
    site = dev_scope(p)
    with connect() as db:
        earliest = db.execute(
            """SELECT least((SELECT min(started_at)::date FROM sw_ai_session WHERE site_id=%(s)s),
           (SELECT min(starts_on) FROM sw_subscription WHERE site_id=%(s)s),(SELECT min(merged_at)::date FROM sw_merged_pr WHERE site_id=%(s)s),
           (SELECT min(started_at)::date FROM sw_model_call WHERE site_id=%(s)s)) d""",
            {"s": site},
        ).fetchone()["d"]
        start, end = window(period, start, end, earliest)
        args = {"site": site, "left": midnight(start), "right": midnight(end) + timedelta(days=1)}
        rows = db.execute(SESSIONS, args).fetchall()
        prs = db.execute(
            """SELECT * FROM sw_merged_pr WHERE site_id=%(site)s AND merged_at >= %(left)s AND merged_at < %(right)s""",
            args,
        ).fetchall()
        price_rows = db.execute(
            "SELECT * FROM sw_ai_price WHERE site_id=%s ORDER BY effective DESC", (site,)
        ).fetchall()
        classic = db.execute("SELECT * FROM sw_classic_sdlc WHERE site_id=%s", (site,)).fetchone()
        daily, by_owner, monthly = charges(seat_list(db, site), changes(db, site), price_rows, start, end)
    by_date = defaultdict(list)
    pr_dates = defaultdict(list)
    by_repo = defaultdict(int)
    recorded = defaultdict(list)
    for r in rows:
        day = r["started_at"].astimezone(UTC).date()
        if r["currency"] and r["cost"] is not None:
            recorded[r["currency"]].append(r["cost"])
        price = next(
            (
                v
                for v in price_rows
                if v["kind"] == "model" and v["name"] == r["model"] and v["effective"] <= day
            ),
            None,
        )
        i, o = r["input_price"], r["output_price"]
        if i is None and price:
            i, o = price["input_usd"], price["output_usd"]
        x, y = r["input_tokens"], r["output_tokens"]
        r["tokens"] = total([x, y])
        r["token_cost"] = None if None in (x, y, i, o) else (x * i + y * o) / MILLION
        r["api_spend"] = (
            (r["cost"] if r["currency"] == "USD" else r["token_cost"] if r["cost"] is None else None)
            if r["billing"] == "api"
            else ZERO
            if r["billing"] in ("subscription", "local")
            else None
        )
        by_date[bucket(day, unit)].append(r)
    for pr in prs:
        pr_dates[bucket(pr["merged_at"].astimezone(UTC).date(), unit)].append(pr)
        by_repo[pr["repo"]] += 1
    totals = metrics(rows)
    billed = total(r["api_spend"] for r in rows)
    subscription = total(daily.values())
    covered = (
        total(r["token_cost"] for r in rows if r["billing"] == "subscription")
        if all(r["billing"] for r in rows)
        else None
    )
    count_days = (end - start).days + 1

    def lines(rs, ps, field):
        return total([p[field] for p in ps] + [r[field] for r in rs if not r["pr_lines"]])

    def period_days():
        for offset in range(count_days):
            yield start + timedelta(days=offset)

    buckets = defaultdict(list)
    for d in period_days():
        buckets[bucket(d, unit)].append(daily.get(d, ZERO))
    timeline = []
    for k, values in sorted(buckets.items()):
        rs = by_date[k]
        ps = pr_dates[k]
        added, removed = lines(rs, ps, "added"), lines(rs, ps, "removed")
        timeline.append(
            {
                "key": k,
                **metrics(rs),
                "subscription": total(values),
                "api_spend": total(r["api_spend"] for r in rs),
                "added": added,
                "removed": removed,
                "diff": difference(added, removed),
                "prs": len(ps),
            }
        )
    modules = grouped(rows, "module")
    for m in modules:
        m["share"] = m["cost"] / totals["cost"] if totals["cost"] and m["cost"] is not None else None
    owners = {r["key"]: r for r in grouped(rows, "owner")}
    for owner in by_owner:
        owners.setdefault(owner, {"key": owner, **metrics([])})
    for owner, row in owners.items():
        row["subscription"] = by_owner.get(owner, ZERO)
        row["api_spend"] = total(r["api_spend"] for r in rows if r["owner"] == owner)
    classic_cost = classic["hours_per_pr"] * classic["hourly_usd"] * len(prs) if classic else None
    review = classic["review_hours_per_pr"] * classic["hourly_usd"] * len(prs) if classic else None
    actual = total([subscription, billed, review])
    end_page = max(1, (len(timeline) + size - 1) // size)
    page = min(page, end_page)
    return {
        "from": start,
        "to": end,
        "timeline": timeline[::-1][(page - 1) * size : page * size],
        "series": [{k: r[k] for k in ("key", "tokens", "cost", "diff")} for r in timeline],
        "page": page,
        "pages": end_page,
        "modules": modules,
        "owners": list(owners.values()),
        "models": grouped(rows, "model"),
        "repositories": [
            {"repo": k, "prs": n, "per_day": n / count_days} for k, n in sorted(by_repo.items())
        ],
        "classic": classic,
        "recorded": [
            {"currency": currency, "sessions": len(amounts), "amount": sum(amounts, ZERO)}
            for currency, amounts in sorted(recorded.items())
        ],
        "summary": {
            **totals,
            "subscription": subscription,
            "monthly": monthly,
            "billed": billed,
            "added": lines(rows, prs, "added"),
            "removed": lines(rows, prs, "removed"),
            "prs": len(prs),
            "per_day": len(prs) / count_days,
            "fdes": len({r["owner"] for r in rows if r["fde"]}),
            "classic": classic_cost,
            "review": review,
            "actual": actual,
            "savings": difference(classic_cost, actual),
            "covered": covered,
            "subscription_difference": difference(covered, subscription),
        },
    }
