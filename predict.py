"""
Race-time estimates for each PB distance, each worked out on its own evidence
(not from the marathon estimate):

  - Best efforts (Strava) in the last 12 weeks at that distance — the strongest signal —
    and at other distances, scaled with your personal fade (Riegel exponent); the further
    the distance, the less it counts. Older efforts count less.
  - Races / time trials (entered, or runs named like a race / parkrun), scaled the same way.
  - Garmin's race predictor (5K, 10K, half, marathon), interpolated for distances between.
  - Lactate threshold pace (Garmin) ≈ the pace you could hold for about an hour, so it counts
    most for distances that take ~40–90 minutes.
  - The marathon keeps its own full estimate (marathon.estimate()).

estimates(metres_by_name, end=None) → {name: {"seconds": s, "sources": [{"label", "seconds", "weight"}]}}
as of `end` (default today): only evidence from the 12 weeks before it; Garmin's prediction and
threshold pace from their dated histories (kept since this feature was added).
history(name, metres, weeks) → weekly estimates for the Predictions chart.
"""

import json
import math
from datetime import date, timedelta

import database as db

WINDOW_DAYS = 84


def _scale(t, d_from, d_to, k):
    """Riegel: time at d_to from a time at d_from (km). Past the half, a gentler 1.06 plus
    the fade already in the half."""
    half = 21.0975
    if d_to <= half or d_from >= half:
        return t * (d_to / d_from) ** k
    return t * (half / d_from) ** k * (d_to / half) ** 1.08


def _closeness(d_from, d_to):
    """1 for the same distance, falling off as the distances get further apart."""
    return math.exp(-abs(math.log(d_to / d_from)) * 1.3)


def _age_factor(day, end):
    age_w = (end - date.fromisoformat(day)).days / 7
    return max(0.35, 1 - age_w / 12)


def _efforts(end):
    since = (end - timedelta(days=WINDOW_DAYS)).isoformat()
    conn = db.get_db()
    try:
        rows = [dict(r) for r in conn.execute(
            """SELECT b.name, b.distance_m, MIN(b.elapsed_sec) AS sec, b.date FROM best_efforts b
               WHERE b.date >= ? AND b.date <= ? AND b.distance_m >= 1000 GROUP BY b.name""", (since, end.isoformat()))]
    except Exception:
        rows = []
    conn.close()
    return rows


def _races(end):
    import marathon
    out = [(r["date"], r["distance_km"], r["time_sec"], r.get("name") or "Race")
           for r in marathon.get_results(days=(date.today() - end).days + WINDOW_DAYS) if r["date"] <= end.isoformat()]
    out += [(r["date"], r["distance_km"], r["duration_sec"], r["name"]) for r in marathon._runs(end)
            if marathon._is_race_name(r.get("name")) and r["distance_km"] >= 3]
    return [r for r in out if (end - date.fromisoformat(r[0])).days <= WINDOW_DAYS]


def _hms(sec):
    sec = int(round(sec))
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _dated(setting, end, max_age):
    """The latest entry on or before `end` (within max_age days) from a {date: value} history."""
    try:
        hist = json.loads(db.get_setting(setting) or "{}")
    except ValueError:
        return None
    keys = [k for k in hist if k <= end.isoformat() and (end - date.fromisoformat(k)).days <= max_age]
    return hist[max(keys)] if keys else None


def _garmin(end):
    g = None
    if end == date.today():
        try:
            g = json.loads(db.get_setting("garmin_race_predictions", "") or "null") or {}
        except ValueError:
            g = None
        if g and (date.today() - date.fromisoformat(g["date"][:10])).days > 21:
            g = None
    g = g or _dated("garmin_race_predictions_history", end, 21)
    if not g:
        return []
    pts = [(5.0, g.get("5k")), (10.0, g.get("10k")), (21.0975, g.get("half")), (42.195, g.get("marathon"))]
    return [(d, float(t)) for d, t in pts if t]


def _garmin_at(pts, km):
    """Garmin's prediction at km: exact, or log-log between the two nearest predictions."""
    if not pts:
        return None
    for d, t in pts:
        if abs(d - km) < 0.05:
            return t
    lo = [p for p in pts if p[0] < km]
    hi = [p for p in pts if p[0] > km]
    if lo and hi:
        (d1, t1), (d2, t2) = lo[-1], hi[0]
        e = math.log(t2 / t1) / math.log(d2 / d1)
        return t1 * (km / d1) ** e
    return None    # outside Garmin's range: the other sources cover it


def _garmin_curve(pts, km):
    """Garmin's time at any distance: its own prediction, else along its own curve —
    log-log between the two nearest predictions, or the 5K→10K slope below 5K."""
    g = _garmin_at(pts, km)
    if g:
        return g
    if len(pts) >= 2 and km < pts[0][0]:
        (d1, t1), (d2, t2) = pts[0], pts[1]
        return t1 * (km / d1) ** (math.log(t2 / t1) / math.log(d2 / d1))
    return None


def estimates(metres_by_name, end=None):
    """Garmin's race predictor for every distance when Garmin has a prediction for `end`
    (you found the blended estimates well off); the blend below only if there's none."""
    end = end or date.today()
    gpts = _garmin(end)
    if gpts:
        out = {}
        for name, metres in metres_by_name.items():
            km = metres / 1000
            if km < 1:
                continue
            t = _garmin_curve(gpts, km)
            if t:
                exact = any(abs(d - km) < 0.1 for d, _ in gpts)
                srcs = [{"key": "garmin", "label": "Garmin race predictor", "seconds": round(t), "weight": 100,
                         "from": "Garmin, from your VO2max" + ("" if exact else " (along its curve between its own predictions)")}]
                kinds = {"garmin": round(t)}
                if km < 42:          # the other evidence, shown for comparison only
                    ref = _blend({name: metres}, end).get(name)
                    if ref:
                        srcs += [{**s, "weight": 0, "from": s["from"] + " · for reference only"} for s in ref["sources"]]
                        kinds.update({k: v for k, v in ref["kinds"].items() if k != "garmin"})
                out[name] = {"seconds": round(t), "sources": srcs, "kinds": kinds}
        return out
    return _blend(metres_by_name, end)


def _blend(metres_by_name, end):
    import marathon
    k = marathon.personal_fade()
    efforts, races, gpts = _efforts(end), _races(end), []
    lt = None
    if end == date.today():
        try:
            import fitness
            snap = fitness.latest(max_age_days=30)
            lt = snap and (snap.get("lactate") or {}).get("pace")
        except Exception:
            pass
    lt = lt or _dated("garmin_lt_history", end, 30)
    out = {}
    for name, metres in metres_by_name.items():
        km = metres / 1000
        if km < 1:
            continue                     # sprints: the formulas don't hold
        if km >= 42:
            best, srcs, _ = marathon.estimate(end)
            if best:
                tot = sum(s["weight"] for s in srcs) or 1
                out[name] = {"seconds": round(best), "kinds": {},
                             "sources": [{"key": s.get("key", ""), "label": s["label"], "seconds": round(s["seconds"]),
                                          "from": s.get("from", ""), "weight": round(s["weight"] / tot * 100)}
                                         for s in sorted(srcs, key=lambda s: -s["weight"])]}
            continue
        srcs = []
        for e in efforts:
            d = e["distance_m"] / 1000
            w = 2.5 * _closeness(d, km) * _age_factor(e["date"], end)
            if w < 0.15:
                continue
            same = abs(d - km) <= 0.05
            srcs.append({"key": "efforts", "label": f"Your best {e['name']} lately" if same else f"Best {e['name']} ({e['date'][5:]})",
                         "seconds": _scale(e["sec"], d, km, k), "weight": w,
                         "from": f"best {e['name']} inside a run: {_hms(e['sec'])} on {e['date']}"
                                 + ("" if same else f", scaled with your fade {k:.3f}")})
        for day, d, t, rname in races:
            w = 3 * _closeness(d, km) * _age_factor(day, end)
            if w >= 0.15:
                srcs.append({"key": "races", "label": f"{rname} ({d:g} km)", "seconds": _scale(t, d, km, k), "weight": w,
                             "from": f"{_hms(t)} on {day}" + ("" if abs(d - km) < 0.05 else f", scaled with your fade {k:.3f}")})
        g = _garmin_at(gpts, km)
        if g:
            srcs.append({"key": "garmin", "label": "Garmin race predictor", "seconds": g, "weight": 2.0, "from": "Garmin, from your VO2max"})
        if lt:
            hour_km = 3600 / lt                      # distance you'd cover in an hour at LT pace
            t = 3600 * (km / hour_km) ** k
            w = 1.2 * _closeness(hour_km, km)
            if w >= 0.15:
                srcs.append({"key": "lt", "label": "Lactate threshold (Garmin)", "seconds": t, "weight": w,
                             "from": f"threshold pace {int(lt // 60)}:{int(round(lt % 60)):02d} /km ≈ what you could hold for an hour"})
        if not srcs:
            continue
        tot = sum(s["weight"] for s in srcs)
        kinds = {}
        for key in {s["key"] for s in srcs}:
            ks = [s for s in srcs if s["key"] == key]
            kinds[key] = round(sum(s["seconds"] * s["weight"] for s in ks) / sum(s["weight"] for s in ks))
        out[name] = {"kinds": kinds, "seconds": round(sum(s["seconds"] * s["weight"] for s in srcs) / tot),
                     "sources": [{**s, "seconds": round(s["seconds"]), "weight": round(s["weight"] / tot * 100)}
                                 for s in sorted(srcs, key=lambda s: -s["weight"])]}
    return out


def history(name, metres, weeks=26):
    """Estimate at the end of each of the last `weeks` weeks (oldest first)."""
    today = date.today()
    out = []
    for w in range(weeks - 1, -1, -1):
        end = today - timedelta(weeks=w)
        e = estimates({name: metres}, end).get(name)
        out.append({"date": end.isoformat(), "seconds": e["seconds"] if e else None, **((e or {}).get("kinds") or {})})
    return out
