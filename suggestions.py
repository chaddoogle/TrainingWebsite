"""
Workout suggestion engine.

Analyses the last 4 weeks of runs and produces 3–5 tailored workout
recommendations based on:
  - Weekly load (10 % rule)
  - Recovery need (last run effort)
  - Workout variety (avoid repeating the same type)
  - User goal (5K / 10K / Half / Full / General fitness)
"""

from datetime import date, timedelta
import database as db


# ── Helpers ────────────────────────────────────────────────────────────────────

def _fmt_pace(sec_per_km):
    if not sec_per_km or sec_per_km <= 0:
        return "—"
    m, s = divmod(int(sec_per_km), 60)
    return f"{m}:{s:02d} /km"


def _pace_zone(pace_sec, threshold_sec):
    """Return 'easy', 'moderate', or 'hard' relative to a threshold pace."""
    if pace_sec == 0:
        return "unknown"
    if pace_sec > threshold_sec * 1.10:
        return "easy"
    if pace_sec < threshold_sec * 0.95:
        return "hard"
    return "moderate"


def _week_km(runs, weeks_ago=0):
    today = date.today()
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=weeks_ago)
    end = start + timedelta(days=7)
    return sum(r["distance_km"] for r in runs if start.isoformat() <= r["date"] < end.isoformat())


# ── Main entry point ───────────────────────────────────────────────────────────

def get_suggestions():
    runs = db.get_recent_runs(days=28)
    goal = db.get_setting("goal_type", "general")

    if not runs:
        return _default_suggestions(goal)

    avg_pace = 0
    pace_runs = [r for r in runs if r.get("avg_pace_sec_km", 0) > 0]
    if pace_runs:
        avg_pace = sum(r["avg_pace_sec_km"] for r in pace_runs) / len(pace_runs)

    this_week_km = _week_km(runs, 0)
    last_week_km = _week_km(runs, 1)
    avg_weekly_km = sum(_week_km(runs, w) for w in range(1, 4)) / 3 if len(runs) > 3 else this_week_km

    last_run = runs[0] if runs else None
    last_effort = _pace_zone(last_run["avg_pace_sec_km"], avg_pace) if last_run and avg_pace else "unknown"

    # How many km can we safely add?
    safe_weekly_km = max(avg_weekly_km * 1.10, 5)

    suggestions = []

    # 1 — Recovery / easy run (always useful)
    easy_pace = int(avg_pace * 1.15) if avg_pace else 0
    suggestions.append({
        "type": "Easy Run",
        "icon": "🟢",
        "distance_km": round(min(max(last_run["distance_km"] * 0.7, 3), 8), 1) if last_run else 5,
        "target_pace": _fmt_pace(easy_pace),
        "effort": "Easy (conversational)",
        "description": "A relaxed run to promote recovery and build your aerobic base. You should be able to hold a full conversation throughout.",
        "tips": [
            "Keep your breathing easy — if you can't chat, slow down",
            "Focus on form: tall posture, relaxed shoulders",
            "Aim for the lower end of your comfortable pace",
        ],
        "priority": 1 if last_effort == "hard" else 2,
    })

    # 2 — Tempo run (if not too fatigued)
    if last_effort != "hard" or len(runs) >= 5:
        tempo_pace = int(avg_pace * 0.93) if avg_pace else 0
        suggestions.append({
            "type": "Tempo Run",
            "icon": "🟠",
            "distance_km": round(max(min(avg_weekly_km * 0.25, 10), 4), 1),
            "target_pace": _fmt_pace(tempo_pace),
            "effort": "Comfortably hard (6–7/10)",
            "description": "A sustained effort at your lactate threshold to improve running economy and race pace. Should feel 'comfortably hard'.",
            "tips": [
                "Warm up for 10 min easy before starting",
                "Hold an effort you could sustain for ~1 hour in a race",
                "Cool down for 5–10 min afterwards",
            ],
            "priority": 3 if last_effort == "hard" else 1,
        })

    # 3 — Long run (weekly cornerstone)
    long_dist = round(min(max(avg_weekly_km * 0.35, 8), _long_run_cap(goal)), 1)
    suggestions.append({
        "type": "Long Run",
        "icon": "🔵",
        "distance_km": long_dist,
        "target_pace": _fmt_pace(int(avg_pace * 1.20)) if avg_pace else "—",
        "effort": "Easy-moderate (5–6/10)",
        "description": "Your key weekly run for building endurance. Go slow — this run builds the aerobic engine that powers all your other workouts.",
        "tips": [
            "Run at least 60–90 seconds per km slower than race pace",
            "Bring water/gels for runs over 75 minutes",
            "Don't skip this one — it's the most important run of the week",
        ],
        "priority": 2,
    })

    # 4 — Interval session (for 10K+ goals or when base is solid)
    if goal in ("10k", "half", "full") or (avg_weekly_km >= 25 and len(runs) >= 6):
        interval_pace = int(avg_pace * 0.87) if avg_pace else 0
        suggestions.append({
            "type": "Interval Session",
            "icon": "🔴",
            "distance_km": round(min(avg_weekly_km * 0.15, 6), 1),
            "target_pace": _fmt_pace(interval_pace),
            "effort": "Hard (8/10)",
            "description": f"6 × 800m at 5K effort with 90-second recovery jogs. Builds speed, VO2max, and running efficiency.",
            "tips": [
                "Warm up 15 min easy before starting",
                "Each rep should feel the same — don't go out too fast",
                "Full recovery between reps is key",
            ],
            "priority": 4,
        })

    # 5 — Mileage increase or maintenance note
    if this_week_km < safe_weekly_km * 0.7 and this_week_km > 0:
        suggestions.append({
            "type": "Mileage Builder",
            "icon": "📈",
            "distance_km": round(safe_weekly_km - this_week_km, 1),
            "target_pace": _fmt_pace(easy_pace),
            "effort": "Easy (5/10)",
            "description": f"You've run {this_week_km:.1f} km this week. You can safely add {(safe_weekly_km - this_week_km):.1f} more km to stay on track without overloading.",
            "tips": [
                "Split this across 1–2 additional easy runs",
                "Consistency beats intensity — fill the weekly volume first",
            ],
            "priority": 5,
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
