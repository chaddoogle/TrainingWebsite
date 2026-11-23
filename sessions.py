"""
Martial arts session tracker.

Syncs events from tracked Outlook calendars into martial_arts_sessions,
then computes smart attendance assumptions:

  - Default assumption: attended = True
  - Skip assumption (assume False) if:
      a) The calendar's manual attendance rate is below 50%
      b) This session clashes with another session from a calendar
         that has a higher manual attendance rate
"""

import outlook
import database as db
from datetime import datetime


def _compute_recovery(rating, duration_min, factor=1.0):
    """Return (re_score, recovery_label) similar to Strava Relative Effort.
    factor: readiness.class_factor() — how much classes count vs runs."""
    if rating is None:
        return None, None
    dur = duration_min or 60
    re = (rating / 10.0) * (dur / 60.0) * 100 * factor
    if re < 25:
        label = "Light · 12–18h"
    elif re < 55:
        label = "Moderate · 24h"
    elif re < 90:
        label = "Hard · 36–48h"
    else:
        label = "Very Hard · 48–72h"
    return round(re, 1), label


def sync_sessions(days=90):
    """Pull past events from all tracked calendars and upsert into the DB."""
    calendars = db.get_tracked_session_calendars()
    total_new = 0

    for cal in calendars:
        try:
            events = outlook.get_past_events(
                calendar_id=cal["calendar_id"],
                account_id=cal["account_id"],
                days_back=days,
            )
        except Exception:
            continue

        for ev in events:
            if outlook.is_run_title(ev.get("subject")):
                continue   # club runs count as runs, not sessions
            start = ev.get("start", {})
            dt_str = start.get("dateTime", "")
            date_str = dt_str[:10] if dt_str else start.get("date", "")
            time_str = dt_str[11:16] if len(dt_str) > 10 else ""

            # Duration in minutes
            end_dt_str = ev.get("end", {}).get("dateTime", "")
            duration_min = None
            if dt_str and end_dt_str:
                try:
                    fmt = "%Y-%m-%dT%H:%M:%S"
                    s = datetime.strptime(dt_str[:19], fmt)
                    e = datetime.strptime(end_dt_str[:19], fmt)
                    duration_min = int((e - s).total_seconds() / 60)
                except Exception:
                    pass

            db.upsert_martial_arts_session(
                event_id=ev["id"],
                account_id=cal["account_id"],
                calendar_id=cal["calendar_id"],
                calendar_name=cal["calendar_name"],
                session_date=date_str,
                session_time=time_str,
                duration_min=duration_min,
                title=ev.get("subject", cal["calendar_name"]),
            )
            total_new += 1

    return total_new


def get_sessions_with_assumptions(days=90):
    """
    Return sessions from the DB with smart attendance/rating assumptions
    applied to any that haven't been manually set.
    """
    sessions = [s for s in db.get_martial_arts_sessions(days=days)
                if not outlook.is_run_title(s.get("title"))]   # club runs count as runs
    if not sessions:
        return sessions

    stats = db.get_session_manual_stats()

    # Build a lightweight time-window list for clash detection
    # Only process past sessions (not future ones)
    today = datetime.utcnow().date().isoformat()
    past = [s for s in sessions if s["session_date"] <= today]

    # Build a lookup of rated sessions per calendar for rolling avg
    # (only sessions with an explicit rating, keyed by calendar_name)
    start = db.sessions_tracking_start()
    rated_by_cal: dict[str, list[dict]] = {}
    for s in past:
        if s["rating"] is not None and s["session_date"] >= start:
            rated_by_cal.setdefault(s["calendar_name"], []).append(s)

    # Compute assumed values
    for s in past:
        s["assumed_attended"] = None
        s["assumed_rating"] = None
        if s["session_date"] < start:
            # Before tracking started: only what you confirmed yourself counts, nothing is estimated
            _set_recovery(s, s["rating"] if s["attended"] else None)
            continue

        # ── Rating assumption: avg of same calendar in the previous 4 weeks ──
        if s["rating"] is None:
            prev = [
                r["rating"] for r in rated_by_cal.get(s["calendar_name"], [])
                if r["session_date"] < s["session_date"]
                and (datetime.fromisoformat(s["session_date"]) - datetime.fromisoformat(r["session_date"])).days <= 28
            ]
            if prev:
                s["assumed_rating"] = round(sum(prev) / len(prev), 1)

        # ── Attendance assumption ─────────────────────────────────────────────
        if s["attended"] is None:
            cal_stats = stats.get(s["calendar_name"], {})
            rate = cal_stats.get("attendance_rate")  # None if no manual data yet

            # Rule 1: if we have enough data and rate < 50%, assume not attended
            if rate is not None and rate < 0.5:
                s["assumed_attended"] = False
                continue

            # Rule 2: check for clashes with other sessions
            clashing = _find_clashes(s, past)
            if clashing:
                # Pick the calendar with the highest attendance rate
                # (or ours if equal / no data)
                best_cal = _best_calendar(s["calendar_name"], [c["calendar_name"] for c in clashing], stats)
                s["assumed_attended"] = (best_cal == s["calendar_name"])
            else:
                # No clash, default: attended
                s["assumed_attended"] = True

        _set_recovery(s, s["rating"] if s["rating"] is not None else s.get("assumed_rating"))

    # Future sessions get no assumption
    future = [s for s in sessions if s["session_date"] > today]
    for s in future:
        s["assumed_attended"] = None
        s["assumed_rating"] = None
        s["re_score"] = None
        s["recovery_label"] = None

    return sessions


def _set_recovery(s, eff_rating):
    import readiness
    s["re_score"], s["recovery_label"] = _compute_recovery(
        eff_rating, s.get("duration_min"), readiness.class_factor(db.session_kind_for(s.get("calendar_name"))))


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
    rows = get_sessions_with_assumptions(days=(today - first).days + 1)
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


def _find_clashes(session, all_sessions):
    """Return sessions (from different calendars) whose time window overlaps."""
    if not session["session_time"] or not session["duration_min"]:
        return []

    try:
        s_start = datetime.strptime(
            f"{session['session_date']}T{session['session_time']}", "%Y-%m-%dT%H:%M"
        )
        s_end_min = (session["duration_min"] or 60)
        s_end = s_start.timestamp() + s_end_min * 60
        s_start_ts = s_start.timestamp()
    except Exception:
        return []

    clashes = []
    for other in all_sessions:
        if other["event_id"] == session["event_id"]:
            continue
        if other["calendar_name"] == session["calendar_name"]:
            continue
        if other["session_date"] != session["session_date"]:
            continue
        if not other["session_time"]:
            continue
        try:
            o_start = datetime.strptime(
                f"{other['session_date']}T{other['session_time']}", "%Y-%m-%dT%H:%M"
            )
            o_end_min = (other["duration_min"] or 60)
            o_start_ts = o_start.timestamp()
            o_end_ts = o_start_ts + o_end_min * 60

            # Overlap if intervals intersect
            if s_start_ts < o_end_ts and s_end > o_start_ts:
                clashes.append(other)
        except Exception:
            continue

    return clashes


def _best_calendar(cal_name, other_cal_names, stats):
    """Return the calendar name that should be assumed attended (highest rate)."""
    def rate(name):
        s = stats.get(name, {})
        r = s.get("attendance_rate")
        return r if r is not None else 0.5  # treat unknown as 50%

    all_cals = [cal_name] + other_cal_names
    return max(all_cals, key=rate)
