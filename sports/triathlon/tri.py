"""
Triathlon plugin: swims and rides, their training load, triathlon race
distances and a predicted finish time. The weekly swim/bike plan is in
tri_plan.py; the hooks the shared code calls are in __init__.py.

Swims and rides go in their own table (tri_activities), so none of the running
stats, PBs or predictions ever see them.
"""

import math
from datetime import date, timedelta
from statistics import median

import database as db

# Strava activity type → our sport
STRAVA_TYPES = {"Swim": "swim", "Ride": "bike", "VirtualRide": "bike", "GravelRide": "bike",
                "MountainBikeRide": "bike", "Velomobile": "bike"}
# Garmin activity list filter → our sport
GARMIN_TYPES = {"swimming": "swim", "cycling": "bike"}

ICONS = {"swim": "🏊", "bike": "🚴", "run": "🏃"}

# Race distances: swim km, bike km, run km, (T1 + T2) minutes
DISTANCES = {
    "sprint":  {"label": "Sprint",       "swim": 0.75, "bike": 20,    "run": 5.0,  "transitions": 4},
    "olympic": {"label": "Olympic",      "swim": 1.5,  "bike": 40,    "run": 10.0, "transitions": 5},
    "70.3":    {"label": "70.3 / Half",  "swim": 1.9,  "bike": 90,    "run": 21.1, "transitions": 8},
    "full":    {"label": "Full / Ironman", "swim": 3.8, "bike": 180.2, "run": 42.2, "transitions": 12},
}

# How much an hour of each counts compared with an hour of running at the same effort
# (cycling is non-weight-bearing, so it costs less recovery per hour)
LOAD_FACTOR = {"swim": 0.9, "bike": 0.7}
DEFAULT_SWIM_SEC_100M = 150          # 2:30 / 100 m until there are swims to go on
DEFAULT_BIKE_KMH = 25
# Run off the bike is slower than a fresh run
RUN_FADE = {"sprint": 1.04, "olympic": 1.06, "70.3": 1.10, "full": 1.18}


# ── Storage ───────────────────────────────────────────────────────────────────

def init_table():
    conn = db.get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tri_activities (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            strava_id       INTEGER UNIQUE,
            garmin_id       INTEGER UNIQUE,
            sport           TEXT NOT NULL,
            name            TEXT,
            date            TEXT NOT NULL,
            start_time      TEXT,
            distance_km     REAL DEFAULT 0,
            duration_sec    INTEGER DEFAULT 0,
            elevation_m     REAL DEFAULT 0,
            avg_hr          INTEGER,
            max_hr          INTEGER,
            avg_watts       REAL,
            relative_effort INTEGER,
            source          TEXT
        )""")
    conn.commit()
    conn.close()


def store_strava(a):
    """Called by strava.sync_activities for each non-run activity. Stores
    swims and rides; returns True if it was new."""
    sport = STRAVA_TYPES.get(a.get("type") or a.get("sport_type"))
    if not sport:
        return False
    row = {
        "strava_id": a["id"], "sport": sport, "name": a.get("name") or sport.title(),
        "date": (a.get("start_date_local") or "")[:10], "start_time": (a.get("start_date_local") or "")[11:16] or None,
        "distance_km": round((a.get("distance") or 0) / 1000, 3), "duration_sec": a.get("moving_time") or 0,
        "elevation_m": round(a.get("total_elevation_gain") or 0, 1),
        "avg_hr": int(a["average_heartrate"]) if a.get("average_heartrate") else None,
        "max_hr": int(a["max_heartrate"]) if a.get("max_heartrate") else None,
        "avg_watts": a.get("average_watts"),
        "relative_effort": int(a["suffer_score"]) if a.get("suffer_score") is not None else None,
        "source": "strava",
    }
    conn = db.get_db()
    exists = conn.execute("SELECT id FROM tri_activities WHERE strava_id = ?", (row["strava_id"],)).fetchone()
    if exists:
        conn.execute("""UPDATE tri_activities SET name=?, distance_km=?, duration_sec=?, elevation_m=?, avg_hr=?,
                        max_hr=?, avg_watts=?, relative_effort=? WHERE id=?""",
                     (row["name"], row["distance_km"], row["duration_sec"], row["elevation_m"], row["avg_hr"],
                      row["max_hr"], row["avg_watts"], row["relative_effort"], exists["id"]))
    else:
        # A Garmin copy of the same session? Then Strava's record replaces it.
        conn.execute("DELETE FROM tri_activities WHERE source='garmin' AND sport=? AND date=? "
                     "AND ABS(distance_km - ?) <= MAX(0.05, ? * 0.05)",
                     (sport, row["date"], row["distance_km"], row["distance_km"]))
        cols = ", ".join(row)
        conn.execute(f"INSERT INTO tri_activities ({cols}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
    conn.commit()
    conn.close()
    return not exists


def sync_garmin(days=365):
    """Garmin swims and rides that Strava doesn't already have. Returns the number added."""
    import garmin
    client = garmin._get_client()
    end = date.today()
    start = end - timedelta(days=days)
    added = 0
    conn = db.get_db()
    for gtype, sport in GARMIN_TYPES.items():
        for a in client.get_activities_by_date(start.isoformat(), end.isoformat(), gtype) or []:
            gid = a.get("activityId")
            day = (a.get("startTimeLocal") or "")[:10]
            km = round((a.get("distance") or 0) / 1000, 3)
            if not gid or not day:
                continue
            if conn.execute("SELECT 1 FROM tri_activities WHERE garmin_id = ?", (gid,)).fetchone():
                continue
            dup = conn.execute("SELECT id FROM tri_activities WHERE sport=? AND date=? AND ABS(distance_km - ?) <= MAX(0.05, ? * 0.05)",
                               (sport, day, km, km)).fetchone()
            if dup:
                conn.execute("UPDATE tri_activities SET garmin_id = ? WHERE id = ?", (gid, dup["id"]))
                continue
            conn.execute("""INSERT INTO tri_activities (garmin_id, sport, name, date, start_time, distance_km, duration_sec,
                            elevation_m, avg_hr, max_hr, avg_watts, source) VALUES (?,?,?,?,?,?,?,?,?,?,?, 'garmin')""",
                         (gid, sport, a.get("activityName") or sport.title(), day,
                          (a.get("startTimeLocal") or "")[11:16] or None, km,
                          int(a.get("movingDuration") or a.get("duration") or 0), round(a.get("elevationGain") or 0, 1),
                          int(a["averageHR"]) if a.get("averageHR") else None,
                          int(a["maxHR"]) if a.get("maxHR") else None, a.get("avgPower")))
            added += 1
    conn.commit()
    conn.close()
    return added


def activities(days=365, sport=None):
    since = (date.today() - timedelta(days=days)).isoformat()
    conn = db.get_db()
    q = "SELECT * FROM tri_activities WHERE date >= ?" + (" AND sport = ?" if sport else "") + " ORDER BY date DESC, start_time DESC"
    rows = conn.execute(q, (since, sport) if sport else (since,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Training load ─────────────────────────────────────────────────────────────

def load(a, hr=None):
    """Effort score on the same scale as runs (Strava Relative Effort)."""
    if a.get("relative_effort") is not None:
        return a["relative_effort"]
    hours = (a.get("duration_sec") or 0) / 3600
    effort = 0.6
    if hr and a.get("avg_hr"):
        rest = hr.get("rest_hr") or 60
        # swimming HR runs ~10 bpm lower than running at the same effort
        avg = a["avg_hr"] + (10 if a["sport"] == "swim" else 0)
        effort = max(0.3, min(1.0, (avg - rest) / max(hr["max_hr"] - rest, 1)))
    return round(hours * effort * 100 * LOAD_FACTOR.get(a["sport"], 1.0))


def daily_loads(since):
    """{date: {"load", "swim", "bike", "hard", "minutes"}} for swims and rides
    since `since` (YYYY-MM-DD). Added to runs + classes by readiness.daily_loads."""
    import readiness as rd
    import training_style
    hard_re = training_style.current()["hard_re"]
    days = (date.today() - date.fromisoformat(since)).days + 1
    hr = rd.hr_profile()
    out = {}
    for a in activities(days=days):
        x = out.setdefault(a["date"], {"load": 0, "swim": 0, "bike": 0, "hard": [], "minutes": 0})
        score = load(a, hr)
        x["load"] += score
        x[a["sport"]] += score
        x["minutes"] += (a.get("duration_sec") or 0) / 60
        if score >= hard_re and a["sport"] not in x["hard"]:
            x["hard"].append(a["sport"])
    return out


# ── Races ─────────────────────────────────────────────────────────────────────

def distance_key(ev):
    """Which triathlon distance an event is, from its name / notes (default Olympic)."""
    text = f"{ev.get('name', '')} {ev.get('notes', '')}".lower()
    if "sprint" in text or "super sprint" in text:
        return "sprint"
    if "70.3" in text or "half" in text or "middle" in text or "113" in text:
        return "70.3"
    if "ironman" in text or "full" in text or "140.6" in text or "long distance" in text:
        return "full"
    return "olympic"


def run_leg_km(ev):
    """The run leg, used by plan.race_distance so the running plan builds towards it."""
    return DISTANCES[distance_key(ev)]["run"]


def swim_pace():
    """Recent typical swim pace in seconds per 100 m (median of the last 90 days), or None."""
    paces = [a["duration_sec"] / (a["distance_km"] * 10) for a in activities(90, "swim")
             if a["distance_km"] >= 0.3 and a["duration_sec"]]
    return round(median(paces)) if paces else None


def bike_speed():
    """Recent typical ride speed in km/h (rides of 15 km+ in the last 90 days), or None."""
    speeds = [a["distance_km"] / (a["duration_sec"] / 3600) for a in activities(90, "bike")
              if a["distance_km"] >= 15 and a["duration_sec"]]
    return round(median(speeds), 1) if speeds else None


def predict(ev):
    """Predicted finish for a triathlon event: each leg plus transitions.
    {"total_sec", "legs": [{sport, km, sec, basis}], "distance": key}."""
    key = distance_key(ev)
    d = DISTANCES[key]
    legs = []
    sp = swim_pace()
    # race pace a touch quicker than training, but open water / longer swims are slower
    swim_100 = (sp * (0.97 + 0.02 * math.log2(max(d["swim"], 0.5) / 0.75))) if sp else DEFAULT_SWIM_SEC_100M
    legs.append({"sport": "swim", "km": d["swim"], "sec": round(swim_100 * d["swim"] * 10),
                 "basis": f"your swims ({_fmt_100(sp)}/100 m)" if sp else f"a default {_fmt_100(swim_100)}/100 m (no swims yet)"})
    bs = bike_speed()
    # longer rides are slower: −4 % per doubling past 40 km; race-day effort +3 %
    kmh = (bs * 1.03 * (1 - 0.04 * max(math.log2(d["bike"] / 40), 0))) if bs else DEFAULT_BIKE_KMH
    legs.append({"sport": "bike", "km": d["bike"], "sec": round(d["bike"] / kmh * 3600),
                 "basis": f"your rides ({bs} km/h)" if bs else f"a default {DEFAULT_BIKE_KMH} km/h (no rides yet)"})
    run_sec = None
    try:
        import plan
        import suggestions as sug
        p, _ = sug.runner_profile()
        if p:
            run_sec = plan.predicted_seconds(p, d["run"])
    except Exception as e:
        print(f"[tri] run prediction: {e}")
    run_sec = (run_sec or d["run"] * 360) * RUN_FADE[key]
    legs.append({"sport": "run", "km": d["run"], "sec": round(run_sec),
                 "basis": f"your running, +{round((RUN_FADE[key] - 1) * 100)}% off the bike"})
    total = sum(l["sec"] for l in legs) + d["transitions"] * 60
    return {"distance": key, "label": d["label"], "legs": legs, "transitions_min": d["transitions"], "total_sec": total}


def _fmt_100(sec):
    if not sec:
        return "–"
    return f"{int(sec // 60)}:{int(sec % 60):02d}"


def upcoming_races(today=None):
    today = (today or date.today()).isoformat()
    return sorted((e for e in db.get_events(include_past=False)
                   if e["event_type"] == "triathlon" and e["event_date"] >= today), key=lambda e: e["event_date"])


# ── Page data (Triathlon page) ────────────────────────────────────────────────

def overview(weeks=8):
    """Weekly swim/bike/run hours, recent swims and rides, current paces and race predictions."""
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    first = monday - timedelta(weeks=weeks - 1)
    span = (today - first).days + 1
    acts = activities(days=span)
    runs = [r for r in db.get_recent_runs(days=span) if r["date"] >= first.isoformat()]
    hr = None
    try:
        import readiness as rd
        hr = rd.hr_profile()
    except Exception:
        pass
    by_week = []
    for k in range(weeks):
        mon = first + timedelta(weeks=k)
        lo, hi = mon.isoformat(), (mon + timedelta(days=6)).isoformat()
        w = {"week_start": lo, "swim_min": 0, "bike_min": 0, "run_min": 0, "swim_km": 0, "bike_km": 0, "run_km": 0}
        for a in acts:
            if lo <= a["date"] <= hi:
                w[f"{a['sport']}_min"] += (a["duration_sec"] or 0) / 60
                w[f"{a['sport']}_km"] += a["distance_km"] or 0
        for r in runs:
            if lo <= r["date"] <= hi:
                w["run_min"] += (r.get("duration_sec") or 0) / 60
                w["run_km"] += r.get("distance_km") or 0
        by_week.append({k2: round(v, 1) if isinstance(v, float) else v for k2, v in w.items()})
    recent = [{**a, "load": load(a, hr), "icon": ICONS[a["sport"]]} for a in acts[:30]]
    races = []
    for ev in upcoming_races():
        pr = predict(ev)
        races.append({"id": ev["id"], "name": ev["name"], "date": ev["event_date"], "goal_time": ev.get("goal_time"),
                      "weeks_to_go": (date.fromisoformat(ev["event_date"][:10]) - today).days // 7, **pr})
    sp, bs = swim_pace(), bike_speed()
    return {"weeks": by_week, "recent": recent, "races": races,
            "swim_pace": _fmt_100(sp) if sp else None, "bike_kmh": bs,
            "distances": {k: v["label"] for k, v in DISTANCES.items()}}
