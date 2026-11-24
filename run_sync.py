"""
Planned runs → Outlook, so your calendar always shows the run the plan (or you) picked.

Sync step `outlook_plan` (and straight after you pick a different run on the day card):
for today to the end of next week, each day with a planned run (not a club run, not a day
you've already run) gets one run event in your primary calendar, category "George Runs":

  - a run event already there that day (one you added from the calendar, or one this
    made) is updated to the planned run: title "🏃 <type> – <km> km", the steps in the
    description and the slot resized to the run's length. Its time stays where you put it, unless
    it would then end after that weekday's finish-by time (`run_finish_by`): then it starts earlier.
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


def finish_by():
    """{weekday 0–6: "HH:MM"}: runs that day must be over by then (Settings → Plan in Outlook)."""
    try:
        v = json.loads(db.get_setting("run_finish_by", "{}") or "{}")
    except ValueError:
        return {}
    return {int(k): t for k, t in v.items() if t}


def set_finish_by(by_weekday):
    db.set_setting("run_finish_by", json.dumps({str(k): t for k, t in by_weekday.items() if t}))


def _fit(day, start, mins, after_min=0):
    """Start time ("HH:MM") so a run of `mins` minutes — plus `after_min` for what follows it, e.g.
    getting to the gym and lifting — is over by that weekday's finish-by time."""
    from datetime import datetime as _dt
    lim = finish_by().get(date.fromisoformat(day).weekday())
    if not lim:
        return start
    end = _dt.strptime(start, "%H:%M") + timedelta(minutes=mins + after_min)
    latest = _dt.strptime(lim, "%H:%M")
    return (latest - timedelta(minutes=mins + after_min)).strftime("%H:%M") if end > latest else start


def _gym_after(day_entry, gym_events, run_start):
    """Minutes the day's strength session needs after the run (travel + session), or 0 if there's
    none, it's done, or it's already in Outlook 6+ h before the run."""
    import gym_times
    st = (day_entry or {}).get("strength")
    if not st or st.get("done"):
        return 0
    for ev in gym_events:
        if _start(ev)[11:16] and run_start and gym_times._m(_start(ev)[11:16]) + _duration(ev) + gym_times.TRAVEL \
                <= gym_times._m(run_start) - gym_times.RUN_GAP:
            return 0
    return gym_times.TRAVEL + (st.get("duration_min") or 45)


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
    days, entries = {}, {}
    for w in range(WEEKS):
        for x in (plan.week_plan(monday + timedelta(days=7 * w)) or {}).get("days", []):
            if x["date"] >= today.isoformat():
                days[x["date"]] = x.get("workout")
                entries[x["date"]] = x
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
                gyms_today = [g for g in events if "George Runs Gym" in (g.get("categories") or []) and _start(g)[:10] == d]
                start = _fit(d, _start(ev)[11:16], mins, _gym_after(entries.get(d), gyms_today, _start(ev)[11:16]))   # run (+ gym after) by the limit
                same = ((ev.get("subject") or "") == t and abs(_duration(ev) - mins) <= 2 and start == _start(ev)[11:16]
                        and (ev.get("bodyPreview") or "").replace("\r", "").startswith(desc[:40]))
                if not same:
                    outlook.update_event(ev["id"], ev.get("_account_id"), t, desc, start_str=f"{d}T{start}", duration_min=mins, category=CATEGORY)
                    out["updated"] += 1
                    ev["start"]["dateTime"] = f"{d}T{start}:00"
                if d in mine and mine[d]["id"] == ev["id"]:
                    mine[d]["start"] = _start(ev)
                continue
            start = _fit(d, weather.usual_start(date.fromisoformat(d)), mins, _gym_after(entries.get(d), [], None))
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
