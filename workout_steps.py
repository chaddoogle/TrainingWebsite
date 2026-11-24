"""
Structured run workouts: every planned or suggested run carries `steps`, a list like

    [{"kind": "warm", "label": "Warm-up", "amount": "2 km", "target": "5:28–5:58 /km"},
     {"kind": "work", "label": "Reps", "reps": 6, "amount": "800 m", "target": "4:04–4:11 /km",
      "recovery": "400 m jog"},
     {"kind": "cool", "label": "Cool-down", "amount": "1.5 km", "target": "easy"}]

so a session reads as distance- or time-based blocks instead of a paragraph. Kinds: warm,
easy, work, steady, strides, cool. `amount` is "2 km" / "15 min" / "30 s"; `reps` and
`recovery` only on repeated blocks.
"""


def km(x):
    x = round(float(x), 1)
    return f"{x:g} km"


def mins(x):
    return f"{int(round(x))} min"


def step(kind, amount, target="", label=None, reps=None, recovery=None):
    s = {"kind": kind, "label": label or {"warm": "Warm-up", "cool": "Cool-down", "easy": "Easy", "work": "Hard",
                                         "steady": "Steady", "strides": "Strides"}.get(kind, kind.title()),
         "amount": amount, "target": target}
    if reps:
        s["reps"] = reps
    if recovery:
        s["recovery"] = recovery
    return s


def split_wu_cd(total_km, block_km, wu_max=2.0):
    """Warm-up and cool-down distances around a block, totalling total_km."""
    rest = max(total_km - block_km, 1.0)
    wu = min(round(rest * 0.6 * 2) / 2, wu_max) or 0.5
    return wu, round(max(rest - wu, 0.5), 1)


def text(steps):
    """One line, e.g. '2 km easy · 6 × 800 m @ 4:04–4:11 /km (400 m jog) · 1.5 km easy'."""
    out = []
    for s in steps or []:
        rep = f"{s['reps']} × " if s.get("reps") else ""
        t = f" @ {s['target']}" if s.get("target") else ""
        r = f" ({s['recovery']})" if s.get("recovery") else ""
        out.append(f"{rep}{s['amount']} {s['label'].lower() if not rep else ''}".strip() + t + r)
    return " · ".join(out)


def _secs(amount, pace):
    """Seconds for an amount like '15 min', '30 s', '2 min 30 s', '3 km', '800 m' (distances at `pace` s/km)."""
    import re
    a = (amount or "").lower()
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*min(?:\s*(\d+)\s*s)?\s*", a)
    if m:
        return float(m[1]) * 60 + float(m[2] or 0)
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*s\s*", a)
    if m:
        return float(m[1])
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*km\s*", a)
    if m:
        return float(m[1]) * pace
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*m\s*", a)
    if m:
        return float(m[1]) / 1000 * pace
    return None


def _pace_of(target, default):
    """Middle of a pace like '5:28–5:58 /km' or '4:00 /km', else default."""
    import re
    ps = [int(m[0]) * 60 + int(m[1]) for m in re.findall(r"(\d+):(\d{2})", target or "")]
    return sum(ps[:2]) / len(ps[:2]) if ps else default


def duration_min(steps, easy_pace):
    """Minutes the whole session takes, summed from its steps (reps × (rep + recovery)), or None
    if a step has no length (e.g. "the club session")."""
    import re
    total = 0.0
    for s in steps or []:
        pace = _pace_of(s.get("target"), easy_pace)
        one = _secs(s.get("amount"), pace)
        if one is None:
            return None
        reps = s.get("reps")
        n = (sum(int(x) for x in str(reps).split("–")) / len(str(reps).split("–"))) if reps else 1
        rec = 0.0
        if s.get("recovery"):
            r = re.match(r"\s*([\d.]+\s*(?:min(?:\s*\d+\s*s)?|s|km|m))\b", s["recovery"])
            rec = _secs(r[1], easy_pace) if r else None
            if rec is None:     # "jog back down" / "walk back": about the rep's own time
                rec = one * (1.5 if "walk" in s["recovery"] else 1.2)
        total += n * one + max(n - 1, 0) * rec
    return round(total / 60)


def distance_km(steps, easy_pace):
    """Kilometres the session covers, from its steps (timed blocks at their pace, recoveries at
    easy pace), or None if a step has no length."""
    import re
    total = 0.0
    for s in steps or []:
        pace = _pace_of(s.get("target"), easy_pace)
        one = _secs(s.get("amount"), pace)
        if one is None:
            return None
        reps = s.get("reps")
        n = (sum(int(x) for x in str(reps).split("–")) / len(str(reps).split("–"))) if reps else 1
        km = one / pace
        rec_km = 0.0
        if s.get("recovery"):
            r = re.match(r"\s*([\d.]+\s*(?:min(?:\s*\d+\s*s)?|s|km|m))\b", s["recovery"])
            sec = _secs(r[1], easy_pace) if r else one * 1.2
            rec_km = (sec or 0) / (easy_pace * (1.25 if "jog" in s["recovery"] else 1.0))
        total += n * km + max(n - 1, 0) * rec_km
    return round(total * 2) / 2
