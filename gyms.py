"""
Gyms and the equipment each one has, so planned strength sessions only use what's there.

Settings → Gyms: any number of named gyms, each with a tick list from EQUIPMENT (`gyms`
setting, a JSON list; the first is the default). Each planned session uses the default gym
unless you pick another for it (Today → day card; `gym_choice` setting, keyed "date|A").
No gyms set up = everything is available (the plan works as before).
Away (away.py) there is no gym (NO_GYM) unless the period names one, or a gym has the place's name.
"""

import json
from datetime import date, timedelta

import database as db

EQUIPMENT = [
    ("barbell", "Barbell & rack"), ("trap_bar", "Trap bar"), ("dumbbells", "Dumbbells"), ("kettlebell", "Kettlebells"),
    ("bench", "Bench"), ("box", "Plyo box"), ("med_ball", "Med ball & wall"), ("pullup_bar", "Pull-up bar"),
    ("dip_bars", "Dip bars"), ("cable", "Cable machine"), ("band", "Resistance bands"), ("landmine", "Landmine"),
    ("leg_press", "Leg press"), ("leg_curl", "Leg curl machine"), ("calf_machine", "Calf raise machine"),
    ("adductor", "Adductor / abductor machine"), ("back_extension", "Back extension bench"), ("nordic", "Nordic anchor / partner"),
    ("neck_harness", "Neck harness"), ("ab_wheel", "Ab wheel"), ("air_bike", "Air bike"), ("rower", "Rowing machine"), ("sled", "Sled"),
    ("battle_ropes", "Battle ropes"), ("jump_rope", "Jump rope"),
]
ALL = {k for k, _ in EQUIPMENT}
NO_GYM = {"name": "No gym", "equipment": []}


def get_gyms():
    try:
        gs = json.loads(db.get_setting("gyms", "[]") or "[]")
    except ValueError:
        return []
    return [{"name": g["name"], "equipment": [e for e in g.get("equipment", []) if e in ALL]}
            for g in gs if isinstance(g, dict) and (g.get("name") or "").strip()]


def set_gyms(gyms):
    clean, seen = [], set()
    for g in gyms or []:
        name = (g.get("name") or "").strip()[:40]
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        clean.append({"name": name, "equipment": sorted({e for e in g.get("equipment", []) if e in ALL})})
    db.set_setting("gyms", json.dumps(clean))
    return clean


def _choices():
    try:
        return json.loads(db.get_setting("gym_choice", "{}") or "{}")
    except ValueError:
        return {}


def for_session(day, kind):
    """The gym for the session on `day` (ISO date) of kind A/B, or None when no gyms are set up.
    NO_GYM when you're away with none, or picked it."""
    import away
    gs, trip = get_gyms(), away.where(day)
    want = _choices().get(f"{day}|{kind}") or (trip and (trip.get("gym") or trip["place"])) or ""
    found = next((g for g in gs if g["name"].lower() == want.lower()), None)
    if found:
        return found
    if trip or want == NO_GYM["name"]:
        return NO_GYM
    return gs[0] if gs else None


def none_on(day):
    """True on a day you're away with no gym."""
    return for_session(day, "") is NO_GYM


def set_choice(day, kind, name):
    ch = _choices()
    old = (date.today() - timedelta(days=14)).isoformat()
    ch = {k: v for k, v in ch.items() if k >= old}          # forget past sessions
    if name:
        ch[f"{day}|{kind}"] = name
    else:
        ch.pop(f"{day}|{kind}", None)
    db.set_setting("gym_choice", json.dumps(ch))


def has(gym, needs):
    """True if the gym has everything in `needs` (each item may be 'a|b' = either). No gym = everything."""
    if gym is None:
        return True
    eq = set(gym["equipment"])
    return all(any(o in eq for o in item.split("|")) for item in needs)


def missing(gym, needs):
    labels = dict(EQUIPMENT)
    if gym is None:
        return []
    eq = set(gym["equipment"])
    return [" or ".join(labels.get(o, o).lower() for o in item.split("|"))
            for item in needs if not any(o in eq for o in item.split("|"))]
