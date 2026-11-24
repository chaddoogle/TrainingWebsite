"""
Quality-session rotation: every intensity at least once every ~14 days.

Types (each a different heart-rate range / system):
  speed      hills, strides, sprints (neuromuscular)        — e.g. club hill sprints
  vo2        VO2 max: 2–5 min reps at 3–5K pace (zone 5)
  threshold  cruise intervals around threshold (zone 4)
  tempo      continuous tempo / marathon pace (zone 3)
(The long run and easy runs cover zone 2.)

What counts as done comes from your actual runs: the name first ("threshold", "intervals",
"tempo", "hill sprints", or a hard club run the sport plugin knows), else Garmin's time in
zones (`activities.hr_zone_secs`): ≥ 5 min in zone 5 → vo2, ≥ 12 min in zone 4 → threshold,
≥ 20 min in zone 3 making up half the run (and not a long run) → tempo.

The plan asks `week_plan_types(monday)` what its quality slot should be: starting from your
real history up to today, it walks forward week by week (club speed sessions on their days,
the plan's slots mid-week) and picks the more overdue of vo2 / threshold — so the same week
always gets the same answer — plus a 2nd mid-week tempo run whenever it's TEMPO_EVERY+ days
since the last tempo-type run, so every 14-day window has all four (speed from the weekly club
hill sprints). Long runs are always easy (zone 2).
"""

import re
from datetime import date, timedelta

import database as db

TYPES = ("speed", "vo2", "threshold", "tempo")
QUALITY = ("vo2", "threshold", "tempo")    # quality sessions; "speed" (hills, strides, sprints) is not one
PLAN_TYPES = ("vo2", "threshold")   # the 1st quality slot alternates these (2-slot styles)
TEMPO_EVERY = 10                     # days: the 2nd quality slot is a tempo run when tempo is this overdue
LABELS = {"speed": "Speed / hills", "vo2": "VO2 max", "threshold": "Threshold", "tempo": "Tempo"}
WINDOW = 14

NAME_RULES = [
    ("threshold", re.compile(r"threshold|cruise", re.I)),
    ("vo2", re.compile(r"conditioning|rounds", re.I)),
    ("vo2", re.compile(r"interval|vo2|repeats|\b\d+\s?x\s?\d|[35]k (pace|effort)|track", re.I)),
    ("tempo", re.compile(r"tempo|marathon pace|progression|fast finish", re.I)),
    ("speed", re.compile(r"hill|sprint|strides", re.I)),
]


def _zones(r):
    try:
        z = [int(float(x or 0)) for x in (r.get("hr_zone_secs") or "").split(",")]
    except ValueError:
        return None
    return z if len(z) == 5 and sum(z) else None


def classify(r):
    """The quality type a run counts as, or None for an easy / long run."""
    import sports
    if r.get("club_run"):
        kind = sports.hook("club_run_kind", r["club_run"], default=None) or {}
        if kind.get("intensity") or kind.get("quality") or kind.get("hard"):
            return kind.get("intensity") or "speed"
    name = r.get("name") or ""
    for t, rx in NAME_RULES:
        if rx.search(name):
            return t
    z = _zones(r)
    if not z:
        return None
    total = sum(z)
    if z[4] >= 300:
        return "vo2"
    if z[3] >= 720:
        return "threshold"
    if z[2] >= 1200 and (z[2] + z[3]) >= total * 0.5 and total < 90 * 60:
        return "tempo"
    return None


def is_quality(r, hr=None, typical=None):
    """A quality session: a real block above easy effort — VO2 max reps, threshold, tempo /
    marathon pace (incl. a fast-finish long run), fight-conditioning rounds. Judged from the run's
    name, else Garmin's zone times (see classify); with neither, an average effort of 0.85+
    (heart-rate reserve or pace). Speed work (hills, strides, sprints) is not a quality session."""
    t = classify(r)
    if t:
        return t in QUALITY
    if _zones(r):
        return False
    import readiness as rd
    return rd.run_effort(r, hr, typical) >= 0.85


def history(until=None, days=42):
    """{type: last date (ISO) done} from your runs before `until` (default: up to today)."""
    until = until or (date.today() + timedelta(days=1))
    out = {}
    for r in db.get_recent_runs(days=days):
        if r["date"] >= until.isoformat():
            continue
        t = classify(r)
        if t and r["date"] > out.get(t, ""):
            out[t] = r["date"]
    return out


def _overdue(done, t, day):
    last = done.get(t)
    return (day - date.fromisoformat(last)).days if last else 999


def pick(done, day, types=PLAN_TYPES):
    """Most overdue type on `day` (ties: the order in `types`)."""
    return max(types, key=lambda t: (_overdue(done, t, day), -types.index(t)))


def week_plan_types(monday, slots=2):
    """{"quality": [types for the plan's quality runs], "done": {type: date}} for the week starting
    `monday`, rotating forward from your real history. With 2 slots: VO2 max / threshold
    alternate in the 1st, and a tempo run is added when tempo is TEMPO_EVERY+ days overdue. With 1
    slot: the most overdue of VO2 max / threshold / tempo. Long runs are always easy."""
    import schedule
    today = date.today()
    this_monday = today - timedelta(days=today.weekday())
    done = history()
    wk = min(monday, this_monday)
    result = None
    while wk <= monday:
        sun = wk + timedelta(days=6)
        for c in schedule.projected_club_runs(wk, wk + timedelta(days=7)):
            if c.get("quality") and c["date"] > today.isoformat():
                t = c.get("intensity") or "speed"
                if c["date"] > done.get(t, ""):
                    done[t] = c["date"]
        mid = max(wk + timedelta(days=1), today)
        if slots >= 2:
            picks = [pick(done, mid)]
            done[picks[0]] = mid.isoformat()
            later = mid + timedelta(days=2)
            if _overdue(done, "tempo", later) >= TEMPO_EVERY:
                picks.append("tempo")
                done["tempo"] = later.isoformat()
        else:
            picks = [pick(done, mid, ("vo2", "threshold", "tempo"))]
            done[picks[0]] = mid.isoformat()
        if wk == monday:
            result = {"quality": picks, "done": dict(done)}
        wk += timedelta(days=7)
    return result or {"quality": [pick(done, monday + timedelta(days=2))], "done": done}


def mix(day=None):
    """The last 14 days for the Analysis tab / week card: [{type, label, last, days_ago, ok}]."""
    day = day or date.today()
    done = history(until=day + timedelta(days=1))
    out = []
    for t in TYPES:
        last = done.get(t)
        ago = (day - date.fromisoformat(last)).days if last else None
        out.append({"type": t, "label": LABELS[t], "last": last, "days_ago": ago, "ok": ago is not None and ago < WINDOW})
    return out


# ── Every run's kind: quality / speed / easy / junk ───────────────────────────
# Junk = neither easy nor quality: too much time above zone 2 for an easy run, but no real
# quality block either (the "grey zone"). It costs recovery without the training benefit of a
# proper session, so it's flagged as a bad thing.
KIND_LABELS = {"quality": "Quality", "speed": "Speed", "easy": "Easy", "junk": "Junk"}
EASY_SHARE = 0.75          # ≥ 75 % of the run in zones 1–2 …
EASY_SHARE_LONG = 0.6      # … or 60 % on a long run (heart rate drifts up late on)
SHORT_MIN = 15             # runs under 15 min (warm-ups, jogs to class) are easy
LONG_MIN = 75              # long runs: judged on average HR as % of max (readiness.LONG_MAXHR, 60–75 %)


def run_kind(r, hr=None, typical=None):
    """{"kind": quality|speed|easy|junk, "type": vo2|threshold|tempo|speed|None, "why": str}."""
    t = classify(r)
    if t == "speed":
        return {"kind": "speed", "type": t, "why": "Speed work: short fast reps with full recovery"}
    if t in QUALITY:
        return {"kind": "quality", "type": t, "why": f"{LABELS[t]} session"}
    mins = (r.get("duration_sec") or 0) / 60
    if mins and mins < SHORT_MIN:
        return {"kind": "easy", "type": None, "why": "Short and easy"}
    if mins >= LONG_MIN and r.get("avg_hr"):
        # Long runs: 60–75 % of max heart rate is the target; above that it's junk
        import readiness as rd
        pct = rd.maxhr_pct(r["avg_hr"])
        if pct is not None:
            lo, hi = (round(x * 100) for x in rd.LONG_MAXHR)
            if pct <= hi:
                return {"kind": "easy", "type": None, "why": f"Long run at {pct} % of max heart rate ({r['avg_hr']} bpm) — in the {lo}–{hi} % target"}
            return {"kind": "junk", "type": None,
                    "why": f"Long run at {pct} % of max heart rate ({r['avg_hr']} bpm), above the {lo}–{hi} % target: too fast for a long run "
                           "(it should feel restrained, RPE 3–5) and not a structured quality session either."}
    z = _zones(r)
    if z:
        tot = sum(z)
        easy_share = (z[0] + z[1]) / tot
        need = EASY_SHARE_LONG if mins >= 75 else EASY_SHARE
        if easy_share >= need and z[3] + z[4] < 180:
            return {"kind": "easy", "type": None, "why": f"{round(easy_share * 100)} % in zones 1–2"}
        top = max(range(2, 5), key=lambda i: z[i])
        # (long runs are judged on heart-rate reserve above, before the zone rules)
        return {"kind": "junk", "type": None,
                "why": f"Only {round(easy_share * 100)} % easy, {round(z[top] / 60)} min in zone {top + 1} but no quality block — "
                       "too fast for an easy run, too easy for a quality one. Slow down to zone 2, or make it a proper session."}
    import readiness as rd
    e = rd.run_effort(r, hr, typical)
    if e < 0.75:
        return {"kind": "easy", "type": None, "why": "Easy effort"}
    return {"kind": "junk", "type": None,
            "why": "Moderate effort with no quality block — too fast for an easy run, too easy for a quality one."}


def _mmss(sec):
    sec = int(round(sec))
    return f"{sec // 60}:{sec % 60:02d}"


def _marathon_pace():
    """Goal marathon pace (s/km) from the target race's goal time, if it's a marathon with a goal."""
    try:
        import plan
        ev = plan.target_event()
        gs = plan.goal_seconds(ev)
        d = plan.race_distance(ev) if ev else None
        return gs / d if gs and d and d >= 42 else None
    except Exception:
        return None


def annotate(rows):
    """Add run_kind / run_kind_why / run_type to run rows (in place); returns rows."""
    import readiness as rd
    from statistics import median
    hr = rd.hr_profile()
    paces = [r["avg_pace_sec_km"] for r in db.get_recent_runs(days=56) if r.get("avg_pace_sec_km")]
    typical = median(paces) if paces else None
    for r in rows:
        if (r.get("type") or "Run") != "Run":
            continue
        k = run_kind(r, hr, typical)
        r["run_kind"], r["run_kind_why"], r["run_type"] = k["kind"], k["why"], k["type"]
    return rows
