"""Observed portal visits, distinct people and overlapping foreground intervals."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request

from .auth import Principal, get_principal, require_role, require_site
from .config import settings
from .db import connect

router = APIRouter()
DayUnit = Literal["day", "week", "month"]
Period = Literal["daily", "weekly", "monthly", "since"]
User = Annotated[Principal, Depends(get_principal)]
LIVE = timedelta(seconds=90)


def track(db, session, subject, beat, now):
    prior = db.execute(
        "SELECT * FROM sw_visit WHERE session_id=%s AND tab_id=%s AND NOT closed FOR UPDATE",
        (session, beat.tab),
    ).fetchone()
    if prior:
        continuous = now - prior["last_at"] <= LIVE
        same = (
            beat.visible
            and continuous
            and prior["site_id"] == beat.site_id
            and prior["module"] == beat.module
            and prior["attentive"] == beat.attentive
        )
        db.execute(
            "UPDATE sw_visit SET last_at=%s,closed=%s WHERE id=%s",
            (now if continuous else prior["last_at"], not same, prior["id"]),
        )
        if same:
            return
    if beat.visible:
        db.execute(
            """INSERT INTO sw_visit(session_id,tab_id,subject,site_id,module,attentive,started_at,last_at)
                      VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
            (session, beat.tab, subject, beat.site_id, beat.module, beat.attentive, now, now),
        )


def bucket(day, unit):
    if unit == "week":
        return day - timedelta(days=day.weekday())
    return day.replace(day=1) if unit == "month" else day


def window(period, start, end, earliest):
    today = datetime.now(UTC).date()
    end = end or today
    defaults = {
        "daily": end,
        "weekly": end - timedelta(days=6),
        "monthly": end.replace(day=1),
        "since": min(earliest or end, end),
    }
    start = start or defaults[period]
    if start > end or end > today:
        raise HTTPException(422, "Geçersiz tarih aralığı.")
    return start, end


def midnight(d):
    return datetime.combine(d, time.min, UTC)


def summarize(users, visits, live, start, end, unit):
    # Count overlapping tabs/devices once per person, preferring the most recent focused module.
    left, right = midnight(start), midnight(end) + timedelta(days=1)
    people = {
        u["subject"]: dict(u, sessions=set(), days=set(), modules=Counter(), attention=0.0, online=0.0)
        for u in users
    }
    groups = {}
    modules, hours, weekdays = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    by_user, changes, observed = defaultdict(list), defaultdict(Counter), set()
    module_people, hour_people, habit_people = defaultdict(set), defaultdict(set), defaultdict(set)

    def period(day):
        return groups.setdefault(
            bucket(day, unit), {"users": set(), "sessions": set(), "attention": 0.0, "online": 0.0, "peak": 0}
        )

    for v in visits:
        if v["subject"] not in people:
            continue
        user = people[v["subject"]]
        a, b = max(left, v["started_at"]), min(right, v["last_at"])
        if a > b or a >= right:
            continue
        day = a.date()
        last_day = (b - timedelta(microseconds=1)).date() if b > a else day
        while day <= last_day:
            observed.add(day)
            user["days"].add(day)
            group = period(day)
            group["users"].add(v["subject"])
            group["sessions"].add(v["session_id"])
            group["peak"] = max(group["peak"], 1)
            day += timedelta(days=1)
        module_people[v["module"]].add(v["subject"])
        hour_people[a.hour].add(v["subject"])
        habit_people[a.weekday()].add(v["subject"])
        modules[v["module"]]["online"] += 0
        user["sessions"].add(v["session_id"])
        user["modules"][v["module"]] += 0
        if b > a:
            by_user[v["subject"]].extend([(a, 1, v), (b, -1, v)])
    for subject, events in by_user.items():
        active = {}
        previous = min(e[0] for e in events)
        for at, direction, visit in sorted(events, key=lambda e: (e[0], e[1], e[2]["id"])):
            if active and at > previous:
                top = max(active.values(), key=lambda v: (v["attentive"], v["started_at"], v["id"]))
                cursor = previous
                while cursor < at:
                    after = min(at, cursor.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))
                    seconds = (after - cursor).total_seconds()
                    d = cursor.date()
                    hour_people[cursor.hour].add(subject)
                    habit_people[d.weekday()].add(subject)
                    user = people[subject]
                    user["modules"][top["module"]] += seconds
                    for target in (
                        user,
                        period(d),
                        modules[top["module"]],
                        hours[cursor.hour],
                        weekdays[d.weekday()],
                    ):
                        target["online"] += seconds
                        target["attention"] += seconds if top["attentive"] else 0
                    changes[bucket(d, unit)][cursor] += 1
                    changes[bucket(d, unit)][after] -= 1
                    cursor = after
            if direction == 1:
                active[visit["id"]] = visit
            else:
                active.pop(visit["id"], None)
            previous = at
    if observed:
        day = start
        while day <= end:
            period(day)
            day += timedelta(days=1)
    for key, marks in changes.items():
        n = 0
        for _, delta in sorted(marks.items()):
            n += delta
            groups[key]["peak"] = max(groups[key]["peak"], n)
    online = {v["subject"]: v for v in live if v["subject"] in people}
    today = datetime.now(UTC).date()
    if online and start <= today <= end:
        current = period(today)
        current["peak"] = max(current["peak"], len(online))
    rows = []
    for u in people.values():
        best = u.pop("modules")
        u["top_module"] = best.most_common(1)[0][0] if best else None
        u["active_days"] = len(u.pop("days"))
        u["sessions"] = len(u["sessions"])
        latest = online.get(u["subject"])
        u["current_module"] = latest["module"] if latest else None
        u["attentive_now"] = bool(latest and latest["attentive"])
        rows.append(u)
    rows.sort(
        key=lambda u: (
            not bool(u["current_module"]),
            -(u["last_active"].timestamp() if u["last_active"] else 0),
            u["subject"],
        )
    )
    for key, group in modules.items():
        group["users"] = len(module_people[key])
    for h in range(24):
        hours[h]["users"] = len(hour_people[h])
    for d in range(7):
        weekdays[d]["users"] = len(habit_people[d])

    def series(items):
        return [{"key": k, **v} for k, v in sorted(items.items())]

    timeline = [
        {"key": k, **v, "users": len(v["users"]), "sessions": len(v["sessions"])}
        for k, v in sorted(groups.items())
    ]
    return {
        "users": rows,
        "timeline": timeline,
        "modules": series(modules),
        "hours": [{"key": h, **{"attention": 0, "online": 0, **hours[h]}} for h in range(24)],
        "habit": [{"key": d, **{"attention": 0, "online": 0, **weekdays[d]}} for d in range(7)],
        "from": start,
        "to": end,
        "summary": {
            "users": len(rows),
            "active_users": sum(r["sessions"] > 0 for r in rows),
            "new_users": sum(bool(r["first_seen"] and left <= r["first_seen"] < right) for r in rows),
            "sessions": sum(r["sessions"] for r in rows),
            "attention": sum(r["attention"] for r in rows),
            "online": sum(r["online"] for r in rows),
            "active_now": sum(r["attentive_now"] for r in rows),
            "online_now": sum(bool(r["current_module"]) for r in rows),
            "days": len(observed),
            "first_day": min(observed, default=None),
            "last_day": max(observed, default=None),
            "peak": max((r["peak"] for r in timeline), default=0),
            "busiest": max(modules, key=lambda m: modules[m]["online"], default=None),
        },
    }


@router.get("/analytics")
def analytics(
    request: Request,
    p: User,
    site_id: str | None = None,
    period: Period = "weekly",
    unit: DayUnit = "day",
    start: date | None = None,
    end: date | None = None,
):
    require_role(p, "admin")
    if site_id:
        require_site(p, site_id)
    # A facility endpoint always reads its own scope. The identity endpoint can report shared portal views.
    if settings.identity_url or not settings.platform_sites:
        site_id = settings.site_id
    sites = [site_id] if site_id else sorted(p.sites)
    # A central admin may have fewer rights on individual facilities. Resolve these on the owning APIs.
    if settings.platform_sites:

        def managed(site):
            peer = settings.platform_peers.get(site)
            if not peer:
                return False
            try:
                reply = httpx.get(
                    peer + "/api/v1/session",
                    cookies={settings.cookie_name: request.cookies[settings.cookie_name]},
                    timeout=3,
                    trust_env=False,
                )
                if reply.status_code == 403:
                    return False
                reply.raise_for_status()
                local = reply.json()
                return local.get("site_id") == site and "admin" in local.get("roles", [])
            except (httpx.HTTPError, ValueError) as exc:
                raise HTTPException(503, "Tesis yönetim kapsamı doğrulanamadı.") from exc

        with ThreadPoolExecutor(max_workers=8) as pool:
            sites = [s for s, allowed in zip(sites, pool.map(managed, sites), strict=True) if allowed]
        if not sites:
            raise HTTPException(403)
    with connect(settings.identity_url or None) as db:
        scope = """(v.site_id=ANY(%(sites)s) OR (%(global)s AND v.site_id IS NULL AND u.sites <@ %(sites)s::text[]))"""
        args = {"sites": sites, "global": site_id is None}
        users = db.execute(
            f"""SELECT u.subject,u.display_name,u.roles,min(v.started_at) first_seen,max(v.last_at) last_active
            FROM sw_user u LEFT JOIN sw_visit v ON u.subject=v.subject AND {scope}
            WHERE u.sites && %(sites)s::text[] GROUP BY u.subject""",
            args,
        ).fetchall()
        start, end = window(
            period, start, end, min((u["first_seen"].date() for u in users if u["first_seen"]), default=None)
        )
        args.update(left=midnight(start), right=midnight(end) + timedelta(days=1))
        visits = db.execute(
            f"""SELECT v.* FROM sw_visit v JOIN sw_user u USING(subject)
            WHERE {scope} AND u.sites && %(sites)s::text[] AND v.last_at >= %(left)s AND v.started_at < %(right)s""",
            args,
        )
        visits = visits.fetchall()
        live = db.execute(
            f"""SELECT DISTINCT ON (v.subject) v.subject,v.module,v.attentive
            FROM sw_visit v JOIN sw_user u USING(subject) JOIN sw_session s ON s.analytics_id=v.session_id
            WHERE {scope} AND u.active AND u.sites && %(sites)s::text[] AND s.expires_at>now() AND NOT v.closed
            AND v.last_at >= now()-interval '90 seconds' ORDER BY v.subject,v.attentive DESC,v.last_at DESC,v.id DESC""",
            args,
        ).fetchall()
    if site_id and not settings.platform_sites:
        from .admin_access import directory

        with connect() as local:
            allowed = {u["subject"]: u for u in directory(local, site_id)}
        users = [
            dict(
                u,
                roles=(
                    sorted(set(u["roles"]) & set(allowed[u["subject"]]["effective_roles"]))
                    if settings.identity_url
                    else allowed[u["subject"]]["effective_roles"]
                ),
            )
            for u in users
            if u["subject"] in allowed
        ]
        live = [v for v in live if v["subject"] in allowed and allowed[v["subject"]]["active"]]
    return summarize(users, visits, live, start, end, unit)
