"""
Suggested gym times for the strength sessions in the weekly plan.

For each strength day it looks at what's already happening that day:
  - your Outlook events (any enabled calendar, not all-day), incl. classes and planned runs
  - repeating classes from your session calendars (schedule.projected_sessions)
  - the plan's run, at its calendar time if it's there, else your usual start time for that weekday
and picks a free slot (with travel time either side) between waking up and ~2 h before your
usual bedtime (from Garmin sleep), within 06:00–22:00.

What makes a good slot:
  On a day with a run, weights go AFTER the run (straight after is best), or before it only if
  the gym is over 6+ h before the run starts (RUN_GAP) — never in between.
  Never in the few hours before a quality run or hard class, which it would blunt.
Ties go to your usual time of day for training (evenings on weekdays, late morning at weekends).
"""

import time
from datetime import date, timedelta

TRAVEL = 20            # min to get to / from the gym, either side
RUN_GAP = 6 * 60       # weights before the day's run only if they're over this long before it
DAY_START, DAY_END = 6 * 60, 22 * 60
STEP = 15
_cache = {}
_ignore_own = False   # gym_sync sets this so it sees the plan's own time, not the event's


def _m(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def _hhmm(m):
    m = int(m) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def _calendar_events(day):
    """Timed Outlook events on this day (cached 10 min per week)."""
    monday = day - timedelta(days=day.weekday())
    key = monday.isoformat()
    hit = _cache.get(key)
    if not hit or time.time() - hit[0] > 600:
        evs = []
        try:
            import outlook
            if outlook.is_connected():
                evs = outlook.get_events_in_range(key, (monday + timedelta(days=7)).isoformat())
        except Exception as e:
            print(f"[gym_times] {e}")
        _cache[key] = (time.time(), evs)
        hit = _cache[key]
    out = []
    for ev in hit[1]:
        if ev.get("isAllDay") or "George Runs Study" in (ev.get("categories") or []):
            continue                     # revision blocks fit around training, not the other way round
        st = (ev.get("start") or {}).get("dateTime") or ""
        en = (ev.get("end") or {}).get("dateTime") or ""
        if st[:10] != day.isoformat() or len(st) < 16 or len(en) < 16:
            continue
        end_m = _m(en[11:16]) if en[:10] == st[:10] else 24 * 60
        out.append({"start": _m(st[11:16]), "end": end_m, "title": ev.get("subject") or "event",
                    "calendar": ev.get("_calendar") or "", "gym": "George Runs Gym" in (ev.get("categories") or []),
                    "not_run": bool(set(ev.get("categories") or []) & {"George Runs Fuel", "George Runs Travel"})})
    return out


def _sleep_window():
    """(earliest start, latest finish) from your usual wake / bed times."""
    early, late = DAY_START, DAY_END
    try:
        import life
        sc = life.sleep_consistency(nights=14)
        if sc:
            wake = _m(sc["avg_wake"])
            bed = _m(sc["avg_bed"])
            if 3 * 60 <= wake <= 11 * 60:
                early = max(early, wake + 45)
            bed = bed if bed >= 12 * 60 else bed + 24 * 60   # after midnight
            late = min(late, bed - 120)                       # lifting late hurts sleep
    except Exception:
        pass
    return early, max(late, early + 60)


def suggest(day, entry, sessions):
    """Suggested time for entry["strength"] on `day` (a date). Returns a dict or None.

    entry: the plan day ({"workout": ..., "strength": ...}); sessions: the week's projected classes.
    """
    st = entry.get("strength")
    if not st:
        return None
    dur = st.get("duration_min") or 45
    kind = st.get("kind", "A")
    travel = TRAVEL
    try:
        import places
        g = places.match(st.get("gym") or "") if places.get() else None
        if g and places.home():
            travel = places.cycle_min(places.home(), g) or TRAVEL    # real bike time to that gym
    except Exception:
        pass
    ds = day.isoformat()

    busy = []        # (start, end, label, is_hard, is_run)
    import outlook
    cal = _calendar_events(day)
    # Already in Outlook (added by gym_sync, maybe moved by you): that's the time
    mine = None if _ignore_own else next((ev for ev in cal if ev["gym"] and f"Strength {kind}" in ev["title"]), None)
    if mine:
        return {"time": _hhmm(mine["start"]), "end": _hhmm(mine["end"]), "alternatives": [],
                "why": "In your Outlook calendar", "in_calendar": True}
    cal = [ev for ev in cal if not ev["gym"]]
    for ev in cal:
        is_run = outlook.is_run_title(ev["title"]) and not ev.get("not_run")
        busy.append((ev["start"], ev["end"], ev["title"], False, is_run))
    for s in sessions:
        if s["date"] == ds and s.get("time"):
            a = _m(s["time"])
            busy.append((a, a + (s.get("duration_min") or 60), s.get("title") or "class", bool(s.get("hard")), False))
    w = entry.get("workout")
    run = None
    if w:
        mins = w.get("duration_min") or round((w.get("distance_km") or 8) * (w.get("pace_sec_km") or 360) / 60)
        in_cal = [b for b in busy if b[4]]
        if in_cal:
            run = (in_cal[0][0], in_cal[0][0] + mins)
        else:
            try:
                import weather
                start = _m(w.get("start_time") or weather.usual_start(day))
            except Exception:
                start = 7 * 60
            run = (start, start + mins)
            busy.append((run[0], run[1], "your run", False, True))
        busy = [(a, b, l, h or (r and bool(w.get("hard"))), r) for a, b, l, h, r in busy]

    early, late = _sleep_window()
    weekend = day.weekday() >= 5
    habit = 10 * 60 + 30 if weekend else 18 * 60

    def score(t):
        e = t + dur
        if t < early or e > late:
            return None
        if any(t - travel < b and e + travel > a for a, b, *_ in busy):
            return None
        if run and not (t >= run[1] + travel or e + travel <= run[0] - RUN_GAP):
            return None                    # weights after the run, or 6+ h before it
        s = abs(t - habit) / 60            # mild pull towards your usual training time
        for a, b, label, hard, is_run in busy:
            gap_before = a - e             # gym finishes this long before it starts
            gap_after = t - b              # gym starts this long after it ends
            if hard and 0 <= gap_before < 4 * 60:
                s += 40 - gap_before / 6   # don't blunt a quality run / hard class
            if is_run and 0 <= gap_before < 3 * 60:
                s += 15                    # legs fresh for the run
        if run:
            after = t - run[1]
            if 0 <= after <= 90:
                s -= 6                     # best: straight after the run
            elif after >= RUN_GAP:
                s -= 3                     # fine: a long gap after running
            elif after > 0:
                s += 3                     # awkward middle gap
        return s

    slots = [(score(t), t) for t in range(DAY_START, DAY_END, STEP)]
    slots = sorted((s, t) for s, t in slots if s is not None)
    if not slots:
        return {"time": None, "why": ("No free slot after your run (or 6+ h before it) — move the run earlier, or lift another day"
                                       if run else "No free slot in your calendar that day — move something or lift another day")}
    best = slots[0][1]
    alts = []
    for s, t in slots[1:]:
        if all(abs(t - x) >= 120 for x in [best] + alts) and s - slots[0][0] < 25:
            alts.append(t)
        if len(alts) == 2:
            break

    # Why
    why = []
    e = best + dur
    if run:
        after = best - run[1]
        if after >= 6 * 60:
            why.append(f"{after // 60} h after your {_hhmm(run[0])} run")
        elif 0 <= after <= 90:
            why.append(f"straight after your {_hhmm(run[0])} run")
        elif after < 0:
            why.append(f"{(run[0] - e) // 60 or 1} h+ before your {_hhmm(run[0])} run")
        else:
            why.append(f"after your {_hhmm(run[0])} run")
    nxt = sorted((a, label) for a, b, label, *_ in busy if a >= e)
    if nxt:
        why.append(f"done by {_hhmm(e)}, before {nxt[0][1]} at {_hhmm(nxt[0][0])}")
    if not cal and not [s for s in sessions if s["date"] == ds]:
        why.append("nothing else in your calendar")
    return {"time": _hhmm(best), "end": _hhmm(e), "alternatives": [_hhmm(t) for t in sorted(alts)],
            "why": (lambda s: s[:1].upper() + s[1:])("; ".join(why)) if why else "A free slot in your day"}
