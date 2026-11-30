"""
Places and cycling times, for leave-by times (briefing, week-ahead check, gym travel).

Settings → Places: named places with an address you type (Home, your gym, club, uni buildings…)
and the words / calendar names that mean that place (e.g. calendar "EUMT" → the club's gym,
"JCMB" in a lecture's location → James Clerk Maxwell Building). Stored in the `places` setting.

  - Addresses are geocoded once with OpenStreetMap Nominatim (only the addresses you type, with a
    generic User-Agent), and the coordinates kept with the place.
  - Cycling time between two places: OSRM's bike profile on routing.openstreetmap.de (free, no key),
    cached per pair in `place_routes`; if that fails, straight-line distance × 1.35 at 16 km/h.
  - + LOCK_MIN to lock / unlock the bike.
  - leave_by(items): for a day's timed items (start, end, place), when to leave for each and
    whether it clashes with the one before.
"""

import json
import math
import re

import requests

import database as db

UA = {"User-Agent": "personal-training-planner/1.0"}
LOCK_MIN = 3
BUFFER_MIN = 5
HOME_GAP_MIN = 90       # a gap this long between items: you go home in between


def get():
    try:
        v = json.loads(db.get_setting("places", "[]") or "[]")
    except ValueError:
        return []
    return [p for p in v if isinstance(p, dict) and p.get("name")]


def _save(ps):
    db.set_setting("places", json.dumps(ps))


def geocode(address):
    r = requests.get("https://nominatim.openstreetmap.org/search", headers=UA, timeout=15,
                     params={"q": address, "format": "json", "limit": 1})
    r.raise_for_status()
    j = r.json()
    if not j:
        raise ValueError(f"Couldn't find \"{address}\" on the map")
    return float(j[0]["lat"]), float(j[0]["lon"])


def set_places(items):
    """Save places [{name, address, words}], geocoding new or changed addresses."""
    old = {p["name"]: p for p in get()}
    out = []
    for it in items:
        name = (it.get("name") or "").strip()[:40]
        addr = (it.get("address") or "").strip()[:160]
        if not name or not addr:
            continue
        words = [w.strip() for w in re.split(r"[,;]", it.get("words") or "") if w.strip()] \
            if isinstance(it.get("words"), str) else [w for w in it.get("words") or [] if w]
        p = {"name": name, "address": addr, "words": words}
        o = old.get(name)
        if o and o.get("address") == addr and o.get("lat") is not None:
            p["lat"], p["lon"] = o["lat"], o["lon"]
        else:
            p["lat"], p["lon"] = geocode(addr)
        out.append(p)
    _save(out)
    return out


def home():
    ps = get()
    return next((p for p in ps if p["name"].lower() == "home"), ps[0] if ps else None)


def by_name(name):
    return next((p for p in get() if p["name"] == name), None)


def match(text="", calendar=""):
    """The place an event is at, from its location / title words or its calendar name."""
    t = f" {text or ''} ".lower()
    for p in get():
        for w in [p["name"]] + p.get("words", []):
            if w and (re.search(r"\b" + re.escape(w.lower()) + r"\b", t) or (calendar and w.lower() == calendar.lower())):
                return p
    return None


def _straight(a, b):
    R = 6371
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def cycle_min(a, b):
    """Minutes by bike from place a to place b (dicts with lat/lon), incl. locking up."""
    if not a or not b or a["name"] == b["name"]:
        return 0
    key = f"{a['lat']:.5f},{a['lon']:.5f}>{b['lat']:.5f},{b['lon']:.5f}"
    try:
        cache = json.loads(db.get_setting("place_routes", "{}") or "{}")
    except ValueError:
        cache = {}
    if key not in cache:
        mins = None
        try:
            r = requests.get(f"https://routing.openstreetmap.de/routed-bike/route/v1/driving/"
                             f"{a['lon']},{a['lat']};{b['lon']},{b['lat']}", params={"overview": "false"},
                             headers=UA, timeout=10)
            if r.ok and r.json().get("routes"):
                mins = r.json()["routes"][0]["duration"] / 60
        except requests.RequestException as e:
            print(f"[places] route: {e}")
        if mins is None:
            mins = _straight(a, b) * 1.35 / 16 * 60
        cache[key] = round(mins, 1)
        db.set_setting("place_routes", json.dumps(cache))
    return round(cache[key] + LOCK_MIN)


def _m(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def _hhmm(m):
    m = int(m) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def leave_by(items):
    """items: [{"start": "HH:MM", "end": "HH:MM", "place": place or None, ...}] sorted by start.
    Adds "leave" (HH:MM), "travel_min" and "clash" (text) where a place is known."""
    h = home()
    prev = None
    for it in items:
        it.pop("leave", None)
        it.pop("clash", None)
        to = it.get("place")
        if not to or not h:
            if to is None and it.get("at_home"):
                prev = {**it, "place": h}
            continue
        frm = h
        if prev and prev.get("place") and _m(it["start"]) - _m(prev["end"]) < HOME_GAP_MIN:
            frm = prev["place"]
        mins = cycle_min(frm, to)
        if mins:
            it["travel_min"] = mins
            it["leave"] = _hhmm(_m(it["start"]) - mins - BUFFER_MIN)
            it["from"] = frm["name"]
            if prev and frm is prev["place"] and _m(prev["end"]) + mins > _m(it["start"]):
                it["clash"] = (f"{prev.get('title', 'the one before')} ends {prev['end']}, {mins} min by bike to "
                               f"{to['name']} — you'd be {_m(prev['end']) + mins - _m(it['start'])} min late")
        prev = it
    return items
