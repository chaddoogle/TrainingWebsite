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

# Hevy exercise title: (dose, equipment needed ('a|b' = either), areas it loads, lift key it logs as or None,
#        (Hevy template id, Hevy type), rehab-only?). Only exercises in Hevy's database, named exactly as
#        Hevy names them, so a planned session can be done and logged in Hevy as it stands.
LIBRARY = {
    # A: jumps & throws
    "Box Jump": ("4 × 3, full reset between reps", ["box"], ["knee", "ankle", "achilles", "calf", "shin"], None, ("56092DD1", "reps_only"), False),
    "Lateral Box Jump": ("4 × 3 each side", ["box"], ["knee", "ankle", "achilles", "calf", "shin"], None, ("07EBC4DC", "reps_only"), False),
    "Jump Squat": ("4 × 4, reset each rep", [], ["knee", "ankle", "achilles", "calf"], None, ("70D4EBBF", "reps_only"), False),
    "Jumping Lunge": ("3 × 4 each leg", [], ["knee", "ankle", "achilles", "calf", "hip"], None, ("5CC07A1F", "reps_only"), False),
    "Ball Slams": ("4 × 5, max effort", ["med_ball"], ["shoulder"], None, ("F51D9080", "weight_reps"), False),
    "Kettlebell Swing": ("4 × 8, explosive", ["kettlebell"], ["lower back", "back"], None, ("F8A0FCCA", "weight_reps"), False),
    "Wall Ball": ("3 × 8", ["med_ball"], ["knee", "shoulder"], None, ("A1F47ACC", "weight_reps"), False),
    "Cable Twist (Down to up)": ("3 × 6 each side, fast", ["cable"], ["lower back"], None, ("92D858EA", "weight_reps"), False),
    "Landmine 180": ("3 × 6 each side, fast", ["landmine|barbell"], ["lower back", "shoulder"], None, ("923874CA", "weight_reps"), False),
    "Russian Twist (Weighted)": ("3 × 10 each side", [], ["lower back"], None, ("2982AA23", "weight_reps"), False),
    # A: hinge
    "Deadlift (Trap bar)": ("4 × 3–5, heavy, 2–3 min rest", ["trap_bar"], ["lower back", "back", "hamstring"], "trap_bar", ("B923B230", "weight_reps"), False),
    "Deadlift (Barbell)": ("4 × 3–5, heavy, 2–3 min rest", ["barbell"], ["lower back", "back", "hamstring"], "deadlift", ("C6272009", "weight_reps"), False),
    "Romanian Deadlift (Barbell)": ("3 × 5–6", ["barbell"], ["lower back", "back", "hamstring"], "rdl", ("2B4B7310", "weight_reps"), False),
    "Romanian Deadlift (Dumbbell)": ("3 × 6–8", ["dumbbells"], ["lower back", "back", "hamstring"], None, ("72CFFAD5", "weight_reps"), False),
    "Hip Thrust (Barbell)": ("4 × 6–8", ["barbell", "bench"], ["hip"], "hip_thrust", ("D57C2EC7", "weight_reps"), False),
    # A: squat / single leg
    "Bulgarian Split Squat (Barbell)": ("3 × 5 each leg", ["bench", "barbell"], ["knee", "hip"], "split_squat", ("0F24286A", "weight_reps"), False),
    "Bulgarian Split Squat (Dumbbell)": ("3 × 6 each leg", ["bench", "dumbbells"], ["knee", "hip"], None, ("B5D3A742", "weight_reps"), False),
    "Front Squat": ("4 × 3–5", ["barbell"], ["knee", "lower back", "back"], "front_squat", ("5046D0A9", "weight_reps"), False),
    "Squat (Barbell)": ("4 × 3–5", ["barbell"], ["knee", "lower back", "back"], "squat", ("D04AC939", "weight_reps"), False),
    "Leg Press (Machine)": ("4 × 5", ["leg_press"], ["knee"], "leg_press", ("C7973E0E", "weight_reps"), False),
    "Leg Press Horizontal (Machine)": ("4 × 5", ["leg_press"], ["knee"], "leg_press", ("0EB695C9", "weight_reps"), False),
    "Goblet Squat": ("3 × 8", ["dumbbells|kettlebell"], ["knee"], None, ("3D0C7C75", "weight_reps"), False),
    "Reverse Lunge (Dumbbell)": ("3 × 8 each leg", ["dumbbells"], ["knee", "hip"], None, ("FFDA283B", "weight_reps"), False),
    # A: push
    "Push Press": ("4 × 3–5", ["barbell"], ["shoulder", "wrist", "lower back"], "push_press", ("542F3CD5", "weight_reps"), False),
    "Overhead Press (Barbell)": ("4 × 4–6", ["barbell"], ["shoulder", "wrist"], "ohp", ("7B8D84E8", "weight_reps"), False),
    "Single Arm Landmine Press (Barbell)": ("3 × 6 each side", ["landmine|barbell"], ["shoulder"], "landmine", ("1837BA23", "weight_reps"), False),
    "Shoulder Press (Dumbbell)": ("3 × 6–8", ["dumbbells"], ["shoulder", "wrist"], "db_shoulder", ("878CD1D0", "weight_reps"), False),
    "Bench Press (Barbell)": ("4 × 4–6", ["barbell", "bench"], ["shoulder", "wrist"], "bench", ("79D0BB3A", "weight_reps"), False),
    "Bench Press (Dumbbell)": ("3 × 6–8", ["dumbbells", "bench"], ["shoulder", "wrist"], "db_bench", ("3601968B", "weight_reps"), False),
    "Triceps Dip (Weighted)": ("3 × 5–8", ["dip_bars"], ["shoulder", "wrist"], "dip", ("10347BAC", "bodyweight_weighted"), False),
    "Push Up": ("3 × 10–15", [], ["shoulder", "wrist"], None, ("392887AA", "reps_only"), False),
    # A: pull
    "Pull Up (Weighted)": ("3 × 4–6", ["pullup_bar"], ["shoulder"], "pullup", ("729237D1", "bodyweight_weighted"), False),
    "Chin Up": ("3 × 5–8", ["pullup_bar"], ["shoulder"], "pullup", ("29083183", "reps_only"), False),
    "Lat Pulldown (Cable)": ("3 × 6–8", ["cable"], ["shoulder"], "pulldown", ("6A6C31A5", "weight_reps"), False),
    "Bent Over Row (Barbell)": ("3 × 6–8", ["barbell"], ["lower back", "back"], "row", ("55E6546F", "weight_reps"), False),
    "Dumbbell Row": ("3 × 8 each side", ["dumbbells", "bench"], [], None, ("F1E57334", "weight_reps"), False),
    "Seated Cable Row - V Grip (Cable)": ("3 × 8", ["cable"], [], "row_db", ("0393F233", "weight_reps"), False),
    "Chest Supported Incline Row (Dumbbell)": ("3 × 8", ["dumbbells", "bench"], [], None, ("914F3A96", "weight_reps"), False),
    # B: posterior chain
    "Single Leg Romanian Deadlift (Dumbbell)": ("3 × 8 each leg", ["dumbbells"], ["hamstring", "lower back"], None, ("937292AB", "weight_reps"), False),
    "Single Leg Glute Bridge": ("3 × 12 each leg", [], ["hip"], None, ("CBC0D834", "reps_only"), False),
    "Single Leg Hip Thrust": ("3 × 10 each leg", ["bench"], ["hip"], None, ("487B3755", "reps_only"), False),
    "Back Extension (Hyperextension)": ("3 × 10", ["back_extension"], ["lower back", "back"], None, ("4F5866F8", "reps_only"), False),
    # B: calves / soleus
    "Seated Calf Raise": ("3 × 15, slow (soleus)", ["calf_machine"], ["achilles", "calf", "ankle"], "calf_raise", ("062AB91A", "weight_reps"), False),
    "Single Leg Standing Calf Raise": ("3 × 12 each leg, 3 s down off a step", [], ["achilles", "calf", "ankle"], None, ("238BA231", "reps_only"), False),
    "Standing Calf Raise (Dumbbell)": ("3 × 12, slow", ["dumbbells"], ["achilles", "calf", "ankle"], None, ("6DA40660", "weight_reps"), False),
    "Standing Calf Raise (Machine)": ("3 × 10, heavy", ["calf_machine"], ["achilles", "calf", "ankle"], "calf_raise", ("E05C2C38", "weight_reps"), False),
    "Standing Calf Raise": ("4 × 1, hold 30–45 s half-way up (isometric)", [], [], None, ("06745E58", "reps_only"), True),
    # B: hamstrings
    "Nordic Hamstrings Curls": ("3 × 5, slow lowering", ["nordic"], ["hamstring", "knee"], None, ("108D7A14", "reps_only"), False),
    "Lying Leg Curl (Machine)": ("3 × 8–10, slow lowering", ["leg_curl"], ["hamstring", "knee"], "leg_curl", ("B8127AD1", "weight_reps"), False),
    "Glute Ham Raise": ("3 × 6", ["back_extension"], ["hamstring", "knee"], None, ("68B83EE0", "reps_only"), False),
    "Glute Bridge": ("4 × 1, hold 30 s, heels far out (isometric)", [], [], None, ("CDA23948", "reps_only"), True),
    # B: adductors / abductors
    "Hip Adduction (Machine)": ("3 × 12", ["adductor"], ["groin"], None, ("8BEBFED6", "weight_reps"), False),
    "Hip Adduction (Cable)": ("3 × 12 each side", ["cable"], ["groin"], None, ("22578A94", "weight_reps"), False),
    "Lateral Lunge": ("3 × 8 each side", [], ["groin", "knee"], None, ("F2A37357", "reps_only"), False),
    "Hip Abduction (Machine)": ("3 × 12–15", ["adductor"], ["hip"], "hip_abductor", ("F4B4C6EE", "weight_reps"), False),
    "Hip Abduction (Cable)": ("3 × 12 each side", ["cable"], ["hip"], None, ("C469EA70", "weight_reps"), False),
    "Lateral Band Walks": ("3 × 12 steps each way", ["band"], ["hip"], None, ("EC02979E", "reps_only"), False),
    "Clamshell": ("3 × 15 each side", ["band"], [], None, ("CC016611", "reps_only"), False),
    # B: trunk
    "Cable Core Pallof Press": ("3 × 10 each side", ["cable"], [], None, ("CC55119B", "weight_reps"), False),
    "Dead Bug": ("3 × 8 each side, slow", [], [], None, ("D8911FC4", "reps_only"), False),
    "Side Plank": ("3 × 30 s each side", [], ["shoulder"], None, ("E3EDA509", "duration"), False),
    "Bird Dog": ("3 × 8 each side, slow", [], [], None, ("BD0AD077", "reps_only"), False),
    "Ab Wheel": ("3 × 8", ["ab_wheel"], ["lower back", "shoulder"], None, ("99D5F10E", "reps_only"), False),
    # B: neck
    "Lying Neck Curls (Weighted)": ("2 × 15", ["bench"], ["neck"], None, ("31B8DA0F", "weight_reps"), False),
    "Lying Neck Extension (Weighted)": ("2 × 15", ["bench"], ["neck"], None, ("D6A73CF2", "weight_reps"), False),
    "Lying Neck Curls": ("2 × 20", [], ["neck"], None, ("22FEDCA4", "reps_only"), False),
    "Lying Neck Extension": ("2 × 20", [], ["neck"], None, ("0910BD28", "reps_only"), False),
    # B: feet / ankles
    "Jump Rope": ("3 × 60 s, light and quick", ["jump_rope"], ["achilles", "calf", "ankle"], None, ("040BA2E3", "duration"), False),
    # weak-spot extras
    "Shrug (Barbell)": ("3 × 8", ["barbell"], ["neck"], "shrug", ("0B841777", "weight_reps"), False),
    "Farmers Walk": ("3 × 30 m", ["dumbbells|kettlebell|trap_bar"], ["wrist"], None, ("50C613D0", "short_distance_weight"), False),
}

# Variations in order of preference (the 4-week rotation steps through them; rehab-only last).
SLOTS = {
    "A": [("jump", ["Box Jump", "Jump Squat", "Lateral Box Jump"], False),
          ("throw", ["Ball Slams", "Kettlebell Swing", "Wall Ball", "Landmine 180"], False),
          ("hinge", ["Deadlift (Trap bar)", "Deadlift (Barbell)", "Romanian Deadlift (Barbell)", "Romanian Deadlift (Dumbbell)", "Hip Thrust (Barbell)"], True),
          ("squat", ["Bulgarian Split Squat (Barbell)", "Front Squat", "Squat (Barbell)", "Leg Press (Machine)", "Bulgarian Split Squat (Dumbbell)", "Goblet Squat", "Reverse Lunge (Dumbbell)"], True),
          ("push", ["Push Press", "Overhead Press (Barbell)", "Single Arm Landmine Press (Barbell)", "Shoulder Press (Dumbbell)", "Bench Press (Barbell)", "Triceps Dip (Weighted)", "Push Up"], True),
          ("pull", ["Pull Up (Weighted)", "Chin Up", "Lat Pulldown (Cable)", "Bent Over Row (Barbell)", "Seated Cable Row - V Grip (Cable)", "Dumbbell Row"], True)],
    "B": [("hinge", ["Single Leg Romanian Deadlift (Dumbbell)", "Single Leg Glute Bridge", "Back Extension (Hyperextension)"], False),
          ("calf", ["Seated Calf Raise", "Single Leg Standing Calf Raise", "Standing Calf Raise (Dumbbell)", "Standing Calf Raise"], False),
          ("hamstring", ["Nordic Hamstrings Curls", "Lying Leg Curl (Machine)", "Glute Ham Raise", "Glute Bridge"], False),
          ("adductor", ["Hip Adduction (Machine)", "Hip Adduction (Cable)", "Lateral Lunge"], False),
          ("core", ["Cable Core Pallof Press", "Dead Bug", "Side Plank", "Bird Dog"], False),
          ("neck", ["Lying Neck Curls (Weighted)", "Lying Neck Extension (Weighted)", "Lying Neck Curls", "Lying Neck Extension"], False)],
}

WEAK_EXTRAS = {
    "glutes": "Hip Thrust (Barbell)", "hamstrings": "Lying Leg Curl (Machine)", "lower_back": "Back Extension (Hyperextension)",
    "traps": "Shrug (Barbell)", "quads": "Front Squat", "calves": "Standing Calf Raise (Machine)", "abs": "Ab Wheel",
    "upper_back": "Seated Cable Row - V Grip (Cable)", "lats": "Pull Up (Weighted)", "chest": "Bench Press (Dumbbell)",
    "shoulders": "Shoulder Press (Dumbbell)", "triceps": "Triceps Dip (Weighted)", "biceps": "Chin Up",
    "forearms": "Farmers Walk",
}


def _lib():
    """The exercise library: LIBRARY plus the sport plugin's STRENGTH_LIBRARY, only exercises with a Hevy template."""
    return {n: v for n, v in {**LIBRARY, **(sports.get("STRENGTH_LIBRARY") or {})}.items() if v[4]}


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


def _hevy_title(lift_key):
    """The Hevy exercise name you've logged a lift under (from Hevy CSV imports), or None."""
    try:
        conn = db.get_db()
        row = conn.execute("SELECT raw FROM lifts WHERE lift_key = ? AND source = 'hevy' AND raw LIKE 'hevy:%' "
                           "ORDER BY date DESC LIMIT 1", (lift_key,)).fetchone()
        conn.close()
    except Exception:
        return None
    return row["raw"].split(":")[1] if row else None


def _usable(name, gym, hurt):
    _, needs, loads, *_ = _lib()[name]
    return gyms.has(gym, needs) and not (set(loads) & hurt)


NAME_NEEDS = {"(Cable)": ["cable"], "(Barbell)": ["barbell"], "(Dumbbell)": ["dumbbells"], "(Kettlebell)": ["kettlebell"],
              "(Machine)": ["leg_press|leg_curl|calf_machine|adductor|cable"], "(Smith Machine)": ["barbell"],
              "(Trap bar)": ["trap_bar"], "(Band)": ["band"]}


def _name_usable(title, gym):
    """For exercises outside LIBRARY (your logged Hevy names): equipment guessed from Hevy's "(Cable)" etc."""
    if title in _lib():
        return gyms.has(gym, _lib()[title][1])
    return all(gyms.has(gym, needs) for tag, needs in NAME_NEEDS.items() if tag.lower() in title.lower())


def _pick(kind, slot, options, anchored, monday, gym, hurt, logged):
    """(exercise, note) for one slot."""
    options = [o for o in options if o in _lib()]        # Hevy exercises only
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


CONDITIONING_SLOTS = {"finisher"}   # energy-system work: left out on days with a quality run or hard class


def _session(kind, phase, injuries, weakest, light=False, day=None, hard_day=False):
    """`hard_day`: the same day already has a quality run or a hard class, so the conditioning
    finisher is dropped (that cardio is already done — more would only add fatigue)."""
    day = day or date.today().isoformat()
    d = date.fromisoformat(day)
    monday = d - timedelta(days=d.weekday())
    gym = gyms.for_session(day, kind)
    hurt = _injured_areas(injuries)
    logged = _logged(monday)
    names, notes, swapped, key = [], [], [], set()     # key: main lifts + the jump, kept in short sessions
    for slot, options, anchored in _slots()[kind]:
        if hard_day and slot in CONDITIONING_SLOTS:
            notes.append("No conditioning finisher: you've a quality run or hard class that day already")
            continue
        options = [o for o in options if o in _lib()]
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
    lift_of = {n: _lib()[n][3] for n in names}
    if not light and phase not in ("peak", "taper"):
        # extras while there's room: your weakest muscle group, then (A) a lift you log a lot that no slot covers
        used_lifts = {_lib()[n][3] for n in names if _lib()[n][3]}
        bases = {n.split(" (")[0] for n in names}       # "Shrug (Dumbbell)" already covers "Shrug (Barbell)"
        extra = next((WEAK_EXTRAS[w] for w in weakest if w in WEAK_EXTRAS and WEAK_EXTRAS[w].split(" (")[0] not in bases
                      and _lib()[WEAK_EXTRAS[w]][3] not in used_lifts and _usable(WEAK_EXTRAS[w], gym, hurt)), None)
        if extra and len(items) < MAX_EXERCISES:
            items.append((extra, _lib()[extra][0] + " (weak spot)"))
            lift_of[extra] = _lib()[extra][3]
            used_lifts.add(_lib()[extra][3])
        if kind == "A" and len(items) < MAX_EXERCISES:
            # a lift you log a lot that no slot covers, under the name you log it as in Hevy
            slot_lifts = {_lib()[o][3] for _, opts, _ in _slots()["A"] for o in opts if o in _lib() and _lib()[o][3]} | used_lifts
            for k, _ in sorted(logged.items(), key=lambda x: -x[1]):
                title = _hevy_title(k) if k not in slot_lifts else None
                if title and _name_usable(title, gym):
                    items.append((title, "3 × 8–12 (from your log)"))
                    lift_of[title] = k
                    break
    if light or phase == "taper":
        # short and sharp: the jump and the main lifts, one set fewer
        items = [(n, d_.replace("4 ×", "3 ×").replace("3 ×", "2 ×", 1)) for n, d_ in items if n in key or not key][:4]
    elif phase == "peak":
        items = [(n, d_.replace("4 ×", "3 ×")) for n, d_ in items]       # same exercises, a set fewer
    exercises = [{"name": n, "dose": d_, "lift": lift_of.get(n)} for n, d_ in items]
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
                "Explosive work, then heavy lifts, stopping with 1–2 reps in reserve."
                if kind == "A" else
                "Controlled tempo. Calves, hamstrings, hips, core and neck.")}


def _lifted_days(days):
    """Days among `days` (up to today) with lifts logged."""
    try:
        import strength
        today = date.today().isoformat()
        end = (date.fromisoformat(days[-1]) + timedelta(days=1)).isoformat()
        return [d for d in strength.strength_sessions(date.fromisoformat(days[0]), date.fromisoformat(end)) if d <= today]
    except Exception:
        return []


def _done(kind, day):
    """A done session: what you logged that day (the Hevy workout when there is one)."""
    import strength
    nxt = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    ws = strength.get_workouts(day, nxt)
    names = {k: v[0] for k, v in strength.LIFTS.items()}
    if ws:
        w = ws[0]
        mins = None
        if w.get("start") and w.get("end_time"):
            h1, m1 = map(int, w["start"].split(":"))
            h2, m2 = map(int, w["end_time"].split(":"))
            mins = h2 * 60 + m2 - h1 * 60 - m1
        workout = {"title": w["title"], "start": w["start"], "end": w.get("end_time"),
                   "lines": (w.get("summary") or "").split("\n") if w.get("summary") else []}
    else:
        sets = [x for x in strength.get_sets(days=400) if x["date"] == day]
        lifts = list(dict.fromkeys(names.get(x["lift_key"], x["lift_key"]) for x in sets))
        workout, mins = {"title": "Lifting", "start": None, "end": None, "lines": lifts}, None
    label = f"Strength {kind}" if kind in ("A", "B") else "Extra strength session"
    return {"type": f"{label} · done", "kind": kind, "icon": "🏋️", "done": True, "duration_min": mins or 60,
            "exercises": [], "workout": workout, "gym": None, "gym_notes": [], "swapped": [],
            "description": "", "why": "Logged" + (" in Hevy" if ws else "") + " — counts as this week's " + (kind if kind in ("A", "B") else "extra") + " session"}


# ── Sessions you add to a day yourself (day card → "Add to this day") ─────────
_CTX = {}     # monday → (phase, injuries, weakest, light): for suggestions on days with no session


def choices():
    """{date: {"kind": "A"|"B", "light": bool}} sessions you've added to days (from today on)."""
    import json
    try:
        c = json.loads(db.get_setting("strength_choice", "{}") or "{}")
    except ValueError:
        return {}
    return {d: v for d, v in c.items() if d >= date.today().isoformat()}


def set_choice(day, kind, light=False):
    import json
    c = choices()
    if kind in ("A", "B"):
        c[day] = {"kind": kind, "light": bool(light)}
    else:
        c.pop(day, None)
    db.set_setting("strength_choice", json.dumps(c))


def options(day, out_day=None, next_day=None):
    """Strength sessions you could do on `day` (ISO): A, B and a short one, plus a note on why the
    plan left the day free. Uses the context of that week's plan (phase, injuries, weak spots)."""
    d = date.fromisoformat(day)
    monday = d - timedelta(days=d.weekday())
    phase, injuries, weakest, light = _CTX.get(monday.isoformat(), ("base", [], [], False))
    out = []
    for kind, short in (("A", False), ("B", False), ("B" if light else "A", True)):
        hard_day = bool(((out_day or {}).get("workout") or {}).get("hard")) or any(x.get("hard") for x in (out_day or {}).get("sessions") or [])
        s = _session(kind, phase, injuries, weakest, light=short or light, day=day, hard_day=hard_day)
        if short:
            s["type"] = s["type"].split(" · ")[0] + " · short (~25 min)"
            s["duration_min"] = 25
        s["light"] = short or light
        out.append(s)
    notes = []
    tw = (next_day or {}).get("workout") or {}
    if tw.get("type", "").startswith("Long") or tw.get("hard"):
        notes.append(f"Tomorrow is {tw.get('type')}: the plan keeps the day before it free of heavy lifting — the short session or B is the safer pick.")
    w = (out_day or {}).get("workout") or {}
    if w.get("type", "").startswith("Long"):
        notes.append("Today is your long run: lift after it (or 6+ h apart), or keep it to the short session.")
    return {"options": out, "notes": notes}


def lift_days():
    """{"main": [weekdays], "backup": [weekdays]} (0 = Monday) you lift on (Settings → Gyms), or empty lists."""
    import json
    try:
        v = json.loads(db.get_setting("lift_days", "{}") or "{}")
    except ValueError:
        v = {}
    return {"main": [int(d) for d in v.get("main", []) if 0 <= int(d) <= 6],
            "backup": [int(d) for d in v.get("backup", []) if 0 <= int(d) <= 6]}


def add_to_week(out_days, sessions, phase, cluster, fight_days, fight_weeks_out, injuries, weakest, fight_dates=()):
    """Put strength sessions on plan days. Mutates out_days (adds 'strength'). Returns (n_planned, why lines)."""
    days = [x["date"] for x in out_days]
    _CTX[days[0]] = (phase, list(injuries), list(weakest), phase == "taper" or (fight_weeks_out is not None and fight_weeks_out <= 1))
    picked = {d: c for d, c in choices().items() if d in days}
    by = {x["date"]: x for x in out_days}
    nxt = lambda d: (date.fromisoformat(d) + timedelta(days=1)).isoformat()
    gym = [s for s in sessions if s.get("kind") == "gym"]
    target = _target(phase, fight_weeks_out)
    # Days you've already lifted this week (Strength tab / Hevy) count as done sessions: A first, then B
    gym_days = {s["date"] for s in gym}
    done_days = [d for d in _lifted_days(days) if d not in gym_days]
    done_kinds = ["A", "B", "+", "+", "+", "+", "+"][:len(done_days)]
    for kind, d in zip(done_kinds, done_days):
        by[d]["strength"] = _done(kind, d)
    need = max(target - len(gym) - len(done_days), 0)
    why = []
    if gym:
        why.append(f"{len(gym)} gym session{'s' if len(gym) > 1 else ''} already in your calendar count towards {target} strength a week")
    if done_days:
        why.append(f"{len(done_days)} strength session{'s' if len(done_days) > 1 else ''} done this week")
    if not need and not picked:
        return len(gym) + len(done_days), why

    def role(d):
        w = by[d]["workout"]
        return (w or {}).get("type", "")

    hard_mt = {s["date"] for s in sessions if s["hard"]}
    long_day = next((d for d in days if role(d) in ("Long Run", "Marathon-pace Long Run")), None)
    hard_run = {d for d in days if (by[d]["workout"] or {}).get("hard") and d != long_day}

    ld = lift_days()
    wd = lambda d: date.fromisoformat(d).weekday()
    main_days = {d for d in days if wd(d) in ld["main"]}

    def pref(d):
        """Your lifting days first (Settings → Gyms), then the backup ones, then the rest."""
        if not (ld["main"] or ld["backup"]):
            return 0
        return 0 if wd(d) in ld["main"] else 1 if wd(d) in ld["backup"] else 3

    def blocked(d):
        n = nxt(d)
        after_fight = any(0 <= (date.fromisoformat(d) - date.fromisoformat(f)).days <= 3 for f in fight_dates)
        if done_days and d <= max(done_days):
            return True          # plan what's left after the session you've done
        if after_fight or fight_days.get(d) in ("rest", "race", "taper") or fight_days.get(n) in ("race",) \
                or any(s["date"] == d and s.get("kind") == "gym" for s in sessions):
            return True
        if gyms.none_on(d):
            return True          # away with no gym (adding a session yourself still works)
        if d in main_days:
            return d == long_day   # your set lifting days hold, except on the long run itself
        return d == long_day or n == long_day or n in hard_run

    no_gym = [d for d in days if d >= date.today().isoformat() and gyms.none_on(d)]
    if no_gym:
        why.append("No gym while you're away: " + ", ".join(date.fromisoformat(d).strftime("%a") for d in no_gym))

    def gap_to_long(d):
        return (date.fromisoformat(long_day) - date.fromisoformat(d)).days if long_day else 9

    light = phase == "taper" or (fight_weeks_out is not None and fight_weeks_out <= 1)
    placed = []
    # A: a hard day (quality run or hard class), else any open day
    cands = [d for d in days if not blocked(d)]
    if "A" in done_kinds:
        # A is done: B on an easier day, 2+ days after it and 2+ days before the long run
        a_day = done_days[0]
        cands_b = [d for d in cands if (date.fromisoformat(d) - date.fromisoformat(a_day)).days >= 2
                   and (gap_to_long(d) >= 2 or gap_to_long(d) < 0 or d in main_days)]
        if cands_b and "B" not in done_kinds and not light:
            placed.append(("B", min(cands_b, key=lambda d: (pref(d), 1 if d in hard_run or d in hard_mt else 0, -abs(gap_to_long(d))))))
        cands = []
    if cands:
        if cluster:
            a = min(cands, key=lambda d: (pref(d), 0 if d in hard_run else 1 if d in hard_mt else 3, abs(gap_to_long(d) - 3)))
        else:
            a = min(cands, key=lambda d: (pref(d), 2 if d in hard_run or d in hard_mt else 0, abs(gap_to_long(d) - 3)))
        placed.append(("A", a))
    # B: an easier day, 2+ days before the long run, not next to A
    if need >= 2:
        cands_b = [d for d in cands if d != placed[0][1] and abs((date.fromisoformat(d) - date.fromisoformat(placed[0][1])).days) >= 2
                   and (gap_to_long(d) >= 2 or gap_to_long(d) < 0 or d in main_days)]
        if cands_b:
            b = min(cands_b, key=lambda d: (pref(d), 1 if d in hard_run or d in hard_mt else 0, -abs(gap_to_long(d))))
            placed.append(("B", b))
    if need == 1 and light and not done_days:
        placed = [("A", placed[0][1])] if placed else []
    if not need:
        placed = []
    # Sessions you added to a day win: that kind moves there (and nothing else stays on that day)
    for d, c in sorted(picked.items()):
        if d in done_days:
            continue
        placed = [(k, x) for k, x in placed if k != c["kind"] and x != d] + [(c["kind"], d)]

    for kind, d in placed:
        mine = picked.get(d)
        s = _session(kind, phase, injuries, weakest, light=light or bool(mine and mine.get("light")), day=d,
                     hard_day=d in hard_run or d in hard_mt or d == long_day)
        if mine:
            if mine.get("light"):
                s["type"] = s["type"].split(" · ")[0] + " · short (~25 min)"
                s["duration_min"] = 25
            s["chosen"] = True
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
        if s.get("chosen"):
            s["why"] = "You added this to the day" + (". " + "; ".join(s["gym_notes"]) if s["gym_notes"] else "")
        by[d]["strength"] = s
    if placed:
        why.append(f"{len(placed)} strength session{'s' if len(placed) > 1 else ''} planned"
                   + (" (one short one for the taper)" if light else "")
                   + (f"; extra work for your weakest areas ({', '.join(_muscle_name(w) for w in weakest[:2])})"
                      if weakest and not light else ""))
    return len(placed) + len(gym) + len(done_days), why
