"""
What to wear for each planned run, from the hourly forecast.

Forecast: Open-Meteo (free, no API key), hourly feels-like temperature, rain
chance, wind, UV and daylight for the next 10 days, cached for an hour in
user_settings. Location: set in Settings (a town name, geocoded by Open-Meteo);
London until you set one.

When you'll run: the run's own time if it has one, otherwise your usual start
time for that weekday (median of your last 90 days of runs), otherwise 07:00.
Conditions are averaged over the run's planned duration.

Clothing rule of thumb: dress for about 10 °C warmer than it feels, because
you heat up within a few minutes. Quality sessions run warmer still (+3 °C), and
long runs (90 min+) get a note to carry a layer and fluids.
"""

import json
import time
from datetime import date, datetime, timedelta
from statistics import median

import requests

import database as db

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
CACHE_SECONDS = 3600
DEFAULT_LOCATION = {"name": "London", "lat": 51.5074, "lon": -0.1278}


# ── Location ──────────────────────────────────────────────────────────────────

def location():
    try:
        loc = json.loads(db.get_setting("weather_location", "") or "null")
    except ValueError:
        loc = None
    return loc or DEFAULT_LOCATION


def set_location(name):
    """Geocode a town name and save it. Returns the saved location."""
    r = requests.get(GEOCODE_URL, params={"name": name, "count": 1, "language": "en"}, timeout=10)
    r.raise_for_status()
    hits = (r.json() or {}).get("results") or []
    if not hits:
        raise ValueError(f"Couldn't find \"{name}\"")
    h = hits[0]
    loc = {"name": ", ".join(x for x in (h.get("name"), h.get("admin1"), h.get("country_code")) if x),
           "lat": h["latitude"], "lon": h["longitude"]}
    db.set_setting("weather_location", json.dumps(loc))
    db.set_setting("weather_cache", "")
    return loc


# ── Forecast ──────────────────────────────────────────────────────────────────

def forecast():
    """Hourly forecast keyed by 'YYYY-MM-DDTHH:00' (local time). Cached for an hour.
    Returns {} if the forecast can't be fetched (offline etc.)."""
    try:
        cache = json.loads(db.get_setting("weather_cache", "") or "null")
    except ValueError:
        cache = None
    loc = location()
    if cache and cache.get("at", 0) > time.time() - CACHE_SECONDS and cache.get("loc") == [loc["lat"], loc["lon"]]:
        return cache["hours"]
    try:
        r = requests.get(FORECAST_URL, timeout=10, params={
            "latitude": loc["lat"], "longitude": loc["lon"], "timezone": "auto", "forecast_days": 10,
            "hourly": "temperature_2m,apparent_temperature,precipitation_probability,precipitation,"
                      "wind_speed_10m,weather_code,uv_index,is_day"})
        r.raise_for_status()
        h = r.json()["hourly"]
    except Exception as e:
        print(f"[weather] forecast unavailable: {e}")
        return cache["hours"] if cache else {}
    hours = {}
    for i, t in enumerate(h["time"]):
        hours[t[:13] + ":00"] = {k: h[k][i] for k in ("temperature_2m", "apparent_temperature", "precipitation_probability",
                                                       "precipitation", "wind_speed_10m", "weather_code", "uv_index", "is_day")}
    db.set_setting("weather_cache", json.dumps({"at": time.time(), "loc": [loc["lat"], loc["lon"]], "hours": hours}))
    return hours


def usual_start(day):
    """Typical start time for this weekday from recent runs, else overall, else 07:00."""
    runs = [r for r in db.get_recent_runs(days=90) if r.get("start_time")]
    same = [r["start_time"][:5] for r in runs if date.fromisoformat(r["date"]).weekday() == day.weekday()]
    pool = same if len(same) >= 3 else [r["start_time"][:5] for r in runs]
    if not pool:
        return "07:00"
    mins = median(int(t[:2]) * 60 + int(t[3:5]) for t in pool)
    mins = int(round(mins / 15) * 15)
    return f"{mins // 60:02d}:{mins % 60:02d}"


def conditions(day, start, minutes):
    """Average conditions over the run window, or None if outside the forecast."""
    hours = forecast()
    if not hours:
        return None
    t0 = datetime.combine(day, datetime.strptime(start, "%H:%M").time())
    slots = []
    t = t0.replace(minute=0)
    while t <= t0 + timedelta(minutes=max(minutes, 30)):
        h = hours.get(t.strftime("%Y-%m-%dT%H:00"))
        if h and h.get("apparent_temperature") is not None:
            slots.append(h)
        t += timedelta(hours=1)
    if not slots:
        return None
    avg = lambda k: sum((s.get(k) or 0) for s in slots) / len(slots)
    return {"temp": round(avg("temperature_2m"), 1), "feels": round(avg("apparent_temperature"), 1),
            "rain_chance": round(max((s.get("precipitation_probability") or 0) for s in slots)),
            "rain_mm": round(sum((s.get("precipitation") or 0) for s in slots), 1),
            "wind": round(max((s.get("wind_speed_10m") or 0) for s in slots)),
            "uv": round(max((s.get("uv_index") or 0) for s in slots), 1),
            "dark": any(not s.get("is_day") for s in slots),
            "code": max((s.get("weather_code") or 0) for s in slots)}


# ── What to wear ──────────────────────────────────────────────────────────────
# Outfits are built only from kit you own (Settings → My running kit).

KIT = {  # key: label
    "tshirt": "T-shirts", "vest": "Vest / singlet", "long_sleeve": "Long-sleeve top", "thermal": "Thermal base layer",
    "gilet": "Gilet", "windproof": "Windproof jacket", "rain_jacket": "Rain jacket",
    "shorts": "Shorts", "tights": "Running tights / leggings",
    "gloves": "Running gloves", "hat": "Woolly hat", "buff": "Buff / neck warmer", "cap": "Cap",
    "sunglasses": "Sunglasses", "hivis": "Hi-vis / reflective kit", "headtorch": "Head torch",
}
DEFAULT_KIT = ["tshirt", "rain_jacket", "shorts", "gloves", "hat"]   # starter kit until you tick yours in Settings


def kit():
    try:
        owned = json.loads(db.get_setting("running_kit", "") or "null")
    except ValueError:
        owned = None
    return set(owned if isinstance(owned, list) else DEFAULT_KIT)


def set_kit(keys):
    keys = [k for k in keys if k in KIT]
    db.set_setting("running_kit", json.dumps(keys))
    return keys


RAIN_JACKET_MAX = 10   # °C (feels like, after effort): above this the rain jacket stays at home


def _layers_needed(t):
    """How many layers on top for a feels-like temperature (after effort adjustment)."""
    return 1 if t >= 7 else 2 if t >= 2 else 3 if t >= -3 else 4


def outfit(t, rain, wind, dark, uv, long_run, owned):
    """(top, bottoms, extras, gaps) for an effective feels-like temperature t, using owned kit only.
    gaps: kit that would help and you don't have."""
    extras, gaps = [], []
    need = _layers_needed(t)
    # A rain jacket doesn't breathe: it runs much warmer than a running layer, so it's only for cold
    # rain (below RAIN_JACKET_MAX) or as a wind layer when it's properly cold, and it counts as two layers.
    wet = rain and t < 15
    shell = "windproof" if "windproof" in owned and not wet else "rain_jacket" if "rain_jacket" in owned \
        else "windproof" if "windproof" in owned else "gilet" if "gilet" in owned else None
    want_shell = need >= 3 or wet or (wind and t < 12)
    if shell == "rain_jacket" and want_shell and need < 3 and not (wet and t < RAIN_JACKET_MAX) and not (wind and t < 5):
        alt = "windproof" if "windproof" in owned else "gilet" if "gilet" in owned else None
        if alt:
            shell = alt
        else:
            want_shell = False
            extras.append("Rain jacket left at home: it runs too hot at this temperature" + (", you'll just get a bit wet" if wet else ""))
            if wet:
                gaps.append("a light, breathable running jacket for mild rain")

    # Inner layers, warmest-first choices for the base
    if t >= 18 and "vest" in owned:
        base = "vest"
    elif need >= 3 and "thermal" in owned:
        base = "thermal"
    elif t < 12 and "long_sleeve" in owned:
        base = "long_sleeve"
    else:
        base = "tshirt" if "tshirt" in owned else next(iter(owned & {"long_sleeve", "vest", "thermal"}), "tshirt")
    inner = [base]
    n_inner = need - (0 if not (want_shell and shell) else 2 if shell == "rain_jacket" else 1)
    while len(inner) < max(n_inner, 1):
        nxt = next((k for k in ("long_sleeve", "gilet", "thermal") if k in owned and k not in inner), None)
        if nxt is None and "tshirt" in owned:
            nxt = "tshirt"                                   # more t-shirts layered
        if nxt is None:
            break
        inner.append(nxt)
    n_tee = inner.count("tshirt")
    parts = []
    if n_tee:
        parts.append({1: "T-shirt", 2: "Two t-shirts layered", 3: "Three t-shirts layered"}.get(n_tee, f"{n_tee} t-shirts layered"))
    parts += [KIT[k] for k in inner if k != "tshirt"]
    if want_shell and shell:
        parts.append(KIT[shell] + (" (as a wind layer)" if shell == "rain_jacket" and not wet else ""))
    elif want_shell and not shell:
        gaps.append("a rain or windproof jacket")
    top = " + ".join(parts)

    # Legs
    if t < 5 and "tights" in owned:
        bottoms = "Running tights" + (" (or shorts if you run warm)" if t >= 2 else "")
    else:
        bottoms = "Shorts"
        if t < 0:
            extras.append("Your legs will feel the cold in shorts — warm up indoors first and keep moving")
            if "tights" not in owned:
                gaps.append("running tights")

    if t < 8:
        extras.append("Running gloves" if "gloves" in owned else "Keep your hands in your sleeves")
        if "gloves" not in owned and t < 3:
            gaps.append("running gloves")
    if t < 3:
        if "hat" in owned:
            extras.append("Woolly hat")
        elif "buff" in owned:
            extras.append("Buff over your ears")
    if t < -3 and "buff" in owned:
        extras.append("Buff over your face")
    if rain and t >= 15:
        extras.append("Cap for the rain" if "cap" in owned else "You'll get wet, but it's warm enough without the jacket")
    if dark:
        have = [KIT[k] for k in ("hivis", "headtorch") if k in owned]
        extras.append(" and ".join(have) if have else "Brightest top on the outside, and stick to lit routes")
        if not have:
            gaps.append("hi-vis or a head torch for dark runs")
    if uv >= 5 and not dark:
        extras.append("Sunscreen" + (", cap and sunglasses" if {"cap", "sunglasses"} <= owned else ""))
    if t <= 0:
        extras.append("Watch for ice on paths and bridges")
    if long_run:
        extras.append("Fluids, and tie a spare layer round your waist — you'll cool down if you slow or stop"
                      if t < 12 else "Fluids for the long run")
    return top, bottoms, list(dict.fromkeys(extras)), gaps


def clothing(day, workout, start=None):
    """Clothing suggestion for a planned run, or None if there's no forecast for it."""
    if not workout:
        return None
    start = start or workout.get("start_time") or usual_start(day)
    minutes = workout.get("duration_min") or round((workout.get("distance_km") or 8) * (workout.get("pace_sec_km") or 360) / 60)
    c = conditions(day, start, minutes)
    if not c:
        return None
    hard = bool(workout.get("hard"))
    effective = c["feels"] + (3 if hard else 0)
    rain = c["rain_chance"] >= 50 or c["rain_mm"] >= 1
    windy = c["wind"] >= 25
    top, bottoms, extras, gaps = outfit(effective, rain, windy, c["dark"], c["uv"], minutes >= 90, kit())
    why = [f"Feels like {c['feels']:g}°C at {start}" + (" (quality session, so a layer lighter)" if hard else "")]
    if rain:
        why.append(f"{c['rain_chance']}% chance of rain")
    if windy:
        why.append(f"wind up to {c['wind']} km/h")
    if c["dark"]:
        why.append("dark for some of the run")
    return {"start": start, "minutes": minutes, **c, "top": top, "bottoms": bottoms, "extras": extras, "gaps": gaps,
            "summary": f"{top} · {bottoms}", "why": " · ".join(why), "location": location()["name"]}
