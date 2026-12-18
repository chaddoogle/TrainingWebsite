"""
Planned strength sessions → Outlook.

Run as a step of the Outlook sync. For this week and next, each planned strength
session (from today on) gets an event in your primary calendar at the suggested
gym time (gym_times), with the exercises in the description and the category
"George Runs Gym" (deliberately not "George Runs", which marks runs).

You stay in charge of the events:
  - moved it in Outlook?  it stays where you put it (never moved back)
  - deleted it?           it isn't added again for that week
  - the plan moves the session and you haven't touched the event: the event follows
  - the plan drops it and you haven't touched it: the (future) event is removed
Events are tracked per week and session (A / B) in user_settings["gym_events"].
Settings → "Add gym sessions to Outlook" turns this off (existing events stay).

Done workouts (sync_done, from Hevy imports in strength_workouts, last 14 days): each gets an
event at the time you actually lifted, titled "🏋️ Gym ✓ · <workout>" with every set in the
description. If the app had put a planned gym event on that day, that event becomes the
workout (and is marked done, so the planner leaves it alone); otherwise a new one is added.
Once linked, a workout is never added again, even if you delete the event.
"""

import json
from datetime import date, datetime, timedelta

import database as db

CATEGORY = "George Runs Gym"
KEY = "gym_events"
WEEKS = 2


def enabled():
    return db.get_setting("gym_to_outlook", "1") == "1"


def set_enabled(on):
    db.set_setting("gym_to_outlook", "1" if on else "0")


def is_gym_event(ev):
    return CATEGORY in (ev.get("categories") or [])


def _title(s):
    return f"🏋️ Gym · {s['type']}" + (f" @ {s['gym']}" if s.get("gym") else "")


def _description(s):
    lines = [f"• {e['name']} — {e['dose']}" + (f" · {e['target']['target']['text']}" if e.get("target") else "")
             for e in s.get("exercises", [])]
    out = "\n".join(lines) + "\n\n" + (s.get("description") or "")
    if s.get("why"):
        out += f"\n\nWhy this day: {s['why']}."
    g = s.get("gym_time") or {}
    if g.get("why"):
        out += f"\nWhy this time: {g['why']}."
    return out + "\n\nAdded by The Athlete Blueprint. Move or delete it freely — the app won't put it back."


def _load():
    try:
        return json.loads(db.get_setting(KEY) or "{}")
    except ValueError:
        return {}


def _start(ev):
    return ((ev.get("start") or {}).get("dateTime") or "")[:16]


def sync():
    """Create / move / remove gym events. Returns counts; never raises for one bad event."""
    import outlook
    import plan
    import gym_times
    if not enabled():
        return {"skipped": "turned off in Settings"}
    if not outlook.is_connected():
        return {"skipped": "Outlook not connected"}

    today = date.today()
    monday = today - timedelta(days=today.weekday())
    now_plus = (datetime.now() + timedelta(minutes=30)).strftime("%H:%M")

    planned = {}   # "monday|A" -> (date, strength)
    gym_times._ignore_own = True
    try:
        for w in range(WEEKS):
            wk = monday + timedelta(days=7 * w)
            for x in (plan.week_plan(wk) or {}).get("days", []):
                s = x.get("strength")
                if s and not s.get("done") and x["date"] >= today.isoformat():
                    planned[f"{wk.isoformat()}|{s['kind']}"] = (x["date"], s)
    finally:
        gym_times._ignore_own = False

    events = outlook.get_events_in_range(monday.isoformat(), (monday + timedelta(days=7 * WEEKS + 1)).isoformat())
    by_id = {ev["id"]: ev for ev in events if is_gym_event(ev)}
    mp = _load()
    out = {"created": 0, "moved": 0, "removed": 0, "errors": []}

    for key, (d, s) in planned.items():
        g = s.get("gym_time") or {}
        m = mp.get(key)
        try:
            if m and (m.get("dismissed") or m.get("done")):
                continue
            if m:
                ev = by_id.get(m["id"])
                if not ev:
                    m["dismissed"] = True          # you deleted it: don't add it back this week
                    continue
                untouched = _start(ev) == f"{m['date']}T{m['time']}"
                want = f"{d}T{g.get('time')}" if g.get("time") else None
                if untouched and want and want != _start(ev) and d >= today.isoformat() \
                        and not (d == today.isoformat() and g["time"] < now_plus):
                    outlook.update_event(m["id"], m["account_id"], _title(s), _description(s),
                                         start_str=want, duration_min=s["duration_min"], category=CATEGORY)
                    m.update(date=d, time=g["time"])
                    out["moved"] += 1
                continue
            if not g.get("time") or (d == today.isoformat() and g["time"] < now_plus):
                continue
            ev = outlook.create_event(_title(s), d, g["time"], s["duration_min"], _description(s), category=CATEGORY)
            mp[key] = {"id": ev["id"], "account_id": ev["_account_id"], "date": d, "time": g["time"]}
            out["created"] += 1
        except Exception as e:
            out["errors"].append(f"{d}: {e}")

    # Sessions the plan no longer has: remove the event if it's still where the app put it and still ahead
    for key, m in list(mp.items()):
        if key in planned or m.get("dismissed") or m.get("done"):
            continue
        ev = by_id.get(m["id"])
        if ev and _start(ev) == f"{m['date']}T{m['time']}" and m["date"] > today.isoformat():
            try:
                outlook.delete_event(m["id"], m["account_id"])
                out["removed"] += 1
                del mp[key]
            except Exception as e:
                out["errors"].append(f"{m['date']}: {e}")
    # Forget weeks that are over
    for key in [k for k in mp if k.split("|")[0] < (monday - timedelta(days=14)).isoformat()]:
        del mp[key]

    db.set_setting(KEY, json.dumps(mp))
    gym_times._cache.clear()     # so the plan shows the calendar times straight away
    return out


def _done_title(w):
    return f"🏋️ Gym ✓ · {w['title'] or 'Workout'}"


def _done_description(w):
    return (w.get("summary") or "") + "\n\nLogged in Hevy. Added by the app: move or delete it freely, it won't be added again."


def _minutes(w):
    if w.get("start") and w.get("end_time"):
        h1, m1 = map(int, w["start"].split(":"))
        h2, m2 = map(int, w["end_time"].split(":"))
        if h2 * 60 + m2 > h1 * 60 + m1:
            return h2 * 60 + m2 - h1 * 60 - m1
    return 60


def sync_done(days=14):
    """Put completed workouts (strength_workouts) into Outlook. Returns counts."""
    import outlook
    import strength
    if not enabled():
        return {"skipped": "turned off in Settings"}
    if not outlook.is_connected():
        return {"skipped": "Outlook not connected"}
    today = date.today()
    since = today - timedelta(days=days)
    todo = [w for w in strength.get_workouts(since.isoformat(), (today + timedelta(days=1)).isoformat())
            if not w["outlook_event_id"] and w.get("start")]
    out = {"added": 0, "replaced_planned": 0, "errors": []}
    if not todo:
        return out
    events = outlook.get_events_in_range(since.isoformat(), (today + timedelta(days=1)).isoformat())
    gym_ids = {ev["id"] for ev in events if is_gym_event(ev)}
    mp = _load()
    for w in todo:
        mins = _minutes(w)
        try:
            key = next((k for k, m in mp.items() if m.get("date") == w["date"] and not m.get("dismissed")
                        and not m.get("done") and m.get("id") in gym_ids), None)
            if key:
                m = mp[key]
                outlook.update_event(m["id"], m["account_id"], _done_title(w), _done_description(w),
                                     start_str=f"{w['date']}T{w['start']}", duration_min=mins, category=CATEGORY)
                m.update(done=True, date=w["date"], time=w["start"])
                strength.set_workout_event(w["id"], m["id"], m["account_id"])
                out["replaced_planned"] += 1
            else:
                ev = outlook.create_event(_done_title(w), w["date"], w["start"], mins, _done_description(w), category=CATEGORY)
                strength.set_workout_event(w["id"], ev["id"], ev.get("_account_id"))
                out["added"] += 1
        except Exception as e:
            out["errors"].append(f"{w['date']} {w['title']}: {e}")
    db.set_setting(KEY, json.dumps(mp))
    return out
