"""
Triathlon plugin: the swims and rides in each week's plan (`week_sessions`,
called by the shared plan through the plan_week hook), and how much the running
is cut back to make room for them (`scale_run`).

Weekly shape (moved to suit your week by editing TEMPLATE):
  Mon swim · Tue bike intervals (+ the hard run, "hard days hard") · Wed swim
  · Thu easy bike · Fri swim (longer races) · Sat long ride (+ brick run in
  build/peak) · Sun long run
Minutes grow with the race distance and the phase (base → build → peak → taper).
"""

from datetime import date, timedelta

from . import tri

# (weekday 0=Mon, sport, kind, minutes in a build week) per race distance
TEMPLATE = {
    "sprint":  [(0, "swim", "technique", 35), (1, "bike", "intervals", 45), (2, "swim", "intervals", 35),
                (5, "bike", "long", 75)],
    "olympic": [(0, "swim", "endurance", 45), (1, "bike", "intervals", 60), (2, "swim", "intervals", 45),
                (3, "bike", "easy", 60), (4, "swim", "technique", 40), (5, "bike", "long", 120)],
    "70.3":    [(0, "swim", "endurance", 50), (1, "bike", "intervals", 75), (2, "swim", "intervals", 55),
                (3, "bike", "easy", 60), (4, "swim", "technique", 45), (5, "bike", "long", 180)],
    "full":    [(0, "swim", "endurance", 60), (1, "bike", "intervals", 90), (2, "swim", "intervals", 65),
                (3, "bike", "easy", 75), (4, "swim", "endurance", 55), (5, "bike", "long", 270)],
}
# Only training for a running race (no triathlon booked)? Keep a swim and a ride going.
MAINTENANCE = [(2, "swim", "endurance", 40), (5, "bike", "easy", 75)]

PHASE_FACTOR = {"base": 0.8, "build": 1.0, "peak": 1.1, "taper": 0.6, "race": 0.35}

# Running is a smaller share of a triathlete's week: weekly run km × share, long run capped
RUN_SHARE = {"sprint": 0.7, "olympic": 0.7, "70.3": 0.75, "full": 0.8}
LONG_RUN_CAP = {"sprint": 10, "olympic": 14, "70.3": 18, "full": 28}

TYPES = {
    ("swim", "technique"): ("Swim — technique", "Drills (catch-up, fingertip drag, side kick) with easy swimming between. "
                                                "Practise sighting every 6–8 strokes."),
    ("swim", "endurance"): ("Swim — endurance", "Steady continuous swimming, e.g. 4 × 400 m with 30 s rest, "
                                                "at a pace you could hold for the race swim."),
    ("swim", "intervals"): ("Swim — intervals", "Warm up 300 m, then 8–12 × 100 m at race pace or faster with 15–20 s "
                                                "rest, 200 m easy to finish."),
    ("bike", "intervals"): ("Bike — intervals", "Warm up 15 min, then 4–5 × 6 min hard (threshold, ~8/10) with 3 min easy "
                                                "between, cool down."),
    ("bike", "easy"):      ("Bike — easy spin", "Easy, conversational effort with a high cadence (85–95 rpm). "
                                                "Recovery and time in the saddle."),
    ("bike", "long"):      ("Bike — long ride", "Long steady ride at an easy-to-moderate effort. Practise eating and "
                                                "drinking as you will on race day."),
}


def scale_run(vols, longs, ev):
    """Weekly run km and long runs for a triathlon build: a share of what a
    pure running plan would do, with the long run capped for the distance."""
    key = tri.distance_key(ev)
    share, cap = RUN_SHARE[key], LONG_RUN_CAP[key]
    return [round(v * share) for v in vols], [min(l, cap) for l in longs]


def _round5(m):
    return max(20, int(round(m / 5) * 5))


def week_sessions(monday, event, phase, blocked=()):
    """Planned swims and rides for the week starting `monday`.
    `event` is the target event (a triathlon, or a running race → maintenance
    only); `blocked` are dates with nothing planned (rest / race days).
    Returns [{date, sport, icon, type, minutes, description, hard, why}]."""
    is_tri = bool(event and event.get("event_type") == "triathlon")
    key = tri.distance_key(event) if is_tri else None
    template = TEMPLATE[key] if is_tri else MAINTENANCE
    factor = PHASE_FACTOR.get(phase, 1.0) if is_tri else 1.0
    out = []
    for wd, sport, kind, minutes in template:
        d = (monday + timedelta(days=wd)).isoformat()
        if d in blocked:
            continue
        if phase == "race" and kind in ("long", "endurance"):
            kind = "easy" if sport == "bike" else "technique"
        if phase == "base" and kind == "intervals" and sport == "bike":
            title, desc = "Bike — tempo", "Steady ride with 3 × 10 min at a comfortably hard effort (~7/10)."
        else:
            title, desc = TYPES.get((sport, kind), (f"{sport.title()} — {kind}", ""))
        mins = _round5(minutes * factor)
        hard = kind == "intervals" and phase in ("build", "peak")
        why = {"intervals": "The week's hard session for this sport",
               "long": "Builds the endurance for the bike leg",
               "easy": "Easy aerobic volume that doesn't take much recovery",
               "technique": "Technique pays off more than fitness in the water",
               "endurance": "Builds the endurance for the swim leg"}.get(kind, "")
        if sport == "bike" and kind == "long" and phase in ("build", "peak"):
            brick = 15 if key in ("sprint", "olympic") else 25
            desc += f" Then straight into a {brick} min easy run off the bike (brick) to get used to running on tired legs."
            why = "Long ride + brick run: the race-specific session of the week"
        if phase == "taper":
            why = "Taper: shorter, with a little intensity to stay sharp"
        elif phase == "race":
            why = "Race week: short and easy, just enough to stay loose"
        if not is_tri:
            why = "Keeping your swimming and cycling going while you train for a running race"
        out.append({"date": d, "sport": sport, "icon": tri.ICONS[sport], "type": title, "minutes": mins,
                    "description": desc, "hard": hard, "why": why})
    return out
