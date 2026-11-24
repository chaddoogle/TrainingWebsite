"""
Planned runs → Outlook, so your calendar always shows the run the plan (or you) picked.

Sync step `outlook_plan` (and straight after you pick a different run on the day card):
for today to the end of next week, each day with a planned run (not a club run, not a day
you've already run) gets one run event in your primary calendar, category "George Runs":

  - a run event already there that day (one you added from the calendar, or one this
    made) is updated to the planned run: title "🏃 <type> – <km> km", the steps in the
    description and the slot resized to the run's length. Its time stays where you put it.
  - none there: one is added at your usual start time for that weekday.
  - the plan drops a run from a day: an event this added (tracked in `plan_run_events`)
    is removed if it's still ahead and you haven't moved it.

A planned run event = what the week view counts as one (a run-titled or "George Runs" event outside class /
club calendars). Completed runs ("✅ …") and events linked to a run you did are never touched.
Settings → "Put planned runs in my Outlook calendar" (`plan_to_outlook`, default on).
"""

import json
from datetime import date, timedelta

import database as db

KEY = "plan_run_events"
WEEKS = 2
CATEGORY = "George Runs"


def enabled():
    return db.get_setting("plan_to_outlook", "1") == "1"


def set_enabled(on):
    db.set_setting("plan_to_outlook", "1" if on else "0")


def title(w):
    return f"🏃 {w['type']} – {w['distance_km']:g} km"


def description(w):
    import workout_steps as ws
    lines = []
    for s in w.get("steps") or []:
        rep = f"{s['reps']} × " if s.get("reps") else ""
        lines.append(f"• {rep}{s['amount']} {s['label']}" + (f" — {s['target']}" if s.get("target") else "")
                     + (f" ({s['recovery']})" if s.get("recovery") else ""))
    out = "\n".join(lines) or w.get("description") or ""
    if w.get("target_hr"):
        out += f"\n\nHeart rate: {w['target_hr']}"
    if w.get("why"):
        out += f"\nWhy: {w['why']}"
    return out + "\n\nFrom your training plan — the app keeps this in step with the plan. Move it to any time you like."


def minutes(w):
    if w.get("duration_min"):
        return int(w["duration_min"])
    return int(round((w.get("distance_km") or 5) * (w.get("pace_sec_km") or 360) / 60))


def _start(ev):
    return ((ev.get("start") or {}).get("dateTime") or "")[:16]


def _load():
    try:
        return json.loads(db.get_setting(KEY, "{}") or "{}")
    except ValueError:
        return {}


def sync(only_day=None):
    """Make Outlook's planned run events match the plan. Returns counts."""
    import outlook
    import plan
    import weather
    if not enabled():
        return {"skipped": "turned off in Settings"}
    if not outlook.is_connected():
        return {"skipped": "Outlook not connected"}
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    end = monday + timedelta(days=7 * WEEKS)
    days = {}
    for w in range(WEEKS):
        for x in (plan.week_plan(monday + timedelta(days=7 * w)) or {}).get("days", []):
            if x["date"] >= today.isoformat():
                days[x["date"]] = x.get("workout")
    if only_day:
        days = {only_day: days.get(only_day)}

    events = outlook.get_events_in_range(today.isoformat(), end.isoformat())
    linked = set(db.get_linked_outlook_event_ids())
    ran = {a["date"] for a in db.get_activities_in_range(today.isoformat(), end.isoformat()) if "run" in (a.get("type") or "").lower()}
    runs_by_day = _runs_by_day(events, linked)

    mine = _load()
    out = {"updated": 0, "added": 0, "removed": 0, "errors": []}
    for d, w in sorted(days.items()):
        try:
            evs = runs_by_day.get(d, [])
            want = w and w.get("distance_km") and w.get("type") != "Club Run" and d not in ran
            if not want:
                m = mine.get(d)
                ev = next((e for e in evs if m and e["id"] == m["id"]), None)
                if ev and _start(ev) == m["start"] and d > today.isoformat():
                    outlook.delete_event(ev["id"], ev.get("_account_id"))
                    mine.pop(d, None)
                    out["removed"] += 1
                continue
            t, desc, mins = title(w), description(w), minutes(w)
            if evs:
                ev = evs[0]
                same = ((ev.get("subject") or "") == t and abs(_duration(ev) - mins) <= 2
                        and (ev.get("bodyPreview") or "").replace("\r", "").startswith(desc[:40]))
                if not same:
                    outlook.update_event(ev["id"], ev.get("_account_id"), t, desc, start_str=_start(ev), duration_min=mins, category=CATEGORY)
                    out["updated"] += 1
                if d in mine and mine[d]["id"] == ev["id"]:
                    mine[d]["start"] = _start(ev)
                continue
            start = weather.usual_start(date.fromisoformat(d))
            if d == today.isoformat() and start <= __import__("datetime").datetime.now().strftime("%H:%M"):
                continue                      # too late today to add one
            ev = outlook.create_event(t, d, start, mins, desc, category=CATEGORY)
            mine[d] = {"id": ev["id"], "start": f"{d}T{start}"}
            out["added"] += 1
        except Exception as e:
            out["errors"].append(f"{d}: {e}")
    mine = {d: m for d, m in mine.items() if d >= (today - timedelta(days=7)).isoformat()}
    db.set_setting(KEY, json.dumps(mine))
    return out


def _runs_by_day(events, linked):
    """{date: [planned run events]}: the same rule as the week view's "planned runs"."""
    import outlook
    tracked = {c["calendar_name"] for c in db.get_tracked_session_calendars()}
    out = {}
    for ev in events:
        cal = ev.get("_calendar") or ""
        if (not ev.get("isAllDay") and not outlook.is_club_run(ev) and cal not in tracked and not outlook.is_locked_calendar(cal)
                and outlook.is_run_event(ev) and ev["id"] not in linked and not (ev.get("subject") or "").startswith("✅")):
            out.setdefault(_start(ev)[:10], []).append(ev)
    return out


def calendar_time(day):
    """Start time ("HH:MM") of the planned run in your calendar on `day`, or None."""
    import outlook
    if not outlook.is_connected():
        return None
    try:
        nxt = (day + timedelta(days=1)).isoformat()
        evs = _runs_by_day(outlook.get_events_in_range(day.isoformat(), nxt), set(db.get_linked_outlook_event_ids()))
    except Exception:
        return None
    first = sorted(evs.get(day.isoformat(), []), key=_start)
    return _start(first[0])[11:16] if first else None


def _duration(ev):
    from datetime import datetime
    try:
        s = datetime.fromisoformat(_start(ev))
        e = datetime.fromisoformat(((ev.get("end") or {}).get("dateTime") or "")[:16])
        return (e - s).total_seconds() / 60
    except ValueError:
        return 0
