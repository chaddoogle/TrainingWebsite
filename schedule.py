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
    for s in _load_series():
        kind = db.session_kind_for(s.get("calendar"))
        if not kind or outlook.is_run_title(s.get("subject")):
            continue
        st = datetime.fromisoformat(s["start"])
        mins = int((datetime.fromisoformat(s["end"]) - st).total_seconds() // 60)
        avg = (stats.get(s["calendar"], {}) or {}).get("avg_rating") or 6
        effort = avg / 10 * mins / 60 * 100 * rd.class_factor(kind)
        for d in _occurrences(s, start, end):
            out.append({"date": d.isoformat(), "time": st.strftime("%H:%M"), "duration_min": mins,
                        "kind": kind, "calendar": s["calendar"], "title": s.get("subject"),
                        "hard": rd.is_hard_session(kind, effort, avg)})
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
        for d in _occurrences(s, start, end):
            out.append({"date": d.isoformat(), "time": st.strftime("%H:%M"), "title": s.get("subject"),
                        "calendar": s["calendar"], "km": km,
                        "quality": bool(kind.get("quality") or kind.get("hard")),
                        "speed": bool(kind.get("intensity")) and not (kind.get("quality") or kind.get("hard")),
                        "label": kind.get("label"), "intensity": kind.get("intensity")})
    return out
