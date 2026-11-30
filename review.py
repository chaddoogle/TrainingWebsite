"""
Weekly review: one summary per Monday–Sunday week — running volume and load,
hard vs easy, martial arts, strength, sleep, weight — plus what to change next
week. Built from data already in the app; nothing extra to log.
"""

from datetime import date, timedelta
from statistics import mean, median

import database as db
import readiness as rd
import training_style


def _monday(d):
    return d - timedelta(days=d.weekday())


LIFT_SESSION_MIN = 45    # a lifting day with no workout times (notes paste / hand-added sets), if no gym class covers it


def _attended(s):
    return s["attended"] if s.get("attended") is not None else s.get("assumed_attended")


def _totals(mon, runs, sessions, lift_days, loads):
    """Total load and time exercising for the week starting `mon`."""
    sun = mon + timedelta(days=6)
    rng = lambda d: mon.isoformat() <= d <= sun.isoformat()
    run_min = sum((r.get("duration_sec") or 0) for r in runs if rng(r["date"])) / 60
    martial_min = gym_min = 0
    gym_days = set()
    for s in sessions:
        if not rng(s["session_date"]) or not _attended(s):
            continue
        mins = s.get("duration_min") or 60
        if db.session_kind_for(s.get("calendar_name")) == "gym":
            gym_min += mins
            gym_days.add(s["session_date"])
        else:
            martial_min += mins
    import strength
    real = strength.workout_minutes(mon.isoformat(), (sun + timedelta(days=1)).isoformat())   # Hevy start → end
    lifted = [d for d in lift_days if rng(d) and d not in gym_days]
    est = [d for d in lifted if d not in real]
    gym_min += sum(real[d] for d in lifted if d in real) + LIFT_SESSION_MIN * len(est)
    sport_min = sum(x["sport"]["minutes"] for d, x in loads.items() if rng(d) and x.get("sport"))   # plugin's own training
    run_load = sum(x["run"] for d, x in loads.items() if rng(d))
    other_load = sum(x["mt"] for d, x in loads.items() if rng(d))
    import sports
    out = {
        "load": {"running": round(run_load), "martial_arts_and_gym": round(other_load), "total": round(run_load + other_load)},
        "time": {"total_min": round(run_min + martial_min + gym_min + sport_min), "running_min": round(run_min),
                 "martial_min": round(martial_min), "gym_min": round(gym_min), "gym_estimated": bool(est)},
    }
    out["load_label"] = sports.get("LOAD_LABEL", "classes & gym")
    if sport_min:
        out["time"]["sport_min"] = round(sport_min)
        out["time"]["sport_label"] = sports.get("TIME_LABEL", "other training")
    return out


def week_totals(mon):
    """Total load and time exercising for one week (used by the Today page's week card)."""
    today = date.today()
    span = max(7, (today - mon).days + 8)
    runs = [r for r in db.get_recent_runs(days=span) if r.get("distance_km")]
    try:
        import sessions as sess
        sessions = sess.get_sessions_with_assumptions(days=span)
    except Exception:
        sessions = []
    try:
        import strength
        lift_days = set(strength.strength_sessions(mon, mon + timedelta(days=7)))
    except Exception:
        lift_days = set()
    return _totals(mon, runs, sessions, lift_days, rd.daily_loads(days=span))


USUAL_WEEKS = 6   # "usual" load = median of the previous 6 weeks that had any exercise


def _usual_load(prev_weeks):
    """Median total load of the given weeks, ignoring weeks with no exercise at all
    (holidays, illness), so a week off doesn't drag "usual" down. None if <2 such weeks."""
    loads = [w["load"]["total"] for w in prev_weeks if w["load"]["total"] > 0]
    return round(median(loads)) if len(loads) >= 2 else None


def weeks(n=12):
    shown = n
    n = shown + USUAL_WEEKS        # extra history so even the oldest shown week has a full baseline
    today = date.today()
    this_monday = _monday(today)
    first = this_monday - timedelta(weeks=n - 1)
    span = (today - first).days + 8
    runs = [r for r in db.get_recent_runs(days=span) if r.get("distance_km")]
    hr = rd.hr_profile()
    paces = [r["avg_pace_sec_km"] for r in runs if r.get("avg_pace_sec_km")]
    typical = median(paces) if paces else None
    loads = rd.daily_loads(days=span)
    wellness = db.get_wellness(span)
    weights = db.get_weights(days=span + 7)
    try:
        import sessions as sess
        sessions = sess.get_sessions_with_assumptions(days=span)
    except Exception:
        sessions = []
    try:
        import strength
        lift_days = set(strength.strength_sessions(first, today + timedelta(days=1)))
    except Exception:
        lift_days = set()
    st = training_style.current()

    out = []
    for k in range(n):
        mon = first + timedelta(weeks=k)
        sun = mon + timedelta(days=6)
        rng = lambda d: mon.isoformat() <= d <= sun.isoformat()
        wr = [r for r in runs if rng(r["date"])]
        import intensity
        kinds = {r["id"]: intensity.run_kind(r, hr, typical) for r in wr}
        quality = [r for r in wr if kinds[r["id"]]["kind"] == "quality"]
        junk = [r for r in wr if kinds[r["id"]]["kind"] == "junk"]
        speed = [r for r in wr if kinds[r["id"]]["kind"] == "speed"]
        easy = [r for r in wr if kinds[r["id"]]["kind"] == "easy"]
        easy_hr = [r["avg_hr"] for r in easy if r.get("avg_hr")]
        z2_top = None
        if hr:
            z2 = next((z for z in hr["zones"] if z["zone"] == 2), None)
            z2_top = z2 and z2["high"]
        ws = [s for s in sessions if rng(s["session_date"])]
        attended = [s for s in ws if (s["attended"] if s.get("attended") is not None else s.get("assumed_attended"))]
        ratings = [s["rating"] if s.get("rating") is not None else s.get("assumed_rating") for s in attended]
        ratings = [r for r in ratings if r is not None]
        hard_mt = sum(1 for d, x in loads.items() if rng(d) and x.get("mt_hard"))
        tot = _totals(mon, runs, sessions, lift_days, loads)
        well = [w for w in wellness if rng(w["date"])]
        sleep = [w["sleep_sec"] / 3600 for w in well if w.get("sleep_sec")]
        sscore = [w["sleep_score"] for w in well if w.get("sleep_score")]
        wk_w = [w["weight_kg"] for w in weights if rng(w["date"])]
        out.append({
            "week_start": mon.isoformat(), "week_end": sun.isoformat(), "current": mon == this_monday,
            "km": round(sum(r["distance_km"] for r in wr), 1), "runs": len(wr),
            "longest_km": max((r["distance_km"] for r in wr), default=0),
            "quality_runs": len(quality), "easy_runs": len(easy), "speed_runs": len(speed), "junk_runs": len(junk),
            "junk": [{"id": r["id"], "name": r["name"], "date": r["date"], "why": kinds[r["id"]]["why"]} for r in junk],
            "quality_km": round(sum(r["distance_km"] for r in quality), 1),
            "easy_avg_hr": round(mean(easy_hr)) if easy_hr else None, "z2_top": z2_top,
            "load": tot["load"], "time": tot["time"], "load_label": tot["load_label"],
            "sessions": len(attended), "sessions_hard": hard_mt,
            "session_rating": round(mean(ratings), 1) if ratings else None,
            "strength_days": len([d for d in lift_days if rng(d)]),
            "sleep_h": round(mean(sleep), 1) if sleep else None, "sleep_score": round(mean(sscore)) if sscore else None,
            "sleep_debt_h": round(sum(max(8 - h, 0) for h in sleep), 1) if sleep else None,
            "weight_kg": round(mean(wk_w), 1) if wk_w else None,
        })

    # Food (Cronometer): average per logged day vs that day's targets (fuelling.py)
    try:
        import cronometer
        import fuelling
        if cronometer.is_connected():
            hist = {r["date"]: r for r in fuelling.history(min((today - first).days + 1, 7 * (shown + 1)))}
            for w in out:
                days = [r for d, r in hist.items() if w["week_start"] <= d <= w["week_end"] and r.get("eaten") and not r["today"]]
                if days:
                    w["food"] = {"days": len(days),
                                 "kcal": round(mean(r["eaten"]["kcal"] or 0 for r in days)),
                                 "kcal_target": round(mean(r["target"]["kcal"] for r in days)),
                                 "carbs_gkg": round(mean(r["carbs_gkg"] for r in days), 1),
                                 "carbs_target": round(mean(r["target"]["carbs_gkg"] for r in days), 1),
                                 "protein_gkg": round(mean(r["protein_gkg"] for r in days), 1),
                                 "under": sum(1 for r in days if r.get("under"))}
    except Exception as e:
        print(f"[review] food: {e}")

    for i, w in enumerate(out):
        prev = out[i - 1] if i else None
        # A week in progress isn't comparable with a full one
        w["km_change_pct"] = round((w["km"] - prev["km"]) / prev["km"] * 100) if prev and prev["km"] and not w["current"] else None
        w["weight_change"] = round(w["weight_kg"] - prev["weight_kg"], 1) if prev and w["weight_kg"] and prev["weight_kg"] else None
        w["chronic_load"] = _usual_load(out[max(0, i - USUAL_WEEKS):i])
        w["usual_weeks"] = len([x for x in out[max(0, i - USUAL_WEEKS):i] if x["load"]["total"] > 0])
        w["changes"] = _changes(w, prev, st)
    out = out[USUAL_WEEKS:]
    out.reverse()
    try:
        import plan
        nxt = plan.week_plan(this_monday + timedelta(weeks=1))
        if nxt:
            out[0]["next_week"] = {"km": nxt.get("planned_km"), "quality_runs": nxt.get("quality_runs"),
                                   "long_km": nxt.get("long_km"), "phase": nxt.get("phase_label"),
                                   "strength": nxt.get("strength_sessions"), "why": nxt.get("why", []),
                                   "days": [{"date": x["date"],
                                             "run": ({"type": x["workout"].get("type"), "km": x["workout"].get("distance_km")}
                                                     if x.get("workout") else None),
                                             "strength": (x.get("strength") or {}).get("kind"),
                                             "classes": [c.get("title") for c in x.get("sessions") or []]}
                                            for x in nxt.get("days", [])]}
        out[0]["next_week"]["check"] = week_ahead(this_monday + timedelta(weeks=1), nxt)
    except Exception as e:
        print(f"[review] next week plan: {e}")
    return out


def week_ahead(monday, wp=None):
    """Things to sort before the week: clashes, busy days, travel / away days, nights out before a
    quality or long run, exams and deadlines, gym sessions with no time, runs that can't finish in time."""
    import plan
    wp = wp or plan.week_plan(monday) or {}
    notes = []
    days = wp.get("days", [])
    dow = lambda d: date.fromisoformat(d).strftime("%a")
    try:
        import outlook
        evs = outlook.get_events_in_range(monday.isoformat(), (monday + timedelta(days=7)).isoformat()) if outlook.is_connected() else []
    except Exception:
        evs = []
    # Clashes between timed events (the app's meal reminders aside), and bike leave-by clashes
    timed = sorted((e for e in evs if not e.get("isAllDay") and "George Runs Fuel" not in (e.get("categories") or [])),
                   key=lambda e: e["start"]["dateTime"])
    for a, b in zip(timed, timed[1:]):
        if a["start"]["dateTime"][:10] == b["start"]["dateTime"][:10] and b["start"]["dateTime"][:16] < a["end"]["dateTime"][:16]:
            import life
            notes.append(f"{dow(a['start']['dateTime'][:10])}: {life.pretty_title(a.get('subject'))} ({a['start']['dateTime'][11:16]}–"
                         f"{a['end']['dateTime'][11:16]}) overlaps {life.pretty_title(b.get('subject'))} ({b['start']['dateTime'][11:16]})")
    try:
        import briefing
        for x in days:
            for c in briefing.build(date.fromisoformat(x["date"])).get("clashes", []):
                notes.append(f"{dow(x['date'])}: {c}")
    except Exception as e:
        print(f"[review] leave-by: {e}")
    # Busy days
    for x in days:
        w = x.get("workout") or {}
        big = w.get("hard") or w.get("type") == "Long Run"
        hard_class = any(s.get("hard") for s in x.get("sessions") or [])
        mins = (w.get("duration_min") or 0) + sum(s.get("duration_min") or 60 for s in x.get("sessions") or []) \
            + ((x.get("strength") or {}).get("duration_min") or 0)
        if big and hard_class and x.get("strength"):
            notes.append(f"{dow(x['date'])}: {w.get('type')}, a hard class and Strength {x['strength'].get('kind')} — a lot for one day")
        elif mins > 270:
            notes.append(f"{dow(x['date'])}: {mins // 60} h {mins % 60:02d} of training planned")
        st = x.get("strength") or {}
        if st and not st.get("done") and (st.get("gym_time") or {}).get("time") is None and st.get("gym_time"):
            notes.append(f"{dow(x['date'])}: no free slot for Strength {st.get('kind')} — move something or lift another day")
    # Travel and away
    try:
        import away
        for p in away.periods():
            if p["start"] <= (monday + timedelta(days=6)).isoformat() and p["end"] >= monday.isoformat():
                notes.append(f"Away in {p['place']} {grd(p['start'])}–{grd(p['end'])}: club classes and runs are off, "
                             f"the plan runs on its own{' and lifts at ' + p['gym'] if p.get('gym') else ''}")
        for e in timed:
            if "George Runs Travel" in (e.get("categories") or []):
                notes.append(f"{dow(e['start']['dateTime'][:10])}: {e.get('subject')} at {e['start']['dateTime'][11:16]}")
    except Exception:
        pass
    # Nights out before a quality / long run
    outs = wp.get("nights_out") or {}
    for d, t in outs.items():
        nxt = next((x for x in days if x["date"] == (date.fromisoformat(d) + timedelta(days=1)).isoformat()), None)
        w = (nxt or {}).get("workout") or {}
        if w.get("hard") or w.get("type") == "Long Run":
            notes.append(f"{dow(d)}: {t} the night before {w.get('type')} — swap them or keep it a quiet one")
    # Exams and deadlines
    uni = wp.get("uni") or []
    for u in uni:
        notes.append(f"{dow(u['date'])}: {u['kind']} — {u.get('title', '')}".rstrip(" —"))
    if sum(1 for u in uni if u["kind"] == "exam") >= 2:
        notes.append("Exam week: the plan is lighter already — keep runs easy and protect sleep")
    return notes


def grd(iso):
    return date.fromisoformat(iso).strftime("%a %d %b").replace(" 0", " ")


def _changes(w, prev, st):
    """A few plain suggestions for the following week."""
    tips = []
    if w["km_change_pct"] is not None and w["km_change_pct"] > 20 and w["km"] > 15:
        tips.append(f"Running jumped {w['km_change_pct']}% on the week before — hold the volume next week rather than adding more.")
    if w["chronic_load"] and w["load"]["total"] > w["chronic_load"] * 1.5:
        tips.append("Relative effort was 50%+ above your recent norm — keep next week a bit lighter to absorb it.")
    if w["quality_runs"] > st["quality_runs"]:
        tips.append(f"{w['quality_runs']} quality runs is more than the {st['quality_runs']} you're aiming for — make the extras easy.")
    if w["runs"] >= 3 and w["quality_runs"] == 0 and w["sessions_hard"] == 0:
        tips.append("No quality sessions at all — fine for a recovery week, otherwise add your quality run back.")
    if w.get("junk_runs"):
        tips.insert(0, f"{w['junk_runs']} junk run{'s' if w['junk_runs'] > 1 else ''} ({', '.join(j['name'] for j in w['junk'][:3])}): "
                       "too fast to be easy, too easy to be quality. Slow them right down to zone 2, or make them a proper session.")
    if w["easy_avg_hr"] and w["z2_top"] and w["easy_avg_hr"] > w["z2_top"] + 3:
        tips.append(f"Easy runs averaged {w['easy_avg_hr']} bpm, above zone 2 (under {w['z2_top']}). Slow them down so the hard days stay hard.")
    if w["sleep_h"] is not None and w["sleep_h"] < 7:
        tips.append(f"Sleep averaged {w['sleep_h']} h. Getting to 7.5 h will do more for next week than any extra session.")
    if w["strength_days"] == 0 and w["runs"] >= 2:
        tips.append("No strength logged — fit in at least one session (the plan puts it on a hard day).")
    if w["sessions"] and w["session_rating"] and w["session_rating"] >= 8 and w["quality_runs"] >= 2:
        tips.append("Hard classes plus two quality runs — make sure the days in between are genuinely easy.")
    if w["current"]:
        tips = [t for t in tips if not t.startswith(("No strength", "No quality sessions", "Relative effort was"))]
    if not tips and w["runs"] and not w["current"]:
        tips.append("Solid, balanced week — carry on with the plan.")
    return tips
