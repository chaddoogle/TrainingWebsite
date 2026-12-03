"""Competition-lift numbers from the shared lift log (strength.py `lifts` table) and weigh-ins."""

from datetime import date

import database as db
import strength

SBD = (("squat", "Squat"), ("bench", "Bench"), ("deadlift", "Deadlift"))
WINDOW_DAYS = 120
ATTEMPTS = (0.91, 0.96, 1.0)     # opener / second / third as a share of e1RM

# DOTS (IPF / USAPL style): total × 500 / polynomial(bodyweight)
DOTS_COEF = {"male": (-0.000001093, 0.0007391293, -0.1918759221, 24.0900756, -307.75076),
             "female": (-0.0000010706, 0.0005158568, -0.1126655495, 13.6175032, -57.96288)}


def dots(total, bw, sex="male"):
    a, b, c, d, e = DOTS_COEF[sex]
    bw = max(40.0, min(bw, 210.0 if sex == "male" else 150.0))   # the formula's valid range
    return total * 500 / (a * bw ** 4 + b * bw ** 3 + c * bw ** 2 + d * bw + e)


def _round(kg):
    return round(kg / 2.5) * 2.5


def overview():
    sets = strength.get_sets(WINDOW_DAYS)
    out = []
    for key, label in SBD:
        rows = [s for s in sets if s["lift_key"] == key and s["weight_kg"] > 0]
        best = max(rows, key=lambda s: strength.e1rm(s["weight_kg"], s["reps"]), default=None)
        e = round(strength.e1rm(best["weight_kg"], best["reps"]), 1) if best else None
        out.append({"key": key, "label": label, "e1rm": e, "best": best,
                    "heaviest": max((s["weight_kg"] for s in rows), default=None),
                    "attempts": [_round(e * p) for p in ATTEMPTS] if e else []})
    total = round(sum(x["e1rm"] for x in out), 1) if all(x["e1rm"] for x in out) else None
    bw = strength.bodyweight()
    sex = db.get_setting("pl_sex", "male") or "male"
    meets = [e for e in db.get_events() if e.get("event_type") == "meet"]
    meet = min(meets, key=lambda e: e["event_date"], default=None)
    if meet:
        meet = {**meet, "days": (date.fromisoformat(meet["event_date"]) - date.today()).days}
    return {"lifts": out, "total": total, "bw": bw, "sex": sex, "window": WINDOW_DAYS, "meet": meet,
            "dots": round(dots(total, bw, sex), 1) if total and bw else None}


assert abs(dots(600, 90) - 388.0) < 0.5, dots(600, 90)   # 600 kg total at 90 kg ≈ 388 DOTS
