"""
Strength sessions in the weekly plan: 1–2 a week to stay injury-free and build
power for fighting, placed by the same "hard days hard, easy days easy" rule.

  A · Power & strength      a jump and a throw first (fresh), then heavy 3–6 rep
                            hinge, squat / single-leg, push and pull. Goes on a hard
                            day: after the quality run or on a hard Muay Thai day.
  B · Injury-proofing & core single-leg hinge, calves/soleus, hamstrings, adductors,
                            anti-rotation core, neck, shins. Goes on an easier day at
                            least 2 days before the long run.

Each session is a list of slots (SLOTS), each with variations (LIBRARY) that say what
equipment they need and which areas they load. For each slot:
  - your own lifts first: a main slot (hinge / squat / push / pull) uses the variation
    you've logged most in the 6 weeks before that week (Strength tab, Hevy), so you
    keep progressing what you actually do (targets come from strength.targets_for_exercises);
  - otherwise the variation for this 4-week block, so exercises stay the same for 4 weeks
    and then rotate (deterministic, by week number);
  - skipped if it loads an injured area (rehab-only variations then step in), or if the
    session's gym (gyms.py) lacks its equipment, in which case the next variation is used.
Plus: one extra for your weakest muscle group, and on A one lift you log a lot that no
slot covers. Never the day before the long run, the quality run, a race or a fight.
Phase: base/build 2 a week, peak 2 lighter ones, taper 1 short one, race/fight week
none in the last 5 days. Gym sessions already in your calendar count.
"""

from datetime import date, timedelta
from zlib import crc32

import database as db
import gyms
import sports

# name: (dose, equipment needed ('a|b' = either), areas it loads, lift key it logs as or None,
#        (Hevy template id, Hevy type) or None, rehab-only?)
LIBRARY = {
    # A: jumps & throws
    "Box jumps": ("4 × 3, full reset between reps", ["box"], ["knee", "ankle", "achilles", "calf", "shin"], None, ("56092DD1", "reps_only"), False),
    "Broad jumps": ("4 × 3, stick the landing", [], ["knee", "ankle", "achilles", "calf", "shin"], None, None, False),
    "Squat jumps": ("4 × 4, reset each rep", [], ["knee", "ankle", "achilles", "calf"], None, ("70D4EBBF", "reps_only"), False),
    "Rotational med-ball throws": ("3 × 5 each side", ["med_ball"], ["lower back"], None, None, False),
    "Med-ball slam": ("4 × 5", ["med_ball"], ["shoulder"], None, None, False),
    "Kettlebell swing": ("4 × 8, explosive", ["kettlebell"], ["lower back", "back"], None, ("F8A0FCCA", "weight_reps"), False),
    "Med-ball chest pass": ("4 × 5", ["med_ball"], ["shoulder", "wrist"], None, None, False),
    # A: hinge
    "Trap-bar deadlift": ("4 × 3–5, heavy, 2–3 min rest", ["trap_bar"], ["lower back", "back", "hamstring"], "trap_bar", ("B923B230", "weight_reps"), False),
    "Deadlift": ("4 × 3–5, heavy, 2–3 min rest", ["barbell"], ["lower back", "back", "hamstring"], "deadlift", ("C6272009", "weight_reps"), False),
    "Romanian deadlift": ("3 × 5–6", ["barbell"], ["lower back", "back", "hamstring"], "rdl", ("2B4B7310", "weight_reps"), False),
    "Dumbbell RDL": ("3 × 6–8", ["dumbbells"], ["lower back", "back", "hamstring"], None, ("72CFFAD5", "weight_reps"), False),
    "Hip thrust": ("4 × 6–8", ["barbell", "bench"], ["hip"], "hip_thrust", ("D57C2EC7", "weight_reps"), False),
    # A: squat / single leg
    "Rear-foot-elevated split squat": ("3 × 5 each leg", ["bench", "dumbbells|barbell"], ["knee", "hip"], "split_squat", ("0F24286A", "weight_reps"), False),
    "Front squat": ("4 × 3–5", ["barbell"], ["knee", "lower back", "back"], "front_squat", ("5046D0A9", "weight_reps"), False),
    "Back squat": ("4 × 3–5", ["barbell"], ["knee", "lower back", "back"], "squat", ("D04AC939", "weight_reps"), False),
    "Leg press": ("4 × 5", ["leg_press"], ["knee"], "leg_press", ("C7973E0E", "weight_reps"), False),
    "Goblet squat": ("3 × 8", ["dumbbells|kettlebell"], ["knee"], None, ("3D0C7C75", "weight_reps"), False),
    "Walking lunges": ("3 × 8 each leg", ["dumbbells|kettlebell"], ["knee", "hip"], None, None, False),
    # A: push
    "Push press": ("4 × 3–5", ["barbell"], ["shoulder", "wrist", "lower back"], "push_press", ("542F3CD5", "weight_reps"), False),
    "Overhead press": ("4 × 4–6", ["barbell"], ["shoulder", "wrist"], "ohp", ("7B8D84E8", "weight_reps"), False),
    "Landmine press": ("3 × 6 each side", ["landmine|barbell"], ["shoulder"], "landmine", ("1837BA23", "weight_reps"), False),
    "Dumbbell shoulder press": ("3 × 6–8", ["dumbbells"], ["shoulder", "wrist"], "db_shoulder", ("878CD1D0", "weight_reps"), False),
    "Bench press": ("4 × 4–6", ["barbell", "bench"], ["shoulder", "wrist"], "bench", ("79D0BB3A", "weight_reps"), False),
    "Weighted dips": ("3 × 5–8", ["dip_bars"], ["shoulder", "wrist"], "dip", ("10347BAC", "bodyweight_weighted"), False),
    "Push-ups": ("3 × 10–15", [], ["shoulder", "wrist"], None, ("392887AA", "reps_only"), False),
    # A: pull
    "Weighted pull-ups": ("3 × 4–6", ["pullup_bar"], ["shoulder"], "pullup", ("729237D1", "bodyweight_weighted"), False),
    "Chin-ups": ("3 × 5–8", ["pullup_bar"], ["shoulder"], "pullup", ("29083183", "reps_only"), False),
    "Lat pulldown": ("3 × 6–8", ["cable"], ["shoulder"], "pulldown", ("6A6C31A5", "weight_reps"), False),
    "Barbell row": ("3 × 6–8", ["barbell"], ["lower back", "back"], "row", ("55E6546F", "weight_reps"), False),
    "Dumbbell row": ("3 × 8 each side", ["dumbbells", "bench"], [], None, ("F1E57334", "weight_reps"), False),
    "Seated cable row": ("3 × 8", ["cable"], [], "row_db", ("0393F233", "weight_reps"), False),
    # B: single-leg hinge / posterior chain
    "Single-leg RDL": ("3 × 8 each leg", ["dumbbells|kettlebell"], ["hamstring", "lower back"], None, ("937292AB", "weight_reps"), False),
    "Single-leg glute bridge": ("3 × 12 each leg", [], ["hip"], None, ("CBC0D834", "reps_only"), False),
    "Back extension": ("3 × 10", ["back_extension"], ["lower back", "back"], None, ("4F5866F8", "reps_only"), False),
    "Glute bridge": ("3 × 12", [], [], None, ("CDA23948", "reps_only"), True),
    # B: calves / soleus
    "Bent-knee calf raise (soleus)": ("3 × 15, slow", ["calf_machine|dumbbells"], ["achilles", "calf", "ankle"], "calf_raise", ("062AB91A", "weight_reps"), False),
    "Single-leg calf raise": ("3 × 12 each leg, slow", [], ["achilles", "calf", "ankle"], None, ("238BA231", "reps_only"), False),
    "Isometric calf hold": ("4 × 30 s", [], [], None, None, True),
    # B: hamstrings
    "Nordic hamstring curl": ("3 × 5, slow lowering", ["nordic"], ["hamstring", "knee"], None, ("108D7A14", "reps_only"), False),
    "Lying leg curl": ("3 × 8–10, slow lowering", ["leg_curl"], ["hamstring", "knee"], "leg_curl", ("B8127AD1", "weight_reps"), False),
    "Isometric hamstring bridge": ("4 × 30 s", [], [], None, None, True),
    # B: adductors
    "Copenhagen plank": ("3 × 20 s each side", ["bench"], ["groin", "hip"], None, None, False),
    "Adductor machine": ("3 × 12", ["adductor"], ["groin"], None, ("8BEBFED6", "weight_reps"), False),
    "Adductor squeeze (ball)": ("3 × 20 s", [], [], None, None, True),
    # B: anti-rotation core
    "Pallof press": ("3 × 10 each side", ["cable|band"], [], None, ("CC55119B", "weight_reps"), False),
    "Dead bug": ("3 × 8 each side, slow", [], [], None, ("D8911FC4", "reps_only"), False),
    "Side plank": ("3 × 30 s each side", [], ["shoulder"], None, ("E3EDA509", "duration"), False),
    # B: neck
    "Neck harness": ("2 × 15 each direction", ["neck_harness"], ["neck"], None, None, False),
    "Band neck work": ("2 × 15 each direction", ["band"], ["neck"], None, None, False),
    "Lying neck curls & extensions": ("2 × 15 each direction", ["bench"], ["neck"], None, ("22FEDCA4", "reps_only"), False),
    # B: shins
    "Tibialis raises": ("2 × 20", [], ["shin"], None, None, False),
    # weak-spot extras
    "Trap-bar shrug": ("3 × 8", ["trap_bar|barbell"], ["neck"], "shrug", None, False),
    "Standing calf raise": ("3 × 10, heavy", ["calf_machine|barbell"], ["achilles", "calf", "ankle"], "calf_raise", ("E53CCBE5", "weight_reps"), False),
    "Ab wheel rollout": ("3 × 8", ["ab_wheel"], ["lower back", "shoulder"], None, ("99D5F10E", "reps_only"), False),
    "Chest-supported row": ("3 × 8", ["dumbbells", "bench"], [], None, ("914F3A96", "weight_reps"), False),
    "Dumbbell bench press": ("3 × 6", ["dumbbells", "bench"], ["shoulder", "wrist"], "db_bench", ("3601968B", "weight_reps"), False),
    "Farmer's carry": ("3 × 30 m", ["dumbbells|kettlebell|trap_bar"], ["wrist"], None, ("50C613D0", "short_distance_weight"), False),
}

# Variations in order of preference (the 4-week rotation steps through them; rehab-only last).
SLOTS = {
    "A": [("jump", ["Box jumps", "Broad jumps", "Squat jumps"], False),
          ("throw", ["Rotational med-ball throws", "Med-ball slam", "Kettlebell swing", "Med-ball chest pass"], False),
          ("hinge", ["Trap-bar deadlift", "Deadlift", "Romanian deadlift", "Dumbbell RDL", "Hip thrust"], True),
          ("squat", ["Rear-foot-elevated split squat", "Front squat", "Back squat", "Leg press", "Goblet squat", "Walking lunges"], True),
          ("push", ["Push press", "Overhead press", "Landmine press", "Dumbbell shoulder press", "Bench press", "Weighted dips", "Push-ups"], True),
          ("pull", ["Weighted pull-ups", "Chin-ups", "Lat pulldown", "Barbell row", "Seated cable row", "Dumbbell row"], True)],
    "B": [("hinge", ["Single-leg RDL", "Single-leg glute bridge", "Back extension", "Glute bridge"], False),
          ("calf", ["Bent-knee calf raise (soleus)", "Single-leg calf raise", "Isometric calf hold"], False),
          ("hamstring", ["Nordic hamstring curl", "Lying leg curl", "Isometric hamstring bridge"], False),
          ("adductor", ["Copenhagen plank", "Adductor machine", "Adductor squeeze (ball)"], False),
          ("core", ["Pallof press", "Dead bug", "Side plank"], False),
          ("neck", ["Neck harness", "Band neck work", "Lying neck curls & extensions"], False),
          ("shin", ["Tibialis raises"], False)],
}

WEAK_EXTRAS = {
    "glutes": "Hip thrust", "hamstrings": "Nordic hamstring curl", "lower_back": "Back extension",
    "traps": "Trap-bar shrug", "quads": "Front squat", "calves": "Standing calf raise", "abs": "Ab wheel rollout",
    "upper_back": "Chest-supported row", "lats": "Weighted pull-ups", "chest": "Dumbbell bench press",
    "shoulders": "Landmine press", "triceps": "Weighted dips", "biceps": "Chin-ups", "forearms": "Farmer's carry",
}


def _lib():
    """The exercise library: LIBRARY plus the sport plugin's STRENGTH_LIBRARY."""
    return {**LIBRARY, **(sports.get("STRENGTH_LIBRARY") or {})}


def _slots():
    """Session slots: the sport plugin's STRENGTH_SLOTS if it has them, else SLOTS."""
    return sports.get("STRENGTH_SLOTS") or SLOTS


def hevy_templates():
    """Exercise name → (Hevy template id, Hevy type) for routines."""
    return {n: v[4] for n, v in _lib().items() if v[4]}

INJURY_AREAS = ["lower back", "achilles", "hamstring", "shoulder", "ankle", "knee", "calf", "shin", "wrist", "groin",
                "hip", "neck", "back"]
MAIN_WEEKS = 4      # a rotation block
LOG_WEEKS = 6       # "what you actually do" looks back this far
MAX_EXERCISES = 8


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


def _injured_areas(injuries):
    out = set()
    for inj in injuries:
        part = inj.lower()
        for area in INJURY_AREAS:
            if area in part:
                out.add(area)
                if area == "lower back":
                    out.add("back")
    return out


def _logged(monday):
    """{lift key: sets} logged in the LOG_WEEKS weeks before `monday`."""
    try:
        conn = db.get_db()
        rows = conn.execute("SELECT lift_key, SUM(COALESCE(sets, 1)) n FROM lifts WHERE date >= ? AND date < ? GROUP BY lift_key",
                            ((monday - timedelta(weeks=LOG_WEEKS)).isoformat(), monday.isoformat())).fetchall()
        conn.close()
        return {r["lift_key"]: r["n"] for r in rows}
    except Exception:
        return {}


def _usable(name, gym, hurt):
    _, needs, loads, *_ = _lib()[name]
    return gyms.has(gym, needs) and not (set(loads) & hurt)


def _pick(kind, slot, options, anchored, monday, gym, hurt, logged):
    """(exercise, note) for one slot."""
    normal = [o for o in options if not _lib()[o][5]]
    # 1. your own lift for a main slot
    if anchored:
        mine = sorted((o for o in normal if _lib()[o][3] and logged.get(_lib()[o][3])),
                      key=lambda o: -logged[_lib()[o][3]])
        for o in mine:
            if _usable(o, gym, hurt):
                return o, None
    # 2. this block's variation, rotating every MAIN_WEEKS weeks
    block = monday.toordinal() // 7 // MAIN_WEEKS
    start = (block + crc32(f"{kind}{slot}".encode())) % len(normal) if normal else 0
    order = normal[start:] + normal[:start]
    want = order[0] if order else None
    for o in order:
        if _usable(o, gym, hurt):
            if o != want and not gyms.has(gym, _lib()[want][1]) and not (set(_lib()[want][2]) & hurt):
                return o, f"{o} instead of {want} (no {', '.join(gyms.missing(gym, _lib()[want][1]))} at {gym['name']})"
            return o, None
    # 3. rehab-only stand-ins (injury) or nothing
    for o in options:
        if _lib()[o][5] and _usable(o, gym, set()):
            return o, None
    return None, None


def _session(kind, phase, injuries, weakest, light=False, day=None):
    day = day or date.today().isoformat()
    d = date.fromisoformat(day)
    monday = d - timedelta(days=d.weekday())
    gym = gyms.for_session(day, kind)
    hurt = _injured_areas(injuries)
    logged = _logged(monday)
    names, notes, swapped, key = [], [], [], set()     # key: main lifts + the jump, kept in short sessions
    for slot, options, anchored in _slots()[kind]:
        default = next((o for o in options if not _lib()[o][5]), None)
        o, note = _pick(kind, slot, options, anchored, monday, gym, hurt, logged)
        if note:
            notes.append(note)
        if default and set(_lib()[default][2]) & hurt and o != default:
            swapped.append(default)
        if o and o not in names:
            names.append(o)
            if anchored or slot == "jump":
                key.add(o)
    items = [(n, _lib()[n][0]) for n in names]
    if not light and phase not in ("peak", "taper"):
        # extras while there's room: your weakest muscle group, then (A) a lift you log a lot that no slot covers
        used_lifts = {_lib()[n][3] for n in names if _lib()[n][3]}
        extra = next((WEAK_EXTRAS[w] for w in weakest if w in WEAK_EXTRAS and WEAK_EXTRAS[w] not in names
                      and _lib()[WEAK_EXTRAS[w]][3] not in used_lifts and _usable(WEAK_EXTRAS[w], gym, hurt)), None)
        if extra and len(items) < MAX_EXERCISES:
            items.append((extra, _lib()[extra][0] + " (weak spot)"))
            used_lifts.add(_lib()[extra][3])
        if kind == "A" and len(items) < MAX_EXERCISES:
            import strength
            slot_lifts = {_lib()[o][3] for _, opts, _ in _slots()["A"] for o in opts if _lib()[o][3]} | used_lifts
            yours = sorted(((k, n) for k, n in logged.items() if k not in slot_lifts and k in strength.LIFTS), key=lambda x: -x[1])
            if yours:
                items.append((strength.LIFTS[yours[0][0]][0], "3 × 8–12 (from your log)"))
    if light or phase == "taper":
        # short and sharp: the jump and the main lifts, one set fewer
        items = [(n, d_.replace("4 ×", "3 ×").replace("3 ×", "2 ×", 1)) for n, d_ in items if n in key or not key][:4]
    elif phase == "peak":
        items = [(n, d_.replace("4 ×", "3 ×")) for n, d_ in items]       # same exercises, a set fewer
    exercises = [{"name": n, "dose": d_} for n, d_ in items]
    try:
        import strength
        strength.targets_for_exercises(exercises)     # weights from your log (Strength tab, Hevy)
    except Exception:
        pass
    own = (sports.get("STRENGTH_SESSIONS") or {}).get(kind) or {}
    title = own.get("title") or ("Strength A · Power & strength" if kind == "A" else "Strength B · Injury-proofing & core")
    mins = 30 if light else own.get("minutes") or (45 if kind == "A" else 40)
    return {"type": title, "kind": kind, "icon": "🏋️", "duration_min": mins, "exercises": exercises,
            "gym": gym["name"] if gym else None, "gym_notes": notes,
            "swapped": sorted(set(swapped)),
            "description": own.get("description") or (
                "Explosive work first while you're fresh, then heavy and crisp — stop with 1–2 reps in reserve."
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
        s = _session(kind, phase, injuries, weakest, light=light, day=d)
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
        if s["gym_notes"]:
            s["why"] += ". " + "; ".join(s["gym_notes"])
        by[d]["strength"] = s
    if placed:
        why.append(f"{len(placed)} strength session{'s' if len(placed) > 1 else ''} planned"
                   + (" (one short one for the taper)" if light else "")
                   + (f"; extra work for your weakest areas ({', '.join(_muscle_name(w) for w in weakest[:2])})"
                      if weakest and not light else ""))
    return len(placed) + len(gym), why
