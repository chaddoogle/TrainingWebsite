"""
Fuelling: what you ate (Cronometer, `nutrition_daily`) vs what the day's training needed.

Targets per day, from body weight (latest weigh-in) and that day's training:
  carbs (g/kg)   rest 3.5 · light training 5 · quality run / hard class 6.5 · long run ≥ 90 min 8
                 · the 2 days before a marathon (carb loading) 9
  protein        1.8 g/kg every day
  energy (kcal)  31 kcal/kg for daily life (≈ BMR × 1.4) + the training: runs ~1 kcal/kg/km,
                 classes ~7 kcal/min (drills and rests included), lifting ~5 kcal/min
Past days use what you did (runs, attended classes, Hevy lifting); today and later use the plan.
A sport plugin can replace a day's targets (hook `fuelling_targets(day, targets)`, e.g. the
martial plugin's fight-week cut).
A day is under-fuelled when carbs are ≥ 20 % below target on a quality or long day; two in a
row add a reason to the recovery prompt.
"""

from datetime import date, timedelta

import database as db

CARBS = {"rest": 3.5, "light": 5.0, "quality": 6.5, "long": 8.0, "carb_load": 9.0}
PROTEIN = 1.8
DAILY_KCAL_PER_KG = 31
LABELS = {"rest": "rest day", "light": "training day", "quality": "quality day", "long": "long run",
          "carb_load": "carb loading"}


def weight():
    conn = db.get_db()
    r = conn.execute("SELECT weight_kg FROM weights ORDER BY date DESC LIMIT 1").fetchone()
    conn.close()
    return r[0] if r else None


def _done(start, end):
    """{date: {"kind", "ex_kcal", "what"}} from what you did between start and end (ISO, inclusive)."""
    import readiness
    import sessions as sess
    import strength
    w = weight() or 75
    days = (date.today() - date.fromisoformat(start)).days + 2
    out = {}

    def day(d):
        return out.setdefault(d, {"kind": "rest", "ex_kcal": 0, "what": []})

    rank = ["rest", "light", "quality", "long", "carb_load"]

    def bump(x, kind):
        if rank.index(kind) > rank.index(x["kind"]):
            x["kind"] = kind

    hr = readiness.hr_profile()
    for r in db.get_recent_runs(days=days):
        if not (start <= r["date"] <= end):
            continue
        x = day(r["date"])
        x["ex_kcal"] += (r.get("distance_km") or 0) * w
        mins = (r.get("duration_sec") or 0) / 60
        bump(x, "long" if mins >= 90 else "quality" if readiness.is_quality_run(r, hr) else "light")
        x["what"].append(f"{r.get('distance_km') or 0:.1f} km run")
    try:
        for s in sess.get_sessions_with_assumptions(days=days):
            att = s["attended"] if s.get("attended") is not None else s.get("assumed_attended")
            if not att or not (start <= s["session_date"] <= end):
                continue
            x = day(s["session_date"])
            x["ex_kcal"] += (s.get("duration_min") or 60) * 7
            rating = s["rating"] if s.get("rating") is not None else s.get("assumed_rating")
            bump(x, "quality" if (rating or 0) >= 8 else "light")
            x["what"].append(s.get("title") or "class")
    except Exception as e:
        print(f"[fuelling] classes: {e}")
    try:
        mins = strength.workout_minutes(start, (date.fromisoformat(end) + timedelta(days=1)).isoformat())
        for d in strength.strength_sessions(date.fromisoformat(start), date.fromisoformat(end) + timedelta(days=1)):
            x = day(d)
            x["ex_kcal"] += (mins.get(d) or 45) * 5
            bump(x, "light")
            x["what"].append("lifting")
    except Exception as e:
        print(f"[fuelling] lifting: {e}")
    return out


def _planned(d):
    """{"kind", "ex_kcal", "what"} for a day from the plan (today and later)."""
    import plan
    w = weight() or 75
    try:
        wp = plan.week_plan(d) or {}
    except Exception:
        return {"kind": "rest", "ex_kcal": 0, "what": []}
    x = next((x for x in wp.get("days", []) if x["date"] == d.isoformat()), {}) or {}
    wk, st = x.get("workout") or {}, x.get("strength") or {}
    out = {"kind": "rest", "ex_kcal": 0, "what": []}
    if wk:
        out["ex_kcal"] += (wk.get("distance_km") or 0) * w
        out["kind"] = ("long" if wk.get("type") == "Long Run" and (wk.get("duration_min") or 0) >= 90
                       else "quality" if wk.get("hard") else "light")
        out["what"].append(wk.get("type") or "run")
    for s in x.get("sessions") or []:
        out["ex_kcal"] += (s.get("duration_min") or 60) * 7
        out["kind"] = out["kind"] if out["kind"] != "rest" else "light"
        out["what"].append(s.get("title") or "class")
    if st and not st.get("done"):
        out["ex_kcal"] += (st.get("duration_min") or 45) * 5
        out["kind"] = out["kind"] if out["kind"] != "rest" else "light"
        out["what"].append(f"Strength {st.get('kind', '')}".strip())
    try:
        ev = plan.target_event()
        marathon = ev and "marathon" in f"{ev.get('name')} {ev.get('notes')}".lower() and "half" not in f"{ev.get('name')} {ev.get('notes')}".lower()
        if marathon and 1 <= (date.fromisoformat(ev["event_date"]) - d).days <= 2:
            out["kind"] = "carb_load"
    except Exception:
        pass
    return out


def targets(d, training=None):
    """{"kind", "label", "carbs_g", "carbs_gkg", "protein_g", "kcal", "what"} for date `d`."""
    w = weight()
    if not w:
        return None
    t = training or (_planned(d) if d >= date.today() else _done(d.isoformat(), d.isoformat()).get(d.isoformat()))
    t = t or {"kind": "rest", "ex_kcal": 0, "what": []}
    out = {"kind": t["kind"], "label": LABELS[t["kind"]], "carbs_gkg": CARBS[t["kind"]],
           "carbs_g": round(CARBS[t["kind"]] * w), "protein_g": round(PROTEIN * w),
           "kcal": round(DAILY_KCAL_PER_KG * w + t["ex_kcal"]), "what": t["what"], "weight": w}
    try:
        import sports
        out = sports.hook("fuelling_targets", d, out, default=None) or out
    except Exception as e:
        print(f"[fuelling] plugin: {e}")
    return out


def history(days=14):
    """Last `days` days (to yesterday, plus today so far): actuals vs targets."""
    import cronometer
    end = date.today()
    start = end - timedelta(days=days - 1)
    eaten = cronometer.daily(start.isoformat(), end.isoformat())
    done = _done(start.isoformat(), (end - timedelta(days=1)).isoformat())
    w = weight()
    rows = []
    for i in range(days):
        d = start + timedelta(days=i)
        t = targets(d, None if d >= end else done.get(d.isoformat()) or {"kind": "rest", "ex_kcal": 0, "what": []})
        e = eaten.get(d.isoformat())
        row = {"date": d.isoformat(), "target": t, "eaten": e, "today": d == end}
        if e and t and w:
            row["carbs_gkg"] = round((e.get("carbs_g") or 0) / w, 1)
            row["protein_gkg"] = round((e.get("protein_g") or 0) / w, 1)
            row["carbs_pct"] = round(100 * (e.get("carbs_g") or 0) / t["carbs_g"]) if t["carbs_g"] else None
            row["kcal_pct"] = round(100 * (e.get("kcal") or 0) / t["kcal"]) if t["kcal"] else None
            row["under"] = d < end and t["kind"] in ("quality", "long", "carb_load") and (row["carbs_pct"] or 0) < 80
        rows.append(row)
    return rows


def underfuelled_streak():
    """A reason line when the last two days with food logged were quality/long days well short on carbs."""
    try:
        import cronometer
        if not cronometer.is_connected():
            return None
    except Exception:
        return None
    rows = [r for r in history(4) if r.get("eaten") and not r["today"]][-2:]
    if len(rows) == 2 and all(r.get("under") for r in rows):
        return f"carbs under target two training days running ({rows[-1]['carbs_gkg']} vs {rows[-1]['target']['carbs_gkg']} g/kg)"
    return None


def yesterday():
    """One line for Today: yesterday's food vs its target, or None."""
    rows = [r for r in history(2) if not r["today"]]
    r = rows[-1] if rows else None
    if not r or not r.get("eaten") or not r.get("target"):
        return None
    e, t = r["eaten"], r["target"]
    return {"kcal": round(e.get("kcal") or 0), "kcal_target": t["kcal"], "carbs_gkg": r["carbs_gkg"],
            "carbs_target": t["carbs_gkg"], "protein_gkg": r["protein_gkg"], "label": t["label"], "under": r.get("under")}
