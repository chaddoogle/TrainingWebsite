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
from datetime import datetime, timedelta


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

    def fetch(cal):
        try:
            return outlook.get_past_events(
                calendar_id=cal["calendar_id"],
                account_id=cal["account_id"],
                days_back=days,
            )
        except Exception:
            return None

    # Fetch every calendar at once; the DB writes below stay in calendar order.
    if len(calendars) > 1:
        from concurrent.futures import ThreadPoolExecutor
        for acc_id in {cal["account_id"] for cal in calendars}:
            try:
                outlook._get_token(acc_id)   # refresh an expired token once, not per thread
            except Exception:
                pass
        import compute_lock
        with compute_lock.released(), ThreadPoolExecutor(max_workers=min(8, len(calendars))) as pool:
            fetched = list(pool.map(fetch, calendars))
    else:
        fetched = [fetch(cal) for cal in calendars]

    # Training known by its title, in any other calendar (the sport plugin's TITLE_SESSIONS)
    import sports
    name = sports.get("TITLE_SESSIONS")
    if name:
        now = datetime.now()
        try:
            for ev in outlook.get_events_in_range((now - timedelta(days=days)).strftime("%Y-%m-%d"), (now + timedelta(days=1)).strftime("%Y-%m-%d")):
                if ev["_calendar"] == name and ev["start"]["dateTime"][:16] <= now.strftime("%Y-%m-%dT%H:%M"):
                    calendars.append({"account_id": ev["_account_id"], "calendar_id": "", "calendar_name": name})
                    fetched.append([ev])
        except Exception as e:
            print(f"[sessions] sessions by title: {e}")

    for cal, events in zip(calendars, fetched):
        if events is None:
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

    # Away from home (away.py): you weren't at the club — those classes didn't happen for you
    import away
    for s in sessions:
        if away.hides(s["session_date"], s.get("calendar_name")):
            s["away"] = True
    past = [s for s in past if not s.get("away")]
    for s in sessions:
        if s.get("away"):
            s["assumed_attended"], s["assumed_rating"] = (0 if s.get("attended") is None else None), None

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
