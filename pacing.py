"""
Race pacing plan: km-by-km splits for a target time (Running → Predictions, under the marathon card).

Even effort: the first 2 km ~5 s/km slower (crowded start), the rest a touch quicker to make it
up; a "watch pace" column because GPS reads ~0.5 % long over a marathon (you can't run perfect
tangents), so the watch should show a slightly quicker pace than the true target; checkpoints at
every 5 km and halfway; a gel every ~35 min from 40 min, with the km it falls at. London is
near-flat, so there's no elevation adjustment. Race-week weather once it's within the 10-day forecast.
"""

from datetime import date

SLOW_START_KM, SLOW_START_S = 2, 5
GPS_LONG = 1.005
GEL_FIRST_MIN, GEL_EVERY_MIN = 40, 35


def _hms(sec):
    sec = int(round(sec))
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _pace(sec):
    sec = int(round(sec))
    return f"{sec // 60}:{sec % 60:02d}"


def plan(total_sec, dist_km=42.195):
    full = int(dist_km)
    avg = total_sec / dist_km
    slow = min(SLOW_START_KM, full)
    rest = dist_km - slow
    fast = avg - SLOW_START_S * slow / rest if rest else avg          # make up the slow start over the rest
    rows, t = [], 0.0
    for k in range(1, full + 1):
        p = avg + SLOW_START_S if k <= slow else fast
        t += p
        rows.append({"km": k, "pace": _pace(p), "watch_pace": _pace(p / GPS_LONG), "split": _hms(t), "secs": round(t)})
    if dist_km > full:
        t += fast * (dist_km - full)
        rows.append({"km": round(dist_km, 2), "pace": _pace(fast), "watch_pace": _pace(fast / GPS_LONG), "split": _hms(t), "secs": round(t)})
    marks = [5, 10, 15, 20, dist_km / 2, 25, 30, 35, 40, dist_km]
    checkpoints = []
    for m in marks:
        if m > dist_km + 1e-6:
            continue
        secs = sum((avg + SLOW_START_S) if k < slow else fast for k in range(int(m))) + (m - int(m)) * fast
        checkpoints.append({"km": round(m, 2), "label": "Half" if abs(m - dist_km / 2) < 0.01 else ("Finish" if m == dist_km else f"{m:g} km"),
                            "time": _hms(secs)})
    gels, g = [], GEL_FIRST_MIN * 60
    while g < total_sec - 10 * 60:
        km = next((r["km"] for r in rows if r["secs"] >= g), dist_km)
        gels.append({"time": _hms(g), "km": km})
        g += GEL_EVERY_MIN * 60
    return {"total": _hms(total_sec), "avg_pace": _pace(avg), "watch_pace": _pace(avg / GPS_LONG),
            "rows": rows, "checkpoints": checkpoints, "gels": gels}


def for_target(which="goal"):
    """The pacing plan for your target race: your goal time, or the predicted time."""
    import marathon
    import plan as _plan
    ev = _plan.target_event()
    if not ev:
        return {"ok": False, "error": "Add a race under Events to get a pacing plan."}
    dist = _plan.race_distance(ev)
    dist = 42.195 if abs(dist - 42.2) < 0.1 else dist
    goal = _plan.goal_seconds(ev)
    pred = None
    try:
        pred = marathon.cached_best() if dist >= 42 else None
    except Exception:
        pass
    if not pred:
        try:
            import suggestions as sug
            pred = _plan.predicted_seconds(sug.runner_profile(), dist)
        except Exception:
            pred = None
    target = goal if which == "goal" and goal else pred or goal
    if not target:
        return {"ok": False, "error": "Set a goal time on the race (Today → week card) to get a pacing plan."}
    out = {"ok": True, "event": ev.get("name"), "date": ev.get("event_date"), "distance_km": dist,
           "which": "goal" if target == goal else "predicted", "goal": goal and _hms(goal), "predicted": pred and _hms(pred),
           **plan(target, dist)}
    try:
        d = date.fromisoformat(ev["event_date"])
        days = (d - date.today()).days
        if 0 <= days <= 9:
            import weather
            out["weather"] = weather.conditions(d, "10:00", target / 60)
        else:
            out["weather_note"] = f"Race-day forecast appears 10 days out ({days} days to go)."
    except Exception:
        pass
    return out
