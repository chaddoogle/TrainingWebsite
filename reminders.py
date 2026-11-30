"""
Pre-session meal reminders in Outlook (sync step `outlook_reminders`, toggle `meal_reminders`, default on).

For each quality run, long run (≥ LONG_MIN) and hard class from today to the end of next week:
a 10-minute "🍝 Eat now — <session> at HH:MM" event EAT_BEFORE before it, with what to eat; if that's
before you're usually up (wake + 30 min), a "🍌 Small snack" SNACK_BEFORE before instead. Skipped when
something else in your calendar already covers that time. Category "George Runs Fuel" ("Meal" on the
Calendar page). Tracked in `meal_events` like gym_sync: ones you move stay put, ones you delete aren't
re-added, untouched ones follow the plan or go if it drops the session.
"""

import json
from datetime import date, datetime, timedelta

import database as db

CATEGORY = "George Runs Fuel"
KEY = "meal_events"
WEEKS = 2
EAT_BEFORE = 150
SNACK_BEFORE = 45
LONG_MIN = 75
DUR = 10


def enabled():
    return db.get_setting("meal_reminders", "1") == "1"


def _m(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def _hhmm(m):
    return f"{int(m) // 60 % 24:02d}:{int(m) % 60:02d}"


def sessions(start, end):
    """[(date, "HH:MM", label, kind)] sessions worth fuelling for, from the plan and your classes."""
    import plan
    import run_sync
    import schedule
    import weather
    out = []
    d = start - timedelta(days=start.weekday())
    while d < end:
        for x in (plan.week_plan(d) or {}).get("days", []):
            day = date.fromisoformat(x["date"])
            if not (start <= day < end):
                continue
            w = x.get("workout") or {}
            long = w.get("type") == "Long Run" and (w.get("duration_min") or 0) >= LONG_MIN
            if w and (w.get("hard") or long) and w.get("type") != "Club Run":
                t = run_sync.calendar_time(day) or w.get("start_time") or weather.usual_start(day)
                out.append((x["date"], t, w["type"], "run"))
        d += timedelta(days=7)
    for s in schedule.projected_sessions(start, end):
        if s.get("hard") and s.get("time"):
            out.append((s["date"], s["time"], s.get("title") or "class", "class"))
    return sorted(out)


def _body(label, t, snack, kg):
    if snack:
        return (f"{label} at {t}. Something small and easy now: a banana, toast with honey or a gel "
                "(~30–40 g carbs), and some water.")
    lo, hi = round(kg * 1.0), round(kg * 1.5)
    return (f"{label} at {t}. Eat now: {lo}–{hi} g carbs (~1–1.5 g/kg — rice, pasta, bagels, oats), low fibre and fat, "
            "a bit of protein, and 400–600 ml of water.\nAdded by the app: move or delete it freely.")


def sync():
    import outlook
    import gym_times
    if not enabled():
        return {"skipped": "turned off in Settings"}
    if not outlook.is_connected():
        return {"skipped": "Outlook not connected"}
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    end = monday + timedelta(days=7 * WEEKS)
    try:
        import fuelling
        kg = fuelling.weight() or 75
    except Exception:
        kg = 75
    wake, _ = gym_times._sleep_window()          # wake + 45 min
    early = wake - 15
    now = datetime.now().strftime("%H:%M")
    want = {}
    for d, t, label, kind in sessions(today, end):
        start = _m(t)
        snack = start - EAT_BEFORE < early
        at = start - (SNACK_BEFORE if snack else EAT_BEFORE)
        if at < 0 or (d == today.isoformat() and _hhmm(at) <= now):
            continue
        key = f"{d}|{label}"
        want[key] = {"date": d, "time": _hhmm(at), "title": f"{'🍌 Small snack' if snack else '🍝 Eat now'} — {label} at {t}",
                     "body": _body(label, t, snack, kg)}
    events = outlook.get_events_in_range(today.isoformat(), end.isoformat())
    mine_ids = {ev["id"]: ev for ev in events if CATEGORY in (ev.get("categories") or [])}
    others = [ev for ev in events if not {CATEGORY, "George Runs Study"} & set(ev.get("categories") or []) and not ev.get("isAllDay")]
    try:
        mp = json.loads(db.get_setting(KEY, "{}") or "{}")
    except ValueError:
        mp = {}
    out = {"created": 0, "moved": 0, "removed": 0, "errors": []}

    def start_of(ev):
        return ((ev.get("start") or {}).get("dateTime") or "")[:16]

    def covered(d, hhmm):
        a = _m(hhmm)
        for ev in others:
            s, e = start_of(ev), ((ev.get("end") or {}).get("dateTime") or "")[:16]
            if s[:10] == d and len(s) >= 16 and _m(s[11:16]) <= a < (_m(e[11:16]) if e[:10] == d else 1440):
                return True
        return False

    for key, w in want.items():
        m = mp.get(key)
        try:
            if m and m.get("dismissed"):
                continue
            if m:
                ev = mine_ids.get(m["id"])
                if not ev:
                    m["dismissed"] = True                 # you deleted it
                    continue
                if start_of(ev) == f"{m['date']}T{m['time']}" and (m["time"] != w["time"] or ev.get("subject") != w["title"]):
                    outlook.update_event(m["id"], m["account_id"], w["title"], w["body"],
                                         start_str=f"{w['date']}T{w['time']}", duration_min=DUR, category=CATEGORY)
                    m.update(time=w["time"])
                    out["moved"] += 1
                continue
            if covered(w["date"], w["time"]):
                continue
            ev = outlook.create_event(w["title"], w["date"], w["time"], DUR, w["body"], category=CATEGORY)
            mp[key] = {"id": ev["id"], "account_id": ev["_account_id"], "date": w["date"], "time": w["time"]}
            out["created"] += 1
        except Exception as e:
            out["errors"].append(f"{w['date']}: {str(e)[:80]}")
    for key, m in list(mp.items()):
        if key in want or m.get("dismissed"):
            if m["date"] < (today - timedelta(days=14)).isoformat():
                del mp[key]
            continue
        ev = mine_ids.get(m["id"])
        if ev and start_of(ev) == f"{m['date']}T{m['time']}" and m["date"] >= today.isoformat():
            try:
                outlook.delete_event(m["id"], m["account_id"])
                out["removed"] += 1
                del mp[key]
            except Exception as e:
                out["errors"].append(str(e)[:80])
        elif m["date"] < today.isoformat():
            del mp[key]
    db.set_setting(KEY, json.dumps(mp))
    return out
