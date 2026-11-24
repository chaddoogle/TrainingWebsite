"""
Strength sessions in the weekly plan: 1–2 a week to stay injury-free and build
power for fighting, placed by the same "hard days hard, easy days easy" rule.

  A · Power & strength      jumps / med-ball throws first (fresh), then heavy
                            3–5 rep lifts. Goes on a hard day: after the quality
                            run or on a hard Muay Thai day.
  B · Injury-proofing & core single-leg work, calves/soleus, hamstrings, hips,
                            anti-rotation core, neck. Goes on an easier day at
                            least 2 days before the long run.

Never the day before the long run, the quality run, a race or a fight.
Phase: base/build 2 a week, peak 2 lighter ones, taper 1 short one, race/fight
week none in the last 5 days. Gym sessions already in your calendar count.
Logged injuries swap out exercises that load that area. Your weakest muscle
groups from the Strength tab get an extra exercise.
"""

from datetime import date, timedelta

import database as db

POWER = [("Box jumps", "4 × 3, full reset between reps"), ("Rotational med-ball throws", "3 × 5 each side"),
         ("Trap-bar deadlift", "4 × 3–5, heavy, 2–3 min rest"), ("Rear-foot-elevated split squat", "3 × 5 each leg"),
         ("Push press", "4 × 3–5"), ("Weighted pull-ups", "3 × 4–6")]
PREHAB = [("Single-leg RDL", "3 × 8 each leg"), ("Bent-knee calf raise (soleus)", "3 × 15, slow"),
          ("Nordic hamstring curl", "3 × 5, slow lowering"), ("Copenhagen plank", "3 × 20 s each side"),
          ("Pallof press", "3 × 10 each side"), ("Neck harness / band neck work", "2 × 15 each direction"),
          ("Tibialis raises", "2 × 20")]

# Injury area → exercises to drop, and what to do instead
SWAPS = {
    "knee": ({"Box jumps", "Rear-foot-elevated split squat", "Nordic hamstring curl"},
             [("Hip thrust", "4 × 6–8"), ("Med-ball chest pass", "4 × 5")]),
    "ankle": ({"Box jumps", "Bent-knee calf raise (soleus)", "Tibialis raises"},
              [("Isometric calf hold", "4 × 30 s"), ("Med-ball slam", "4 × 5")]),
    "achilles": ({"Box jumps", "Bent-knee calf raise (soleus)"}, [("Isometric calf hold", "5 × 45 s")]),
    "calf": ({"Box jumps", "Bent-knee calf raise (soleus)"}, [("Isometric calf hold", "4 × 30 s")]),
    "shin": ({"Box jumps", "Tibialis raises"}, [("Med-ball slam", "4 × 5")]),
    "hamstring": ({"Nordic hamstring curl", "Single-leg RDL", "Trap-bar deadlift"},
                  [("Isometric hamstring bridge", "4 × 30 s"), ("Leg press", "3 × 6")]),
    "lower back": ({"Trap-bar deadlift", "Single-leg RDL", "Push press"},
                   [("Leg press", "4 × 5"), ("Landmine press", "3 × 6 each side")]),
    "back": ({"Trap-bar deadlift", "Single-leg RDL", "Push press"}, [("Leg press", "4 × 5")]),
    "shoulder": ({"Push press", "Weighted pull-ups"}, [("Landmine press", "3 × 6 each side")]),
    "wrist": ({"Push press"}, [("Landmine press", "3 × 6 each side")]),
    "hip": ({"Copenhagen plank", "Rear-foot-elevated split squat"}, [("Glute bridge", "3 × 12")]),
    "groin": ({"Copenhagen plank"}, [("Adductor squeeze (ball)", "3 × 20 s")]),
    "neck": ({"Neck harness / band neck work"}, []),
}

WEAK_EXTRAS = {
    "glutes": ("Hip thrust", "3 × 8"), "hamstrings": ("Nordic hamstring curl", "3 × 5"),
    "lower_back": ("Back extension", "3 × 10"), "traps": ("Trap-bar shrug", "3 × 8"),
    "quads": ("Front squat", "3 × 5"), "calves": ("Standing calf raise", "3 × 10, heavy"),
    "abs": ("Ab wheel rollout", "3 × 8"), "upper_back": ("Chest-supported row", "3 × 8"),
    "lats": ("Weighted pull-ups", "3 × 5"), "chest": ("Dumbbell bench press", "3 × 6"),
    "shoulders": ("Landmine press", "3 × 6 each side"), "triceps": ("Weighted dips", "3 × 6"),
    "biceps": ("Chin-ups", "3 × 6"), "forearms": ("Farmer's carry", "3 × 30 m"),
}


def _muscle_name(key):
    import strength
    return strength.MUSCLES.get(key, key).lower()


def _target(phase, fight_weeks_out):
    try:
        wanted = int(db.get_setting("strength_per_week", "2") or 2)
    except ValueError:
        wanted = 2
    n = {"base": 2, "build": 2, "peak": 2, "taper": 1, "race": 0}.get(phase, 2)
    if fight_weeks_out is not None and fight_weeks_out <= 1:
        n = min(n, 1)
    return max(0, min(n, wanted))


def _session(kind, phase, injuries, weakest, light=False):
    base = POWER if kind == "A" else PREHAB
    drop, add = set(), []
    for inj in injuries:
        part = inj.lower()
        for area, (bad, alt) in SWAPS.items():
            if area in part:
                drop |= bad
                add += [a for a in alt if a not in add]
    items = [(n, d) for n, d in base if n not in drop] + [a for a in add if a[0] not in {n for n, _ in base}]
    extra = next((WEAK_EXTRAS[w] for w in weakest if w in WEAK_EXTRAS and WEAK_EXTRAS[w][0] not in {n for n, _ in items}
                  and WEAK_EXTRAS[w][0] not in drop), None)
    if extra and not light:
        items.append((extra[0], extra[1] + " (weak spot)"))
    if light or phase in ("peak", "taper"):
        # Keep the intensity, cut the volume: drop a set, fewer exercises
        items = [(n, d.replace("4 ×", "3 ×").replace("3 ×", "2 ×", 1) if phase == "taper" or light else d.replace("4 ×", "3 ×"))
                 for n, d in items[: 4 if light else 5]]
    exercises = [{"name": n, "dose": d} for n, d in items]
    try:
        import strength
        strength.targets_for_exercises(exercises)     # weights from your log (Strength tab, Hevy)
    except Exception:
        pass
    title = "Strength A · Power & strength" if kind == "A" else "Strength B · Injury-proofing & core"
    mins = 30 if light else (45 if kind == "A" else 40)
    return {"type": title, "kind": kind, "icon": "🏋️", "duration_min": mins, "exercises": exercises,
            "swapped": sorted(drop) if drop else [],
            "description": ("Explosive work first while you're fresh, then heavy and crisp — stop with 1–2 reps in reserve."
                            if kind == "A" else
                            "Controlled tempo. The areas runners and fighters most often get hurt: calves, hamstrings, hips, core, neck.")}


def add_to_week(out_days, sessions, phase, cluster, fight_days, fight_weeks_out, injuries, weakest, fight_dates=()):
    """Put strength sessions on plan days. Mutates out_days (adds 'strength'). Returns (n_planned, why lines)."""
    days = [x["date"] for x in out_days]
    by = {x["date"]: x for x in out_days}
    nxt = lambda d: (date.fromisoformat(d) + timedelta(days=1)).isoformat()
    gym = [s for s in sessions if s.get("kind") == "gym"]
    target = _target(phase, fight_weeks_out)
    need = max(target - len(gym), 0)
    why = []
    if gym:
        why.append(f"{len(gym)} gym session{'s' if len(gym) > 1 else ''} already in your calendar count towards {target} strength a week")
    if not need:
        return len(gym), why

    def role(d):
        w = by[d]["workout"]
        return (w or {}).get("type", "")

    hard_mt = {s["date"] for s in sessions if s["hard"]}
    long_day = next((d for d in days if role(d) in ("Long Run", "Marathon-pace Long Run")), None)
    hard_run = {d for d in days if (by[d]["workout"] or {}).get("hard") and d != long_day}

    def blocked(d):
        n = nxt(d)
        after_fight = any(0 <= (date.fromisoformat(d) - date.fromisoformat(f)).days <= 3 for f in fight_dates)
        return (after_fight or fight_days.get(d) in ("rest", "race", "taper") or fight_days.get(n) in ("race",)
                or d == long_day or n == long_day or n in hard_run or any(s["date"] == d and s.get("kind") == "gym" for s in sessions))

    def gap_to_long(d):
        return (date.fromisoformat(long_day) - date.fromisoformat(d)).days if long_day else 9

    light = phase == "taper" or (fight_weeks_out is not None and fight_weeks_out <= 1)
    placed = []
    # A: a hard day (quality run or hard class), else any open day
    cands = [d for d in days if not blocked(d)]
    if cands:
        if cluster:
            a = min(cands, key=lambda d: (0 if d in hard_run else 1 if d in hard_mt else 3, abs(gap_to_long(d) - 3)))
        else:
            a = min(cands, key=lambda d: (2 if d in hard_run or d in hard_mt else 0, abs(gap_to_long(d) - 3)))
        placed.append(("A", a))
    # B: an easier day, 2+ days before the long run, not next to A
    if need >= 2:
        cands_b = [d for d in cands if d != placed[0][1] and abs((date.fromisoformat(d) - date.fromisoformat(placed[0][1])).days) >= 2
                   and (gap_to_long(d) >= 2 or gap_to_long(d) < 0)]
        if cands_b:
            b = min(cands_b, key=lambda d: (1 if d in hard_run or d in hard_mt else 0, -abs(gap_to_long(d))))
            placed.append(("B", b))
    if need == 1 and light:
        placed = [("A", placed[0][1])] if placed else []

    for kind, d in placed:
        s = _session(kind, phase, injuries, weakest, light=light)
        if kind == "A":
            s["why"] = ("Same day as your hard session — keeps the hard days hard and the easy days easy. "
                        "Lift after running (or 6+ h apart)" if cluster and (d in hard_run or d in hard_mt)
                        else "On a day with room for it, away from the long run")
        else:
            s["why"] = "Lower-intensity prehab on an easier day, at least 2 days before the long run"
        if light:
            s["why"] += ". Short and sharp: taper / fight week"
        if s["swapped"]:
            s["why"] += f". Swapped out {', '.join(s['swapped'])} because of your injury"
        by[d]["strength"] = s
    if placed:
        why.append(f"{len(placed)} strength session{'s' if len(placed) > 1 else ''} planned"
                   + (" (one short one for the taper)" if light else "")
                   + (f"; extra work for your weakest areas ({', '.join(_muscle_name(w) for w in weakest[:2])})"
                      if weakest and not light else ""))
    return len(placed) + len(gym), why
