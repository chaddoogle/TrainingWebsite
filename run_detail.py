"""
Run detail page data and personal bests.

detail(activity_id) — everything for /run/<id>: splits (per km), laps, pace / heart-rate /
elevation streams for the charts, the route (decoded polyline) and the weather during
the run. From Strava when the run is on Strava (GET /activities/{id} + /streams),
otherwise from Garmin (splits + route). Cached in `run_details` so each run is only
fetched once (Strava allows ~100 requests per 15 min, 1,000 a day).

Personal bests: Strava's detailed activity includes "best efforts" — your fastest
400 m, 1 km, mile, 5K, 10K, half, ... *inside* every run. They're kept in
`best_efforts`; backfill() fills in runs that haven't been fetched yet (a few per
sync, or a bigger batch from the "Scan history" button). pbs() returns the board.
"""

import json
import math
import time
from datetime import date, datetime, timedelta

import requests

import database as db

PB_DISTANCES = ["400m", "1/2 mile", "1K", "1 mile", "2 mile", "5K", "10K", "15K", "10 mile",
                "20K", "Half-Marathon", "30K", "Marathon"]
PB_METRES = {"400m": 400, "1/2 mile": 805, "1K": 1000, "1 mile": 1609, "2 mile": 3219, "5K": 5000,
             "10K": 10000, "15K": 15000, "10 mile": 16093, "20K": 20000, "Half-Marathon": 21097,
             "30K": 30000, "Marathon": 42195}
BACKFILL_PER_SYNC = 25
BACKFILL_HISTORY = 150
STREAM_POINTS = 400          # downsampled points kept for the charts
ROUTE_POINTS = 600


WMO = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Fog",
       51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
       61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain",
       71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Showers", 81: "Showers",
       82: "Heavy showers", 85: "Snow showers", 86: "Snow showers", 95: "Thunderstorm", 96: "Thunderstorm", 99: "Thunderstorm"}


class RateLimited(Exception):
    pass


def init_table():
    conn = db.get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS run_details (
            activity_id INTEGER PRIMARY KEY,
            fetched     TEXT,
            source      TEXT,
            data        TEXT
        );
        CREATE TABLE IF NOT EXISTS best_efforts (
            activity_id INTEGER NOT NULL,
            name        TEXT NOT NULL,
            distance_m  REAL,
            elapsed_sec INTEGER NOT NULL,
            date        TEXT,
            PRIMARY KEY (activity_id, name)
        );
    """)
    conn.commit()
    conn.close()


# ── helpers ──────────────────────────────────────────────────────────────────

def decode_polyline(s):
    """Google/Strava encoded polyline → [[lat, lng], ...]."""
    pts, idx, lat, lng = [], 0, 0, 0
    while idx < len(s or ""):
        for which in (0, 1):
            shift = result = 0
            while True:
                b = ord(s[idx]) - 63
                idx += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            d = ~(result >> 1) if result & 1 else result >> 1
            if which == 0:
                lat += d
            else:
                lng += d
        pts.append([lat / 1e5, lng / 1e5])
    return pts


def _thin(seq, n):
    if not seq or len(seq) <= n:
        return seq
    step = len(seq) / n
    return [seq[int(i * step)] for i in range(n)] + [seq[-1]]


def _strava_get(path, params=None):
    import strava
    tok = strava._refresh_token_if_needed()
    if not tok:
        raise RuntimeError("Not connected to Strava")
    r = requests.get(f"{strava.STRAVA_API_BASE}{path}", headers={"Authorization": f"Bearer {tok}"},
                     params=params or {}, timeout=20)
    if r.status_code == 429:
        raise RateLimited("Strava's request limit reached — try again in 15 minutes")
    r.raise_for_status()
    return r.json()


def _store_best_efforts(activity_id, run_date, efforts):
    conn = db.get_db()
    conn.execute("DELETE FROM best_efforts WHERE activity_id = ?", (activity_id,))
    conn.executemany(
        "INSERT OR REPLACE INTO best_efforts (activity_id, name, distance_m, elapsed_sec, date) VALUES (?,?,?,?,?)",
        [(activity_id, e.get("name"), e.get("distance"), e.get("elapsed_time"), run_date)
         for e in efforts or [] if e.get("name") and e.get("elapsed_time")])
    conn.commit()
    conn.close()


def _save(activity_id, source, data):
    conn = db.get_db()
    conn.execute("INSERT OR REPLACE INTO run_details (activity_id, fetched, source, data) VALUES (?,?,?,?)",
                 (activity_id, datetime.now().isoformat(timespec="seconds"), source, json.dumps(data)))
    conn.commit()
    conn.close()


def _cached(activity_id):
    conn = db.get_db()
    row = conn.execute("SELECT * FROM run_details WHERE activity_id = ?", (activity_id,)).fetchone()
    conn.close()
    return json.loads(row["data"]) if row else None


# ── Strava / Garmin fetches ──────────────────────────────────────────────────

def _from_strava(act, with_streams=True):
    d = _strava_get(f"/activities/{act['strava_id']}", {"include_all_efforts": "false"})
    out = {
        "source": "strava",
        "description": d.get("description"),
        "calories": d.get("calories"),
        "device": d.get("device_name"),
        "splits": [{"km": i + 1, "distance": s.get("distance"), "sec": s.get("moving_time"),
                    "pace": round(s["moving_time"] / (s["distance"] / 1000)) if s.get("distance") else None,
                    "hr": s.get("average_heartrate") and round(s["average_heartrate"]),
                    "elev": s.get("elevation_difference")}
                   for i, s in enumerate(d.get("splits_metric") or [])],
        "laps": [{"name": l.get("name"), "distance": l.get("distance"), "sec": l.get("moving_time"),
                  "pace": round(l["moving_time"] / (l["distance"] / 1000)) if l.get("distance") else None,
                  "hr": l.get("average_heartrate") and round(l["average_heartrate"])}
                 for l in d.get("laps") or []],
        "best_efforts": [{"name": e.get("name"), "sec": e.get("elapsed_time"), "pr_rank": e.get("pr_rank")}
                         for e in d.get("best_efforts") or []],
        "route": _thin(decode_polyline((d.get("map") or {}).get("polyline") or (d.get("map") or {}).get("summary_polyline")), ROUTE_POINTS),
        "start_latlng": d.get("start_latlng"),
    }
    _store_best_efforts(act["id"], act["date"], d.get("best_efforts"))
    if with_streams:
        try:
            s = _strava_get(f"/activities/{act['strava_id']}/streams",
                            {"keys": "time,distance,heartrate,velocity_smooth,altitude", "key_by_type": "true"})
            dist = (s.get("distance") or {}).get("data") or []
            hr = (s.get("heartrate") or {}).get("data") or []
            vel = (s.get("velocity_smooth") or {}).get("data") or []
            alt = (s.get("altitude") or {}).get("data") or []
            rows = [[round(dist[i] / 1000, 3),
                     round(1000 / vel[i]) if i < len(vel) and vel[i] and vel[i] > 1.2 else None,
                     hr[i] if i < len(hr) else None,
                     round(alt[i], 1) if i < len(alt) else None] for i in range(len(dist))]
            out["stream"] = _thin(rows, STREAM_POINTS)
        except RateLimited:
            raise
        except Exception as e:
            out["stream_error"] = str(e)[:120]
    return out


def _from_garmin(act):
    import shoes
    c = shoes._garmin()
    out = {"source": "garmin", "splits": [], "laps": [], "best_efforts": [], "route": []}
    try:
        sp = c.get_activity_splits(act["garmin_id"]) or {}
        for i, l in enumerate(sp.get("lapDTOs") or []):
            dist, sec = l.get("distance"), l.get("movingDuration") or l.get("duration")
            out["laps"].append({"name": f"Lap {i + 1}", "distance": dist, "sec": sec and round(sec),
                                "pace": round(sec / (dist / 1000)) if dist and sec else None,
                                "hr": l.get("averageHR") and round(l["averageHR"])})
    except Exception as e:
        out["laps_error"] = str(e)[:120]
    try:
        det = c.get_activity_details(act["garmin_id"], maxchart=STREAM_POINTS, maxpoly=ROUTE_POINTS) or {}
        poly = (det.get("geoPolylineDTO") or {}).get("polyline") or []
        out["route"] = [[p["lat"], p["lon"]] for p in poly if p.get("lat") is not None]
        # each descriptor says which column it is (metricsIndex); the order can vary by device
        ix = {m.get("key"): (m["metricsIndex"] if isinstance(m.get("metricsIndex"), int) else i)
              for i, m in enumerate(det.get("metricDescriptors") or [])}
        rows = []
        for m in det.get("activityDetailMetrics") or []:
            v = m.get("metrics") or []
            g = lambda k: v[ix[k]] if k in ix and ix[k] < len(v) else None
            dist, speed, hr, alt = g("sumDistance"), g("directSpeed"), g("directHeartRate"), g("directElevation")
            if dist is None:
                continue
            rows.append([round(dist / 1000, 3), round(1000 / speed) if speed and speed > 1.2 else None,
                         hr and round(hr), alt and round(alt, 1)])
        if rows:
            out["stream"] = _thin(rows, STREAM_POINTS)
        if out["route"]:
            out["start_latlng"] = out["route"][0]
    except Exception as e:
        out["route_error"] = str(e)[:120]
    return out


def _weather(act, latlng):
    """Hourly weather at the start of the run (Open-Meteo: forecast API for the last ~3
    months, archive API before that)."""
    if not latlng or not act.get("start_time"):
        return None
    lat, lng = latlng[0], latlng[1]
    day = act["date"]
    recent = (date.today() - date.fromisoformat(day)).days <= 85
    url = "https://api.open-meteo.com/v1/forecast" if recent else "https://archive-api.open-meteo.com/v1/archive"
    r = requests.get(url, params={
        "latitude": lat, "longitude": lng, "start_date": day, "end_date": day, "timezone": "auto",
        "hourly": "temperature_2m,apparent_temperature,precipitation,wind_speed_10m,relative_humidity_2m,weather_code",
    }, timeout=15)
    r.raise_for_status()
    h = r.json().get("hourly") or {}
    hour = int(act["start_time"][:2]) + round((act.get("duration_sec") or 0) / 7200)   # middle of the run
    hour = min(max(hour, 0), 23)
    pick = lambda k: (h.get(k) or [None] * 24)[hour]
    return {"temp": pick("temperature_2m"), "feels": pick("apparent_temperature"), "rain_mm": pick("precipitation"),
            "wind_kmh": pick("wind_speed_10m"), "humidity": pick("relative_humidity_2m"),
            "sky": WMO.get(pick("weather_code"))}


# ── public ───────────────────────────────────────────────────────────────────

def detail(activity_id, refresh=False):
    act = db.get_activity(activity_id)
    if not act:
        raise ValueError("Run not found")
    data = None if refresh else _cached(activity_id)
    if data is None or (data.get("source") == "strava-summary"):
        if act.get("strava_id"):
            data = _from_strava(act)
        elif act.get("garmin_id"):
            data = _from_garmin(act)
        else:
            data = {"source": "manual", "splits": [], "laps": [], "best_efforts": [], "route": []}
        try:
            data["weather"] = _weather(act, data.get("start_latlng") or (data.get("route") or [None])[0])
        except Exception as e:
            data["weather_error"] = str(e)[:120]
        _save(activity_id, data["source"], data)
    import shoes
    act = shoes.annotate([dict(act)])[0]
    try:
        segs = segments(data.get("stream"), by_time=is_treadmill(act, data), duration_sec=act.get("duration_sec"))
        auto = "intervals" if segs else None
        if not segs:
            segs = loop_laps(data.get("route"), data.get("stream"), act.get("distance_km"), act.get("duration_sec"))
            auto = "loops" if segs else "km"
    except Exception as e:
        print(f"[run] segments: {e}")
        segs, auto = [], "km"
    return {"activity": act, **data, "segments": segs, "auto_splits": auto}


def backfill(full=False):
    """Fetch Strava detail (best efforts) for runs that don't have it yet, newest first."""
    import strava
    if not strava.is_connected():
        return {"fetched": 0, "left": 0}
    conn = db.get_db()
    rows = [dict(r) for r in conn.execute(
        """SELECT a.* FROM activities a LEFT JOIN run_details d ON d.activity_id = a.id
           WHERE a.type = 'Run' AND a.strava_id IS NOT NULL AND d.activity_id IS NULL
           ORDER BY a.date DESC""")]
    conn.close()
    limit = BACKFILL_HISTORY if full else BACKFILL_PER_SYNC
    fetched = 0
    for act in rows[:limit]:
        try:
            data = _from_strava(act, with_streams=False)   # streams are fetched when you open the run
            data["source"] = "strava-summary"
            _save(act["id"], "strava-summary", data)
            fetched += 1
        except RateLimited:
            break
        except Exception as e:
            print(f"[pbs] run {act['id']}: {e}")
        time.sleep(0.2)
    return {"fetched": fetched, "left": max(0, len(rows) - fetched)}


def pbs():
    """Best time at each distance (all-time and the last 12 months), with the run."""
    conn = db.get_db()
    rows = [dict(r) for r in conn.execute(
        """SELECT b.*, a.name AS run_name, a.id AS run_id FROM best_efforts b
           JOIN activities a ON a.id = b.activity_id ORDER BY b.elapsed_sec""")]
    left = conn.execute("""SELECT COUNT(*) FROM activities a LEFT JOIN run_details d ON d.activity_id = a.id
                           WHERE a.type = 'Run' AND a.strava_id IS NOT NULL AND d.activity_id IS NULL""").fetchone()[0]
    conn.close()
    year_ago = (date.today() - timedelta(days=365)).isoformat()
    try:
        import predict
        est = predict.estimates(PB_METRES)
    except Exception as e:
        print(f"[pbs] estimates: {e}")
        est = None               # couldn't work them out: show every distance rather than none
    board = []
    for name in PB_DISTANCES:
        mine = [r for r in rows if r["name"] == name]
        if not mine or (est is not None and name not in est):    # no prediction at all → leave it out
            continue
        best = mine[0]
        recent = next((r for r in mine if r["date"] >= year_ago), None)
        board.append({"name": name, "metres": PB_METRES.get(name), "best": best, "year_best": recent,
                      "count": len(mine), "estimate": (est.get(name) or {}).get("seconds"),
                      "estimate_sources": (est.get(name) or {}).get("sources", [])})
    est = est or {}
    # Distances you haven't run a best effort at yet still get an estimate
    for name in PB_DISTANCES:
        if name in est and not any(b["name"] == name for b in board):
            board.append({"name": name, "metres": PB_METRES[name], "best": None, "year_best": None,
                          "count": 0, "estimate": est[name]["seconds"], "estimate_sources": est[name]["sources"]})
    board.sort(key=lambda b: PB_DISTANCES.index(b["name"]))
    return {"pbs": board, "runs_to_scan": left}


def recent_best(names=("5K", "10K", "Half-Marathon"), days=84):
    """Fastest effort at these distances in the last `days` days (for the marathon predictor)."""
    since = (date.today() - timedelta(days=days)).isoformat()
    conn = db.get_db()
    out = []
    for n in names:
        r = conn.execute("""SELECT b.*, a.name AS run_name FROM best_efforts b JOIN activities a ON a.id = b.activity_id
                            WHERE b.name = ? AND b.date >= ? ORDER BY b.elapsed_sec LIMIT 1""", (n, since)).fetchone()
        if r:
            out.append(dict(r))
    conn.close()
    return out


def vdot(metres, sec):
    """Daniels' VDOT: one score for a performance at any distance (higher = better)."""
    t = sec / 60
    v = metres / t
    return ((-4.6 + 0.182258 * v + 0.000104 * v * v)
            / (0.8 + 0.1894393 * math.exp(-0.012778 * t) + 0.2989558 * math.exp(-0.1932605 * t)))


def best_run():
    """Your best performance for its distance: the 5 km or longer stretch, run without stopping the clock, with the
    highest VDOT. Whole-run times aren't used: an interval session's leaves out the rests."""
    conn = db.get_db()
    rows = [dict(r) for r in conn.execute(
        """SELECT b.activity_id AS id, b.name AS distance, b.distance_m, b.elapsed_sec, b.date, a.name
           FROM best_efforts b JOIN activities a ON a.id = b.activity_id
           WHERE b.distance_m >= 4990 AND b.elapsed_sec > 0""")]
    conn.close()
    return max(rows, key=lambda r: vdot(r["distance_m"], r["elapsed_sec"]), default=None)


# ── Auto splits: where the pace actually changes ─────────────────────────────
# Binary segmentation on speed over the pace stream ([km, sec/km, hr, alt] rows): split where it
# best separates faster from slower running, if both sides last ≥ SEG_MIN_SEC and differ by
# ≥ SEG_MIN_DIFF; then neighbours closer than SEG_MERGE are joined. Each segment is labelled from
# the run's structure: Warm-up / Rep n / Recovery / Cool-down when there are clear fast and easy
# parts, else Steady / Faster / Slower.
SEG_MIN_SEC = 40
SEG_MIN_DIFF = 0.08
SEG_MERGE = 0.04
SEG_MAX = 40


def _seg_points(stream):
    pts, prev, gap = [], None, 0.0
    for r in stream or []:
        if prev is not None:
            d = (r[0] - prev[0]) * 1000
            if not r[1]:
                gap += max(d, 0)          # walking / standing: no pace — its distance (and time) go to the next point
            elif d > 0:
                pts.append({"km": r[0], "m": d + gap, "sec": d * r[1] / 1000, "speed": 1000 / r[1], "hr": r[2], "alt": r[3],
                            "gap_m": gap})
                gap = 0.0
        prev = r
    # 3-point median on speed: GPS spikes aren't pace changes
    sp = [p["speed"] for p in pts]
    for i in range(1, len(pts) - 1):
        pts[i]["speed"] = sorted(sp[i - 1:i + 2])[1]
    return pts


def _best_split(pts, a, b):
    """Index k in (a, b) to cut pts[a:b] at: the best single split by speed, else the start (or end)
    of the middle chunk that differs most from the rest (e.g. one recovery between reps)."""
    k = _best_single(pts, a, b)
    if k:
        return k
    n = b - a
    if n < 6:
        return None
    step = max(1, n // 150)                     # keep it O(150²) on long runs
    w = [0.0]
    x = [0.0]
    for p in pts[a:b]:
        w.append(w[-1] + p["sec"])
        x.append(x[-1] + p["speed"] * p["sec"])
    tw, tx = w[-1], x[-1]
    best, cut = 0.0, None
    for i in range(1, n, step):
        for j in range(i + 1, n, step):
            iw, ix = w[j] - w[i], x[j] - x[i]
            ow, ox = tw - iw, tx - ix
            if iw < SEG_MIN_SEC or ow < SEG_MIN_SEC:
                continue
            mi, mo = ix / iw, ox / ow
            gain = iw * ow / tw * (mi - mo) ** 2
            if abs(mi - mo) / ((mi + mo) / 2) >= SEG_MIN_DIFF and gain > best:
                best, cut = gain, (a + i if w[i] >= SEG_MIN_SEC else a + j)
    return cut if cut and a < cut < b else None


def _best_single(pts, a, b):
    """Index k in (a, b) that best splits pts[a:b] by speed (time-weighted), or None."""
    w = [p["sec"] for p in pts[a:b]]
    x = [p["speed"] * p["sec"] for p in pts[a:b]]
    tw, tx = sum(w), sum(x)
    best, k_best, lw, lx = 0.0, None, 0.0, 0.0
    for i in range(len(w) - 1):
        lw += w[i]
        lx += x[i]
        rw, rx = tw - lw, tx - lx
        if lw < SEG_MIN_SEC or rw < SEG_MIN_SEC:
            continue
        ml, mr = lx / lw, rx / rw
        gain = lw * rw / tw * (ml - mr) ** 2          # between-group variance
        if abs(ml - mr) / ((ml + mr) / 2) >= SEG_MIN_DIFF and gain > best:
            best, k_best = gain, a + i + 1
    return k_best


def _coarsen(segs, tol=0.10, min_sec=120):
    """Join short segments (< min_sec) into the neighbour closest in pace, then neighbours within tol."""
    segs = [dict(x) for x in segs]

    def join(a, b):
        hr = (a["hr"] * a["sec"] + b["hr"] * b["sec"]) / (a["sec"] + b["sec"]) if a["hr"] and b["hr"] else a["hr"] or b["hr"]
        out = {"start_km": a["start_km"], "distance": a["distance"] + b["distance"], "sec": a["sec"] + b["sec"],
               "hr": round(hr) if hr else None,
               "elev": (a["elev"] or 0) + (b["elev"] or 0) if a["elev"] is not None or b["elev"] is not None else None}
        out["pace"] = round(out["sec"] / (out["distance"] / 1000)) if out["distance"] else None
        return out
    while len(segs) > 1:
        i = min(range(len(segs)), key=lambda k: segs[k]["sec"])
        if segs[i]["sec"] >= min_sec:
            break
        nb = [j for j in (i - 1, i + 1) if 0 <= j < len(segs)]
        j = min(nb, key=lambda k: abs((segs[k]["pace"] or 0) - (segs[i]["pace"] or 0)))
        a, b = sorted((i, j))
        segs[a:b + 1] = [join(segs[a], segs[b])]
    k = 0
    while k < len(segs) - 1:
        p1, p2 = segs[k]["pace"], segs[k + 1]["pace"]
        if p1 and p2 and abs(p1 - p2) / ((p1 + p2) / 2) < tol:
            segs[k:k + 2] = [join(segs[k], segs[k + 1])]
        else:
            k += 1
    return segs


SNAP_SEC = 12      # a part within this of a whole minute is that minute (sessions are set in minutes)
ROUND_DIST = [200, 300, 400, 500, 600, 800, 1000, 1200, 1500, 1600, 2000, 2500, 3000, 4000, 5000, 6000, 8000, 10000]


def is_treadmill(act, data=None):
    """Treadmill run: its name, a Technogym / trainer device, or no GPS route."""
    import re as _re
    text = f"{act.get('name') or ''} {(data or {}).get('device') or ''}"
    return bool(_re.search(r"treadmill|technogym|mywellness|excite|custom exercise|trainer", text, _re.I))


def _snap_minutes(segs, by_time=False):
    """Move each boundary so a part close to a whole number of minutes is exactly that (e.g. 3:58 → 4:00),
    taking / giving the difference at the neighbour's pace. The last part keeps what's left."""
    segs = [dict(x) for x in segs]
    for i in range(len(segs) - 1):
        a, b = segs[i], segs[i + 1]
        # whole distances first (a 989 m rep is a 1 km rep), else whole minutes
        target = next((t for t in ROUND_DIST if abs(a["distance"] - t) <= max(10, t * 0.025)), None)
        m_near = round(a["sec"] / 60)
        if by_time:
            target = None     # treadmill: sessions are set by time
        if target and a.get("kind") not in ("rep", "faster") and m_near >= 1 and abs(m_near * 60 - a["sec"]) <= SNAP_SEC:
            target = None     # reps go to a whole distance; warm-ups, recoveries and cool-downs to a whole minute
        if target and a["pace"]:
            delta = round((target - a["distance"]) * a["pace"] / 1000)     # seconds at this part's pace
            delta_m = target - a["distance"]
            if delta_m and b["sec"] - delta >= 20:
                a["sec"] += delta
                a["distance"] = target
                b["sec"] -= delta
                b["distance"] = round(b["distance"] - delta_m)
                b["start_km"] = round(b["start_km"] + delta_m / 1000, 2)
                b["pace"] = round(b["sec"] / (b["distance"] / 1000)) if b["distance"] > 0 else b["pace"]
                a["pace"] = round(a["sec"] / (a["distance"] / 1000))
            continue
        m = round(a["sec"] / 60)
        delta = m * 60 - a["sec"]
        if m < 1 or not delta or abs(delta) > SNAP_SEC or b["sec"] - delta < 20:
            continue
        donor = b if delta > 0 else a                         # the part whose running moves across
        d_m = abs(delta) * 1000 / (donor["pace"] or 360)
        sign = 1 if delta > 0 else -1
        a["sec"] += delta
        a["distance"] = round(a["distance"] + sign * d_m)
        b["sec"] -= delta
        b["distance"] = round(b["distance"] - sign * d_m)
        b["start_km"] = round(b["start_km"] + sign * d_m / 1000, 2)
        for x in (a, b):
            x["pace"] = round(x["sec"] / (x["distance"] / 1000)) if x["distance"] > 0 else x["pace"]
    return segs


def segments(stream, by_time=False, duration_sec=None):
    """[{n, label, start_km, distance, sec, pace, hr, elev}] where the pace changes, or []."""
    pts = _seg_points(stream)
    if len(pts) < 10:
        return []
    cuts, todo = [0, len(pts)], [(0, len(pts))]
    while todo and len(cuts) < SEG_MAX:
        a, b = todo.pop()
        k = _best_split(pts, a, b)
        if k:
            cuts.append(k)
            todo += [(a, k), (k, b)]
    cuts.sort()
    segs = []
    for a, b in zip(cuts, cuts[1:]):
        ps = pts[a:b]
        sec, m = sum(p["sec"] for p in ps), sum(p["m"] for p in ps)
        hrs = [(p["hr"], p["sec"]) for p in ps if p["hr"]]
        alts = [p["alt"] for p in ps if p["alt"] is not None]
        segs.append({"start_km": round(ps[0]["km"] - ps[0]["m"] / 1000, 2), "distance": m, "sec": sec,
                     "gap_m": sum(p.get("gap_m", 0) for p in ps),
                     "hr": round(sum(h * s for h, s in hrs) / sum(s for _, s in hrs)) if hrs else None,
                     "elev": round(alts[-1] - alts[0]) if len(alts) > 1 else None})
    # The pace stream misses time (walking / standing has no pace, and points are thinned): make the parts add up
    # to the run's time — the missing seconds go where the pace gaps were, else in proportion to each part's time
    if duration_sec and segs:
        missing = duration_sec - sum(x["sec"] for x in segs)
        if abs(missing) >= 2:
            gaps = sum(x["gap_m"] for x in segs)
            for x in segs:
                share = x["gap_m"] / gaps if gaps > 0 and missing > 0 else x["sec"] / sum(y["sec"] for y in segs)
                x["sec"] += missing * share
    # join neighbours that are really the same pace
    merged = []
    for s in segs:
        if merged:
            p = merged[-1]
            v1, v2 = p["distance"] / p["sec"], s["distance"] / s["sec"]
            if abs(v1 - v2) / ((v1 + v2) / 2) < SEG_MERGE:
                hr = (p["hr"] * p["sec"] + s["hr"] * s["sec"]) / (p["sec"] + s["sec"]) if p["hr"] and s["hr"] else p["hr"] or s["hr"]
                merged[-1] = {"start_km": p["start_km"], "distance": p["distance"] + s["distance"], "sec": p["sec"] + s["sec"],
                              "hr": round(hr) if hr else None,
                              "elev": (p["elev"] or 0) + (s["elev"] or 0) if p["elev"] is not None or s["elev"] is not None else None}
                continue
        merged.append(dict(s))
    for s in merged:
        s["pace"] = round(s["sec"] / (s["distance"] / 1000)) if s["distance"] else None
        s["sec"] = round(s["sec"])
        s["distance"] = round(s["distance"])
    # labels: reps = segments within 10 % of the fastest pace (≥ 30 s long), when the easy parts are
    # clearly slower; else Steady / Faster / Slower around the run's average
    timed = [x for x in merged if x["pace"] and x["sec"] >= 30]
    fastest = min((x["pace"] for x in timed), default=None)
    fast = [bool(fastest and x["pace"] and x["pace"] <= fastest * 1.10 and x["sec"] >= 30) for x in merged]
    fast_t = sum(x["sec"] for x, f in zip(merged, fast) if f)
    slow = [x for x, f in zip(merged, fast) if not f and x["pace"]]
    slow_pace = sum(x["sec"] for x in slow) / max(sum(x["distance"] for x in slow) / 1000, 0.01) if slow else None
    total_t = sum(x["sec"] for x in merged) or 1
    long_reps = sum(1 for x, f in zip(merged, fast) if f and x["sec"] >= 60)
    short_reps = sum(1 for x, f in zip(merged, fast) if f and 25 <= x["sec"] <= 90)
    session = (fastest and slow_pace and slow_pace >= fastest * 1.12 and fast_t >= 120
               and (total_t - fast_t) / total_t <= 0.65                                         # a session, not an easy run
               and (long_reps >= 2 or any(f and x["sec"] >= 480 for x, f in zip(merged, fast))))
    sprints = not session and fastest and slow_pace and short_reps >= 3 and slow_pace >= fastest * 1.3
    if sprints:                      # sprints / hill reps: only the short fast bits are reps
        fast = [f and x["sec"] <= 90 for x, f in zip(merged, fast)]
    structured = session or sprints
    if structured:     # a slight fade inside a rep isn't a recovery: only clearly slower parts are
        for i, x in enumerate(merged):
            if not fast[i] and x["pace"] and x["pace"] < fastest * 1.15 and 0 < i < len(merged) - 1 \
                    and fast[i - 1] and fast[i + 1]:
                fast[i] = True
    else:              # not intervals: the page shows loops of the route, or per-km splits, instead
        return []
    if structured:
        first_fast = fast.index(True)
        last_fast = len(fast) - 1 - fast[::-1].index(True)
        for i, x in enumerate(merged):
            x["kind"] = "rep" if fast[i] else "easy" if i < first_fast or i > last_fast else "recovery"
    else:
        avg = sum(x["sec"] for x in merged) / max(sum(x["distance"] for x in merged) / 1000, 0.01)
        for x in merged:
            d = (x["pace"] or avg) / avg
            x["kind"] = "steady" if 0.95 <= d <= 1.05 else "faster" if d < 1 else "slower"
    # neighbours of the same kind are one part (a rep that eased off at the end, a recovery with a stop)
    joined = []
    for x in merged:
        if joined and joined[-1]["kind"] == x["kind"]:
            j = joined[-1]
            hr = (j["hr"] * j["sec"] + x["hr"] * x["sec"]) / (j["sec"] + x["sec"]) if j["hr"] and x["hr"] else j["hr"] or x["hr"]
            j.update(distance=j["distance"] + x["distance"], sec=j["sec"] + x["sec"], hr=round(hr) if hr else None,
                     elev=(j["elev"] or 0) + (x["elev"] or 0) if j["elev"] is not None or x["elev"] is not None else None)
            j["pace"] = round(j["sec"] / (j["distance"] / 1000)) if j["distance"] else None
        else:
            joined.append(dict(x))
    merged = joined
    merged = _snap_minutes(merged, by_time)
    n_reps = sum(1 for x in merged if x["kind"] == "rep")
    rep_secs = sorted(x["sec"] for x in merged if x["kind"] == "rep")
    typ = None
    if rep_secs:
        mid = rep_secs[len(rep_secs) // 2]
        recs = sorted(x["sec"] for x in merged if x["kind"] == "recovery")
        rec = recs[len(recs) // 2] if recs else 0
        short_rec = mid >= 4 * 60 and rec and rec < mid * 0.4            # cruise intervals: threshold
        typ = ("Sprint" if mid < 90 else "VO2 max" if mid <= 6 * 60 and not short_rec
               else "Threshold" if mid <= 15 * 60 and len(rep_secs) > 1 else "Tempo")
    rep = 0
    for i, x in enumerate(merged):
        if x["kind"] == "rep":
            rep += 1
            x["label"] = (typ if typ in ("Tempo", "Threshold") else "Main set") if n_reps == 1 else f"{typ} {rep}/{n_reps}"
        elif x["kind"] == "easy":
            x["label"] = "Easy · warm-up" if i == 0 or all(y["kind"] != "rep" for y in merged[:i]) else "Easy · cool-down"
        else:
            x["label"] = {"recovery": "Recovery", "steady": "Steady", "faster": "Faster", "slower": "Slower"}[x["kind"]]
    for i, s in enumerate(merged):
        s["n"] = i + 1
    return merged


# ── Not intervals: loops of a route, else per-km ─────────────────────────────
LOOP_NEAR_M = 40          # passing within this of the loop's point counts as a lap
LOOP_AWAY_M = 250         # …after getting at least this far from it
LOOP_MIN = 2              # this many similar loops make it a loop run


def _hav(a, b):
    import math
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def _time_at(stream):
    """f(km) → seconds from the start, from the pace stream."""
    pts, t = [(0.0, 0.0)], 0.0
    for prev, r in zip(stream, stream[1:]):
        d = r[0] - prev[0]
        if d > 0:
            t += d * (r[1] or prev[1] or 0)
        pts.append((r[0], t))

    def f(km):
        for (k1, t1), (k2, t2) in zip(pts, pts[1:]):
            if k2 >= km:
                return t1 + (t2 - t1) * ((km - k1) / (k2 - k1) if k2 > k1 else 0)
        return pts[-1][1]
    return f


def loop_laps(route, stream, total_km, duration_sec=None):
    """Laps of a loop you ran round several times ([{label, start_km, distance, sec, pace, hr}]), or []."""
    if not route or len(route) < 30 or not total_km:
        return []
    cum = [0.0]
    for a, b in zip(route, route[1:]):
        cum.append(cum[-1] + _hav(a, b))
    if cum[-1] <= 0:
        return []
    scale = total_km * 1000 / cum[-1]
    cum = [c * scale for c in cum]
    best = None
    for ai in range(0, len(route), max(1, len(route) // 60)):          # try ~60 anchor points
        anchor, passes, away = route[ai], [], True
        for i, p in enumerate(route):
            d = _hav(anchor, p)
            if d > LOOP_AWAY_M:
                away = True
            elif d < LOOP_NEAR_M and away:
                passes.append(i)
                away = False
        if len(passes) < LOOP_MIN + 1:
            continue
        lens = [cum[b] - cum[a] for a, b in zip(passes, passes[1:])]
        # the longest run of similar laps in a row (the way in to a loop can pass the same spot first)
        run_best = None
        for i in range(len(lens)):
            for j in range(len(lens), i, -1):
                w = lens[i:j]
                mean = sum(w) / len(w)
                if len(w) >= LOOP_MIN and mean >= 300 and max(abs(x - mean) for x in w) <= mean * 0.15:
                    if not run_best or len(w) > run_best[1] - run_best[0]:
                        run_best = (i, j)
                    break
        if not run_best:
            continue
        i, j = run_best
        ps = passes[i:j + 1]
        if not best or len(ps) > len(best[0]):
            best = (ps, [cum[k] for k in ps], None)
    if not best:
        return []
    marks = best[1]
    if stream:
        t = _time_at(stream)
    else:                                   # no pace stream cached: even pace (times are estimates)
        avg = (duration_sec or 0) / total_km if duration_sec else 0
        t = lambda km: km * avg
    hr_at = lambda a, b: [r[2] for r in stream or [] if a <= r[0] * 1000 <= b and r[2]]
    edges = [0.0] + marks + [total_km * 1000]
    out = []
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        if b - a < 50:
            continue
        sec = t(b / 1000) - t(a / 1000)
        hrs = hr_at(a, b)
        label = ("To the loop" if i == 0 else "Finish" if i == len(edges) - 2 else f"Loop {i}")
        out.append({"label": label, "kind": "rep" if label.startswith("Loop") else "easy", "start_km": round(a / 1000, 2),
                    "distance": round(b - a), "sec": round(sec), "pace": round(sec / ((b - a) / 1000)) if b > a else None,
                    "hr": round(sum(hrs) / len(hrs)) if hrs else None})
    loops = [x["distance"] for x in out if x["label"].startswith("Loop")]
    if loops:                     # a start / finish about one loop long is a loop too (you started or ended away)
        mean = sum(loops) / len(loops)
        for x in (out[0], out[-1]):
            if not x["label"].startswith("Loop") and abs(x["distance"] - mean) <= mean * 0.15:
                x["label"], x["kind"] = "Loop", "rep"
        n = 0
        for x in out:
            if x["label"].startswith("Loop"):
                n += 1
                x["label"] = f"Loop {n}"
    return out if sum(1 for x in out if x["label"].startswith("Loop")) >= LOOP_MIN else []
