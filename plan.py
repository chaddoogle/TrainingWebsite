"""
Training plan built around your events and your weekly schedule.

Target event: the upcoming event with the highest priority (soonest if tied).
For a race the weeks run Base → Build → Peak → Taper → Race week:
  - weekly km ramps from what you run now towards a peak (≤10 %/week, every
    4th week is a lighter cut-back week), then tapers over the last 2 weeks
  - the long run grows by ≤2 km/week to a peak 3 weeks out (32 km for a marathon)
  - one quality session a week, changing with the phase
Fights layer on top: from 6 weeks out the quality session becomes fight
conditioning intervals; in the final 2 weeks long runs are capped; the last
5 days are easy/short and the day before is rest.

Each week is laid out around your repeating Muay Thai / kickboxing / gym
sessions: the long run goes on a weekend day away from hard sessions, the
quality session never follows a hard session, and easy runs fill the rest.
"""

import re
from datetime import date, timedelta

import database as db
import life
import readiness as rd
import schedule
import suggestions as sug


# ── Events ────────────────────────────────────────────────────────────────────

def race_distance(ev):
    text = f"{ev.get('name', '')} {ev.get('notes', '')}".lower()
    if "half" in text:
        return 21.1
    if "marathon" in text:
        return 42.2
    m = re.search(r"\b(\d{1,2})\s?k\b", text)
    return float(m.group(1)) if m else 10.0


def target_event(today=None):
    today = today or date.today()
    events = [e for e in db.get_events(include_past=False) if e["event_date"] >= today.isoformat()]
    races = [e for e in events if e["event_type"] == "race"]
    if not races:
        return None
    races.sort(key=lambda e: (-int(e["priority"] or 0), e["event_date"]))
    return races[0]


def upcoming_fights(today=None):
    today = today or date.today()
    return [e for e in db.get_events(include_past=False)
            if e["event_type"] == "fight" and e["event_date"] >= today.isoformat()]


# ── Volume / long run progression ─────────────────────────────────────────────

PEAK_LONG = {42.2: 32, 21.1: 19, 10.0: 14, 5.0: 10}


def _monday(d):
    return d - timedelta(days=d.weekday())


def _phase(weeks_left, total_weeks):
    if weeks_left <= 0:
        return "race", "Race week"
    if weeks_left <= 2:
        return "taper", "Taper"
    if weeks_left <= 6:
        return "peak", "Peak"
    if weeks_left <= 14 or total_weeks <= 16:
        return "build", "Build"
    return "base", "Base"


def _progression(profile, dist, weeks_total):
    """Lists (index = weeks from this week) of weekly km and long-run km."""
    base_vol = max(profile["weekly_km"], 15)
    # A long run should be clearly longer than a normal run: ≥1.6× your usual run and
    # ≥1.25× your typical long run; for a marathon build, at least 12 km once you're
    # running 30+ km a week.
    base_long = max(profile["usual_long_km"] * 1.25, profile["typical_km"] * 1.6, 6)
    if dist >= 42 and profile["weekly_km"] >= 30:
        base_long = max(base_long, 12)
    peak_vol = {42.2: max(base_vol * 1.5, 50), 21.1: max(base_vol * 1.3, 35)}.get(dist, max(base_vol * 1.15, 25))
    peak_vol = min(peak_vol, max(base_vol * 2.2, 40), 75)
    peak_long = PEAK_LONG.get(dist, 14)
    peak_idx = max(weeks_total - 3, 0)          # longest run 3 weeks out

    vols, longs = [], []
    v, l = base_vol, base_long
    for k in range(weeks_total + 1):
        left = weeks_total - k
        if left <= 2:                            # taper
            ratio = {2: 0.75, 1: 0.6, 0: 0.4}[left]
            vols.append(round(peak_vol * ratio))
            longs.append(round({2: peak_long * 0.75, 1: peak_long * 0.5, 0: dist}[left] * 2) / 2)
            continue
        steps_left = max(peak_idx - k, 1)
        v = min(v * 1.10, v + (peak_vol - v) / steps_left) if k else v
        l = min(l + 2, l + (peak_long - l) / steps_left) if k else l
        cutback = k > 0 and k % 4 == 3 and left > 3
        vol_k = v * (0.8 if cutback else 1)
        # Keep the long run in proportion to the week: ~45 % of weekly km early on,
        # rising to ~60 % at peak (marathon long runs are a big share for lower mileage)
        share = 0.45 + 0.15 * min(k / max(peak_idx, 1), 1)
        long_k = min(l * (0.75 if cutback else 1), max(vol_k * share, 10))
        vols.append(round(vol_k))
        longs.append(round(long_k * 2) / 2)
    return vols, longs


# ── Workouts ──────────────────────────────────────────────────────────────────

def _fmt_range(a, b):
    return sug._fmt_range(a, b)


def _hr(zone_lo, zone_hi=None):
    hr = rd.hr_profile()
    if not hr:
        return None
    z = {zn["zone"]: zn for zn in hr["zones"]}
    if zone_hi is None:
        return f"under {z[zone_lo]['high']} bpm"
    return f"{z[zone_lo]['low']}–{z[zone_hi]['high']} bpm"


def goal_seconds(ev):
    g = (ev or {}).get("goal_time")
    if not g:
        return None
    parts = [int(x) for x in g.split(":")]
    while len(parts) < 3:
        parts.append(0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def predicted_seconds(p, dist):
    return p["five_k_sec"] * (dist / 5) ** 1.06


def _fmt_hms(sec):
    sec = int(round(sec))
    return f"{sec // 3600}:{(sec % 3600) // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def _workout(kind, km, z, p, phase, dist):
    easy = z["easy"]
    # Marathon pace: your goal pace if you've set a goal time, else predicted from fitness
    mp = p.get("goal_mp") or p["five_k_sec"] * (42.195 / 5) ** 1.06 / 42.195
    if kind == "long":
        return {"type": "Long Run", "icon": "🔵", "distance_km": km, "target_pace": _fmt_range(*z["long"]),
                "pace_sec_km": round(sum(z["long"]) / 2), "target_hr": _hr(2), "effort": "Easy, steady (5/10)",
                "description": f"Long run — {km} km easy." + (f" Last 3 km at marathon pace ({sug._fmt_pace(mp)}) if you feel good."
                                                               if phase in ("build", "peak") and dist == 42.2 else "")}
    if kind == "easy":
        return {"type": "Easy Run", "icon": "🟢", "distance_km": km, "target_pace": _fmt_range(*easy),
                "pace_sec_km": round(sum(easy) / 2), "target_hr": _hr(2), "effort": "Easy (conversational)",
                "description": f"{km} km easy."}
    if kind == "shakeout":
        return {"type": "Shakeout", "icon": "🟢", "distance_km": km, "target_pace": _fmt_range(*easy),
                "pace_sec_km": round(sum(easy) / 2), "target_hr": _hr(1), "effort": "Very easy",
                "description": f"{km} km very easy with 4 × 20 s strides. Keep the legs fresh."}
    if kind == "fight":
        reps = 8 if km >= 6 else 6
        return {"type": "Fight Conditioning", "icon": "🥊", "distance_km": km, "hard": True,
                "target_pace": _fmt_range(*z["interval"]), "pace_sec_km": round(sum(easy) / 2),
                "target_hr": _hr(4, 5), "effort": "Hard (8–9/10)",
                "description": f"Round-style intervals: {reps} × 3 min hard / 1 min easy (like rounds), "
                               f"15 min easy warm-up and cool-down. ~{km} km."}
    # quality by phase
    if phase == "base":
        return {"type": "Hills & Strides", "icon": "🟠", "distance_km": km, "hard": True,
                "target_pace": _fmt_range(*easy), "pace_sec_km": round(sum(easy) / 2), "target_hr": _hr(2),
                "effort": "Moderate (6/10)",
                "description": f"{km} km easy with 6–8 × 30 s uphill efforts and 6 × 20 s strides. Builds strength and form."}
    if phase == "peak" and dist == 42.2:
        block = sug._round_km(min(max(km * 0.6, 6), 16))
        return {"type": "Marathon-pace Run", "icon": "🟠", "distance_km": km, "hard": True,
                "target_pace": sug._fmt_pace(mp), "pace_sec_km": round((block * mp + (km - block) * sum(easy) / 2) / km),
                "target_hr": _hr(3), "effort": "Steady (6–7/10)",
                "description": f"{block} km at marathon pace ({sug._fmt_pace(mp)}) inside a {km} km run. Practise fuelling."}
    block = sug._round_km(min(max(km * 0.5, 3), 10))
    tempo_mid = sum(z["tempo"]) / 2
    return {"type": "Tempo Run", "icon": "🟠", "distance_km": km, "hard": True, "target_pace": _fmt_range(*z["tempo"]),
            "pace_sec_km": round((block * tempo_mid + (km - block) * sum(easy) / 2) / km), "target_hr": _hr(4, 4),
            "effort": "Comfortably hard (7/10)",
            "description": f"Warm up, {block} km at tempo ({_fmt_range(*z['tempo'])}), cool down. {km} km total."}


# ── Week layout ───────────────────────────────────────────────────────────────

def _layout(days, sessions, long_needed, quality_needed, n_easy, club_days=(), avoid_hard=()):
    """Pick long / quality / easy days around fixed club runs.
    Returns {date: 'club'|'long'|'quality'|'easy'}."""
    hard = {s["date"] for s in sessions if s["hard"]}
    any_s = {s["date"] for s in sessions}
    prev = lambda d: (date.fromisoformat(d) - timedelta(days=1)).isoformat()
    nxt = lambda d: (date.fromisoformat(d) + timedelta(days=1)).isoformat()
    out = {d: "club" for d in club_days if d in days}
    n_easy = max(n_easy - len(out), 0)          # club runs count towards your runs
    days = [d for d in days if d not in out]

    if long_needed:
        pref = {6: 0, 5: 0.5}            # Sunday, then Saturday
        def lscore(d):
            wd = date.fromisoformat(d).weekday()
            return (pref.get(wd, 2) + (3 if d in hard else 0) + (2 if prev(d) in hard else 0)
                    + (1 if d in any_s else 0) + (6 if d in avoid_hard else 0))
        best = min(days, key=lscore)
        out[best] = "long"

    if quality_needed:
        long_day = next((d for d, k in out.items() if k == "long"), None)
        def qscore(d):
            if d in out:
                return 99
            gap = abs((date.fromisoformat(d) - date.fromisoformat(long_day)).days) if long_day else 9
            return ((5 if gap < 2 else 0) + (3 if prev(d) in hard else 0) + (3 if d in hard else 0)
                    + (1 if d in any_s else 0) + (1 if nxt(d) in hard else 0) + (6 if d in avoid_hard else 0))
        best = min(days, key=qscore)
        if qscore(best) < 99:
            out[best] = "quality"

    def escore(d):
        return (2 if d in hard else 0) + (1 if d in any_s else 0) + (0.5 if out.get(nxt(d)) == "long" else 0)
    for d in sorted((d for d in days if d not in out), key=escore)[:max(n_easy, 0)]:
        out[d] = "easy"
    return out


def week_plan(any_day=None):
    """The plan for the week containing any_day (default: this week), or None
    if there's no upcoming race and no fight."""
    today = date.today()
    monday = _monday(any_day or today)
    event = target_event(today)
    fights = upcoming_fights(today)
    if not event and not fights:
        return None
    p, z = sug.runner_profile()
    if not p:
        return None

    runs_per_week = int(db.get_setting("runs_per_week", "5") or 5)
    this_monday = _monday(today)
    k = (monday - this_monday).days // 7
    if k < 0:
        return None

    summary = {"week_start": monday.isoformat(), "notes": []}
    if event:
        dist = race_distance(event)
        race_monday = _monday(date.fromisoformat(event["event_date"]))
        total = (race_monday - this_monday).days // 7
        weeks_left = (race_monday - monday).days // 7
        if weeks_left < 0:
            event = None
    if event:
        vols, longs = _progression(p, dist, total)
        vol, long_km = vols[min(k, len(vols) - 1)], longs[min(k, len(longs) - 1)]
        phase, phase_label = _phase(weeks_left, total)
        summary.update(event=event["name"], event_id=event["id"], event_date=event["event_date"], distance_km=dist,
                       weeks_to_go=weeks_left, week_number=k + 1, total_weeks=total + 1,
                       phase=phase, phase_label=phase_label, target_km=vol, long_km=long_km)
        gs = goal_seconds(event)
        pred = predicted_seconds(p, dist)
        summary.update(predicted_time=_fmt_hms(pred), predicted_pace=sug._fmt_pace(pred / dist))
        if gs:
            p = {**p, "goal_mp": gs / dist}
            summary.update(goal_time=_fmt_hms(gs), goal_pace=sug._fmt_pace(gs / dist),
                           goal_gap_min=round((pred - gs) / 60, 1))
    else:
        dist, phase, phase_label = 10.0, "build", "Fight prep"
        vol = round(max(p["weekly_km"], 15))
        long_km = sug._round_km(max(p["usual_long_km"], 8))
        summary.update(event=None, phase=phase, phase_label=phase_label, target_km=vol, long_km=long_km)

    days = [(monday + timedelta(days=i)).isoformat() for i in range(7)]
    sessions = schedule.projected_sessions(monday, monday + timedelta(days=7))
    club_runs = {c["date"]: c for c in schedule.projected_club_runs(monday, monday + timedelta(days=7))}

    # Fight adjustments
    fight_days = {}
    for f in fights:
        fd = date.fromisoformat(f["event_date"])
        weeks_out = (_monday(fd) - monday).days // 7
        if 0 <= weeks_out <= 6:
            summary["notes"].append(f"🥊 {f['name']} in {weeks_out} week{'s' if weeks_out != 1 else ''}"
                                    if weeks_out else f"🥊 {f['name']} this week")
            if weeks_out == 0:
                summary["fight_week"] = True
            if weeks_out <= 1:
                long_km = min(long_km, 10)
                vol = round(vol * (0.6 if weeks_out == 0 else 0.8))
            for i in range(7):
                d = monday + timedelta(days=i)
                gap = (fd - d).days
                if 0 <= gap <= 5 or gap == -1:
                    fight_days[d.isoformat()] = "rest" if gap in (0, 1, -1) else "taper"
            summary["fight_conditioning"] = summary.get("fight_conditioning") or 2 <= weeks_out <= 6
    if phase == "race":
        race_day = summary["event_date"]
        fight_days[race_day] = "race"
        for i in (1, 2):
            fight_days.setdefault((date.fromisoformat(race_day) - timedelta(days=i)).isoformat(),
                                  "rest" if i == 1 else "taper")

    # Uni: exams / deadlines → nothing hard on (or the day before) an exam, lighter exam weeks
    uni = life.uni_events(monday, monday + timedelta(days=7))
    exam_days = {u["date"] for u in uni if u["kind"] == "exam"}
    deadline_days = {u["date"] for u in uni if u["kind"] == "deadline"}
    avoid_hard = exam_days | deadline_days | {(date.fromisoformat(d) - timedelta(days=1)).isoformat() for d in exam_days}
    summary["uni"] = uni
    if exam_days:
        vol = round(vol * 0.85)
        n = len(exam_days)
        summary["notes"].append(f"📚 {n} exam{'s' if n > 1 else ''} this week — lighter week, nothing hard the day before")
    elif deadline_days:
        summary["notes"].append(f"📝 {len(deadline_days)} deadline{'s' if len(deadline_days) > 1 else ''} — hard runs kept off those days")

    # Injuries (this week and next — further out we assume it's settled)
    injury_level = "none"
    if monday <= this_monday + timedelta(days=7):
        inj = life.injury_status()
        injury_level = inj["running_level"]
        if injury_level != "none":
            labels = ", ".join(f"{i['label']} ({i['pain']}/10)" for i in inj["injuries"] if i["affects_running"])
            summary["injury"] = {"level": injury_level, "advice": inj["advice"], "labels": labels}
            summary["notes"].append(f"🩹 {labels} — {inj['advice']}")
            if injury_level == "reduce":
                vol = round(vol * 0.6)
            elif injury_level == "return":
                vol = round(vol * 0.8)
            elif injury_level == "caution":
                long_km = sug._round_km(long_km * 0.8)

    free_days = [d for d in days if fight_days.get(d) not in ("rest", "race")]
    if injury_level == "stop":
        free_days = []
    quality_needed = (phase not in ("race",) and not any(v == "taper" for v in fight_days.values())
                      and injury_level in ("none",))
    long_needed = (phase != "race" and long_km >= 6 and not summary.get("fight_week")
                   and injury_level not in ("reduce", "stop"))
    n_easy = max(runs_per_week - int(long_needed) - int(quality_needed), 0)
    if phase == "race" or any(v == "taper" for v in fight_days.values()) or injury_level == "reduce":
        n_easy = min(n_easy, 3)          # keep the legs fresh / let a niggle settle
    summary["target_km"], summary["long_km"] = vol, long_km   # long_km cleared below if no long run
    layout = _layout(free_days, sessions, long_needed, quality_needed, n_easy,
                     club_days=[d for d in club_runs if d in free_days], avoid_hard=avoid_hard)
    club_km = sum((club_runs[d]["km"] or p["typical_km"]) for d, r in layout.items() if r == "club")

    quality_km = sug._round_km(min(max(p["typical_km"] * 1.1, 6), 16 if dist == 42.2 else 12))
    if dist == 42.2 and phase == "peak":
        quality_km = sug._round_km(min(max(vol * 0.25, 12), 20))   # marathon-pace runs need some length
    n_easy_days = sum(1 for v in layout.values() if v == "easy") or 1
    easy_km = sug._round_km(max((vol - club_km - (long_km if long_needed else 0) - (quality_km if quality_needed else 0))
                                / n_easy_days, 4))
    easy_km = min(easy_km, max(p["typical_km"] * 1.3, 6))
    if phase == "race" or summary.get("fight_week"):
        easy_km = min(easy_km, 5)
    if injury_level == "reduce":
        easy_km = min(easy_km, 6)

    out_days = []
    for d in days:
        role = layout.get(d)
        fd = fight_days.get(d)
        w = None
        if fd == "race" and phase == "race":
            w = {"type": f"🏁 {summary.get('event')}", "icon": "🏁", "distance_km": dist,
                 "description": "Race day. Start steady, fuel early, enjoy it.", "target_pace": "", "pace_sec_km": None}
        elif fd == "rest":
            w = None
        elif role == "club":
            c = club_runs[d]
            km = c["km"] or sug._round_km(p["typical_km"])
            w = _workout("easy", km, z, p, phase, dist)
            w.update(type="Club Run", icon="🥊", club=True,
                     description=f"{c['title']} at {c['time']} ({c['calendar']}) — fixed in your calendar, counts as one of this week's runs.")
        elif fd == "taper" and role:
            w = _workout("shakeout", min(easy_km, 5), z, p, phase, dist)
        elif role == "long":
            w = _workout("long", long_km, z, p, phase, dist)
        elif role == "quality":
            w = _workout("fight" if summary.get("fight_conditioning") else "quality", quality_km, z, p, phase, dist)
        elif role == "easy":
            w = _workout("easy", min(easy_km, 5) if d in exam_days else easy_km, z, p, phase, dist)
            if d in exam_days:
                w["description"] += " Exam day — keep it short and relaxed, or skip it."
        if w:
            w["from_plan"] = True
            w["priority"] = -1
        out_days.append({"date": d, "workout": w, "rest": fd in ("rest",) or (not w and not role),
                         "sessions": [s for s in sessions if s["date"] == d]})
    summary["days"] = out_days
    if not long_needed:
        summary["long_km"] = None
    summary["planned_km"] = round(sum(x["workout"]["distance_km"] for x in out_days if x["workout"]), 1)
    return summary


def workout_for(day):
    """The plan's workout for a date, plus a short label, or (None, None)."""
    try:
        wp = week_plan(day)
    except Exception as e:
        print(f"[plan] {e}")
        return None, None
    if not wp:
        return None, None
    entry = next((x for x in wp["days"] if x["date"] == day.isoformat()), None)
    label = (f"{wp['event']} · {wp['phase_label']} · {wp['weeks_to_go']} wk{'s' if wp['weeks_to_go'] != 1 else ''} to go"
             if wp.get("event") else wp["phase_label"])
    return (entry or {}).get("workout"), label
