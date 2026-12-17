"""
Your own run workouts, imported once from an intervals.icu workout library
(tools/import_intervals.py) and offered as extra suggestions.

Each workout is stored in the `workout_library` setting as steps in the app's format
(workout_steps.py), but with a `zone` (easy / steady / tempo / interval) instead of a pace,
so the targets always come from your current paces in suggestions._paces.
"""
import json

import database as db

LEVEL = {"easy": 2, "steady": 3, "tempo": 4, "interval": 5}
ZONE_WORD = {"easy": "easy", "steady": "steady", "tempo": "threshold", "interval": "fast"}


def _band(value, cuts):
    """easy / steady / tempo / interval for a value, with cuts (steady_from, tempo_from, interval_from)."""
    names = ["easy", "steady", "tempo", "interval"]
    return names[sum(value >= c for c in cuts)]


def _zone(st):
    """How hard one intervals.icu step is, from its pace / HR / power target, else its text."""
    for key in ("pace", "hr", "power"):
        t = st.get(key)
        if not isinstance(t, dict):
            continue
        v = t.get("value")
        if v is None and t.get("start") is not None:
            v = (t["start"] + (t.get("end") or t["start"])) / 2
        if v is None:
            continue
        u = (t.get("units") or "").lower()
        if "zone" in u:                                   # Z1–Z7
            return _band(v, (3, 4, 5))
        if u == "%pace":                                  # % of threshold pace, higher = faster
            return _band(v, (85, 92, 101))
        if u == "%lthr":
            return _band(v, (85, 92, 100))
        if u in ("%hr", "%max_hr"):
            return _band(v, (75, 82, 90))
        if u == "%ftp":
            return _band(v, (76, 88, 101))
    text = (st.get("text") or "").lower()
    for word, z in (("threshold", "tempo"), ("tempo", "tempo"), ("vo2", "interval"), ("fast", "interval"),
                    ("hard", "interval"), ("steady", "steady"), ("marathon", "steady")):
        if word in text:
            return z
    return "easy"


def _amount(st):
    """'800 m' / '2 km' / '3 min' / '30 s' / '2 min 30 s' from a step's distance (m) or duration (s)."""
    d, s = st.get("distance"), st.get("duration")
    if d:
        return f"{d / 1000:g} km" if d >= 1000 else f"{round(d)} m"
    if s:
        s = round(s)
        if s < 60:
            return f"{s} s"
        return f"{s // 60} min" + (f" {s % 60} s" if s % 60 else "")
    return None


def _flat(st):
    """One plain (non-repeated) intervals.icu step as an app step, or None without a length."""
    amount = _amount(st)
    if not amount:
        return None
    z = _zone(st)
    kind = "warm" if st.get("warmup") else "cool" if st.get("cooldown") else {"easy": "easy", "steady": "steady"}.get(z, "work")
    out = {"kind": kind, "amount": amount, "zone": z}
    if st.get("text"):
        out["label"] = st["text"][:40]
    return out


def convert(workout):
    """An intervals.icu library workout → {name, description, steps} (steps with zones), or None
    if it isn't a run or has no usable steps."""
    if (workout.get("type") or "").lower() not in ("run", "virtualrun", "trailrun"):
        return None
    doc = workout.get("workout_doc") or {}
    steps = []
    for st in doc.get("steps") or []:
        inner = st.get("steps")
        if inner and st.get("reps"):
            parts = [p for p in (_flat(i) for i in inner) if p]
            if not parts:
                continue
            if len(parts) == 2:                           # rep + recovery
                rep, rec = parts
                rep["reps"] = st["reps"]
                rep["recovery"] = f"{rec['amount']} {ZONE_WORD[rec['zone']]}"
                steps.append(rep)
            else:
                # shortcut: a set of 1 or 3+ steps is listed once with "× n" on each step, so
                # duration_min undercounts it; repeat the steps if such workouts matter
                for p in parts:
                    p["label"] = f"{p.get('label') or p['kind'].title()} (set × {st['reps']})"
                    steps.append(p)
        else:
            p = _flat(st)
            if p:
                steps.append(p)
    if not steps:
        return None
    for s in steps:                                       # strides: short fast reps are speed work, not quality
        if s["kind"] == "work" and s.get("reps") and s["amount"].endswith(" s") and int(s["amount"].split()[0]) <= 30:
            s["kind"] = "strides"
    return {"name": (workout.get("name") or "Workout").strip(),
            "description": (workout.get("description") or "").strip(),
            "steps": steps}


def saved():
    try:
        return json.loads(db.get_setting("workout_library") or "[]")
    except ValueError:
        return []


def save(workouts):
    db.set_setting("workout_library", json.dumps(workouts))


def suggestion_steps(w, targets):
    """The workout's steps with targets filled from your paces: targets = {zone: 'm:ss–m:ss /km'}."""
    import workout_steps as ws
    out = []
    for s in w["steps"]:
        target = "quick, relaxed" if s["kind"] == "strides" else targets[s["zone"]]
        out.append(ws.step(s["kind"], s["amount"], target, label=s.get("label"), reps=s.get("reps"),
                           recovery=s.get("recovery")))
    return out


def level(w):
    """Intensity 2–5 from the hardest step (strides don't make it a quality session)."""
    zs = [s["zone"] for s in w["steps"] if s["kind"] != "strides"] or ["easy"]
    return max(LEVEL[z] for z in zs)


if __name__ == "__main__":                               # self-check: python workout_library.py
    sample = {"name": "5 x 1k", "type": "Run", "description": "VO2 session", "workout_doc": {"steps": [
        {"duration": 900, "warmup": True, "pace": {"units": "%pace", "start": 70, "end": 80}},
        {"reps": 5, "steps": [{"distance": 1000, "pace": {"units": "%pace", "value": 105}},
                              {"duration": 120, "hr": {"units": "hr_zone", "value": 1}}]},
        {"reps": 6, "steps": [{"duration": 20, "text": "fast"}, {"duration": 60}]},
        {"duration": 600, "cooldown": True}]}}
    w = convert(sample)
    assert [s["kind"] for s in w["steps"]] == ["warm", "work", "strides", "cool"], w
    assert w["steps"][1] == {"kind": "work", "amount": "1 km", "zone": "interval", "reps": 5,
                             "recovery": "2 min easy"}, w["steps"][1]
    assert level(w) == 5
    assert convert({"type": "Ride", "workout_doc": sample["workout_doc"]}) is None
    print("ok")
