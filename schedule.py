"""
Your regular weekly schedule, projected into the future.

Almost everything in the calendars repeats (Muay Thai, kickboxing, gym,
lectures), so instead of fetching every occurrence months ahead we read each
repeating event's pattern once (cached, refreshed every 12 h) and expand it
locally. One-off events still come from Outlook directly.
"""

import json
import time
from datetime import date, datetime, timedelta

import database as db

REFRESH_SEC = 12 * 3600
DAY_INDEX = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
             "friday": 4, "saturday": 5, "sunday": 6}


def _load_series(force=False):
    cached = db.get_setting("recurring_series")
    at = float(db.get_setting("recurring_series_at", "0") or 0)
    if cached and not force and time.time() - at < REFRESH_SEC:
        return json.loads(cached)
    try:
        import outlook
        if not outlook.is_connected():
            return json.loads(cached) if cached else []
        series = outlook.get_recurring_series()
        db.set_setting("recurring_series", json.dumps(series))
        db.set_setting("recurring_series_at", str(time.time()))
        return series
    except Exception as e:
        print(f"[schedule] refresh failed: {e}")
        return json.loads(cached) if cached else []


def refresh():
    return _load_series(force=True)


def _occurrences(series, start, end):
    """Dates in [start, end) on which a series occurs (daily / weekly / monthly)."""
    p, r = series.get("pattern", {}), series.get("range", {})
    first = date.fromisoformat(r.get("startDate") or series["start"][:10])
    last = date.fromisoformat(r["endDate"]) if r.get("type") == "endDate" and r.get("endDate") else None
    max_n = r.get("numberOfOccurrences") if r.get("type") == "numbered" else None
    interval = max(1, int(p.get("interval") or 1))
    kind = p.get("type")
    days = {DAY_INDEX[d.lower()] for d in p.get("daysOfWeek") or [] if d.lower() in DAY_INDEX}

    out, n = [], 0
    d = first
    hard_stop = min(end, last + timedelta(days=1)) if last else end
    while d < hard_stop:
        hit = False
        if kind == "daily":
            hit = (d - first).days % interval == 0
        elif kind == "weekly":
            week_no = ((d - timedelta(days=d.weekday())) - (first - timedelta(days=first.weekday()))).days // 7
            hit = d.weekday() in days and week_no % interval == 0
        elif kind == "absoluteMonthly":
            hit = d.day == int(p.get("dayOfMonth") or first.day) and \
                ((d.year - first.year) * 12 + d.month - first.month) % interval == 0
        if hit:
            n += 1
            if max_n and n > max_n:
                break
            if d >= start:
                out.append(d)
        d += timedelta(days=1)
    return out


def projected_sessions(start, end):
    """Expected Muay Thai / kickboxing / gym sessions in [start, end) from the
    repeating events in your session calendars, with whether each is likely hard
    (based on your average rating for that calendar)."""
    import readiness as rd
    stats = db.get_session_manual_stats()
    out = []
    import outlook
    import away
    import sports
    for s in _load_series():
        kind = db.session_kind_for(s.get("calendar"))
        if not kind or outlook.is_run_title(s.get("subject")):
            continue
        st = datetime.fromisoformat(s["start"])
        mins = int((datetime.fromisoformat(s["end"]) - st).total_seconds() // 60)
        avg = (stats.get(s["calendar"], {}) or {}).get("avg_rating") or 6
        effort = avg / 10 * mins / 60 * 100 * rd.class_factor(kind)
        import away
        for d in _occurrences(s, start, end):
            if away.hides(d, s.get("calendar")):
                continue                      # away from home: your club classes aren't happening
            out.append({"date": d.isoformat(), "time": st.strftime("%H:%M"), "duration_min": mins,
                        "kind": kind, "calendar": s["calendar"], "title": s.get("subject"),
                        "hard": rd.is_hard_session(kind, effort, avg)})
    # One-off classes in your class calendars too (e.g. a London timetable added for a trip)
    try:
        seen = {(x["date"], x["time"], x["calendar"]) for x in out}
        tracked = {c["calendar_name"] for c in db.get_tracked_session_calendars()} | {sports.get("TITLE_SESSIONS")}
        for ev in outlook.get_events_in_range(start.isoformat(), end.isoformat()):
            cal, st_ = ev.get("_calendar") or "", (ev.get("start") or {}).get("dateTime") or ""
            if ev.get("isAllDay") or cal not in tracked or outlook.is_run_title(ev.get("subject")) or not st_:
                continue
            d, t = st_[:10], st_[11:16]
            if (d, t, cal) in seen or away.hides(d, cal):
                continue
            kind = db.session_kind_for(cal) or "muaythai"
            mins = int((datetime.fromisoformat(((ev.get("end") or {}).get("dateTime") or st_)[:19])
                        - datetime.fromisoformat(st_[:19])).total_seconds() // 60) or 60
            avg = (stats.get(cal, {}) or {}).get("avg_rating") or 6
            effort = avg / 10 * mins / 60 * 100 * rd.class_factor(kind)
            out.append({"date": d, "time": t, "duration_min": mins, "kind": kind, "calendar": cal,
                        "title": ev.get("subject"), "hard": rd.is_hard_session(kind, effort, avg)})
            seen.add((d, t, cal))
    except Exception as e:
        print(f"[schedule] one-off classes: {e}")
    out.sort(key=lambda x: (x["date"], x["time"]))
    return out


def projected_club_runs(start, end):
    """Repeating runs in session calendars (e.g. "Muay Thai Run 5k") in [start, end)."""
    import re
    import outlook
    out = []
    for s in _load_series():
        if not db.session_kind_for(s.get("calendar")) or not outlook.is_run_title(s.get("subject")):
            continue
        st = datetime.fromisoformat(s["start"])
        m = re.search(r"(\d+(?:\.\d+)?)\s?k(?:m)?\b", s.get("subject") or "", re.I)
        km = float(m.group(1)) if m else None
        import sports
        kind = sports.hook("club_run_kind", s.get("subject"), default=None) or {}
        import away
        for d in _occurrences(s, start, end):
            if away.hides(d, s.get("calendar")):
                continue                      # away: no club run — the plan puts its own run there
            out.append({"date": d.isoformat(), "time": st.strftime("%H:%M"), "title": s.get("subject"),
                        "calendar": s["calendar"], "km": km,
                        "quality": bool(kind.get("quality") or kind.get("hard")),
                        "speed": bool(kind.get("intensity")) and not (kind.get("quality") or kind.get("hard")),
                        "label": kind.get("label"), "intensity": kind.get("intensity")})
    return out
