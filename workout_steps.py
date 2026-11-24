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
