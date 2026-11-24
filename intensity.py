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
the plan's slot mid-week) and picks the more overdue of vo2 / threshold — so the same week
always gets the same answer. Tempo comes from a fast-finish long run (`long_finish`) whenever
it's TEMPO_EVERY+ days since the last tempo-type run, so every 14-day window has all four
(speed from the weekly club hill sprints).
"""

import re
from datetime import date, timedelta

import database as db

TYPES = ("speed", "vo2", "threshold", "tempo")
QUALITY = ("vo2", "threshold", "tempo")    # quality sessions; "speed" (hills, strides, sprints) is not one
PLAN_TYPES = ("vo2", "threshold")   # the plan's own quality slot alternates these; tempo comes from the long run
TEMPO_EVERY = 10                     # days: a fast-finish long run when tempo is this overdue by the weekend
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


def week_plan_types(monday, slots=1):
    """{"quality": [types for the plan's slots], "long_finish": bool, "done": {type: date}} for the
    week starting `monday`, rotating forward from your real history."""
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
        mid = max(wk + timedelta(days=2), today)
        picks = []
        for i in range(slots):
            t = pick(done, mid + timedelta(days=i * 2))
            picks.append(t)
            done[t] = (mid + timedelta(days=i * 2)).isoformat()
        long_finish = _overdue(done, "tempo", sun - timedelta(days=1)) >= TEMPO_EVERY
        if long_finish:
            done["tempo"] = (sun - timedelta(days=1)).isoformat()
        if wk == monday:
            result = {"quality": picks, "long_finish": long_finish, "done": dict(done)}
        wk += timedelta(days=7)
    return result or {"quality": [pick(done, monday + timedelta(days=2))] * slots, "long_finish": False, "done": done}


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
