"""
Martial arts plugin: classes a week for Muay Thai and kickboxing over a semester
(editable `semesters` setting), since tracking started, or the last 4 / 12 weeks.
Shown on the Martial arts page.
"""

import database as db
import sessions as sess

DEFAULT_SEMESTERS = [   # edit on the attendance card (saved as user_settings["semesters"])
    {"name": "Semester 1", "start": "2026-09-21", "end": "2026-12-21"},
    {"name": "Semester 2", "start": "2027-01-11", "end": "2027-05-22"},
]


def semesters():
    import json
    try:
        v = json.loads(db.get_setting("semesters") or "null")
        if isinstance(v, list) and v:
            return v
    except ValueError:
        pass
    return DEFAULT_SEMESTERS


def set_semesters(items):
    import json
    from datetime import date
    clean = []
    for it in items:
        name = str(it.get("name") or "").strip()[:40]
        s, e = date.fromisoformat(it["start"]), date.fromisoformat(it["end"])
        if not name or e <= s:
            raise ValueError(f"Check the dates for {name or 'the semester'}")
        clean.append({"name": name, "start": s.isoformat(), "end": e.isoformat()})
    db.set_setting("semesters", json.dumps(clean))


def attendance_ranges():
    """Time frames the attendance card can show, with their dates."""
    from datetime import date, timedelta
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    track = db.sessions_tracking_start()
    out = [{"key": f"sem{i}", "label": s["name"], "start": max(s["start"], track), "end": s["end"]}
           for i, s in enumerate(semesters()) if s["start"] <= today.isoformat()]
    out += [{"key": "since", "label": f"Since {date.fromisoformat(track).strftime('%-d %b')}", "start": track, "end": today.isoformat()},
            {"key": "4w", "label": "Last 4 weeks", "start": max(track, (monday - timedelta(weeks=4)).isoformat()), "end": today.isoformat()},
            {"key": "12w", "label": "Last 12 weeks", "start": max(track, (monday - timedelta(weeks=12)).isoformat()), "end": today.isoformat()}]
    return out


def attendance_overview(range_key=None):
    """Classes a week for Muay Thai and kickboxing over a time frame (a semester, since tracking
    started, last 4 / 12 weeks): average per full week, last 4 weeks, this week, per-week counts.
    A class counts if you confirmed it, or (from the tracking start on) the app assumes you went."""
    from datetime import date, timedelta
    ranges = attendance_ranges()
    current_sem = next((r for r in ranges if r["key"].startswith("sem") and r["start"] <= date.today().isoformat() <= r["end"]), None)
    rng = next((r for r in ranges if r["key"] == range_key), None) or current_sem or next(r for r in ranges if r["key"] == "since")
    start, end = date.fromisoformat(rng["start"]), date.fromisoformat(rng["end"])
    today = date.today()
    last_day = min(end, today)
    first = start - timedelta(days=start.weekday())
    rows = sess.get_sessions_with_assumptions(days=(today - first).days + 1)
    went = lambda s: s["attended"] if s["attended"] is not None else s.get("assumed_attended")
    week_starts = []
    ws = first
    while ws <= last_day:
        week_starts.append(ws)
        ws += timedelta(days=7)
    this_monday = today - timedelta(days=today.weekday())
    out = {"range": rng, "ranges": ranges, "semesters": semesters(), "since": db.sessions_tracking_start(),
           "weeks": [w.isoformat() for w in week_starts], "kinds": {}}
    for kind in ("muaythai", "kickboxing"):
        mine = [s for s in rows if went(s) and db.session_kind_for(s.get("calendar_name")) == kind
                and start.isoformat() <= s["session_date"] <= last_day.isoformat()]
        per_week = [sum(1 for s in mine if w.isoformat() <= s["session_date"] < (w + timedelta(days=7)).isoformat())
                    for w in week_starts]
        full = [n for w, n in zip(week_starts, per_week) if w < this_monday]     # this week isn't over
        out["kinds"][kind] = {
            "label": db.SESSION_KINDS[kind]["label"], "icon": db.SESSION_KINDS[kind]["icon"],
            "per_week": per_week,
            "avg": round(sum(full) / len(full), 1) if full else None,
            "last4": round(sum(full[-4:]) / len(full[-4:]), 1) if full else None,
            "this_week": per_week[-1] if week_starts and week_starts[-1] == this_monday else None,
            "total": len(mine), "confirmed": sum(1 for s in mine if s["attended"]),
        }
    return out
