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
sessions: the long run goes on a weekend day away from hard classes and easy
runs fill the rest. Where the quality session goes depends on the training
style (training_style.py): Conservative keeps it away from hard classes;
Balanced/Aggressive put it on the same day as a hard class ("hard days hard,
easy days easy"), so the days in between stay genuinely easy. With two hard
runs a week, a marathon build also gets a marathon-pace block inside the long
run that grows towards race day.
"""

import re
from datetime import date, timedelta

import database as db
import life
import readiness as rd
import schedule
import suggestions as sug
import training_style
import strength_plan


# ── Events ────────────────────────────────────────────────────────────────────

def race_distance(ev):
    import sports
    km = sports.hook("race_distance", ev)      # e.g. a triathlon's run leg
    if km:
        return km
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
    import sports
    race_types = ("race",) + tuple(sports.get("RACE_TYPES", ()))
    races = [e for e in events if e["event_type"] in race_types]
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
CLUB_RUN_SEC_PER_KM = 360      # club runs (e.g. Muay Thai 5k) are planned at 6:00/km → 5k = 30 min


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


LONG_STEP_KM = 1.5     # weekly long-run build from your own starting point (Settings → Training style)


def long_run_start():
    """{"km", "monday"}: the long run you set for a week (Settings), which the build grows from, or None."""
    import json
    try:
        v = json.loads(db.get_setting("long_run_start", "") or "null")
    except ValueError:
        return None
    return v if isinstance(v, dict) and v.get("km") and v.get("monday") else None


def _anchored_long(monday, dist, weeks_left, default):
    """Long run for `monday` built from your set start: +LONG_STEP_KM a week, every 4th week ~20 %
    shorter, up to the distance's peak; the taper (last 2 weeks) and earlier weeks keep `default`."""
    a = long_run_start()
    if not a or (weeks_left is not None and weeks_left <= 2):
        return default
    n = (monday - date.fromisoformat(a["monday"])).days // 7
    if n < 0:
        return default
    km = min(float(a["km"]) + LONG_STEP_KM * (n - n // 4), PEAK_LONG.get(dist, max(float(a["km"]), 14)))
    if n % 4 == 3:
        km *= 0.8
    return round(km * 2) / 2


def _progression(profile, dist, weeks_total, style=None):
    """Lists (index = weeks from this week) of weekly km and long-run km."""
    st = style or training_style.current()
    base_vol = max(profile["weekly_km"], 15)
    # A long run should be clearly longer than a normal run: ≥1.6× your usual run and
    # ≥1.25× your typical long run; for a marathon build, at least 12 km once you're
    # running 30+ km a week.
    base_long = max(profile["usual_long_km"] * 1.25, profile["typical_km"] * 1.6, 6)
    if dist >= 42 and profile["weekly_km"] >= 30:
        base_long = max(base_long, 12)
    peak_vol = {42.2: max(base_vol * 1.5, st["marathon_peak_km"]),
                21.1: max(base_vol * 1.3, st["marathon_peak_km"] * 0.7)}.get(dist, max(base_vol * 1.15, 25))
    peak_vol = min(peak_vol, max(base_vol * 2.4, 40), st["peak_cap_km"])
    growth = st["weekly_growth"]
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
        v = min(v * growth, v + (peak_vol - v) / steps_left) if k else v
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


def _hr_reach(zone):
    """Heart rate for hard reps: it lags, so go by pace and expect to reach the zone by each rep's end."""
    hr = rd.hr_profile()
    if not hr:
        return None
    z = {zn["zone"]: zn for zn in hr["zones"]}
    return f"reach {z[zone]['low']}+ bpm by the end of each rep"


def goal_seconds(ev):
    g = (ev or {}).get("goal_time")
    if not g:
        return None
    parts = [int(x) for x in g.split(":")]
    while len(parts) < 3:
        parts.append(0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def predicted_seconds(p, dist):
    """Race-time prediction. For the marathon, use the tracker's blended estimate
    (races, quality runs, Garmin, pace vs HR, with the marathon fade correction)
    so the dashboard shows one number; plain Riegel from 5K fitness otherwise."""
    if dist >= 40:
        try:
            import marathon
            best = marathon.cached_best()
            if best:
                return best
        except Exception as e:
            print(f"[plan] marathon estimate: {e}")
    return p["five_k_sec"] * (dist / 5) ** 1.06


def _fmt_hms(sec):
    sec = int(round(sec))
    return f"{sec // 3600}:{(sec % 3600) // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


MP_LONG_EVERY = 3     # weeks: a marathon-pace long run every 3rd week of the build / peak (every 3–4 weeks for
                      # less experienced or injury-prone runners — Runner's World / Norris); never in the base or taper


def mp_block_km(weeks_left, long_km, phase):
    """Marathon-pace km in this week's long run (alternating 1.6 km at MP with 3.2 km easy), or 0.
    Every other long run is easy: marathon pace is too fast for the weekly long run."""
    if phase not in ("build", "peak") or weeks_left is None or weeks_left < 3 or weeks_left % MP_LONG_EVERY:
        return 0
    return sug._round_km(min(3 * 1.6 if weeks_left > 6 else 4 * 1.6, long_km * 0.35), 1.6)


def _workout(kind, km, z, p, phase, dist, mp_km=0, quality_runs=1):
    w = _workout_base(kind, km, z, p, phase, dist, mp_km, quality_runs)
    if not w.get("steps"):
        w["steps"] = _steps(w, kind, km, z, p, phase, dist, mp_km)
    return _timed(w, z)


def _timed(w, z):
    """The session's length from its steps (warm-up + reps + recoveries + cool-down), so the
    Outlook event and clothing window fit the session — not the other way round."""
    import workout_steps as ws
    mins = ws.duration_min(w.get("steps"), sum(z["easy"]) / 2)
    if mins:
        w["duration_min"] = mins
    if w.get("intensity") in ("vo2", "threshold", "tempo"):      # interval sessions: distance from the steps too
        km = ws.distance_km(w.get("steps"), sum(z["easy"]) / 2)
        if km:
            w["distance_km"] = km
    return w


def _steps(w, kind, km, z, p, phase, dist, mp_km):
    """The run as distance / time blocks (workout_steps)."""
    import workout_steps as ws
    E, L = _fmt_range(*z["easy"]), _fmt_range(*z["long"])
    T, I = _fmt_range(*z["tempo"]), _fmt_range(*z["interval"])
    mp = sug._fmt_pace(p.get("goal_mp") or p["five_k_sec"] * (42.195 / 5) ** 1.06 / 42.195)
    t = w["type"]
    if t == "Marathon-pace Long Run":
        reps = w.get("mp_reps") or 2
        warm = max(km - reps * 1.6 - (reps - 1) * 3.2 - 2, 3)
        return [ws.step("warm", ws.km(warm), L, label="Easy warm-up"),
                ws.step("work", "1.6 km", mp, label="Marathon pace", reps=reps, recovery="3.2 km easy"),
                ws.step("cool", ws.km(max(km - warm - reps * 1.6 - (reps - 1) * 3.2, 1)), L, label="Easy to finish")]
    if t == "Long Run":
        band = rd.maxhr_bpm(*rd.LONG_MAXHR)
        return [ws.step("easy", ws.km(km), w["target_pace"] + (f" · {band[0]}–{band[1]} bpm" if band else ""), label="Long run, RPE 3 → 4–5")]
    if t == "Easy Run":
        return [ws.step("easy", ws.km(km), E)]
    if t == "Shakeout":
        return [ws.step("easy", ws.km(km), E, label="Very easy"), ws.step("strides", "20 s", "quick, relaxed", reps=4, recovery="walk back")]
    if t == "Fight Conditioning":
        reps = 8 if km >= 6 else 6
        return [ws.step("warm", "15 min", E), ws.step("work", "3 min", f"hard · {I}", label="Rounds", reps=reps, recovery="1 min easy"),
                ws.step("cool", "15 min", E)]
    if t == "Hills & Strides":
        return [ws.step("warm", "2 km", E), ws.step("work", "30 s", "hard uphill", label="Hill efforts", reps="6–8", recovery="jog back down"),
                ws.step("easy", ws.km(max(km - 4, 1)), E), ws.step("strides", "20 s", "quick, relaxed", reps=6, recovery="walk back"),
                ws.step("cool", "1 km", "easy")]
    if t == "Threshold Intervals":
        reps, rep_min = (3, 8) if phase == "build" else (4, 10)
        return [ws.step("warm", "15 min", E), ws.step("work", f"{rep_min} min", T, label="Threshold", reps=reps, recovery="2 min jog"),
                ws.step("cool", "10 min", E)]
    if t == "Marathon-pace Run":
        block = sug._round_km(min(max(km * 0.6, 6), 16))
        wu, cd = ws.split_wu_cd(km, block)
        return [ws.step("warm", ws.km(wu), E), ws.step("work", ws.km(block), mp, label="Marathon pace"), ws.step("cool", ws.km(cd), E)]
    if t == "Tempo Run":
        block = sug._round_km(min(max(km * 0.5, 3), 10))
        wu, cd = ws.split_wu_cd(km, block)
        return [ws.step("warm", ws.km(wu), E), ws.step("work", ws.km(block), T, label="Tempo"), ws.step("cool", ws.km(cd), E)]
    if t == "Club Run" and w.get("club_label"):
        return [ws.step("warm", "10 min", E, label="Warm-up (jog to the hill)"),
                ws.step("work", "the club session", "hard · follow the coach" if w.get("hard") else "fast and short, full recovery · follow the coach",
                        label=w.get("club_label") or "Club session"),
                ws.step("cool", "10 min", E)]
    return [ws.step("easy", ws.km(km), E, label="Club run" if t == "Club Run" else None)]


# Each intensity's session, dose by phase: (reps, rep, recovery)
# VO2 max: reps of ~3–5 min (heart rate takes ~2 min to climb), 15–20 min of work in all
VO2_DOSE = {"base": (5, "3 min", "2 min jog"), "build": (5, "4 min", "2 min 30 s jog"), "peak": (5, "1 km", "2 min jog")}
THR_DOSE = {"base": (3, "8 min", "2 min jog"), "build": (3, "10 min", "2 min jog"), "peak": (4, "10 min", "2 min jog")}
TEMPO_MIN = {"base": 20, "build": 25, "peak": 30}


def _intensity_workout(kind, km, z, p, phase):
    import workout_steps as ws
    ph = phase if phase in ("base", "build", "peak") else "base"
    E, I, T = _fmt_range(*z["easy"]), _fmt_range(*z["interval"]), _fmt_range(*z["tempo"])
    easy_mid = sum(z["easy"]) / 2
    if kind == "vo2":
        reps, rep, rec = VO2_DOSE[ph]
        steps = [ws.step("warm", "15 min", E), ws.step("work", rep, f"{I} · 3–5K effort", label="VO2 max", reps=reps, recovery=rec),
                 ws.step("cool", "10 min", E)]
        return {"type": "VO2 Max Intervals", "icon": "🔴", "distance_km": km, "hard": True, "intensity": "vo2",
                "target_pace": I, "pace_sec_km": round(easy_mid * 0.9), "target_hr": _hr_reach(5), "effort": "Hard (8–9/10)",
                "description": f"Warm up, {reps} × {rep} at 3–5K effort ({I}) with {rec}, cool down. ~{km} km.", "steps": steps}
    if kind == "threshold":
        reps, rep, rec = THR_DOSE[ph]
        steps = [ws.step("warm", "15 min", E), ws.step("work", rep, T, label="Threshold", reps=reps, recovery=rec),
                 ws.step("cool", "10 min", E)]
        return {"type": "Threshold Intervals", "icon": "🟠", "distance_km": km, "hard": True, "intensity": "threshold",
                "target_pace": T, "pace_sec_km": round(easy_mid * 0.92), "target_hr": _hr_reach(4), "effort": "Comfortably hard (7–8/10)",
                "description": f"Warm up, {reps} × {rep} at threshold ({T}) with {rec}, cool down. ~{km} km.", "steps": steps}
    mins = TEMPO_MIN[ph]
    steps = [ws.step("warm", "15 min", E), ws.step("work", f"{mins} min", T, label="Tempo, continuous"), ws.step("cool", "10 min", E)]
    return {"type": "Tempo Run", "icon": "🟠", "distance_km": km, "hard": True, "intensity": "tempo",
            "target_pace": T, "pace_sec_km": round(easy_mid * 0.93), "target_hr": _hr(3, 4), "effort": "Comfortably hard (7/10)",
            "description": f"Warm up, {mins} min continuous at tempo ({T}), cool down. ~{km} km.", "steps": steps}


def _workout_base(kind, km, z, p, phase, dist, mp_km=0, quality_runs=1):
    easy = z["easy"]
    # Marathon pace: your goal pace if you've set a goal time, else predicted from fitness
    mp = p.get("goal_mp") or p["five_k_sec"] * (42.195 / 5) ** 1.06 / 42.195
    if kind == "long" and mp_km:
        long_mid = sum(z["long"]) / 2
        reps = max(2, round(mp_km / 1.6))
        return {"type": "Marathon-pace Long Run", "icon": "🔵", "distance_km": km, "hard": True,
                "target_pace": f"easy, with {reps} × 1.6 km at {sug._fmt_pace(mp)}",
                "pace_sec_km": round((reps * 1.6 * mp + (km - reps * 1.6) * long_mid) / km), "target_hr": _hr(2, 3),
                "effort": "Easy, with steady marathon-pace sections (6–7/10)", "mp_reps": reps,
                "description": (f"{km} km long run: easy to warm up, then alternate 1.6 km (1 mile) at marathon pace ({sug._fmt_pace(mp)}) "
                                f"with 3.2 km (2 miles) easy, {reps} times, then easy to finish. Practise race fuelling.")}
    if kind == "long":
        band = rd.maxhr_bpm(*rd.LONG_MAXHR)
        hr_txt = f"{band[0]}–{band[1]} bpm (60–75 % of max)" if band else None
        slow = max(mp + rd.LONG_SLOWER_THAN_MP, z["long"][0])
        return {"type": "Long Run", "icon": "🔵", "distance_km": km, "target_pace": f"{sug._fmt_pace(slow)[:-4]} /km or slower",
                "pace_sec_km": round(slow + 10), "target_hr": hr_txt or _hr(2), "effort": "RPE 3 at the start, no more than 4–5 late on",
                "description": (f"Long run — {km} km at {sug._fmt_pace(slow)[:-4]} /km or slower (90 s/mile slower than marathon pace)"
                                + (f", heart rate {hr_txt}; if it goes above {band[1]}, slow down or walk." if hr_txt else "."))}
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
    if kind in ("vo2", "threshold", "tempo"):
        return _intensity_workout(kind, km, z, p, phase)
    if kind == "speed":
        phase = "base"           # hills & strides
    # quality by phase
    if phase == "base":
        return {"type": "Hills & Strides", "icon": "🟠", "distance_km": km, "hard": False, "intensity": "speed",
                "target_pace": _fmt_range(*easy), "pace_sec_km": round(sum(easy) / 2), "target_hr": _hr(2),
                "effort": "Moderate (6/10)",
                "description": f"{km} km easy with 6–8 × 30 s uphill efforts and 6 × 20 s strides. Builds strength and form."}
    if phase in ("build", "peak") and dist == 42.2 and quality_runs >= 2:
        # Marathon pace lives in the long run, so midweek is threshold work
        reps = 3 if phase == "build" else 4
        rep_min = 8 if phase == "build" else 10
        tempo_mid = sum(z["tempo"]) / 2
        block = reps * rep_min * 60 / tempo_mid          # km at threshold
        return {"type": "Threshold Intervals", "icon": "🟠", "distance_km": km, "hard": True,
                "target_pace": _fmt_range(*z["tempo"]),
                "pace_sec_km": round((block * tempo_mid + (km - block) * sum(easy) / 2) / km) if km > block else round(tempo_mid),
                "target_hr": _hr(4, 4), "effort": "Comfortably hard (7–8/10)",
                "description": f"Warm up 15 min, {reps} × {rep_min} min at threshold ({_fmt_range(*z['tempo'])}) with 2 min jog, "
                               f"cool down. ~{km} km total."}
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

def _layout(days, sessions, long_needed, quality_needed, n_easy, club_days=(), avoid_hard=(), cluster=False, club_hard=()):
    """Pick long / quality / easy days around fixed club runs. `quality_needed` is how many
    quality days (0–2): the 2nd goes 2+ days from the 1st and from the long run. A quality club
    run (club_hard) is a hard day. Returns {date: 'club'|'long'|'quality'|'quality2'|'easy'}."""
    out = {d: "club" for d in club_days if d in days}
    hard_club = {d for d in out if d in club_hard}
    hard = {s["date"] for s in sessions if s["hard"]} | hard_club
    any_s = {s["date"] for s in sessions}
    prev = lambda d: (date.fromisoformat(d) - timedelta(days=1)).isoformat()
    nxt = lambda d: (date.fromisoformat(d) + timedelta(days=1)).isoformat()
    n_easy = max(n_easy - len(out), 0)          # club runs (easy or hard) count towards your runs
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
            if cluster:
                # Hard days hard, easy days easy: prefer the day of a hard class,
                # never the day after one, and keep it away from the long run.
                return ((5 if gap < 2 else 0) + (-3 if d in hard else 0) + (4 if prev(d) in hard else 0)
                        + (2 if nxt(d) in hard and d not in hard else 0) + (6 if d in avoid_hard else 0))
            return ((5 if gap < 2 else 0) + (3 if prev(d) in hard else 0) + (3 if d in hard else 0)
                    + (1 if d in any_s else 0) + (1 if nxt(d) in hard else 0) + (6 if d in avoid_hard else 0))
        best = min(days, key=qscore)
        if qscore(best) < 99:
            out[best] = "quality"
            if int(quality_needed) >= 2:
                # 2+ days from the 1st quality run, never the day after the long run (the day before is OK: it's steady)
                far = lambda d, o: o is None or abs((date.fromisoformat(d) - date.fromisoformat(o)).days) >= 2
                cands = [d for d in days if d not in out and far(d, best) and d not in avoid_hard
                         and not (long_day and d == nxt(long_day))]
                if cands:
                    out[min(cands, key=lambda d: qscore(d) + (2 if long_day and nxt(d) == long_day else 0))] = "quality2"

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

    import sports
    runs_per_week = int(db.get_setting("runs_per_week", str(sports.get("RUNS_PER_WEEK", 5))) or 5)
    st = training_style.current()
    this_monday = _monday(today)
    k = (monday - this_monday).days // 7
    if k < 0:
        return None

    summary = {"week_start": monday.isoformat(), "notes": [], "why": [], "style": st["label"]}
    weeks_left = None
    if event:
        dist = race_distance(event)
        race_monday = _monday(date.fromisoformat(event["event_date"]))
        total = (race_monday - this_monday).days // 7
        weeks_left = (race_monday - monday).days // 7
        if weeks_left < 0:
            event = None
    if event:
        vols, longs = _progression(p, dist, total, st)
        scaled = sports.hook("scale_run", vols, longs, event)   # e.g. less running in a triathlon build
        if scaled:
            vols, longs = scaled
        vol, long_km = vols[min(k, len(vols) - 1)], longs[min(k, len(longs) - 1)]
        anchored = _anchored_long(monday, dist, weeks_left, None)
        if anchored:
            long_km = anchored                       # weekly km stays as built (George: "long run only")
        phase, phase_label = _phase(weeks_left, total)
        summary.update(event=event["name"], event_id=event["id"], event_date=event["event_date"], distance_km=dist,
                       weeks_to_go=weeks_left, week_number=k + 1, total_weeks=total + 1,
                       phase=phase, phase_label=phase_label, target_km=vol, long_km=long_km)
        peak = max(vols) if vols else vol
        prev_vol = vols[k - 1] if 0 < k < len(vols) else round(p["weekly_km"])
        cutback = 0 < k and k % 4 == 3 and weeks_left > 3
        summary["peak_km"] = peak
        vol_why = (
            (f"Lighter week to absorb training ({prev_vol} km last week)" if cutback else
             f"Building from {prev_vol} km last week") +
            f" towards a {peak} km peak {max(total - 3 - k, 0)} weeks from now, at most "
            f"+{round((st['weekly_growth'] - 1) * 100)}%/week, every 4th week lighter ({st['label']})"
            if phase not in ("taper", "race") else
            f"Taper from the {peak} km peak so you're fresh on race day")
        gs = goal_seconds(event)
        pred = predicted_seconds(p, dist)
        summary.update(predicted_time=_fmt_hms(pred), predicted_pace=sug._fmt_pace(pred / dist))
        whole = sports.hook("predict_event", event)   # a multi-sport race: the goal is the whole race
        if whole:
            summary.update(event_label=whole["label"], predicted_time=_fmt_hms(whole["total_sec"]), predicted_pace="")
            if gs:
                summary.update(goal_time=_fmt_hms(gs), goal_pace=whole["label"],
                               goal_gap_min=round((whole["total_sec"] - gs) / 60, 1))
            gs = None
        if gs:
            p = {**p, "goal_mp": gs / dist}
            summary.update(goal_time=_fmt_hms(gs), goal_pace=sug._fmt_pace(gs / dist),
                           goal_gap_min=round((pred - gs) / 60, 1))
    else:
        dist, phase, phase_label = 10.0, "build", "Fight prep"
        vol = round(max(p["weekly_km"], 15))
        long_km = sug._round_km(max(p["usual_long_km"], 8))
        summary.update(event=None, phase=phase, phase_label=phase_label, target_km=vol, long_km=long_km)
        vol_why = "Holding your usual volume while you prepare for the fight"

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
    # University term periods this week (uni.py): exam diets, reading / flexible weeks, vacations
    try:
        import uni
        for pr in uni.periods():
            if pr["kind"] != "teaching" and pr["start"] <= (monday + timedelta(days=6)).isoformat() and pr["end"] >= monday.isoformat():
                f = lambda iso: date.fromisoformat(iso).strftime("%d %b").lstrip("0")
                summary["notes"].append(f"🎓 {pr['label']} ({f(pr['start'])}–{f(pr['end'])})")
                summary.setdefault("uni_periods", []).append(pr)
    except Exception as e:
        print(f"[plan] uni periods: {e}")
    # Nights out (Outlook): the day after gets no quality run or long run
    try:
        import nightlife
        outs = nightlife.nights_out(monday - timedelta(days=1), monday + timedelta(days=7))
        after_out = {(date.fromisoformat(d) + timedelta(days=1)).isoformat() for d in outs}
        avoid_hard |= after_out
        for d, t in sorted(outs.items()):
            if d >= monday.isoformat() or (date.fromisoformat(d) + timedelta(days=1)) >= monday:
                summary["notes"].append(f"🍻 {t} ({date.fromisoformat(d).strftime('%a')}) — easy the next day")
        summary["nights_out"] = outs
    except Exception as e:
        print(f"[plan] nights out: {e}")
    if exam_days:
        vol = round(vol * 0.85)
        n = len(exam_days)
        summary["notes"].append(f"📚 {n} exam{'s' if n > 1 else ''} this week — lighter week, nothing hard the day before")
    elif deadline_days:
        summary["notes"].append(f"📝 {len(deadline_days)} deadline{'s' if len(deadline_days) > 1 else ''} — quality runs kept off those days")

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
    # A club run that's a quality session uses one of the week's quality slots; speed work (hill sprints) doesn't
    n_club_quality = sum(1 for d, c in club_runs.items() if c.get("quality") and d in free_days)
    quality_slots = max(st["quality_runs"] - n_club_quality, 0)
    quality_needed = (phase not in ("race",) and not any(v == "taper" for v in fight_days.values())
                      and injury_level in ("none",) and quality_slots >= 1)
    import intensity
    # Quality runs must fit your runs per week: club runs and the long run come first
    n_club_runs = sum(1 for d in club_runs if d in free_days)
    long_planned = phase != "race" and long_km >= 6 and not summary.get("fight_week") and injury_level not in ("reduce", "stop")
    run_room = max(runs_per_week - n_club_runs - int(long_planned), 0)
    quality_slots = min(quality_slots, run_room)
    quality_needed = quality_needed and quality_slots >= 1
    rot = intensity.week_plan_types(monday, slots=max(quality_slots, 1))   # which quality types are due
    long_needed = (phase != "race" and long_km >= 6 and not summary.get("fight_week")
                   and injury_level not in ("reduce", "stop"))
    mp_km = (mp_block_km(weeks_left, long_km, phase)
             if dist == 42.2 and quality_slots >= 1 and long_needed and not summary.get("fight_conditioning")
             and injury_level == "none" else 0)
    n_quality = min(len(rot["quality"]), quality_slots) if quality_needed else 0
    if mp_km:
        n_quality = max(n_quality - 1, 0)     # a race-rehearsal long run is one of the week's quality sessions
    n_easy = max(runs_per_week - int(long_needed) - n_quality, 0)
    if phase == "race" or any(v == "taper" for v in fight_days.values()) or injury_level == "reduce":
        n_easy = min(n_easy, 3)          # keep the legs fresh / let a niggle settle
    summary["target_km"], summary["long_km"] = vol, long_km   # long_km cleared below if no long run
    cluster = st["same_day_hard_ok"]
    # The sport plugin's own sessions (e.g. swims and rides) — hard ones shape the run layout like hard classes
    blocked = {d for d, v in fight_days.items() if v in ("rest", "race")}
    sport_sessions = sports.hook("plan_week", monday, event, phase, blocked) or []
    layout = _layout(free_days, sessions + [{"date": t["date"], "hard": t["hard"]} for t in sport_sessions], long_needed, n_quality, n_easy,
                     club_days=[d for d in club_runs if d in free_days], avoid_hard=avoid_hard, cluster=cluster,
                     club_hard={d for d, c in club_runs.items() if c.get("quality")})   # only quality club runs are hard days
    club_km = sum((club_runs[d]["km"] or p["typical_km"]) for d, r in layout.items() if r == "club")

    quality_km = sug._round_km(min(max(p["typical_km"] * 1.1, 6), 16 if dist == 42.2 else 12))
    if dist == 42.2 and phase == "peak" and st["quality_runs"] < 2:
        quality_km = sug._round_km(min(max(vol * 0.25, 12), 20))   # marathon-pace runs need some length
    elif dist == 42.2 and phase in ("build", "peak") and st["quality_runs"] >= 2:
        quality_km = sug._round_km(min(max(vol * 0.18, 10 if phase == "build" else 12), 16))  # threshold reps + WU/CD
    n_easy_days = sum(1 for v in layout.values() if v == "easy") or 1
    n_quality_days = sum(1 for v in layout.values() if v in ("quality", "quality2"))
    easy_km = sug._round_km(max((vol - club_km - (long_km if long_needed else 0) - quality_km * n_quality_days)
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
            w["description"] = sports.hook("race_day_text", event) or w["description"]
        elif fd == "rest":
            w = None
        elif role == "club":
            c = club_runs[d]
            km = c["km"] or sug._round_km(p["typical_km"])
            w = _workout("easy", km, z, p, phase, dist)
            w.update(type="Club Run", icon="🥊", club=True, time_based=True, start_time=c["time"],
                     duration_min=round(km * CLUB_RUN_SEC_PER_KM / 60),   # a 5k club run = 30 min
                     description=f"{c['title']} at {c['time']} ({c['calendar']}) — fixed in your calendar, counts as one of this week's runs.")
            if c.get("quality") or c.get("speed"):
                q = bool(c.get("quality"))
                w.update(hard=q, club_label=c.get("label"), intensity=c.get("intensity"),
                         effort="Comfortably hard to hard (7–8/10)" if q else "Short, fast reps with full recovery — speed / power",
                         description=f"{c['title']} at {c['time']} ({c['calendar']}) — this week's "
                                     + ("quality session." if q else "speed / power work."))
                if q:
                    w["target_hr"] = _hr(4, 5)
                w["why"] = (f"A quality session with the club ({(c.get('label') or 'club session').lower()})" if q else
                            f"Speed work with the club ({(c.get('label') or 'club session').lower()}): short and sharp, not a quality "
                            "session — no quality slot, no easy day needed after")
                w["steps"] = _steps(w, "club", km, z, p, phase, dist, 0)
        elif fd == "taper" and role:
            w = _workout("shakeout", min(easy_km, 5), z, p, phase, dist)
        elif role == "long":
            w = _workout("long", long_km, z, p, phase, dist, mp_km=mp_km)
            if mp_km:
                w["hard"] = True
                w["why"] = (f"Marathon-pace long run ({weeks_left} weeks to go): practise race pace and fuelling — only every "
                            f"{MP_LONG_EVERY} weeks; the other long runs stay easy")
            else:
                w["why"] = "Long run, easy: 60–75 % of max heart rate and 90 s/mile slower than marathon pace — it builds fitness, it doesn't prove it"
        elif role in ("quality", "quality2"):
            due = rot["quality"][0 if role == "quality" else min(1, len(rot["quality"]) - 1)]
            w = _workout("fight" if summary.get("fight_conditioning") else due, quality_km, z, p, phase, dist,
                         quality_runs=st["quality_runs"])
            last = rot["done"].get(due)
            today_hard = [x for x in sessions if x["date"] == d and x["hard"]]
            if today_hard and cluster:
                cls = today_hard[0]
                am_class = (cls.get("time") or "18:00") < "12:00"
                order = ("Class in the morning, run in the evening (leave 6+ hours)." if am_class
                         else "Run in the morning, class in the evening.")
                w["why"] = (f"Same day as {cls.get('title') or 'your hard class'} at {cls.get('time')}: "
                            f"hard days hard, easy days easy. {order}")
                w["description"] += " " + order
            elif cluster:
                w["why"] = "No hard class this week to pair it with, so it goes mid-week away from the long run"
            else:
                w["why"] = "Kept away from hard classes and the long run (Conservative)"
            if not summary.get("fight_conditioning"):
                w["why"] = (f"{intensity.LABELS[due]} is due — every intensity at least every 2 weeks. " + (w.get("why") or "")).strip()
        elif role == "easy":
            w = _workout("easy", min(easy_km, 5) if d in exam_days else easy_km, z, p, phase, dist)
            if d in exam_days:
                w["description"] += " Exam day — keep it short and relaxed, or skip it."
            prev_d = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
            if (any(x["date"] == prev_d and x["hard"] for x in sessions) or layout.get(prev_d) in ("quality", "quality2", "long")
                    or (layout.get(prev_d) == "club" and (club_runs.get(prev_d) or {}).get("quality"))):
                w["why"] = "Easy because yesterday was hard: genuinely easy, so the hard days can be hard"
            else:
                w["why"] = "Easy volume: most of your running should feel like this"
        if w:
            w["from_plan"] = True
            w["priority"] = -1
        sport_today = [t for t in sport_sessions if t["date"] == d]
        out_days.append({"date": d, "workout": w, "rest": fd in ("rest",) or (not w and not role and not sport_today),
                         "sessions": [s for s in sessions if s["date"] == d], "sport": sport_today})
    # Strength: 1–2 a week, same hard-days-hard rule
    fight_weeks_out = min(((_monday(date.fromisoformat(f["event_date"])) - monday).days // 7 for f in fights), default=None)
    try:
        import strength
        weakest = strength.ratings().get("weakest", [])
    except Exception:
        weakest = []
    inj_labels = [i["label"] for i in life.injury_status()["injuries"] if not i.get("resolved")]
    if phase != "race" and injury_level != "stop":
        n_str, str_why = strength_plan.add_to_week(out_days, sessions, phase, cluster, fight_days,
                                                   fight_weeks_out if fight_weeks_out is not None and fight_weeks_out >= 0 else None,
                                                   inj_labels, weakest, fight_dates=[f["event_date"] for f in fights])
        summary["strength_sessions"] = n_str
        summary["why"] += str_why
        import gym_times
        for x in out_days:
            if x.get("strength") and not x["strength"].get("done") and x["date"] >= date.today().isoformat():
                try:
                    x["strength"]["gym_time"] = gym_times.suggest(date.fromisoformat(x["date"]), x, sessions)
                except Exception as e:
                    print(f"[gym_times] {e}")
    for x in out_days:
        if x.get("strength"):
            x["rest"] = False
    # A run you picked instead of the plan's (day card → "Do this instead")
    chosen = run_choices()
    for x in out_days:
        c = chosen.get(x["date"])
        if c and c.get("rest") and x["date"] >= date.today().isoformat():
            x["planned_workout"], x["workout"] = x["workout"], None
            x["run_moved"] = {"to": c.get("moved_to")}
            x["rest"] = not x.get("strength")
        elif c and x["date"] >= date.today().isoformat():
            x["planned_workout"] = x["workout"]
            x["workout"] = {**c, "chosen": True, "from_plan": True, "priority": -1,
                            "why": "You picked this instead of the plan's "
                                   + ((x["workout"] or {}).get("type") or "rest day").lower()}
            x["rest"] = False
    if monday <= date.today() < monday + timedelta(days=7):
        try:
            replan_why = _replan(out_days, monday)
            if replan_why:
                summary["why"].append(replan_why)
                summary["replanned"] = True
        except Exception as e:
            print(f"[plan] re-plan: {e}")
    summary["days"] = out_days
    n_quality = sum(1 for x in out_days if x["workout"] and x["workout"].get("hard"))   # workout["hard"] = a quality session
    planned_total = round(sum(x["workout"]["distance_km"] for x in out_days if x["workout"]), 1)
    if summary.get("fight_week") or any(v == "taper" for v in fight_days.values()):
        vol_why = "Fight taper: short, easy runs so you're fresh and making weight"
    summary["why"].insert(0, f"{planned_total} km planned. {vol_why}")
    if n_quality:
        summary["why"].append(f"{n_quality} quality run{'s' if n_quality != 1 else ''} this week"
                              + (", paired with hard classes where possible" if cluster else "")
                              + (" (a 2nd, marathon pace in the long run, starts in the build phase)"
                                 if st["quality_runs"] >= 2 and n_quality < 2 and dist == 42.2 and phase == "base" else ""))
    summary["quality_runs"] = n_quality
    # Every intensity every ~2 weeks: what's done (your runs) and what this week plans (this week only)
    try:
        if not (monday <= date.today() < monday + timedelta(days=7)):
            raise StopIteration
        mix = intensity.mix()
        planned = {x["workout"].get("intensity") or ("speed" if x["workout"].get("club_label") else None): x["date"]
                   for x in out_days if x["workout"] and x["date"] >= date.today().isoformat()}
        parts = []
        for m in mix:
            if m["ok"]:
                parts.append(f"✓ {m['label']} {m['days_ago']}d ago" if m["days_ago"] else f"✓ {m['label']} today")
            elif m["type"] in planned:
                parts.append(f"→ {m['label']} {date.fromisoformat(planned[m['type']]).strftime('%a')}")
            else:
                parts.append(f"✗ {m['label']} due")
        summary["intensity_mix"] = mix
        summary["why"].append("Last 2 weeks: " + " · ".join(parts))
    except StopIteration:
        pass
    except Exception as e:
        print(f"[intensity] {e}")
    if not long_needed:
        summary["long_km"] = None
    summary["planned_km"] = round(sum(x["workout"]["distance_km"] for x in out_days if x["workout"]), 1)
    return summary


def _replan(days, monday):
    """This week, after what you actually did: a quality run or long run you missed moves to the next
    good day left (not next to another quality run, the long run or a hard class; not a club run or a
    run you picked); km you missed (or ran extra) is shared across the easy runs left, ±2 km each.
    Mutates `days`; returns a why line or None."""
    today = date.today().isoformat()
    runs = [a for a in db.get_activities_in_range(monday.isoformat(), (monday + timedelta(days=7)).isoformat())
            if "run" in (a.get("type") or "").lower()]
    ran = {}
    for a in runs:
        ran[a["date"]] = ran.get(a["date"], 0) + (a.get("distance_km") or 0)
    by_date = {x["date"]: x for x in days}
    future = [x for x in days if x["date"] > today or (x["date"] == today and today not in ran)]
    notes = []

    def free(x, quality):
        w = x.get("workout") or {}
        if w and (w.get("type") not in ("Easy Run",) or w.get("chosen") or w.get("from_plan") and w.get("chosen")):
            return False
        i = days.index(x)
        nb = [days[j] for j in (i - 1, i + 1) if 0 <= j < len(days)
              and not (days[j]["date"] < today and days[j]["date"] not in ran)]     # a missed day isn't a hard day
        if quality and any((n.get("workout") or {}).get("hard") or (n.get("workout") or {}).get("type") == "Long Run"
                           or any(se.get("hard") for se in n.get("sessions") or []) for n in nb):
            return False
        return True

    missed = [x for x in days if x["date"] < today and x.get("workout") and x["date"] not in ran
              and x["workout"].get("type") != "Club Run"]
    # Club runs are fixed in their calendar, so one that didn't happen isn't moved — but you know it
    # didn't: it's marked missed and its km go onto the easy runs left (below)
    for x in days:
        if x["date"] < today and (x.get("workout") or {}).get("type") == "Club Run" and x["date"] not in ran:
            x["workout"] = {**x["workout"], "missed": True}
            notes.append(f"{date.fromisoformat(x['date']).strftime('%a')}'s club run didn't happen")
    quality_done = sum(1 for a in runs if _quality_done(a))
    for x in missed:
        w = x["workout"]
        if w.get("type") == "Long Run" or (w.get("hard") and quality_done < sum(1 for d in days if (d.get("workout") or {}).get("hard"))):
            spot = next((f for f in future if free(f, True)), None) or \
                   (next((f for f in future if free(f, False)), None) if w.get("type") == "Long Run" else None)
            if spot:
                spot["planned_workout"] = spot.get("workout")
                spot["workout"] = {**w, "why": f"Moved from {date.fromisoformat(x['date']).strftime('%A')} (missed)",
                                   "replanned": True}
                spot["rest"] = False
                notes.append(f"{w['type']} moved from {date.fromisoformat(x['date']).strftime('%a')} to "
                             f"{date.fromisoformat(spot['date']).strftime('%a')}")
                if w.get("hard"):
                    quality_done += 1
            else:
                notes.append(f"{w['type']} on {date.fromisoformat(x['date']).strftime('%a')} missed — no good day left "
                             "this week, so it comes round again next week")
    # km: what the past days planned vs what you ran
    planned_past = sum((x.get("workout") or {}).get("distance_km") or 0 for x in days
                       if x["date"] < today or (x["date"] == today and today in ran))
    moved_km = sum((x["workout"].get("distance_km") or 0) for x in future
                   if (x.get("workout") or {}).get("replanned"))
    gap = planned_past - sum(ran.values()) - moved_km
    easy = [x for x in future if (x.get("workout") or {}).get("type") == "Easy Run" and not x["workout"].get("chosen")]
    if easy and abs(gap) >= 2:
        per = max(min(gap / len(easy), 2), -2)
        for x in easy:
            w = x["workout"]
            new = max(round(((w.get("distance_km") or 0) + per) * 2) / 2, 3)
            if new != w.get("distance_km"):
                x["workout"] = {**w, "distance_km": new, "replanned": True,
                                "duration_min": round(new * (w.get("pace_sec_km") or 360) / 60)}
        notes.append(f"easy runs {'+' if per > 0 else ''}{per:.1f} km each for the "
                     f"{abs(gap):.0f} km {'missed' if gap > 0 else 'extra'} so far")
    return ("Re-planned after what you did: " + "; ".join(notes)) if notes else None


def _quality_done(a):
    try:
        import readiness
        return readiness.is_quality_run(a)
    except Exception:
        return False


def run_choices():
    """{date: workout} runs you picked instead of the plan's (from today on)."""
    import json
    try:
        c = json.loads(db.get_setting("run_choice", "{}") or "{}")
    except ValueError:
        return {}
    return {d: w for d, w in c.items() if d >= date.today().isoformat()}


def set_run_choice(day, workout, moved_to=None):
    """Pick `workout` for `day` (ISO date), "rest" for no run that day (its run moved to `moved_to`),
    or None to go back to the plan."""
    import json
    c = run_choices()
    if workout == "rest":
        c[day] = {"rest": True, "moved_to": moved_to}
    elif workout:
        keep = ("type", "icon", "distance_km", "duration_min", "time_based", "target_pace", "pace_sec_km", "target_hr",
                "effort", "intensity", "intensity_level", "hard", "description", "steps", "tips")
        c[day] = {k: workout[k] for k in keep if k in workout}
    else:
        c.pop(day, None)
    db.set_setting("run_choice", json.dumps(c))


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
