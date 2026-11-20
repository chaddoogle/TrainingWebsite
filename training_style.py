"""
Training style: how hard the plan, the daily suggestions and readiness push.

Set in Settings (user_settings key "training_style"); "balanced" by default.

  conservative  the original rules: every Muay Thai class of an hour or more
                counts as hard and blocks hard running that day and the next,
                one hard run a week, readiness "Ready" at 75+.
  balanced      hard days hard, easy days easy: hard runs go on the same day
                as a hard class (run AM, class PM), so the days in between stay
                genuinely easy. A class only counts as hard if you rate it 7+
                (or it's long enough to score 90+). Two hard runs a week
                (quality session + marathon-pace block in the long run).
  aggressive    as balanced, but a hard run is also fine the day after a hard
                class, a bit more volume, and lower readiness thresholds.
"""

import database as db

STYLES = {
    "conservative": {
        "label": "Conservative",
        "desc": "Cautious: martial arts blocks hard runs that day and the next, one hard run a week.",
        "marathon_peak_km": 50, "peak_cap_km": 70, "weekly_growth": 1.10,
        "hard_runs": 1,
        "hard_re": 55, "hard_rating": None,          # RE 55+ = hard (Sessions tracker "Hard")
        "same_day_hard_ok": False, "day_after_hard_ok": False,
        "ready": 75, "low": 50,
    },
    "balanced": {
        "label": "Balanced",
        "desc": "Hard days hard, easy days easy: hard runs share a day with hard classes, two hard runs a week.",
        "marathon_peak_km": 60, "peak_cap_km": 75, "weekly_growth": 1.12,
        "hard_runs": 2,
        "hard_re": 90, "hard_rating": 7,             # rated 7+/10, or a long class scoring 90+
        "same_day_hard_ok": True, "day_after_hard_ok": "if_ready",
        "ready": 65, "low": 45,
    },
    "aggressive": {
        "label": "Aggressive",
        "desc": "More volume, hard runs allowed the day after a hard class, lower readiness bar.",
        "marathon_peak_km": 68, "peak_cap_km": 85, "weekly_growth": 1.15,
        "hard_runs": 2,
        "hard_re": 100, "hard_rating": 8,
        "same_day_hard_ok": True, "day_after_hard_ok": True,
        "ready": 58, "low": 40,
    },
}
DEFAULT = "balanced"


def current_key():
    key = db.get_setting("training_style", DEFAULT) or DEFAULT
    return key if key in STYLES else DEFAULT


def current():
    return {"key": current_key(), **STYLES[current_key()]}


def set_style(key):
    if key not in STYLES:
        raise ValueError(f"Unknown training style: {key}")
    db.set_setting("training_style", key)
