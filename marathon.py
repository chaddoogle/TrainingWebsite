"""
Marathon pace tracker: two independent predictions of your marathon time, side
by side with your goal, and how they've moved over the last 12 weeks.

  From hard efforts   your best recent hard run (3–25 km), scaled to the
                      marathon with Riegel's formula T2 = T1 × (D2/D1)^1.06.
                      A run counts as a hard effort when its average HR is 80 %+
                      of heart-rate reserve, or (without HR) it's within ~12 %
                      of your estimated 5K pace.
  From training       the pace you'd hold at marathon heart rate (~80 % of
                      heart-rate reserve), from a pace-vs-HR line fitted to your
                      runs. Without HR data: easy pace ÷ 1.17 (marathon pace is
                      typically 15–20 % quicker than easy pace).

Both assume you've done the long runs; with under ~50 km/week the real
marathon usually comes out slower than Riegel says, so that's flagged.
"""

from datetime import date, timedelta
from statistics import median

import database as db
import readiness as rd

MARATHON_KM = 42.195
WINDOW_DAYS = 56


def _runs(end, days=WINDOW_DAYS):
    start = (end - timedelta(days=days)).isoformat()
    return [r for r in db.get_recent_runs(days=(date.today() - end).days + days + 1)
            if start < r["date"] <= end.isoformat() and (r.get("distance_km") or 0) >= 1
            and r.get("duration_sec") and 150 <= (r.get("avg_pace_sec_km") or 0) <= 720]


def _hard_effort(runs, hr):
    """(predicted seconds, the run) from the best hard effort, or (None, None)."""
    if not runs:
        return None, None
    rest = (hr or {}).get("rest_hr") or 60
    mx = (hr or {}).get("max_hr")
    five_k = min(r["duration_sec"] * (5 / r["distance_km"]) ** 1.06 for r in runs if r["distance_km"] >= 3) \
        if any(r["distance_km"] >= 3 for r in runs) else None
    best = (None, None)
    for r in runs:
        if not 3 <= r["distance_km"] <= 25:
            continue
        if mx and r.get("avg_hr"):
            hard = (r["avg_hr"] - rest) / max(mx - rest, 1) >= 0.80     # warm-up/cool-down pull the average down
        else:
            hard = five_k and r["avg_pace_sec_km"] <= five_k / 5 * 1.12
        if not hard:
            continue
        pred = r["duration_sec"] * (MARATHON_KM / r["distance_km"]) ** 1.06
        if best[0] is None or pred < best[0]:
            best = (pred, r)
    return best


def _from_training(runs, hr):
    """(predicted seconds, method) from pace vs heart rate, or easy pace."""
    pts = [(r["avg_hr"], r["avg_pace_sec_km"]) for r in runs if r.get("avg_hr") and r["distance_km"] >= 3]
    if hr and hr.get("max_hr") and len(pts) >= 6 and len({h for h, _ in pts}) >= 3:
        n = len(pts)
        mh, mp = sum(h for h, _ in pts) / n, sum(p for _, p in pts) / n
        sxx = sum((h - mh) ** 2 for h, _ in pts)
        if sxx > 0:
            slope = sum((h - mh) * (p - mp) for h, p in pts) / sxx     # sec/km per bpm (negative)
            if slope < 0:
                rest = hr.get("rest_hr") or 60
                target_hr = rest + 0.80 * (hr["max_hr"] - rest)
                pace = mp + slope * (target_hr - mh)
                lo, hi = min(p for _, p in pts) * 0.95, max(p for _, p in pts)
                pace = min(max(pace, lo), hi)
                return pace * MARATHON_KM, f"pace at ~{round(target_hr)} bpm (80% of HR reserve)"
    if len(runs) >= 3:
        easy = median(r["avg_pace_sec_km"] for r in runs)
        return easy / 1.17 * MARATHON_KM, "typical easy pace ÷ 1.17 (no heart-rate data)"
    return None, None


def _fmt(sec):
    if not sec:
        return None
    sec = int(round(sec))
    return f"{sec // 3600}:{(sec % 3600) // 60:02d}:{sec % 60:02d}"


def _pace(sec):
    if not sec:
        return None
    p = sec / MARATHON_KM
    return f"{int(p // 60)}:{int(round(p % 60)):02d} /km"


def status():
    import plan
    today = date.today()
    hr = rd.hr_profile()
    ev = next((e for e in db.get_events(include_past=False)
               if e["event_type"] == "race" and plan.race_distance(e) == 42.2), None)
    goal = plan.goal_seconds(ev) if ev else None
    runs = _runs(today)
    hard_pred, hard_run = _hard_effort(runs, hr)
    train_pred, method = _from_training(runs, hr)

    trend = []
    for w in range(11, -1, -1):
        end = today - timedelta(weeks=w)
        rr = _runs(end)
        hp, _ = _hard_effort(rr, hr)
        tp, _ = _from_training(rr, hr)
        trend.append({"week_end": end.isoformat(), "hard_efforts": round(hp) if hp else None,
                      "training": round(tp) if tp else None})

    last4 = _runs(today, 28)
    weekly_km = round(sum(r["distance_km"] for r in last4) / 4, 1)
    longest = max((r["distance_km"] for r in last4), default=0)
    notes = []
    if weekly_km < 50:
        notes.append(f"You're averaging {weekly_km} km/week. Below ~50 km/week, real marathons usually come out "
                     "slower than these predictions, mostly in the last 10 km.")
    if longest < 28 and ev:
        notes.append(f"Longest run in the last 4 weeks is {longest:g} km. The predictions assume you'll build to 30 km+ long runs.")
    if not hard_run:
        notes.append("No hard effort (tempo, intervals, race) in the last 8 weeks, so there's no hard-effort prediction yet.")

    def gap(pred):
        return round((pred - goal) / 60, 1) if pred and goal else None

    return {
        "event": ev and {"name": ev["name"], "date": ev["event_date"], "id": ev["id"],
                         "weeks_to_go": (date.fromisoformat(ev["event_date"]) - today).days // 7},
        "goal": goal and {"time": _fmt(goal), "seconds": goal, "pace": _pace(goal)},
        "hard_efforts": hard_pred and {
            "time": _fmt(hard_pred), "seconds": round(hard_pred), "pace": _pace(hard_pred), "gap_min": gap(hard_pred),
            "from": f"{hard_run['name']} · {hard_run['distance_km']:g} km in {_fmt(hard_run['duration_sec'])[2:] if hard_run['duration_sec'] < 3600 else _fmt(hard_run['duration_sec'])} on {date.fromisoformat(hard_run['date']).strftime('%-d %b')}"},
        "training": train_pred and {"time": _fmt(train_pred), "seconds": round(train_pred), "pace": _pace(train_pred),
                                    "gap_min": gap(train_pred), "from": method},
        "trend": trend, "weekly_km": weekly_km, "longest_km": longest, "notes": notes,
    }
