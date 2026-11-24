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
    return {"activity": act, **data}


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


def five_k_trend():
    """Your fastest 5K inside each run, oldest first (for the 5K chart)."""
    conn = db.get_db()
    rows = [dict(r) for r in conn.execute(
        """SELECT b.date, b.elapsed_sec AS time_5k_sec, a.name FROM best_efforts b
           JOIN activities a ON a.id = b.activity_id WHERE b.name = '5K' ORDER BY b.date""")]
    conn.close()
    return rows
