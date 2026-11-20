"""
Workout suggestion engine.

Every pace and distance is derived from your own recent runs (last 8 weeks):
  - Current fitness: your best recent effort, converted to an equivalent 5K
    time with Riegel's formula. Training paces are set relative to that.
  - Easy pace is also anchored to the pace you actually run most of your runs at.
  - Distances come from your typical (median) run, your longest recent run and
    your average weekly volume, with at most ~10 % progression.
"""

from datetime import date, timedelta
from statistics import median
import database as db

HISTORY_DAYS = 56          # look back 8 weeks
MIN_RUN_KM = 1.0           # ignore tiny / mis-recorded activities
PACE_SANE = (150, 720)     # 2:30–12:00 /km; outside this is GPS noise or walking


# ── Helpers ────────────────────────────────────────────────────────────────────

def _fmt_pace(sec_per_km):
    if not sec_per_km or sec_per_km <= 0:
        return "—"
    m, s = divmod(int(round(sec_per_km)), 60)
    return f"{m}:{s:02d} /km"


def _fmt_range(fast, slow):
    if not fast or not slow:
        return "—"
    return f"{_fmt_pace(fast)[:-4]}–{_fmt_pace(slow)}"


def _fmt_time(sec):
    sec = int(round(sec))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _round_km(km, step=0.5):
    return round(round(km / step) * step, 1)


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _weekly_avg_km(runs, weeks=4):
    """Average km over the last N complete weeks (Mon–Sun), ignoring weeks
    before you started logging so a short history isn't diluted."""
    today = date.today()
    this_monday = today - timedelta(days=today.weekday())
    totals = []
    for w in range(1, weeks + 1):
        start = this_monday - timedelta(weeks=w)
        end = start + timedelta(days=7)
        totals.append(sum(r["distance_km"] for r in runs if start.isoformat() <= r["date"] < end.isoformat()))
    first_run = min(r["date"] for r in runs)
    counted = [t for w, t in enumerate(totals, 1)
               if (this_monday - timedelta(weeks=w - 1)).isoformat() > first_run]
    return sum(counted) / len(counted) if counted else 0


def _this_week_km(runs):
    monday = (date.today() - timedelta(days=date.today().weekday())).isoformat()
    return sum(r["distance_km"] for r in runs if r["date"] >= monday)


def _equiv_5k_sec(run):
    """Riegel: T2 = T1 * (D2/D1)^1.06"""
    return run["duration_sec"] * (5.0 / run["distance_km"]) ** 1.06


def _profile(runs):
    """Summarise the runner from real data."""
    paces = sorted(r["avg_pace_sec_km"] for r in runs)
    dists = [r["distance_km"] for r in runs]
    recent4 = [r for r in runs if r["date"] >= (date.today() - timedelta(days=28)).isoformat()] or runs

    # Fitness: best equivalent 5K among runs of 3 km+. Most runs are easy, so
    # also infer it from your everyday pace (easy pace is ~1.2x 5K pace) and
    # use whichever says you're fitter.
    candidates = [_equiv_5k_sec(r) for r in runs if r["distance_km"] >= 3] or \
                 [_equiv_5k_sec(r) for r in runs]
    typical_pace = median(paces)
    five_k = min(min(candidates), typical_pace / 1.20 * 5)

    return {
        "n": len(runs),
        "five_k_sec": five_k,
        "p5": five_k / 5,                                  # 5K race pace, sec/km
        "typical_pace": typical_pace,
        "typical_km": median(dists),
        "longest_km": max(r["distance_km"] for r in recent4),
        "weekly_km": _weekly_avg_km(runs),
        "this_week_km": _this_week_km(runs),
        "last_run": runs[0],
        "days_since_last": (date.today() - date.fromisoformat(runs[0]["date"])).days,
    }


def _paces(p):
    """Training paces relative to current 5K pace (Daniels-style ratios),
    with easy pace pulled towards what you actually run day to day."""
    p5 = p["p5"]
    # Easy = around the pace you normally run, never quicker than ~1.15x 5K pace
    easy_fast = max(p5 * 1.15, p["typical_pace"] - 10)
    easy_slow = easy_fast + 30
    return {
        "easy": (easy_fast, easy_slow),
        "long": (easy_fast + 5, easy_slow + 10),
        "tempo": (p5 * 1.06, p5 * 1.09),
        "interval": (p5 * 0.97, p5 * 1.00),
    }


# ── Main entry point ───────────────────────────────────────────────────────────

def get_suggestions():
    goal = db.get_setting("goal_type", "general")
    runs = [r for r in db.get_recent_runs(days=HISTORY_DAYS)
            if (r.get("distance_km") or 0) >= MIN_RUN_KM and r.get("duration_sec")
            and PACE_SANE[0] <= (r.get("avg_pace_sec_km") or 0) <= PACE_SANE[1]]
    if len(runs) < 2:
        return _default_suggestions(goal)

    p = _profile(runs)
    z = _paces(p)
    basis = (f"Based on your {p['n']} runs in the last 8 weeks: usually {p['typical_km']:.1f} km "
             f"at {_fmt_pace(p['typical_pace'])}, longest recently {p['longest_km']:.1f} km, "
             f"~{p['weekly_km']:.0f} km/week. Estimated 5K: {_fmt_time(p['five_k_sec'])}.")

    last = p["last_run"]
    last_was_hard = last["avg_pace_sec_km"] < p["p5"] * 1.10 or last["distance_km"] >= p["longest_km"] * 0.95
    fresh = p["days_since_last"] >= 1 and not (last_was_hard and p["days_since_last"] <= 1)

    suggestions = []

    # 1 — Easy run: your normal distance, at a genuinely easy pace
    easy_km = _round_km(_clamp(p["typical_km"], 3, p["longest_km"]))
    easy_mid = sum(z["easy"]) / 2
    suggestions.append({
        "type": "Easy Run",
        "icon": "🟢",
        "distance_km": easy_km,
        "target_pace": _fmt_range(*z["easy"]),
        "pace_sec_km": round(easy_mid),
        "effort": "Easy (conversational)",
        "description": f"Your usual {easy_km} km, kept relaxed. Most of your running should feel like this.",
        "tips": [
            f"If you're quicker than {_fmt_pace(z['easy'][0])}, ease off — easy days make the hard days work",
            "You should be able to hold a full conversation",
        ],
        "basis": basis,
        "priority": 1 if not fresh else 2,
    })

    # 2 — Tempo: warm-up + threshold block + cool-down, totalling about a normal run
    if p["n"] >= 3:
        total = _clamp(p["typical_km"] * 1.1, 4, p["longest_km"])
        tempo_block = _round_km(_clamp(total * 0.5, 2, 8))
        wu, cd = 1.5, 1.0
        total = round(wu + tempo_block + cd, 1)
        tempo_mid = sum(z["tempo"]) / 2
        session_sec = (wu + cd) * easy_mid + tempo_block * tempo_mid
        suggestions.append({
            "type": "Tempo Run",
            "icon": "🟠",
            "distance_km": total,
            "target_pace": _fmt_range(*z["tempo"]),
            "pace_sec_km": round(session_sec / total),
            "effort": "Comfortably hard (7/10)",
            "description": f"{wu} km easy warm-up, {tempo_block} km at {_fmt_range(*z['tempo'])}, {cd} km easy cool-down.",
            "tips": [
                "Tempo pace should feel controlled — you could hold it for about an hour",
                "If the last km is a struggle, start the next tempo 5 s/km slower",
            ],
            "basis": basis,
            "priority": 1 if fresh else 3,
        })

    # 3 — Long run: ~10 % past your longest recent run
    long_km = _round_km(_clamp(max(p["longest_km"] * 1.10, p["typical_km"] * 1.3),
                               p["longest_km"], min(p["longest_km"] + 2, _long_run_cap(goal))))
    suggestions.append({
        "type": "Long Run",
        "icon": "🔵",
        "distance_km": long_km,
        "target_pace": _fmt_range(*z["long"]),
        "pace_sec_km": round(sum(z["long"]) / 2),
        "effort": "Easy, steady (5/10)",
        "description": (f"Your longest run lately was {p['longest_km']:.1f} km — this nudges it to {long_km} km at easy pace."
                        if long_km > p["longest_km"] else f"Repeat your longest recent run ({long_km} km) at easy pace."),
        "tips": [
            "Slower than feels necessary for the first half",
            "Take water if it's over 75 minutes",
        ],
        "basis": basis,
        "priority": 2,
    })

    # 4 — Intervals: 800 m reps at 5K pace, number of reps scaled to your volume
    if goal in ("5k", "10k", "half", "full") or (p["weekly_km"] >= 15 and p["n"] >= 5):
        reps = int(_clamp(round(p["weekly_km"] * 0.08 / 0.8), 4, 8))
        wu = cd = _round_km(_clamp(p["typical_km"] * 0.2, 1.0, 2.0))
        jog = 0.4 if p["weekly_km"] >= 30 else 0.2
        total = round(wu + reps * 0.8 + (reps - 1) * jog + cd, 1)
        rep_sec = 0.8 * sum(z["interval"]) / 2
        session_sec = (wu + cd + (reps - 1) * jog) * easy_mid + reps * rep_sec
        suggestions.append({
            "type": "Interval Session",
            "icon": "🔴",
            "distance_km": total,
            "target_pace": _fmt_range(*z["interval"]),
            "pace_sec_km": round(session_sec / total),
            "effort": "Hard (8/10)",
            "description": (f"{reps} × 800 m in {_fmt_time(0.8 * z['interval'][0])}–{_fmt_time(0.8 * z['interval'][1])} "
                            f"each, with {int(jog * 1000)} m easy jogs between. {wu} km warm-up, {cd} km cool-down."),
            "tips": [
                "Every rep should be the same time — don't win the first one",
                "Skip this if you ran hard yesterday",
            ],
            "basis": basis,
            "priority": 4 if fresh else 5,
        })

    # 5 — Weekly volume top-up (only when this week is clearly behind your norm)
    target_week = p["weekly_km"] * 1.10
    gap = target_week - p["this_week_km"]
    if p["weekly_km"] > 0 and gap >= max(3, p["typical_km"] * 0.6) and date.today().weekday() >= 3:
        km = _round_km(_clamp(gap, 3, p["typical_km"] * 1.2))
        suggestions.append({
            "type": "Mileage Builder",
            "icon": "📈",
            "distance_km": km,
            "target_pace": _fmt_range(*z["easy"]),
            "pace_sec_km": round(easy_mid),
            "effort": "Easy (5/10)",
            "description": (f"You've run {p['this_week_km']:.1f} km this week vs a usual ~{p['weekly_km']:.0f} km. "
                            f"An easy {km} km keeps you on track."),
            "tips": ["Keep it fully easy — it's about volume, not speed"],
            "basis": basis,
            "priority": 3,
        })

    suggestions.sort(key=lambda x: x["priority"])
    return suggestions[:5]


def _long_run_cap(goal):
    return {"5k": 12, "10k": 18, "half": 22, "full": 35}.get(goal, 20)


def _default_suggestions(goal):
    """Suggestions when no data exists yet."""
    return [
        {
            "type": "Start Here: Easy Run",
            "icon": "🟢",
            "distance_km": 5,
            "target_pace": "Comfortable",
            "effort": "Easy",
            "description": "Welcome! Start with a comfortable 5 km run to establish your baseline. No pressure on pace — just get out there and move.",
            "tips": [
                "Run/walk intervals are perfectly fine",
                "Note how you feel at the end: this is your starting point",
                "Connect Strava in Settings to auto-import your history",
            ],
            "priority": 1,
        },
        {
            "type": "Build Consistency",
            "icon": "🔵",
            "distance_km": 3,
            "target_pace": "Comfortable",
            "effort": "Easy",
            "description": "Aim to run 3 times this week. Short and easy runs build the habit that everything else depends on.",
            "tips": ["Same time each day helps build the habit", "Rest days are as important as run days"],
            "priority": 2,
        },
        {
            "type": "Explore a New Route",
            "icon": "🗺️",
            "distance_km": 5,
            "target_pace": "Comfortable",
            "effort": "Easy-moderate",
            "description": "Variety keeps running fresh. Find a new park, trail, or neighbourhood to explore on your next run.",
            "tips": ["New scenery reduces perceived effort", "Map your route in advance if unfamiliar"],
            "priority": 3,
        },
    ]
