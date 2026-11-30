"""
Readiness score (0–100) and heart-rate zones.

Readiness combines up to five parts, each scored 0–100 against your own baseline:
  - Sleep               last night's sleep vs 8 h and your recent average
  - Body Battery/stress Garmin's Body Battery high and average stress
  - Resting HR & HRV    today vs your 30-day baseline
  - Training load       last 7 days vs your 4-week norm (runs + Muay Thai),
                        plus how hard yesterday was
  - Garmin Training Readiness  Garmin's own score for today, when the watch has one

Training load uses one unit for everything, on Strava's Relative Effort scale:
  - Runs: Strava's Relative Effort when Strava has it; otherwise the same kind
    of score worked out from Garmin's time in each heart-rate zone (or Garmin's
    Training Load), scaled to match your Strava scores; otherwise an estimate.
  - Muay Thai: your session rating / 10 (the same "RE" score the Sessions
    tracker shows), so a session you rated 8/10 for 90 min = 120.

Missing data is skipped and the remaining parts are re-weighted.
"""

from datetime import date, timedelta
from statistics import median, mean

import database as db
import sessions as sess
import training_style

WEIGHTS = {"sleep": 0.25, "energy": 0.20, "heart": 0.25, "load": 0.30, "garmin": 0.25}
HARD_GYM_RATING = 8    # gym only counts as hard (blocks quality runs next day) at 8/10+


def class_factor(kind):
    """How much a class of this kind counts compared with a run (1.0 = the same).
    The sport plugin decides (martial: Settings → "Classes vs runs"). Scales the
    session's effort score and the rating used to decide whether it's a hard day."""
    import sports
    return sports.hook("class_factor", kind, default=1.0)


def is_hard_session(kind, re_score, rating, style=None):
    """Whether a session is hard enough to change the running plan. The bar
    depends on the training style (see training_style.py). re_score should
    already include class_factor; the rating is scaled here."""
    if kind == "gym":
        return (rating or 0) >= HARD_GYM_RATING
    st = style or training_style.current()
    rating = (rating or 0) * class_factor(kind)
    if st["hard_rating"] is not None and rating >= st["hard_rating"]:
        return True
    return (re_score or 0) >= st["hard_re"]


def _clamp(v, lo=0, hi=100):
    return max(lo, min(hi, v))


# ── Heart rate ────────────────────────────────────────────────────────────────

def hr_profile():
    """HR zones for workout targets.

    Priority:
      1. Garmin Connect zones (what your watch uses)
      2. Strava athlete/zones
      3. Karvonen formula from a robust recorded max HR + Garmin resting HR
    Returns None if no HR data available at all."""
    import strava as _strava
    import garmin as _garmin

    # ── 1. Garmin Connect zones ───────────────────────────────────────────────
    g = _garmin.get_cached_hr_zones()
    if g and len(g.get("zones") or []) >= 5:
        rests = [w["resting_hr"] for w in db.get_wellness(14) if w.get("resting_hr")]
        rest_hr = round(median(rests)) if rests else (g.get("rest_hr") or 60)
        return {"max_hr": g["max_hr"], "rest_hr": rest_hr, "zones": g["zones"], "source": "garmin"}

    # ── 2. Strava-configured zones ────────────────────────────────────────────
    strava_zones = _strava.get_cached_hr_zones()
    if strava_zones and len(strava_zones) >= 5:
        z = strava_zones
        max_hr = z[-1]["high"]
        rests = [w["resting_hr"] for w in db.get_wellness(14) if w.get("resting_hr")]
        rest_hr = round(median(rests)) if rests else None
        return {"max_hr": max_hr, "rest_hr": rest_hr, "zones": z, "source": "strava"}

    # ── 2. Karvonen fallback ──────────────────────────────────────────────────
    runs = db.get_recent_runs(days=180)
    maxes = [r["max_hr"] for r in runs if r.get("max_hr")]
    if not maxes:
        return None
    # Ignore one-off sensor spikes: use the 3rd-highest reading when there are enough runs
    maxes.sort(reverse=True)
    max_hr = maxes[2] if len(maxes) >= 10 else maxes[0]
    rests = [w["resting_hr"] for w in db.get_wellness(14) if w.get("resting_hr")]
    rest_hr = round(median(rests)) if rests else 60
    reserve = max_hr - rest_hr

    def bpm(frac):
        return round(rest_hr + reserve * frac)

    zones = [
        {"zone": 1, "name": "Recovery",  "low": bpm(0.50), "high": bpm(0.60)},
        {"zone": 2, "name": "Easy",      "low": bpm(0.60), "high": bpm(0.70)},
        {"zone": 3, "name": "Steady",    "low": bpm(0.70), "high": bpm(0.80)},
        {"zone": 4, "name": "Threshold", "low": bpm(0.80), "high": bpm(0.90)},
        {"zone": 5, "name": "Max",       "low": bpm(0.90), "high": max_hr},
    ]
    return {"max_hr": max_hr, "rest_hr": rest_hr, "zones": zones, "source": "karvonen"}


# Long runs (Runner's World, "Find your long run pace", 2025): 60–75 % of MAX heart rate,
# at least 90 s/mile (~56 s/km) slower than goal marathon pace, RPE 3 at the start rising to 4–5.
LONG_MAXHR = (0.60, 0.75)
LONG_SLOWER_THAN_MP = 56      # s/km


def maxhr_bpm(frac_lo, frac_hi=None):
    """Heart rate at a fraction of max HR: (lo, hi) bpm, or None."""
    h = hr_profile()
    if not h or not h.get("max_hr"):
        return None
    f = lambda x: round(x * h["max_hr"])
    return (f(frac_lo), f(frac_hi if frac_hi is not None else frac_lo))


def maxhr_pct(bpm):
    """Heart rate as % of max HR, or None."""
    h = hr_profile()
    if not h or not bpm or not h.get("max_hr"):
        return None
    return round(100 * bpm / h["max_hr"])


def is_quality_run(r, hr=None, typical=None):
    """A quality session (intensity.is_quality): VO2 max / threshold / tempo work, not speed work."""
    import intensity
    return intensity.is_quality(r, hr, typical)


def run_effort(run, hr=None, typical_pace=None):
    """0–1 effort for a run: heart-rate reserve if known, else pace-based."""
    if hr and run.get("avg_hr"):
        rest = hr.get("rest_hr") or 60
        return _clamp((run["avg_hr"] - rest) / max(hr["max_hr"] - rest, 1), 0.3, 1.0)
    pace = run.get("avg_pace_sec_km") or 0
    if pace and typical_pace:
        # typical (easy) pace ≈ 0.6 effort; faster runs scale up
        return _clamp(0.6 * typical_pace / pace, 0.4, 1.0)
    return 0.6


# ── Relative Effort from Garmin ───────────────────────────────────────────────
# Strava's Relative Effort weights each minute by heart-rate zone. Garmin records
# time in each zone, so we score it the same way, then scale it to match your
# own Strava scores on runs that have both (self-calibrating).
ZONE_WEIGHTS = (0.4, 0.9, 1.8, 3.2, 5.0)        # per minute in zones 1–5


def _zone_score(run):
    secs = [int(x) for x in (run.get("hr_zone_secs") or "").split(",") if x.strip().isdigit()]
    if len(secs) != 5 or not sum(secs):
        return None
    return sum(s / 60 * w for s, w in zip(secs, ZONE_WEIGHTS))


_calibration = {"at": 0, "zone": 1.0, "load": 0.6}


def _calibrate():
    """Median ratio of Strava Relative Effort to our Garmin-based scores."""
    import time as _t
    if _t.time() - _calibration["at"] < 60:
        return _calibration
    both = [r for r in db.get_recent_runs(days=365) if r.get("relative_effort")]
    zr = sorted(r["relative_effort"] / z for r in both if (z := _zone_score(r)))
    lr = sorted(r["relative_effort"] / r["garmin_load"] for r in both if r.get("garmin_load"))
    if len(zr) >= 3:
        _calibration["zone"] = zr[len(zr) // 2]
    if len(lr) >= 3:
        _calibration["load"] = lr[len(lr) // 2]
    _calibration["at"] = _t.time()
    return _calibration


def strava_scale():
    """Strava Relative Effort per point of the app's own scores (zone minutes × ZONE_WEIGHTS,
    class rating × hours × 100), measured from your runs that have both — ~0.36 for George.
    Everything (runs, classes, gym) is reported as Relative Effort on Strava's scale."""
    return _calibrate()["zone"] or 1.0


def run_load(run, hr=None, typical_pace=None):
    """(relative effort, source) for a run, on Strava's Relative Effort scale: Strava's own number,
    else Garmin zone minutes × ZONE_WEIGHTS converted with strava_scale(), else Garmin's load."""
    if run.get("relative_effort") is not None:
        return run["relative_effort"], "strava"
    z = _zone_score(run)
    if z:
        return round(z * strava_scale()), "garmin_zones"
    if run.get("garmin_load"):
        return round(run["garmin_load"] * _calibrate()["load"]), "garmin_load"
    hours = (run.get("duration_sec") or 0) / 3600
    return round(hours * run_effort(run, hr, typical_pace) * 100 * strava_scale()), "estimate"


# ── Training load ─────────────────────────────────────────────────────────────

def daily_loads(days=42):
    """{date: {"run": load, "mt": load, "mt_hard": bool, "hard_kinds": [...]}} for the
    last N days. "mt" is all session load (Muay Thai, kickboxing, gym); "mt_hard" is
    True when any session that day was hard enough to rule out hard running."""
    since = (date.today() - timedelta(days=days)).isoformat()
    hr = hr_profile()
    runs = [r for r in db.get_recent_runs(days=days) if r["date"] >= since]
    paces = [r["avg_pace_sec_km"] for r in runs if r.get("avg_pace_sec_km")]
    typical = median(paces) if paces else None

    loads = {}
    scale = strava_scale()       # classes and gym onto Strava's Relative Effort scale, like runs
    for r in runs:
        hours = (r.get("duration_sec") or 0) / 3600
        d = loads.setdefault(r["date"], {"run": 0, "mt": 0, "mt_hard": False, "hard_kinds": []})
        d["run"] += run_load(r, hr, typical)[0]   # Strava RE → Garmin zones (rescaled) → Garmin load → estimate

    try:
        sessions = sess.get_sessions_with_assumptions(days=days)
    except Exception:
        sessions = []
    for s in sessions:
        attended = s["attended"] if s.get("attended") is not None else s.get("assumed_attended")
        if not attended or s["session_date"] < since or not s.get("re_score"):
            continue
        d = loads.setdefault(s["session_date"], {"run": 0, "mt": 0, "mt_hard": False, "hard_kinds": []})
        d["mt"] += s["re_score"] * scale          # the class's effort score, on Strava's scale
        kind = db.session_kind_for(s.get("calendar_name")) or "muaythai"
        if kind == "gym":
            d["gym"] = True
        rating = s["rating"] if s.get("rating") is not None else s.get("assumed_rating")
        if is_hard_session(kind, s["re_score"], rating):
            d["mt_hard"] = True
            if kind not in d["hard_kinds"]:
                d["hard_kinds"].append(kind)
    # The sport plugin's own training (e.g. triathlon swims and rides) counts like classes
    try:
        import sports
        for d_str, x in (sports.hook("daily_loads", since) or {}).items():
            d = loads.setdefault(d_str, {"run": 0, "mt": 0, "mt_hard": False, "hard_kinds": []})
            d["mt"] += x["load"]
            d["sport"] = x
            for k in x.get("hard") or []:
                d["mt_hard"] = True
                if k not in d["hard_kinds"]:
                    d["hard_kinds"].append(k)
    except Exception as e:
        print(f"[sports] loads: {e}")
    # Lifting days logged in the Strength tab, unless a gym session already covers that day
    try:
        import strength
        until = (date.today() + timedelta(days=1)).isoformat()
        real = strength.workout_minutes(since, until)             # Hevy start → end, where known
        for d_str in strength.strength_sessions(date.fromisoformat(since), date.today() + timedelta(days=1)):
            d = loads.setdefault(d_str, {"run": 0, "mt": 0, "mt_hard": False, "hard_kinds": []})
            if "gym" not in d["hard_kinds"] and not d.get("gym"):
                mins = real.get(d_str) or LIFT_DEFAULT_MIN
                d["mt"] += STRENGTH_RPE / 10 * mins / 60 * 100 * STRENGTH_FACTOR * scale
                d["gym"] = True
    except Exception:
        pass
    return loads


# Lifting: scored like a class (rating × hours × 100) at 6/10 and half weight over the real Hevy
# workout length (else 45 min), then put on Strava's scale like classes (× strava_scale()).
STRENGTH_RPE, STRENGTH_FACTOR, LIFT_DEFAULT_MIN = 6, 0.5, 45
STRENGTH_SESSION_LOAD = round(STRENGTH_RPE / 10 * LIFT_DEFAULT_MIN / 60 * 100 * STRENGTH_FACTOR)   # a 45-min session


def _load_total(loads, start, end):
    """Sum of load for dates in [start, end)."""
    total = 0
    d = start
    while d < end:
        x = loads.get(d.isoformat())
        if x:
            total += x["run"] + x["mt"]
        d += timedelta(days=1)
    return total


# ── Readiness ─────────────────────────────────────────────────────────────────

def _latest(rows, key):
    """Most recent value for key within the last 2 days."""
    cutoff = (date.today() - timedelta(days=1)).isoformat()
    for w in reversed(rows):
        if w["date"] >= cutoff and w.get(key) is not None:
            return w[key]
    return None


def _baseline(rows, key):
    cutoff = (date.today() - timedelta(days=1)).isoformat()
    vals = [w[key] for w in rows if w["date"] < cutoff and w.get(key) is not None]
    return mean(vals) if len(vals) >= 5 else None


def get_readiness():
    wellness = db.get_wellness(35)
    parts = []

    # Sleep
    sleep = _latest(wellness, "sleep_sec")
    if sleep:
        hrs = sleep / 3600
        base = _baseline(wellness, "sleep_sec")
        score = _clamp(hrs / 7.5 * 100)           # 7.5 h+ counts as a full night
        g_score = _latest(wellness, "sleep_score")
        if g_score:
            score = (score + g_score) / 2          # hours vs 8 h, and Garmin's sleep quality score
        if base and hrs < base / 3600 - 1:
            score -= 10
        detail = f"{int(hrs)}h {round((hrs % 1) * 60):02d}m" + (f" · score {g_score}" if g_score else "")
        if base:
            detail += f" · avg {base / 3600:.1f}h"
        # Regular bed/wake times matter as well as hours: 70 % duration, 30 % consistency
        try:
            import life
            cons = life.sleep_consistency()
        except Exception:
            cons = None
        if cons:
            score = score * 0.7 + cons["score"] * 0.3
            detail += f" · bedtime ±{cons['spread_min']} min"
        parts.append({"key": "sleep", "name": "Sleep", "score": round(_clamp(score)), "detail": detail})

    # Body Battery & stress
    bb, stress = _latest(wellness, "body_battery_high"), _latest(wellness, "avg_stress")
    if bb is not None or stress is not None:
        bits, scores = [], []
        if bb is not None:
            scores.append((bb, 0.6)); bits.append(f"Body Battery {bb}")
        if stress is not None:
            scores.append((_clamp(100 - stress * 1.2), 0.4)); bits.append(f"stress {stress}")
        score = sum(v * w for v, w in scores) / sum(w for _, w in scores)
        parts.append({"key": "energy", "name": "Body Battery & stress", "score": round(score), "detail": " · ".join(bits)})

    # Resting HR & HRV vs baseline
    rhr, rhr_base = _latest(wellness, "resting_hr"), _baseline(wellness, "resting_hr")
    # HRV: last night vs your usual nights (Garmin's weekly average lags a bad night by days)
    hrv, hrv_base = _latest(wellness, "hrv_last_night"), _baseline(wellness, "hrv_last_night")
    if not (hrv and hrv_base):
        hrv, hrv_base = _latest(wellness, "hrv_weekly_avg"), _baseline(wellness, "hrv_weekly_avg")
    heart_scores, bits = [], []
    # Normal day-to-day wobble (RHR within ~2 bpm, HRV within ~5 %) scores 90;
    # only a real rise in RHR or drop in HRV pulls it down.
    if rhr and rhr_base:
        diff = rhr - rhr_base
        heart_scores.append(_clamp(90 - max(diff - 2, 0) * 10 + max(-diff - 2, 0) * 2))
        bits.append(f"RHR {rhr} ({'+' if diff >= 0 else ''}{diff:.0f})")
    if hrv and hrv_base:
        ratio = hrv / hrv_base
        heart_scores.append(_clamp(90 - max(0.95 - ratio, 0) * 400 + max(ratio - 1.05, 0) * 50))
        bits.append(f"HRV {hrv:.0f} ({(ratio - 1) * 100:+.0f}%)")
    if heart_scores:
        parts.append({"key": "heart", "name": "Resting HR & HRV", "score": round(mean(heart_scores)),
                      "detail": " · ".join(bits)})

    # Training load: acute (7 d) vs chronic (28 d, per week) + yesterday
    loads = daily_loads(42)
    today = date.today()
    acute = _load_total(loads, today - timedelta(days=7), today + timedelta(days=1))
    chronic_week = _load_total(loads, today - timedelta(days=28), today + timedelta(days=1)) / 4
    empty = {"run": 0, "mt": 0, "mt_hard": False, "hard_kinds": []}
    yesterday = loads.get((today - timedelta(days=1)).isoformat(), empty)
    today_l = loads.get(today.isoformat(), empty)
    if chronic_week > 0 or acute > 0:
        ratio = acute / chronic_week if chronic_week else 1.5
        # Acute:chronic 0.8–1.3 is the normal training range; above ~1.5 is a spike.
        if ratio <= 1.3:
            score = 90
        elif ratio <= 1.5:
            score = 90 - (ratio - 1.3) / 0.2 * 25
        else:
            score = _clamp(65 - (ratio - 1.5) / 0.5 * 40, 20, 65)
        # Yesterday only counts against you if it was big for *you*
        y_total = yesterday["run"] + yesterday["mt"]
        day_loads = sorted(x["run"] + x["mt"] for d, x in loads.items() if x["run"] + x["mt"] > 0)
        big_day = max(day_loads[int(len(day_loads) * 0.75)] if len(day_loads) >= 8 else 120, 80)
        if y_total > big_day:
            score -= min(15, (y_total - big_day) * 0.2)
        parts.append({"key": "load", "name": "Relative effort", "score": round(_clamp(score)),
                      "detail": f"7 days {acute:.0f} vs usual {chronic_week:.0f}/wk"})

    # Garmin's own Training Readiness for today (it weighs sleep, recovery time, HRV and load its way)
    try:
        import fitness
        snap = fitness.latest(max_age_days=0)
        g = snap and snap.get("readiness")
        if g and g.get("score") is not None:
            parts.append({"key": "garmin", "name": "Garmin Training Readiness", "score": round(_clamp(g["score"])),
                          "detail": " · ".join(x for x in (g.get("level"), g.get("feedback") and g["feedback"].replace("_", " ").capitalize(),
                                                           g.get("recovery_h") and f"{g['recovery_h']} h recovery left") if x)})
    except Exception as e:
        print(f"[readiness] garmin readiness: {e}")

    if not parts:
        return {"score": None, "label": "No data yet",
                "advice": "Connect Garmin and sync wellness data to see your readiness.",
                "parts": [], "hard_mt_yesterday": False, "hard_mt_today": False,
                "hard_yesterday": [], "hard_today": []}

    weight = sum(WEIGHTS[p["key"]] for p in parts)
    score = round(sum(p["score"] * WEIGHTS[p["key"]] for p in parts) / weight)
    st = training_style.current()
    # Red flags: an average hides one bad signal, so each caps the score (one → Moderate at most,
    # two or more → Low) and the advice names it.
    flags = []
    sleep_h = (sleep or 0) / 3600
    if sleep and sleep_h < 6:
        flags.append(f"{int(sleep_h)} h {round(sleep_h % 1 * 60):02d} sleep")
    if hrv and hrv_base and hrv <= hrv_base * 0.85:
        flags.append(f"HRV {hrv:.0f}, {round((1 - hrv / hrv_base) * 100)} % under usual")
    if rhr and rhr_base and rhr - rhr_base >= 5:
        flags.append(f"resting HR +{rhr - rhr_base:.0f}")
    if (chronic_week > 0 or acute > 0) and (acute / chronic_week if chronic_week else 1.5) > 1.5:
        flags.append(f"a {acute / chronic_week if chronic_week else 1.5:.1f}× training week")
    try:
        import nightlife
        n = nightlife.last_night()
        if n:
            flags.append(f"night out last night ({n})")
    except Exception:
        pass
    raw = score
    if len(flags) >= 2:
        score = min(score, st["low"] - 1)
    elif flags:
        score = min(score, st["ready"] - 5)
    if score >= st["ready"]:
        label, advice = "Ready", "Good day for a quality session."
    elif score >= st["low"]:
        label, advice = "Moderate", "Fine for steady running; a planned quality session is OK if you feel good."
        if flags:
            advice = f"Take it steadier today — {flags[0]}. Quality only if you feel good once warmed up."
    else:
        label, advice = "Low", "Recover today — easy run or rest."
        if flags:
            advice = f"Recover today — {' and '.join(flags[:2])}. Easy run or rest."
    why = _why(parts, score, label, st)
    if score < raw:
        why = f"Capped from {raw} by {', '.join(flags)}. " + why

    return {
        "score": score,
        "label": label,
        "advice": advice,
        "why": why,
        "ready_at": st["ready"], "low_at": st["low"], "style": st["label"],
        "parts": parts,
        "hard_mt_yesterday": yesterday["mt_hard"],
        "hard_mt_today": today_l["mt_hard"],
        "injuries": _injury_flags(),
        "hard_yesterday": [db.SESSION_KINDS[k]["label"] for k in yesterday["hard_kinds"]],
        "hard_today": [db.SESSION_KINDS[k]["label"] for k in today_l["hard_kinds"]],
        "flags": flags,
        "acute_load": round(acute),
        "chronic_week_load": round(chronic_week),
    }


def _why(parts, score, label, st):
    """One plain line on what's driving the score."""
    weak = sorted((p for p in parts if p["score"] < 70), key=lambda p: p["score"])
    short = {"sleep": "sleep", "energy": "Body Battery", "heart": "heart rate & HRV", "load": "training load"}
    strong = [short.get(p["key"], p["name"]) for p in parts if p["score"] >= 80]
    bar = f"{st['label']}: Ready at {st['ready']}+, Low under {st['low']}"
    if not weak:
        return f"Nothing holding you back — {', '.join(strong) or 'all parts'} look normal. ({bar})"
    held = "; ".join(f"{p['name']} {p['score']} ({p['detail']})" for p in weak[:2])
    return f"Held back by {held}. ({bar})"


def _injury_flags():
    try:
        import life
        return [f"🩹 {i['label'].capitalize()} {i['pain']}/10" for i in life.injury_status()["injuries"]
                if not i.get("resolved")]
    except Exception:
        return []
