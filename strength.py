"""
Strength: lift log, estimated 1-rep maxes, muscle-group ratings, Apple Notes import.

Lifts with established strength standards (the barbell and bodyweight lifts
Symmetric Strength covers, see STANDARD_LIFTS) give the main ratings. Machine,
cable, dumbbell and isolation lifts carry rough standards: they are rated too,
flagged "rough", and count at ROUGH_WEIGHT in muscle-group scores, so a real
standard lift dominates whenever one trains that muscle. Lifts with no standard
at all (e.g. hanging leg raises) are logged only. Ratings compare your best
estimated 1RM for each lift (last 120 days) with approximate bodyweight-ratio
standards for men: Beginner → Novice → Intermediate → Advanced → Elite, scored
20 / 40 / 60 / 80 / 100. A muscle group's score is the average of the lifts that
train it, weighted by how much each lift works it; a group is "rough" when most
of that weight comes from rough lifts.

Estimated 1RM: Epley, weight × (1 + reps / 30), using up to 12 reps. For
bodyweight lifts (pull-ups, dips) the load is bodyweight + any added weight.
"""

import math
import re
import sqlite3
import subprocess
import sys
from datetime import date, datetime, timedelta

import database as db

LEVELS = ["Beginner", "Novice", "Intermediate", "Advanced", "Elite"]

# key: (display name, aliases, bodyweight lift?, 1RM/bodyweight standards B,N,I,A,E, {muscle: involvement})
LIFTS = {
    "squat": ("Back Squat", ["back squat", "squat", "squats", "bs"], False, (0.75, 1.25, 1.5, 2.0, 2.5),
              {"quads": 1, "glutes": .7, "hamstrings": .3, "lower_back": .3, "abs": .3}),
    "front_squat": ("Front Squat", ["front squat", "front squats", "fs"], False, (0.6, 1.0, 1.25, 1.6, 2.0),
                    {"quads": 1, "glutes": .5, "abs": .5, "upper_back": .3}),
    "deadlift": ("Deadlift", ["deadlift", "deadlifts", "conventional deadlift", "dl", "deads", "sumo deadlift"], False,
                 (1.0, 1.5, 2.0, 2.5, 3.0),
                 {"hamstrings": .8, "glutes": .8, "lower_back": 1, "traps": .5, "forearms": .4, "quads": .3}),
    "trap_bar": ("Trap Bar Deadlift", ["trap bar deadlift", "trap bar", "hex bar deadlift", "hex bar", "tbdl"], False,
                 (1.1, 1.6, 2.1, 2.6, 3.1),
                 {"quads": .6, "glutes": .8, "hamstrings": .6, "lower_back": .7, "traps": .5, "forearms": .3}),
    "rdl": ("Romanian Deadlift", ["romanian deadlift", "rdl", "rdls", "stiff leg deadlift", "sldl"], False,
            (0.75, 1.1, 1.5, 1.9, 2.3), {"hamstrings": 1, "glutes": .7, "lower_back": .6}),
    "bench": ("Bench Press", ["bench press", "bench", "bp", "flat bench"], False, (0.5, 0.8, 1.1, 1.5, 1.9),
              {"chest": 1, "triceps": .6, "shoulders": .5}),
    "smith_incline": ("Smith Incline Bench", ["smith incline bench press", "smith incline bench", "smith incline",
                                              "smith machine incline"], False, None, {"chest": .9, "shoulders": .7, "triceps": .5}),
    "incline_bench": ("Incline Bench", ["incline bench press", "incline bench", "incline press"], False,
                      (0.4, 0.65, 0.9, 1.25, 1.6), {"chest": .9, "shoulders": .7, "triceps": .5}),
    "db_bench": ("Dumbbell Bench (per hand)", ["dumbbell bench press", "db bench press", "dumbbell bench", "db bench"], False,
                 (0.2, 0.33, 0.45, 0.6, 0.75), {"chest": 1, "triceps": .5, "shoulders": .5}),
    "ohp": ("Overhead Press", ["overhead press", "ohp", "military press", "shoulder press", "press"], False,
            (0.35, 0.55, 0.75, 1.0, 1.25), {"shoulders": 1, "triceps": .6, "traps": .3, "abs": .3}),
    "push_press": ("Push Press", ["push press"], False, (0.45, 0.7, 0.95, 1.25, 1.5),
                   {"shoulders": 1, "triceps": .5, "quads": .3, "abs": .3}),
    "row": ("Barbell Row", ["barbell row", "bent over row", "bent-over row", "pendlay row", "bb row"], False,
            (0.4, 0.65, 0.9, 1.2, 1.5), {"upper_back": 1, "lats": .8, "biceps": .4, "lower_back": .3}),
    "row_db": ("Row (dumbbell/cable)", ["seated cable row", "cable row", "dumbbell row", "db row", "seated row", "row", "rows"],
               False, (0.5, 0.75, 1.05, 1.4, 1.8), {"upper_back": 1, "lats": .8, "biceps": .4}),
    "pulldown": ("Lat Pulldown", ["lat pulldown", "lat pull down", "pulldown", "pull down", "pulldowns"], False,
                 (0.5, 0.75, 1.0, 1.35, 1.7), {"lats": 1, "biceps": .5, "upper_back": .4}),
    "face_pull": ("Face Pull", ["face pulls", "face pull"], False, (0.2, 0.4, 0.6, 0.85, 1.15),
                  {"upper_back": .8, "shoulders": .6}),
    "rear_delt": ("Rear Delt Fly (machine)", ["rear delt fly", "reverse pec deck", "rear delt", "rear delts"], False,
                  (0.25, 0.5, 0.85, 1.3, 1.8), {"shoulders": .8, "upper_back": .6}),
    "db_shoulder": ("Dumbbell Shoulder Press (per hand)", ["dumbbell shoulder press", "db shoulder press", "dumbbell shoulder",
                                                           "db shoulder", "seated dumbbell press"], False,
                    (0.15, 0.25, 0.35, 0.5, 0.6), {"shoulders": 1, "triceps": .5}),
    "lat_raise": ("Lateral Raise (per hand)", ["lateral raises", "lateral raise", "lat raises", "lat raise", "side raises"], False,
                  (0.05, 0.1, 0.15, 0.2, 0.25), {"shoulders": 1}),
    "pec_fly": ("Pec Fly (machine)", ["pec fly", "pec deck", "chest fly", "machine fly", "cable fly"], False,
                (0.3, 0.6, 1.0, 1.5, 2.1), {"chest": 1, "shoulders": .3}),
    "tricep_ext": ("Overhead Tricep Extension", ["overhead tricep extensions", "overhead tricep extension", "overhead triceps extension",
                                                 "tricep extensions", "tricep extension", "triceps extension", "tricep pushdown",
                                                 "triceps pushdown", "tricep push downs", "tricep push down", "tricep pushdowns",
                                                 "cable tricep", "skull crushers", "skullcrushers", "skullcrusher"], False,
                   (0.25, 0.45, 0.7, 1.0, 1.35), {"triceps": 1}),
    "preacher_curl": ("Preacher Curl", ["preacher curls", "preacher curl"], False, (0.15, 0.3, 0.45, 0.6, 0.8),
                      {"biceps": 1, "forearms": .3}),
    "leg_curl": ("Leg Curl (machine)", ["seated leg curl", "lying leg curl", "leg curls", "leg curl", "hamstring curl"], False,
                 (0.35, 0.6, 0.9, 1.3, 1.7), {"hamstrings": 1}),
    "leg_ext": ("Leg Extension (machine)", ["leg extensions", "leg extension"], False, (0.5, 0.85, 1.25, 1.75, 2.3), {"quads": 1}),
    "calf_press": ("Calf Press (leg press)", ["calf press", "leg press calf raise"], False, (1.0, 1.75, 2.5, 3.25, 4.0),
                   {"calves": 1}),
    "cable_crunch": ("Cable Crunch", ["kneeling cable crunch", "cable crunches", "cable crunch"], False,
                     (0.3, 0.55, 0.85, 1.2, 1.6), {"abs": 1}),
    "delt_machine": ("Lateral Raise (machine)", ["lateral raise machine", "delts machine", "delt machine", "shoulder raise machine"],
                     False, (0.2, 0.4, 0.65, 1.0, 1.4), {"shoulders": 1}),
    "landmine": ("Landmine Press (plates)", ["landmine press", "landmine"], False, (0.15, 0.3, 0.45, 0.6, 0.8),
                 {"shoulders": .8, "chest": .5, "triceps": .4, "abs": .3}),
    "machine_chest": ("Chest Press (machine)", ["machine chest press", "chest press machine", "chest press"], False,
                      (0.5, 0.85, 1.25, 1.75, 2.3), {"chest": 1, "triceps": .5, "shoulders": .4}),
    "machine_shoulder": ("Shoulder Press (machine)", ["machine shoulder press", "shoulder press machine"], False,
                         (0.3, 0.55, 0.85, 1.2, 1.6), {"shoulders": 1, "triceps": .5}),
    "db_incline": ("Incline Dumbbell Press (per hand)", ["incline dumbbell press", "incline db press", "incline dumbbell bench"],
                   False, (0.18, 0.3, 0.42, 0.55, 0.7), {"chest": .9, "shoulders": .6, "triceps": .4}),
    "cable_curl": ("Cable Curl", ["cable curls", "cable curl"], False, (0.15, 0.3, 0.45, 0.6, 0.8), {"biceps": 1, "forearms": .3}),
    "hip_abductor": ("Hip Abductor (machine)", ["hip abductors", "hip abductor", "abductor"], False,
                     (0.5, 0.9, 1.4, 2.0, 2.6), {"glutes": .8}),
    "leg_raise": ("Leg Raise", ["hanging leg raises", "hanging leg raise", "leg raises", "leg raise"], True, None, {"abs": 1}),
    "pullup": ("Pull-up", ["pull ups", "pull-ups", "pullups", "pull up", "pull-up", "pullup", "chin ups", "chin-ups",
                           "chinups", "chin up", "chin-up", "chinup", "weighted pull ups", "weighted pull-ups"], True,
               (1.0, 1.15, 1.35, 1.6, 1.85), {"lats": 1, "biceps": .6, "upper_back": .5, "forearms": .3}),
    "dip": ("Dip", ["triceps dips", "tricep dips", "triceps dip", "tricep dip", "dips", "dip", "weighted dips"], True, (1.0, 1.25, 1.5, 1.8, 2.1),
            {"triceps": 1, "chest": .7, "shoulders": .4}),
    "hip_thrust": ("Hip Thrust", ["hip thrust", "hip thrusts", "barbell hip thrust", "glute bridge"], False,
                   (0.75, 1.25, 1.75, 2.5, 3.0), {"glutes": 1, "hamstrings": .4}),
    "split_squat": ("Bulgarian Split Squat (total load)", ["bulgarian split squat", "bulgarian split squats", "bss",
                                                           "split squat", "split squats", "rfess"], False,
                    (0.3, 0.5, 0.75, 1.0, 1.25), {"quads": .8, "glutes": .8, "hamstrings": .2}),
    "lunge": ("Lunge (total load)", ["walking lunges", "walking lunge", "lunges", "lunge", "reverse lunge"], False,
              (0.3, 0.5, 0.75, 1.0, 1.25), {"quads": .8, "glutes": .8}),
    "leg_press": ("Leg Press", ["leg press"], False, (1.0, 1.75, 2.5, 3.5, 4.5), {"quads": 1, "glutes": .4}),
    "calf_raise": ("Calf Raise", ["standing calf raise", "calf raises", "calf raise", "calves", "seated calf raise"], False,
                   (0.5, 1.0, 1.5, 2.0, 2.5), {"calves": 1}),
    "power_clean": ("Power Clean", ["power clean", "power cleans", "clean", "hang clean", "hang power clean"], False,
                    (0.5, 0.8, 1.1, 1.4, 1.7),
                    {"hamstrings": .5, "glutes": .6, "traps": .8, "quads": .5, "shoulders": .3}),
    "curl": ("Barbell Curl", ["barbell curl", "bicep curl", "biceps curl", "curls", "curl", "ez bar curl"], False,
             (0.2, 0.4, 0.6, 0.85, 1.1), {"biceps": 1, "forearms": .4}),
    "shrug": ("Shrug", ["shrugs", "shrug", "barbell shrug"], False, (0.75, 1.25, 1.75, 2.25, 2.75),
              {"traps": 1, "forearms": .3}),
}

# Lifts with established bodyweight standards. Every other lift with standards in LIFTS is "rough".
STANDARD_LIFTS = {"squat", "front_squat", "deadlift", "bench", "incline_bench", "ohp", "push_press",
                  "row", "pullup", "dip", "power_clean"}
ROUGH_WEIGHT = 0.5   # how much a rough lift counts in a muscle-group score vs a standard lift

MUSCLES = {
    "chest": "Chest", "shoulders": "Shoulders", "triceps": "Triceps", "biceps": "Biceps", "forearms": "Forearms",
    "traps": "Traps", "upper_back": "Upper back", "lats": "Lats", "lower_back": "Lower back", "abs": "Core",
    "glutes": "Glutes", "quads": "Quads", "hamstrings": "Hamstrings", "calves": "Calves",
}

# Longest aliases first so "front squat" wins over "squat"
_ALIASES = sorted(((a, k) for k, v in LIFTS.items() for a in v[1]), key=lambda x: -len(x[0]))


# ── Storage ───────────────────────────────────────────────────────────────────

def init_table():
    conn = db.get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS lifts (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            date       TEXT NOT NULL,
            lift_key   TEXT NOT NULL,
            weight_kg  REAL NOT NULL,      -- added weight for bodyweight lifts
            reps       INTEGER NOT NULL,
            sets       INTEGER NOT NULL DEFAULT 1,
            source     TEXT DEFAULT 'manual',
            raw        TEXT,
            UNIQUE (date, lift_key, weight_kg, reps, sets, raw)
        )""")
    # Whole workouts with their times (Hevy CSV / API), for the calendar and Outlook
    conn.execute("""
        CREATE TABLE IF NOT EXISTS strength_workouts (
            id                 TEXT PRIMARY KEY,   -- "hevy:<title>:<start>" (CSV) or "hevyapi:<id>"
            date               TEXT NOT NULL,
            start              TEXT,               -- HH:MM local
            end_time           TEXT,
            title              TEXT,
            summary            TEXT,               -- one line per exercise
            source             TEXT,
            outlook_event_id   TEXT,
            outlook_account_id INTEGER
        )""")
    conn.commit()
    conn.close()


def save_workouts(workouts):
    """Insert or refresh workouts ({id, date, start, end_time, title, summary, source}); keeps Outlook links."""
    conn = db.get_db()
    for w in workouts:
        conn.execute("""INSERT INTO strength_workouts (id, date, start, end_time, title, summary, source)
                        VALUES (:id, :date, :start, :end_time, :title, :summary, :source)
                        ON CONFLICT(id) DO UPDATE SET date=excluded.date, start=excluded.start, end_time=excluded.end_time,
                          title=excluded.title, summary=excluded.summary""", w)
    conn.commit()
    conn.close()


def delete_workout(workout_id):
    conn = db.get_db()
    conn.execute("DELETE FROM strength_workouts WHERE id = ?", (workout_id,))
    conn.commit()
    conn.close()


def get_workouts(since=None, until=None):
    conn = db.get_db()
    rows = conn.execute("SELECT * FROM strength_workouts WHERE date >= ? AND date < ? ORDER BY date, start",
                        (since or "0000", until or "9999")).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def workout_minutes(since, until):
    """{date: minutes} from workouts with real start / end times (Hevy) in [since, until)."""
    out = {}
    for w in get_workouts(since, until):
        if w.get("start") and w.get("end_time"):
            h1, m1 = map(int, w["start"].split(":"))
            h2, m2 = map(int, w["end_time"].split(":"))
            mins = h2 * 60 + m2 - h1 * 60 - m1
            if mins > 0:
                out[w["date"]] = out.get(w["date"], 0) + mins
    return out


def set_workout_event(workout_id, event_id, account_id):
    conn = db.get_db()
    conn.execute("UPDATE strength_workouts SET outlook_event_id = ?, outlook_account_id = ? WHERE id = ?",
                 (event_id, account_id, workout_id))
    conn.commit()
    conn.close()


def summarise(exercises):
    """'Deadlift (Barbell): 100 kg × 5, 100 kg × 5' lines from [(title, [(weight, reps, type)])]."""
    lines = []
    for title, sets in exercises:
        parts = []
        for w, r, kind in sets:
            if kind == "warmup":
                continue
            parts.append((f"{w:g} kg × {r}" if w else f"{r} reps") if r else (f"{w:g} kg" if w else "done"))
        if parts:
            lines.append(f"{title}: {', '.join(parts)}")
    return "\n".join(lines)


def add_sets(rows, source="manual"):
    """Insert parsed sets; duplicates (same day/lift/weight/reps/sets/line) are skipped. Returns count added."""
    conn = db.get_db()
    added = 0
    for r in rows:
        try:
            conn.execute("INSERT INTO lifts (date, lift_key, weight_kg, reps, sets, source, raw) VALUES (?,?,?,?,?,?,?)",
                         (r["date"], r["lift"], r["weight_kg"], r["reps"], r.get("sets", 1), source, r.get("raw")))
            added += 1
        except sqlite3.IntegrityError:
            pass
    conn.commit()
    conn.close()
    return added


def get_sets(days=365):
    conn = db.get_db()
    rows = conn.execute("SELECT * FROM lifts WHERE date >= date('now', ?) ORDER BY date DESC, id",
                        (f"-{days} days",)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_set(set_id):
    conn = db.get_db()
    conn.execute("DELETE FROM lifts WHERE id = ?", (set_id,))
    conn.commit()
    conn.close()


def strength_sessions(start, end):
    """Dates in [start, end) with at least one lift logged."""
    conn = db.get_db()
    rows = conn.execute("SELECT DISTINCT date FROM lifts WHERE date >= ? AND date < ?",
                        (start.isoformat(), end.isoformat())).fetchall()
    conn.close()
    return sorted(r["date"] for r in rows)


# ── Parsing ───────────────────────────────────────────────────────────────────

_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_NUM = r"(\d+(?:\.\d+)?)"
_UNIT = r"\s*(kg|kgs|lb|lbs)?"


def _parse_date(line, today):
    try:
        return _parse_date_inner(line, today)
    except ValueError:            # e.g. "60/50/50" is a rep list, not a date
        return None


def _parse_date_inner(line, today):
    s = line.strip().lower()
    m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", s)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.search(r"\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2,4}))?\b", s)
    if m and int(m[2]) <= 12:
        y = int(m[3]) if m[3] else today.year
        y = y + 2000 if y < 100 else y
        d = date(y, int(m[2]), int(m[1]))
        return d.replace(year=d.year - 1) if not m[3] and d > today + timedelta(days=1) else d
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?(?:\s+(\d{4}))?", s) \
        or re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", s)
    if m:
        a, b, y = m.groups()
        day, mon = (int(a), _MONTHS[b]) if a.isdigit() else (int(b), _MONTHS[a])
        d = date(int(y) if y else today.year, mon, day)
        return d.replace(year=d.year - 1) if not y and d > today + timedelta(days=1) else d
    return None


def _match_lift(line):
    low = re.sub(r"[^a-z0-9.,@×x+\-/ ]", " ", line.lower())
    low = re.sub(r"\s+", " ", low).strip()
    for alias, key in _ALIASES:
        m = re.match(rf"^(?:[-•*\d.)\s]*\s)?{re.escape(alias)}\b[:\-\s]*", low)
        if m:
            return key, low[m.end():]
    return None, None


def _kg(v, unit):
    v = float(v)
    return round(v * 0.4536, 1) if unit and unit.startswith("lb") else v


def _parse_sets(rest, bodyweight, default_unit):
    """List of (weight_kg, reps, sets) from the text after the lift name."""
    rest = rest.replace("×", "x")
    bw_added = 0.0
    m = re.search(r"(?:bw|bodyweight)\s*\+\s*" + _NUM + _UNIT, rest) or re.search(r"\+\s*" + _NUM + _UNIT, rest)
    if bodyweight and m:
        bw_added = _kg(m[1], m[2] or default_unit)
        rest = rest[:m.start()] + " " + rest[m.end():]
    if bodyweight and re.search(r"\b(bw|bodyweight)\b", rest):
        rest = re.sub(r"\b(bw|bodyweight)\b", " ", rest)
    out = []
    # 3x5 @ 100kg | 3x5 100kg
    for m in re.finditer(r"(\d+)\s*x\s*(\d+)\s*(?:@|at)?\s*" + _NUM + r"\s*(kg|kgs|lb|lbs)\b", rest):
        out.append((_kg(m[3], m[4]), int(m[2]), int(m[1])))
    if out:
        return out
    for m in re.finditer(r"(\d+)\s*x\s*(\d+)\s*(?:@|at)\s*" + _NUM + _UNIT, rest):
        out.append((_kg(m[3], m[4] or default_unit), int(m[2]), int(m[1])))
    if out:
        return out
    # 100kg 3x5 | 100kg x 5 | 100 x 5 x 3 | 80 x 5, 5, 4 | 60x10, 80x5
    for m in re.finditer(_NUM + _UNIT + r"\s*(?:for\s*)?(?:(\d+)\s*x\s*(\d+)|x\s*(\d+)(?:\s*x\s*(\d+))?((?:\s*[,/]\s*\d+(?!\s*(?:x|kg|lb)))*))", rest):
        w, unit = m[1], m[2] or default_unit
        if m[3]:                                    # 100kg 3x5 → sets x reps
            out.append((_kg(w, unit), int(m[4]), int(m[3])))
            continue
        reps, sets = int(m[5]), int(m[6]) if m[6] else 1
        if not m[2] and bodyweight and float(w) <= 10 and reps <= 30:
            out.append((bw_added, reps, int(float(w))))   # "pull ups 3x8" → sets x reps at bodyweight
            continue
        out.append((_kg(w, unit), reps, sets))
        for extra in re.findall(r"\d+", m[7] or ""):
            out.append((_kg(w, unit), int(extra), 1))
    if not out and bodyweight:
        m = re.search(r"(\d+)\s*x\s*(\d+)", rest) or re.search(r"^(\d+)\s*(?:reps)?$", rest.strip())
        if m:
            out.append((bw_added, int(m[2]) if m.lastindex == 2 else int(m[1]), int(m[1]) if m.lastindex == 2 else 1))
    return [(w, r, s) for w, r, s in out if 0 < r <= 50 and 0 < s <= 20 and 0 <= w <= 500]


def _num_list(cell):
    """'80,110,110' → [80, 110, 110]; '6 wait 1 ,5, 5' → [6, 5, 5]; '4+1' → [4]; 'bw' → ['bw']."""
    out = []
    for part in re.split(r"[,;/]", cell or ""):
        part = part.strip().lower()
        if not part:
            continue
        if re.match(r"^(bw|bodyweight)\b", part):
            out.append("bw")
            continue
        m = re.match(r"^(\d+(?:\.\d+)?)", part)      # first number; "4+1" and "6 wait 1" count the first set
        if m:
            out.append(float(m[1]))
    return out


_BAND = re.compile(r"\b(blue|red|green|black|purple|yellow|orange|band|assisted)\b", re.I)


def _groups(seg):
    """Number groups in a cell segment: '10/7.5/7.5 10/9/8' → [{vals:[10,7.5,7.5]}, {vals:[10,9,8]}],
    with a 'kg'/'lb' tag, 'bw', and an 'x3' sets multiplier picked out."""
    seg = re.sub(r"\d+(?:\.\d+)?\s*(?:degrees|deg|°)", " ", seg, flags=re.I)     # incline angle
    sets_mult = None
    m = re.search(r"(?:^|\s)x\s*(\d+)\b|\b(\d+)\s*x\s*(\d+)\b", seg, re.I)
    out = []
    if m and m[1]:
        sets_mult = int(m[1]); seg = seg[:m.start()] + " " + seg[m.end():]
    elif m and float(m[2]) > 30:              # "45 x3" → 45 kg, 3 sets
        sets_mult = int(m[3])
        seg = seg[:m.start()] + f" {m[2]} " + seg[m.end():]
    elif m:                                   # "12x3" → 12 reps × 3 sets
        out.append({"vals": [float(m[2])], "tag": "reps"}); sets_mult = int(m[3])
        seg = seg[:m.start()] + " " + seg[m.end():]
    for g in re.finditer(r"(bw|bodyweight)|((?:\d+(?:\.\d+)?)?(?:\s*/\s*\d+(?:\.\d+)?)*)\s*(kg|kgs|lbs?)?", seg, re.I):
        if g[1]:
            out.append({"vals": ["bw"], "tag": "weight"})
            continue
        if not g[2] or not re.search(r"\d", g[2]):
            continue
        vals = [float(v) for v in re.split(r"\s*/\s*", g[2].strip().strip("/")) if v]
        out.append({"vals": vals, "tag": "weight" if g[3] else None, "unit": "lb" if g[3] and g[3].lower().startswith("lb") else None})
    return out, sets_mult


def _repsy(vals):
    """How much a list of numbers looks like reps (higher = more)."""
    if any(v == "bw" for v in vals):
        return -9
    if any(v != int(v) or v > 30 or v < 1 for v in vals):
        return -5
    common = sum(1 for v in vals if v in (5, 6, 8, 10, 12, 15)) / len(vals)
    same = 0.5 if len(set(vals)) == 1 and len(vals) > 1 else 0
    low = 0.5 if sum(vals) / len(vals) <= 15 else 0
    return common + same + low


def _normalise_cell(text):
    """Comma lists → slash lists, drop rest-pause extras ('6 wait 1', '4+1') and notes."""
    t = re.sub(r"\bwait\s*\d+", " ", text, flags=re.I)
    t = re.sub(r"(\d)\s*\+\s*\d+(?!\s*(?:kg|lb))", r"\1", t, flags=re.I)
    t = re.sub(r"\(\s*heavy bar\s*\)|\(.*?lbs?\)", " ", t, flags=re.I)
    t = re.sub(r"(\d)\s*,\s*(?=\d)", r"\1/", t)
    return re.sub(r"\s+", " ", t).strip()


def _parse_cell(cell, bodyweight, default_unit, hint_kg=None):
    """One person's cell from a shared table, e.g. '28 12/10/5', '8/12/12 60/50/50', '12/10/10 bw',
    '12.5 12x3', '15.5kg 12/11/8'. Segments split by '|' or wide gaps are separate entries.
    Band-assisted entries are skipped."""
    out = []
    for seg in re.split(r"\||\s{3,}", cell or ""):
        if not seg.strip() or _BAND.search(seg):
            continue
        groups, mult = _groups(seg)
        if not groups:
            continue
        untagged = [g for g in groups if not g["tag"]]
        if len(untagged) >= 4 and len(untagged) % 2 == 0 and len(untagged) == len(groups):
            # "60/55/50 12/6/12 35/55/55 12/12/10" → two entries written one after the other
            for i in range(0, len(untagged), 2):
                out += _parse_cell(" ".join("/".join(f"{v:g}" for v in g["vals"]) for g in untagged[i:i + 2]),
                                   bodyweight, default_unit, hint_kg)
            continue
        weights = next((g for g in groups if g["tag"] == "weight"), None)
        reps = next((g for g in groups if g["tag"] == "reps"), None)
        rest = [g for g in groups if g is not weights and g is not reps]
        if reps is None and rest:
            if weights is not None:
                reps = max(rest, key=lambda g: _repsy(g["vals"]))
            elif len(rest) >= 2:
                a, b = rest[0], rest[1]
                ra, rb = _repsy(a["vals"]), _repsy(b["vals"])
                if ra == rb and hint_kg:      # tie: the one nearer the other lifter's weight is the weight
                    ma, mb = (sum(g["vals"]) / len(g["vals"]) for g in (a, b))
                    reps = b if abs(ma - hint_kg) < abs(mb - hint_kg) else a
                else:
                    reps = a if ra > rb else b
            elif bodyweight:
                reps = rest[0]
            elif _repsy(rest[0]["vals"]) > 0 and len(rest[0]["vals"]) > 1:
                continue                      # reps only, no weight
        if reps is None:
            continue
        if weights is None:
            others = [g for g in groups if g is not reps]
            weights = others[0] if others else ({"vals": ["bw"]} if bodyweight else None)
        if weights is None or _repsy(reps["vals"]) < 0:
            continue
        unit = weights.get("unit") or default_unit
        for i, r in enumerate(reps["vals"]):
            w = weights["vals"][min(i, len(weights["vals"]) - 1)]
            out.append((0.0 if w == "bw" else _kg(w, unit), int(r), mult or 1))
    return [(w, r, n) for w, r, n in out if 0 < r <= 50 and w <= 500]


def _hint_kg(cell):
    m = re.search(r"(\d+(?:\.\d+)?)\s*kg", cell or "", re.I)
    return float(m[1]) if m else None


def _lift_in(name):
    """Lift key for a table's movement name, matching an alias anywhere in it."""
    key, _ = _match_lift(name + " ")
    if key:
        return key
    low = " " + re.sub(r"[^a-z ]", " ", name.lower()) + " "
    low = re.sub(r"\s+", " ", low)
    for alias, k in _ALIASES:
        if f" {alias} " in low or (len(alias) > 4 and f" {alias}" in low):
            return k
    return None


def lift_for_name(name):
    """Lift key for any exercise name (app exports, Garmin), or None."""
    return match_exercise(name) or _lift_in(name or "")


def _parse_table_row(cols, default_unit, bodyweight):
    """Columns [movement, weight(s), reps] → list of (weight_kg, reps, sets)."""
    weights_cell, reps_cell = (cols + ["", ""])[1:3]
    unit = "lb" if re.search(r"\blbs?\b", weights_cell) and not re.search(r"\d\s*kg|\(\s*\d+(?:\.\d+)?\s*lbs?\)", weights_cell) else default_unit
    weights = _num_list(re.sub(r"\(.*?\)", "", weights_cell))      # "138.35 (305lbs)" → 138.35
    reps = [int(r) for r in _num_list(reps_cell) if r != "bw"]
    if not reps:
        return []
    if not weights:
        if not bodyweight:
            return []
        weights = ["bw"]
    out = []
    for i, r in enumerate(reps):
        w = weights[min(i, len(weights) - 1)]
        out.append((0.0 if w == "bw" else _kg(w, unit), r, 1))
    return out


def _rejoin_cells(text):
    """Some copy routes put each table cell on its own line. If there's a table
    header like that (Movement / Weight / Reps, or @Max / @Sam), glue each
    movement and the cells after it back into one tab-separated row."""
    lines = []
    for ln in text.splitlines():
        t = ln.strip()
        if re.fullmatch(r"\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?", t):
            continue                                   # markdown table separator row
        if t.startswith("|") and t.endswith("|") and t.count("|") >= 3:
            ln = "\t".join(c.strip() for c in t[1:-1].split("|"))   # markdown row → tabs
        lines.append(ln)
    if any("\t" in ln for ln in lines):
        return "\n".join(lines)
    out, i, ncols = [], 0, None
    while i < len(lines):
        ln = lines[i].strip()
        low = ln.lower()
        if low.startswith(("movement", "exercise")) and i + 2 < len(lines) and "weight" in lines[i + 1].lower() \
                and "rep" in lines[i + 2].lower():
            out.append("\t".join(x.strip() for x in lines[i:i + 3])); ncols = 3; i += 3
            continue
        if ln.startswith("@"):
            j = i
            while j < len(lines) and lines[j].strip().startswith("@"):
                j += 1
            if j - i >= 1 and not re.search(r"\d", " ".join(lines[i:j])):
                out.append("\t" + "\t".join(x.strip() for x in lines[i:j])); ncols = j - i + 1; i = j
                continue
        if ncols and ln and not re.search(r"\d", ln) and _lift_in(ln) and i + 1 < len(lines) \
                and re.search(r"\d|\bbw\b", " ".join(lines[i + 1:i + ncols]), re.I):
            cells = [x.strip() for x in lines[i + 1:i + ncols]]
            out.append("\t".join([ln] + cells)); i += ncols
            continue
        out.append(lines[i]); i += 1
    return "\n".join(out)


def parse_text(text, default_date=None, default_unit="kg", person=None):
    """Parse free-form workout notes. Date lines set the date for the lines below
    them; lines starting with a known lift name become sets. Tables pasted from
    Notes work too: 'Movement / Weight / Reps' columns, or a shared table with a
    column per person ('@Max  @Sam') — then only `person`'s column is read.
    Returns (rows, skipped_lines)."""
    today = date.today()
    current = default_date or today
    rows, skipped = [], []
    person_col = person_idx = None
    person = (person or db.get_setting("lifter_name", "") or "").strip().lower()
    text = (text or "").replace("\u00a0", " ").replace("\u2028", "\n").replace("\r\n", "\n")
    for raw in _rejoin_cells(text).splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.search(r"weight\s*/\s*lbs?\b|\(lbs?\)", line, re.I) and re.search(r"movement|exercise", line, re.I):
            default_unit = "lb"
        elif re.search(r"weight\s*/\s*kg\b", line, re.I):
            default_unit = "kg"
        # Shared table header: "@Max  @Sam" (tabs or not) → read your column (the first if no name is set)
        names = re.findall(r"@\s*([A-Za-z]+)", raw)
        if names and not re.search(r"\d", raw):
            idx = next((i for i, n in enumerate(names) if n.lower().startswith(person)), None) if person else 0
            person_col = (idx + 1) if idx is not None else None
            person_idx = idx
            continue
        if person_col is not None and "\t" in raw:
            cols = [c.strip() for c in raw.split("\t")]
            key = _lift_in(cols[0]) if cols and cols[0] else None
            if not key:
                if cols[0] and len(cols) > 1 and any(re.search(r"\d", c) for c in cols[1:]):
                    skipped.append(line)
                continue
            cell = cols[person_col] if person_col < len(cols) else ""
            hint = next((_hint_kg(c) for i, c in enumerate(cols[1:], 1) if i != person_col and _hint_kg(c)), None)
            sets = _parse_cell(cell, LIFTS[key][2], default_unit, hint)
            if sets:
                for w, r, n in sets:
                    rows.append({"date": current.isoformat(), "lift": key, "weight_kg": w, "reps": r, "sets": n,
                                 "raw": f"{cols[0][:60]}|{cell[:120]}#{len(rows)}"})
            elif cell.strip():
                skipped.append(f"{cols[0]}: {cell}")
            continue
        if "\t" not in raw and re.search(r"\d|\bbw\b", line, re.I):
            # Pasted without tabs: "<movement> <numbers…>". Movement = text before the first number.
            m = re.search(r"\d|\bbw\b|\bbodyweight\b", line, re.I)
            name, rest = line[:m.start()], line[m.start():]
            key = _lift_in(name) if name.strip() else None
            if key and person_col is not None:
                if person_idx and person_idx > 0:
                    # Drop the other people's cells in front ("12 x 28kg", "11 x bw - 15", "12x 45 (2legs)")
                    for _ in range(person_idx):
                        rest = re.sub(r"^\s*\d+\s*x\s*(?:bw|bodyweight|\d+(?:\.\d+)?\s*(?:kg|lbs?)?)"
                                      r"(?:\s*[-+]\s*\d+(?:\.\d+)?\s*(?:kg)?(?:\s*bar)?)?(?:\s*\(.*?\)|\s*1\s*leg)?",
                                      "", rest, count=1, flags=re.I)
                if not re.search(r"\d|\bbw\b", rest, re.I):
                    continue                      # only the other person's numbers on this row
                sets = _parse_cell(_normalise_cell(rest), LIFTS[key][2], default_unit)
            elif key:
                sets = _parse_sets(_match_lift(line)[1] or "", LIFTS[key][2], default_unit) if _match_lift(line)[0] == key else []
                if not sets:
                    sets = _parse_cell(_normalise_cell(rest), LIFTS[key][2], default_unit)
            else:
                sets = None
            if key and sets:
                for w, r, n in sets:
                    rows.append({"date": current.isoformat(), "lift": key, "weight_kg": w, "reps": r, "sets": n,
                                 "raw": f"{name.strip()[:60]}|{rest[:120]}#{len(rows)}"})
                continue
            if key:
                skipped.append(line)
                continue
        # Table layout (pasted from Notes/a spreadsheet): Movement <tab> Weight <tab> Reps
        cols = [c.strip() for c in re.split(r"\t|\s{3,}", raw.strip())]
        if len(cols) >= 2 and any(re.search(r"\d|\bbw\b", c, re.I) for c in cols[1:]):
            key = _lift_in(cols[0])
            if key:
                sets = _parse_table_row(cols, default_unit, LIFTS[key][2])
                if sets:
                    for w, r, n in sets:
                        rows.append({"date": current.isoformat(), "lift": key, "weight_kg": w, "reps": r, "sets": n,
                                     "raw": f"{line[:180]}#{len(rows)}"})
                else:
                    skipped.append(line)
                continue
        key, rest = _match_lift(line)
        if not key:
            d = _parse_date(line, today)
            if d:
                current = d
            elif re.search(r"\d", line):
                skipped.append(line)
            continue
        d = _parse_date(rest, today) if re.search(r"\d{4}-\d\d-\d\d", rest) else None
        sets = _parse_sets(rest, LIFTS[key][2], default_unit)
        if not sets:
            if re.search(r"\d", line):           # a movement with no numbers is just an empty row
                skipped.append(line)
            continue
        for w, r, s in sets:
            rows.append({"date": (d or current).isoformat(), "lift": key, "weight_kg": w, "reps": r, "sets": s, "raw": line[:200]})
    return rows, skipped


# ── CSV import (Hevy / Strong) ────────────────────────────────────────────────
# Hevy:   title,start_time,end_time,description,exercise_title,superset_id,exercise_notes,
#         set_index,set_type,weight_kg,reps,distance_km,duration_seconds,rpe
# Strong: Date,Workout Name,Duration,Exercise Name,Set Order,Weight,Reps,Distance,Seconds,Notes,Workout Notes,RPE

_EQUIP = {"trap bar": "trap_bar", "hex bar": "trap_bar"}


def match_exercise(name):
    """Lift key for an app exercise name like 'Squat (Barbell)' or 'Deadlift (Trap bar)', or None."""
    low = (name or "").lower().strip()
    for word, key in _EQUIP.items():
        if word in low and "deadlift" in low or low.startswith(word):
            return key
    if "dumbbell" in low and "bench" in low:
        return "db_bench"
    base = re.sub(r"\(.*?\)", "", low).strip()
    base = re.sub(r"\s+", " ", base.replace("-", " "))
    for alias, key in _ALIASES:
        a = alias.replace("-", " ")
        if base == a or base == a + "s" or base.startswith(a + " "):
            return key
    return None


def _date_from(value):
    v = (value or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d %b %Y, %H:%M", "%d %b %Y %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    d = _parse_date(v, date.today())
    if not d:
        raise ValueError(f"Unrecognised date: {v}")
    return d


def parse_csv(text):
    """Rows from a Hevy or Strong CSV export. Returns (rows, unknown exercise names, format)."""
    import csv
    import io
    text = text.lstrip("\ufeff")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    cols = {c.strip().lower(): c for c in (reader.fieldnames or [])}
    if "exercise_title" in cols:
        fmt, ex, dt, w, reps, kind = "hevy", cols["exercise_title"], cols["start_time"], cols.get("weight_kg"), cols.get("reps"), cols.get("set_type")
        unit = "kg"
        if not w and cols.get("weight_lbs"):
            w, unit = cols["weight_lbs"], "lb"
    elif "exercise name" in cols:
        fmt, ex, dt, w, reps, kind = "strong", cols["exercise name"], cols["date"], cols.get("weight"), cols.get("reps"), None
        unit = "kg"
    else:
        raise ValueError("This doesn't look like a Hevy or Strong export (no exercise column found).")
    rows, unknown = [], set()
    for r in reader:
        key = lift_for_name(r.get(ex))
        if not key:
            if r.get(ex):
                unknown.add(r[ex])
            continue
        if kind and (r.get(kind) or "").lower() == "warmup":
            continue
        try:
            n = int(float(r.get(reps) or 0))
            weight = _kg(r.get(w) or 0, unit)
        except ValueError:
            continue
        if n <= 0:
            continue
        rows.append({"date": _date_from(r.get(dt)).isoformat(), "lift": key, "weight_kg": weight, "reps": n, "sets": 1,
                     "raw": f"{fmt}:{r.get(ex)}:{r.get(cols.get('set_index') or cols.get('set order') or '', '')}:{r.get(dt)}"})
    return rows, sorted(unknown), fmt


def workouts_from_csv(text):
    """Whole workouts (title, start/end, every exercise) from a Hevy CSV export; [] for other formats."""
    import csv
    import io
    text = text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(text))
    if "exercise_title" not in [c.strip().lower() for c in (reader.fieldnames or [])]:
        return []
    by = {}
    for r in reader:
        r = {k.strip().lower(): v for k, v in r.items() if k}
        key = (r.get("title") or "Workout", r.get("start_time") or "")
        w = by.setdefault(key, {"end": r.get("end_time") or "", "ex": {}})
        try:
            wt = float(r.get("weight_kg") or 0)
            reps = int(float(r.get("reps") or 0))
        except ValueError:
            wt, reps = 0, 0
        w["ex"].setdefault(r.get("exercise_title") or "?", []).append((wt, reps, (r.get("set_type") or "normal").lower()))
    out = []
    for (title, start), w in by.items():
        try:
            st = _datetime_from(start)
        except ValueError:
            continue
        try:
            en = _datetime_from(w["end"])
        except ValueError:
            en = None
        out.append({"id": f"hevy:{title}:{start}", "date": st.date().isoformat(), "start": st.strftime("%H:%M"),
                    "end_time": en.strftime("%H:%M") if en and en > st else None, "title": title,
                    "summary": summarise(list(w["ex"].items())), "source": "hevy"})
    return out


def _datetime_from(value):
    v = (value or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d %b %Y, %H:%M", "%d %b %Y %H:%M"):
        try:
            return datetime.strptime(v, fmt)
        except ValueError:
            pass
    raise ValueError(f"Unrecognised date and time: {v}")


# ── Apple Notes (macOS only) ──────────────────────────────────────────────────

def apple_notes_available():
    return sys.platform == "darwin"


def read_apple_note(name):
    """(text, modified date) of the note with this name, via AppleScript."""
    if not apple_notes_available():
        raise RuntimeError("Apple Notes import only works when the app runs on a Mac. Paste the note text instead.")
    esc = name.replace("\\", "\\\\").replace('"', '\\"')
    script = (f'tell application "Notes"\n set n to first note whose name is "{esc}"\n'
              f' return (body of n) & "\\n@@MOD@@" & ((modification date of n) as «class isot» as string)\nend tell')
    res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        raise RuntimeError(f"Couldn't read the note \"{name}\": {res.stderr.strip() or 'not found'}. "
                           "Check the name, and allow the app to control Notes if macOS asks.")
    body, _, mod = res.stdout.rpartition("\n@@MOD@@")
    # Notes bodies are HTML: turn block tags into line breaks, drop the rest
    text = re.sub(r"(?i)<br\s*/?>|</(div|p|li|h\d)>", "\n", body)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    try:
        modified = datetime.fromisoformat(mod.strip()[:19]).date()
    except ValueError:
        modified = None
    return text, modified


# ── Ratings ───────────────────────────────────────────────────────────────────

def bodyweight():
    w = db.get_weights(days=60)
    return w[-1]["weight_kg"] if w else None


# Standards in LIFTS are × bodyweight for an adult man of REF_BW kg. For anyone else they're
# rescaled so equal DOTS points (the powerlifting score that compares bodyweights and sexes) mean
# equal strength, then eased by the usual junior / masters age coefficients (McCulloch / Foster).
REF_BW = 80.0
DOTS_COEF = {"male": (-0.000001093, 0.0007391293, -0.1918759221, 24.0900756, -307.75076),
             "female": (-0.0000010706, 0.0005158568, -0.1126655495, 13.6175032, -57.96288)}
AGE_COEF = [(14, 1.23), (16, 1.13), (18, 1.06), (20, 1.03), (23, 1.0), (40, 1.0), (45, 1.06), (50, 1.13),
            (55, 1.23), (60, 1.36), (65, 1.51), (70, 1.72), (75, 1.92), (80, 2.17)]


def profile():
    """{"sex": "male"|"female", "age": int|None} from Settings → About you."""
    sex = db.get_setting("sex", "male") or "male"
    born = db.get_setting("birth_date", "")
    age = None
    if born:
        b, t = date.fromisoformat(born), date.today()
        age = t.year - b.year - ((t.month, t.day) < (b.month, b.day))
    return {"sex": sex if sex in DOTS_COEF else "male", "age": age, "birth_date": born}


def _dots_poly(bw, sex):
    a, b, c, d, e = DOTS_COEF[sex]
    bw = max(40.0, min(bw, 210.0 if sex == "male" else 150.0))     # the formula's valid range
    return a * bw ** 4 + b * bw ** 3 + c * bw ** 2 + d * bw + e


def age_factor(age):
    """How much more a lift is worth at this age (1.0 from 23 to 40)."""
    if age is None:
        return 1.0
    pts = AGE_COEF
    if age <= pts[0][0]:
        return pts[0][1]
    for (a0, f0), (a1, f1) in zip(pts, pts[1:]):
        if age <= a1:
            return f0 + (f1 - f0) * (age - a0) / (a1 - a0)
    return pts[-1][1]


def standard_bw(bw, bodyweight_lift=False, who=None):
    """The bodyweight the × bodyweight standards are multiplied by, for your weight, sex and age.
    Bodyweight lifts (pull-ups, dips) already carry your weight, so only sex and age change them."""
    who = who or profile()
    sex = who["sex"]
    if bodyweight_lift:
        base = bw * _dots_poly(bw, sex) / _dots_poly(bw, "male")
    else:
        base = REF_BW * _dots_poly(bw, sex) / _dots_poly(REF_BW, "male")
    return base / age_factor(who["age"])


def e1rm(weight, reps):
    return weight * (1 + min(reps, 12) / 30) if reps > 1 else weight


def _score(ratio, stds):
    """0–100 from a 1RM/bodyweight ratio: 20 per level, linear in between. Rounded down: just short of a level isn't that level."""
    if ratio <= 0:
        return 0
    if ratio < stds[0]:
        return int(20 * ratio / stds[0])
    for i in range(len(stds) - 1):
        if ratio < stds[i + 1]:
            return int(20 * (i + 1) + 20 * (ratio - stds[i]) / (stds[i + 1] - stds[i]))
    return 100


def level_for(score):
    if score < 20:
        return "Untrained"
    return LEVELS[min(int(score // 20) - 1, 4)]


def _group_lifts(m, lifts, total):
    """The rated lifts behind muscle group m, biggest influence first (share = % of the group score)."""
    out = []
    for k, x in lifts.items():
        if m in LIFTS[k][4] and "score" in x:
            w = LIFTS[k][4][m] * (ROUGH_WEIGHT if x["rough"] else 1)
            out.append({"name": x["name"], "level": x["level"], "score": x["score"], "rough": x["rough"],
                        "best_set": x["best_set"], "share": round(100 * w / total)})
    return sorted(out, key=lambda l: -l["share"])


def suggest_lifts(m, logged, n=2):
    """Lifts with an established standard that work muscle m hard (≥ 0.5) and you haven't logged lately,
    to rate a muscle with no data or only rough data. With no data at all, a rough-standard lift will do."""
    opts = [(k, v) for k, v in LIFTS.items() if v[3] and v[4].get(m, 0) >= 0.5 and k not in logged]
    std = [o for o in opts if o[0] in STANDARD_LIFTS]
    pick = std or (opts if not any(m in LIFTS[k][4] and "score" in x for k, x in logged.items()) else [])
    return [v[0] for k, v in sorted(pick, key=lambda o: -o[1][4][m])[:n]]


def ratings(days=120):
    bw = bodyweight()
    sets = [s for s in get_sets(days=days)]
    lifts = {}
    for s in sets:
        key = s["lift_key"]
        if key not in LIFTS:
            continue
        name, _, is_bw, stds, _ = LIFTS[key]
        if is_bw and not bw:
            continue
        load = (bw + s["weight_kg"]) if is_bw else s["weight_kg"]
        est = e1rm(load, s["reps"])
        cur = lifts.get(key)
        if not cur or est > cur["e1rm"]:
            best = (f"BW × {s['reps']}" if not s["weight_kg"] else f"BW + {s['weight_kg']:g} kg × {s['reps']}") if is_bw \
                else f"{s['weight_kg']:g} kg × {s['reps']}"
            lifts[key] = {"key": key, "name": name, "e1rm": round(est, 1), "best_set": best,
                          "date": s["date"], "bodyweight_lift": is_bw}
    who = profile()
    for key, x in lifts.items():
        stds = LIFTS[key][3]
        x["standard"] = key in STANDARD_LIFTS
        x["rough"] = bool(stds) and not x["standard"]
        if bw and stds:
            sbw = standard_bw(bw, LIFTS[key][2], who)      # your weight, sex and age
            x["ratio"] = round(x["e1rm"] / bw, 2)
            x["score"] = _score(x["e1rm"] / sbw, stds)
            x["level"] = level_for(x["score"])
            nxt = next((i for i, v in enumerate(stds) if x["e1rm"] / sbw < v), None)
            if nxt is not None:
                target = stds[nxt] * sbw
                x["next"] = {"level": LEVELS[nxt], "e1rm": round(target, 1), "gap": round(target - x["e1rm"], 1)}
        x["standards_kg"] = [round(v * standard_bw(bw, LIFTS[key][2], who), 1) for v in stds] if bw and stds else None

    groups = {}
    for m, label in MUSCLES.items():
        # (score, weight, is_rough) for each rated lift that works this muscle
        contrib = [(x["score"], LIFTS[k][4][m] * (ROUGH_WEIGHT if x["rough"] else 1), x["rough"])
                   for k, x in lifts.items() if m in LIFTS[k][4] and "score" in x]
        total = sum(w for _, w, _ in contrib)
        # Only rate a group when rated lifts work it meaningfully (e.g. squats alone don't rate your core)
        if contrib and total >= 0.5:
            score = round(sum(s * w for s, w, _ in contrib) / total)
            rough_share = sum(w for _, w, r in contrib if r) / total
            groups[m] = {"key": m, "name": label, "score": score, "level": level_for(score),
                         "rough": rough_share > 0.5,
                         "lifts": _group_lifts(m, lifts, total)}
        else:
            groups[m] = {"key": m, "name": label, "score": None, "level": "No data", "rough": False, "lifts": []}
    for m, g in groups.items():
        g["suggest"] = suggest_lifts(m, lifts) if g["score"] is None or g["rough"] else []
    rated = [g for g in groups.values() if g["score"] is not None]
    overall = round(sum(g["score"] for g in rated) / len(rated)) if rated else None
    weakest = sorted(rated, key=lambda g: g["score"])[:3]
    return {"bodyweight": bw, "profile": who, "lifts": sorted(lifts.values(), key=lambda x: -(x.get("score") or 0)),
            "groups": groups, "overall": overall, "overall_level": level_for(overall) if overall is not None else None,
            "weakest": [g["key"] for g in weakest], "untested": [g["name"] for g in groups.values() if g["score"] is None],
            "days": days}


def lift_catalog():
    return [{"key": k, "name": v[0], "bodyweight": v[2], "standard": k in STANDARD_LIFTS} for k, v in LIFTS.items()]


# ── Progression targets ───────────────────────────────────────────────────────
# Double progression: stay at a weight and add reps until you reach the top of the
# rep range, then add the smallest sensible jump and drop back to the bottom.
# Missing the bottom of the range two sessions running backs off 10 %. When the plan
# asks for a different rep range from what you've been doing, the weight comes from
# your estimated 1RM instead (Epley, 5 % in reserve).

LOWER_BARBELL = {"squat", "front_squat", "deadlift", "trap_bar", "rdl", "hip_thrust", "leg_press", "calf_press", "shrug"}
NO_TARGET = re.compile(r"single[- ]leg|glute bridge|isometric|med[- ]ball|box jump|copenhagen|pallof|nordic|neck|tibialis",
                       re.I)


def parse_dose(dose):
    """'4 × 3–5, heavy' → (4, 3, 5); '3 × 8 each leg' → (3, 8, 8); timed or distance doses → None."""
    m = re.match(r"\s*(\d+)\s*[×x]\s*(\d+)(?:\s*[–-]\s*(\d+))?(?![\d.])(?!\s*(?:s|m|sec|secs|min|mins)\b)", dose or "")
    if not m:
        return None
    lo = int(m[2])
    return int(m[1]), lo, int(m[3] or lo)


def _step(key, weight):
    name = LIFTS[key][0].lower()
    if "per hand" in name or "dumbbell" in name:
        return 2.0
    if "machine" in name:
        return 5.0
    if key in LOWER_BARBELL and weight >= 80:
        return 5.0
    return 2.5


def _round_to(w, step, down=False):
    q = w / step
    return max(0.0, (math.floor(q) if down else round(q)) * step)


def _range_for(reps):
    return (3, 5) if reps <= 5 else (6, 8) if reps <= 8 else (8, 12) if reps <= 12 else (12, 20)


def _history(days=120):
    """{lift: [(date, [(weight, reps, sets)])]} newest session first."""
    out = {}
    for s in get_sets(days=days):          # newest first
        if s["lift_key"] not in LIFTS:
            continue
        sess = out.setdefault(s["lift_key"], [])
        if not sess or sess[-1][0] != s["date"]:
            sess.append((s["date"], []))
        sess[-1][1].append((s["weight_kg"], s["reps"], s["sets"] or 1))
    return out


def _top(rows):
    w = max(r[0] for r in rows)
    at = [r for r in rows if r[0] == w]
    return w, max(r[1] for r in at), sum(r[2] for r in at)


def _target(key, sessions, bw, dose=None):
    name, _, is_bw, _, _ = LIFTS[key]
    if is_bw and not bw:
        bw = 0
    day, rows = sessions[0]
    w, reps, n_sets = _top(rows)
    parsed = parse_dose(dose) if dose else None
    sets, lo, hi = parsed if parsed else (max(n_sets, 1), *_range_for(reps))
    step = _step(key, w)
    load = lambda x: x + bw if is_bw else x
    recent = [r for d, rr in sessions if (date.fromisoformat(day) - date.fromisoformat(d)).days <= 42 for r in rr]
    best = max(e1rm(load(r[0]), r[1]) for r in recent)
    if parsed and not lo - 1 <= reps <= hi + 2:
        t_w = _round_to(best / (1 + lo / 30) * 0.95 - (bw if is_bw else 0), step, down=True)
        t_r, rule = lo, f"new rep range: from your estimated 1RM ({best:.0f} kg)"
    elif not parsed and reps < lo - 1:          # a heavy single: more reps at that weight can't be done yet
        t_w = _round_to(best / (1 + lo / 30) * 0.95 - (bw if is_bw else 0), step, down=True)
        t_r, rule = lo, f"lighter for {lo} reps, from your estimated 1RM ({best:.0f} kg)"
    elif reps >= hi:
        t_w = _round_to(w + step, step) if w % step == 0 else w + step
        t_r, rule = lo, f"you hit {reps} reps at {w:g} kg: add {t_w - w:g} kg" if w or not is_bw else f"you hit {reps} reps at bodyweight: add {t_w:g} kg"
    elif reps < lo and len(sessions) > 1 and _top(sessions[1][1])[1] < lo and _top(sessions[1][1])[0] >= w:
        t_w, t_r, rule = _round_to(w * 0.9, step, down=True), lo, f"short of {lo} reps twice: back off 10 %"
    else:
        t_w, t_r, rule = w, max(lo, min(reps + 1, hi)), "same weight, one more rep"
    t_w = max(t_w, 0.0)
    shown = (f"BW + {t_w:g} kg" if t_w else "BW") if is_bw else f"{t_w:g} kg"
    return {"key": key, "name": name, "e1rm": round(best, 1),
            "last": {"date": day, "weight_kg": w, "reps": reps, "sets": n_sets},
            "target": {"weight_kg": t_w, "reps": t_r, "sets": sets, "rep_range": [lo, hi], "text": f"{shown} × {t_r}"},
            "rule": rule}


def targets(days=120):
    """Next-session target for every lift trained in the last `days` days, most recent first."""
    hist, bw = _history(days), bodyweight()
    out = [_target(k, s, bw) for k, s in hist.items()]
    return sorted(out, key=lambda t: t["last"]["date"], reverse=True)


def targets_for_exercises(exercises, days=120):
    """Adds 'lift' and 'target' to plan exercises ({name, dose}) that match a lift you've logged."""
    hist, bw = None, None
    for ex in exercises:
        if "lift" in ex:                 # the plan says which lift it logs as (None = no target)
            key = ex["lift"]
        elif NO_TARGET.search(ex["name"]):
            continue
        else:
            key = lift_for_name(ex["name"])
        if not key or not parse_dose(ex.get("dose")):
            continue
        if hist is None:
            hist, bw = _history(days), bodyweight()
        if key in hist:
            ex["lift"] = key
            ex["target"] = _target(key, hist[key], bw, ex["dose"])
    return exercises


_t = _target("deadlift", [("2026-01-05", [(120.0, 2, 1), (140.0, 1, 1)])], 80)["target"]
assert _t["weight_kg"] == 120 and _t["reps"] == 3                                        # never 3 reps at a one-rep best
assert _score(1.99, [1, 2, 3, 4, 5]) == 39 and _score(2, [1, 2, 3, 4, 5]) == 40
assert "bodyweight" in _target("dip", [("2026-01-05", [(0.0, 12, 3)])], 80)["rule"]

# Self-checks: an 80 kg man under 40 is the reference; lighter / female / older lifters need less.
_ref = {"sex": "male", "age": 30}
assert abs(standard_bw(80, who=_ref) - 80) < 1e-6
assert standard_bw(60, who=_ref) < 60 * 1.1 and standard_bw(100, who=_ref) < 100
assert standard_bw(80, who={"sex": "female", "age": 30}) < 60
assert standard_bw(80, who={"sex": "male", "age": 60}) < 60 and age_factor(30) == 1.0
