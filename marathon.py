"""
Marathon pace tracker: a best estimate of your marathon time from up to four
independent sources, next to your goal, with a 12-week trend.

Sources (each converted to a marathon time, then blended by how much it's worth):

  Races & time trials   races you enter (or runs named parkrun / race / time
                        trial / TT). Most reliable: weight 3, fading over 12 weeks.
  Hard training runs    the two best hard efforts of 5 km+ in the last 8 weeks
                        (averaged, so one GPS glitch can't skew it). Weight 1.
  Garmin                Garmin's own race predictor, from VO2max. Weight 2: it
                        sees all your data and tends to be closest in practice.
  Pace vs heart rate    the pace you'd hold at ~75 % of heart-rate reserve (what
                        most recreational runners can hold for 3.5 h+, allowing
                        for heart-rate drift) over your steady 5 km+ runs. Weight 1.

Durability. Until your long runs reach ~30 km, the sources built from your own
runs are slowed by 0.25 % per km short (up to 4 %): that's where an under-trained
marathon loses its time, in the last 10 km. Garmin's and Strava's predictions are
used as they come. Calibrated against George's Garmin (3:46:27) and Strava
(4:15:06) marathon predictions, Nov 2026.

Converting to the marathon. Up to the half, times scale as T2 = T1 × (D2/D1)^k.
Riegel's k = 1.06 is the textbook value, but it's tuned on elite runners: Garmin's
own 5K and half predictions for you imply k ≈ 1.10 and Strava's ≈ 1.12. So k is
calibrated from Garmin's 5K/half predictions when synced (clamped 1.06–1.15),
otherwise 1.09. Beyond the half, Riegel Vickers & Vertosick (2016) found it runs 10+ min too
fast at the marathon for half of recreational runners; they found marathon ≈
half × 2.19. So times are first scaled to a half with Riegel, then half →
marathon with a ratio that depends on your weekly volume: ~2.25 at 30 km/week,
2.19 around 55 km/week, down to 2.10 at 90+ km/week. Garmin's prediction is
used as it comes.
"""

import json
import math
import sqlite3
from datetime import date, timedelta

import database as db
import readiness as rd

MARATHON_KM = 42.195
HALF_KM = 21.0975
WINDOW_DAYS = 56
MARATHON_HRR = 0.75          # marathon effort as a fraction of heart-rate reserve
RACE_WORDS = ("parkrun", "race", "time trial", " tt ", "half marathon", "marathon")


# ── Race results (entered by you) ─────────────────────────────────────────────

def init_table():
    conn = db.get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS race_results (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            date        TEXT NOT NULL,
            name        TEXT,
            distance_km REAL NOT NULL,
            time_sec    INTEGER NOT NULL,
            UNIQUE (date, distance_km, time_sec)
        )""")
    conn.commit()
    conn.close()


def add_result(day, name, distance_km, time_sec):
    if not (1 <= distance_km <= 50) or time_sec <= 0:
        raise ValueError("Distance must be 1–50 km and the time positive")
    if not 140 <= time_sec / distance_km <= 720:
        raise ValueError("That pace looks wrong — check the time and distance")
    conn = db.get_db()
    try:
        conn.execute("INSERT INTO race_results (date, name, distance_km, time_sec) VALUES (?,?,?,?)",
                     (day, name or None, distance_km, int(time_sec)))
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    finally:
        conn.close()
    _cache.clear()


def delete_result(rid):
    conn = db.get_db()
    conn.execute("DELETE FROM race_results WHERE id = ?", (rid,))
    conn.commit()
    conn.close()
    _cache.clear()


def get_results(days=365):
    conn = db.get_db()
    rows = conn.execute("SELECT * FROM race_results WHERE date >= date('now', ?) ORDER BY date DESC",
                        (f"-{days} days",)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Conversions ───────────────────────────────────────────────────────────────

def half_to_marathon_ratio(weekly_km):
    """Vickers & Vertosick: marathon ≈ half × 2.19 on average; more volume, less fade."""
    return min(2.25, max(2.10, 2.25 - (weekly_km - 30) * 0.0025))


DEFAULT_FADE = 1.09


def personal_fade():
    """Fatigue exponent up to the half, from Garmin's own 5K and half predictions."""
    try:
        g = json.loads(db.get_setting("garmin_race_predictions", "") or "null") or {}
        five, half = float(g.get("5k") or 0), float(g.get("half") or 0)
        if five > 0 and half > five:
            return min(1.15, max(1.06, math.log(half / five) / math.log(HALF_KM / 5)))
    except (ValueError, TypeError):
        pass
    return DEFAULT_FADE


def to_marathon(time_sec, distance_km, weekly_km, k=None):
    k = k or personal_fade()
    if distance_km >= 40:
        return time_sec * (MARATHON_KM / distance_km) ** 1.06
    half = time_sec * (HALF_KM / distance_km) ** k
    return half * half_to_marathon_ratio(weekly_km)


def _fmt(sec):
    if not sec:
        return None
    sec = int(round(sec))
    return f"{sec // 3600}:{(sec % 3600) // 60:02d}:{sec % 60:02d}"


def _short(sec):
    sec = int(round(sec))
    return _fmt(sec) if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def _pace(sec):
    if not sec:
        return None
    p = sec / MARATHON_KM
    return f"{int(p // 60)}:{int(round(p % 60)):02d} /km"


def _day(d):
    return date.fromisoformat(d).strftime("%-d %b")


# ── Sources ───────────────────────────────────────────────────────────────────

def _runs(end, days=WINDOW_DAYS):
    start = (end - timedelta(days=days)).isoformat()
    return [r for r in db.get_recent_runs(days=(date.today() - end).days + days + 1)
            if start < r["date"] <= end.isoformat() and (r.get("distance_km") or 0) >= 1
            and r.get("duration_sec") and 150 <= (r.get("avg_pace_sec_km") or 0) <= 720]


def _weekly_km(end):
    return round(sum(r["distance_km"] for r in _runs(end, 28)) / 4, 1)


def _is_race_name(name):
    n = f" {(name or '').lower()} "
    return any(w in n for w in RACE_WORDS)


def _from_races(end, weekly_km, runs):
    """Best race in the last 12 weeks (entered, or a run named like a race), fading with age."""
    cands = [(r["date"], r["distance_km"], r["time_sec"], r.get("name") or "Race", "entered")
             for r in get_results(days=(date.today() - end).days + 84) if r["date"] <= end.isoformat()]
    cands += [(r["date"], r["distance_km"], r["duration_sec"], r["name"], "from your runs")
              for r in runs if _is_race_name(r.get("name")) and r["distance_km"] >= 3]
    cands = [c for c in cands if (end - date.fromisoformat(c[0])).days <= 84]
    if not cands:
        return None
    best = min(cands, key=lambda c: to_marathon(c[2], c[1], weekly_km))
    age_w = (end - date.fromisoformat(best[0])).days / 7
    return {"key": "races", "label": "Races & time trials", "seconds": to_marathon(best[2], best[1], weekly_km),
            "weight": 3 * max(0.35, 1 - age_w / 12),
            "from": f"{best[3]} · {best[1]:g} km in {_short(best[2])} on {_day(best[0])} ({best[4]})"}


def _from_best_efforts(end, weekly_km):
    """Your fastest 5K / 10K / half *inside* any run in the last 12 weeks (Strava best efforts)."""
    if end != date.today():
        return None
    try:
        import run_detail
        efforts = run_detail.recent_best()
    except Exception:
        return None
    km = {"5K": 5.0, "10K": 10.0, "Half-Marathon": 21.0975}
    cands = [(e, km[e["name"]]) for e in efforts if e["name"] in km]
    if not cands:
        return None
    e, d = min(cands, key=lambda c: to_marathon(c[0]["elapsed_sec"], c[1], weekly_km))
    return {"key": "efforts", "label": "Best efforts (Strava)", "seconds": to_marathon(e["elapsed_sec"], d, weekly_km),
            "weight": 1.5, "from": f"fastest {e['name']} inside a run: {_short(e['elapsed_sec'])} on {_day(e['date'])} ({e['run_name']})"}


def _from_hard_runs(end, weekly_km, runs, hr):
    rest = (hr or {}).get("rest_hr") or 60
    mx = (hr or {}).get("max_hr")
    longish = [r for r in runs if 5 <= r["distance_km"] <= 30 and not _is_race_name(r.get("name"))]
    if not longish:
        return None
    five_k = min(r["duration_sec"] * (5 / r["distance_km"]) ** 1.06 for r in longish)
    preds = []
    for r in longish:
        if mx and r.get("avg_hr"):
            hard = (r["avg_hr"] - rest) / max(mx - rest, 1) >= 0.80     # warm-up/cool-down pull the average down
        else:
            hard = r["avg_pace_sec_km"] <= five_k / 5 * 1.12
        if hard:
            preds.append((to_marathon(r["duration_sec"], r["distance_km"], weekly_km), r))
    if not preds:
        return None
    preds.sort(key=lambda x: x[0])
    top = preds[:2]
    r = top[0][1]
    return {"key": "hard", "label": "Hard training runs", "seconds": sum(p for p, _ in top) / len(top),
            "weight": 1.0 if len(top) > 1 else 0.7,
            "from": f"{r['name']} · {r['distance_km']:g} km in {_short(r['duration_sec'])} on {_day(r['date'])}"
                    + (" and 1 more" if len(top) > 1 else "")}


def _from_garmin(end):
    if end != date.today():
        return None
    try:
        g = json.loads(db.get_setting("garmin_race_predictions", "") or "null")
    except ValueError:
        g = None
    if not g or not g.get("marathon"):
        return None
    age = (date.today() - date.fromisoformat(g["date"][:10])).days
    if age > 21:
        return None
    return {"key": "garmin", "label": "Garmin race predictor", "seconds": g["marathon"], "weight": 2.0,
            "from": f"Garmin, from your VO2max ({'today' if age == 0 else f'{age} days ago'})"}


def set_strava_prediction(seconds):
    """Strava doesn't let other apps read its predictions, so you can type its marathon time in."""
    if seconds is None:
        db.set_setting("strava_marathon_prediction", "")
    else:
        if not 2 * 3600 <= seconds <= 7 * 3600:
            raise ValueError("Marathon prediction should be between 2:00:00 and 7:00:00")
        db.set_setting("strava_marathon_prediction", json.dumps({"date": date.today().isoformat(), "marathon": int(seconds)}))
    _cache.clear()


def _from_strava(end):
    if end != date.today():
        return None
    try:
        g = json.loads(db.get_setting("strava_marathon_prediction", "") or "null")
    except ValueError:
        g = None
    if not g or not g.get("marathon"):
        return None
    age = (date.today() - date.fromisoformat(g["date"][:10])).days
    if age > 28:
        return None
    return {"key": "strava", "label": "Strava prediction", "seconds": g["marathon"], "weight": 1.0,
            "from": f"entered from Strava ({'today' if age == 0 else f'{age} days ago'}; update it every few weeks)"}


def _from_hr(end, runs, hr):
    steady = [r for r in runs if r.get("avg_hr") and r["distance_km"] >= 5
              and (r.get("elevation_m") or 0) / r["distance_km"] < 15]
    if not (hr and hr.get("max_hr")) or len(steady) < 6:
        return None
    pts = [(r["avg_hr"], r["avg_pace_sec_km"]) for r in steady]
    n = len(pts)
    mh, mp = sum(h for h, _ in pts) / n, sum(p for _, p in pts) / n
    sxx = sum((h - mh) ** 2 for h, _ in pts)
    if sxx <= 0 or len({h for h, _ in pts}) < 3:
        return None
    slope = sum((h - mh) * (p - mp) for h, p in pts) / sxx
    if slope >= -0.3:                  # flat or backwards line: the data can't say
        return None
    rest = hr.get("rest_hr") or 60
    target = rest + MARATHON_HRR * (hr["max_hr"] - rest)
    pace = mp + slope * (target - mh)
    pace = min(max(pace, min(p for _, p in pts) * 0.95), max(p for _, p in pts))
    return {"key": "hr", "label": "Pace vs heart rate", "seconds": pace * MARATHON_KM, "weight": 1.0,
            "from": f"pace at ~{round(target)} bpm ({round(MARATHON_HRR * 100)}% of HR reserve) from {n} steady runs"}


def durability_factor(longest_km):
    """Slow-down for long runs still short of ~30 km: 0.25 % per km, max 4 %."""
    return 1 + min(0.04, max(0.0, (30 - longest_km) * 0.0025))


def estimate(end=None):
    end = end or date.today()
    hr = rd.hr_profile()
    runs = _runs(end)
    weekly = _weekly_km(end)
    lt = None
    if end == date.today():
        try:
            import fitness
            lt = fitness.lt_marathon_source()
        except Exception:
            lt = None
    srcs = [s for s in (_from_races(end, weekly, runs), _from_hard_runs(end, weekly, runs, hr),
                        _from_garmin(end), _from_strava(end), _from_hr(end, runs, hr), lt,
                        _from_best_efforts(end, weekly)) if s]
    longest = max((r["distance_km"] for r in _runs(end, 42)), default=0)
    dur = durability_factor(longest)
    for s in srcs:
        if s["key"] not in ("garmin", "strava") and dur > 1:
            s["seconds"] *= dur
            s["from"] += f" · +{round((dur - 1) * 100, 1)}% for long runs so far"
    if not srcs:
        return None, [], weekly
    best = sum(s["seconds"] * s["weight"] for s in srcs) / sum(s["weight"] for s in srcs)
    return best, srcs, weekly


_cache = {}


def predict_distances(metres_by_name):
    """Estimated time now for each distance (name → metres), worked back from today's blended
    marathon estimate: marathon → half with the mileage ratio (minus the long-run durability
    allowance, which only applies to the marathon), half → shorter distances with your
    personal fade exponent, and between half and marathon along the same curve.
    Returns {name: seconds}; sprints under 1 km aren't estimated (the formula doesn't hold)."""
    best, _, weekly = estimate()
    if not best:
        return {}
    longest = max((r["distance_km"] for r in _runs(date.today(), 42)), default=0)
    half = best / durability_factor(longest) / half_to_marathon_ratio(weekly)
    k = personal_fade()
    k_long = math.log(best / half) / math.log(MARATHON_KM / HALF_KM)
    out = {}
    for name, m in metres_by_name.items():
        km = m / 1000
        if km < 1:
            continue
        if km >= MARATHON_KM - 0.1:
            out[name] = best
        elif km <= HALF_KM:
            out[name] = half * (km / HALF_KM) ** k
        else:
            out[name] = half * (km / HALF_KM) ** k_long
    return {n: round(s) for n, s in out.items()}


def cached_best():
    """Today's best estimate, recomputed at most every 10 minutes (the plan asks often)."""
    import time
    now = time.time()
    if _cache.get("at", 0) > now - 600 and _cache.get("day") == date.today():
        return _cache["best"]
    best, _, _ = estimate()
    _cache.update(at=now, day=date.today(), best=best)
    return best


def status():
    import plan
    today = date.today()
    ev = next((e for e in db.get_events(include_past=False)
               if e["event_type"] == "race" and plan.race_distance(e) == 42.2), None)
    goal = plan.goal_seconds(ev) if ev else None
    best, srcs, weekly = estimate(today)

    trend = []
    for w in range(11, -1, -1):
        end = today - timedelta(weeks=w)
        b, s, _ = estimate(end)
        trend.append({"week_end": end.isoformat(), "best": round(b) if b else None,
                      **{x["key"]: round(x["seconds"]) for x in s}})

    longest = max((r["distance_km"] for r in _runs(today, 42)), default=0)
    notes = []
    k = personal_fade()
    if not any(s["key"] == "races" for s in srcs):
        notes.append("No race or time trial in the last 12 weeks. A parkrun or 10k at full effort is the single "
                     "best input: add it below, or call the run \"parkrun\" or \"race\" on Strava.")
    if longest < 30 and ev:
        notes.append(f"Longest run in the last 6 weeks is {longest:g} km, so the estimates (except Garmin's and Strava's) include "
                     f"+{round((durability_factor(longest) - 1) * 100, 1)}% for the last 10 km. That comes off as your long runs build to 30 km.")
    if len(srcs) > 1:
        spread = (max(s["seconds"] for s in srcs) - min(s["seconds"] for s in srcs)) / 60
        if spread > 15:
            notes.append(f"The sources disagree by {round(spread)} min, so treat the estimate loosely until you race.")

    def gap(sec):
        return round((sec - goal) / 60, 1) if sec and goal else None

    total = sum(s["weight"] for s in srcs) or 1
    return {
        "event": ev and {"name": ev["name"], "date": ev["event_date"], "id": ev["id"],
                         "weeks_to_go": (date.fromisoformat(ev["event_date"]) - today).days // 7},
        "goal": goal and {"time": _fmt(goal), "seconds": goal, "pace": _pace(goal)},
        "best": best and {"time": _fmt(best), "seconds": round(best), "pace": _pace(best), "gap_min": gap(best),
                          "low": _fmt(min(s["seconds"] for s in srcs)), "high": _fmt(max(s["seconds"] for s in srcs))},
        "sources": [{**s, "time": _fmt(s["seconds"]), "seconds": round(s["seconds"]), "pace": _pace(s["seconds"]),
                     "gap_min": gap(s["seconds"]), "share": round(s["weight"] / total * 100)} for s in srcs],
        "trend": trend, "weekly_km": weekly, "longest_km": longest,
        "fade_ratio": round(half_to_marathon_ratio(weekly), 2), "fade_k": round(k, 3),
        "fade_from_garmin": k != DEFAULT_FADE, "notes": notes,
        "strava_prediction": (json.loads(db.get_setting("strava_marathon_prediction", "") or "null") or {}).get("marathon"),
        "results": get_results(days=365)[:10],
    }
