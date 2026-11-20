"""
Life around training: injuries, weight, uni pressure, sleep consistency and a
weekly balance score.
"""

import re
import time
from datetime import date, datetime, timedelta
from statistics import mean, pstdev

import database as db

# ── Injuries ──────────────────────────────────────────────────────────────────

BODY_PARTS = ["Foot", "Ankle", "Achilles", "Shin", "Calf", "Knee", "Hamstring", "Quad", "Hip", "Glute",
              "IT band", "Lower back", "Upper back", "Shoulder", "Elbow", "Wrist", "Hand", "Ribs",
              "Neck", "Head", "Other"]
RUNNING_PARTS = {"foot", "ankle", "achilles", "shin", "calf", "knee", "hamstring", "quad", "hip",
                 "glute", "it band", "lower back"}

# Restriction levels, mildest first
LEVELS = ["none", "return", "caution", "reduce", "stop"]
LEVEL_TEXT = {
    "stop": "No running until the pain settles — rest or low-impact (bike, swim, mobility).",
    "reduce": "Easy runs only, shorter, and no long or hard runs.",
    "caution": "Easy running is fine; skip hard sessions.",
    "return": "Coming back: a lighter week with no hard sessions.",
}


def _level_for(pain):
    if pain >= 7:
        return "stop"
    if pain >= 4:
        return "reduce"
    if pain >= 1:
        return "caution"
    return "return"


def injury_status():
    """Active (and recently healed) injuries with what they mean for running."""
    today = date.today()
    out, worst = [], "none"
    for inj in db.get_injuries(include_resolved_days=7):
        checks = inj["checks"]
        latest = checks[-1] if checks else {"date": inj["started"], "pain": 0}
        affects_running = inj["body_part"].lower() in RUNNING_PARTS
        if inj["resolved"]:
            level = "return"
        else:
            level = _level_for(latest["pain"])
            # pain-free on the last 3 check-ins → returning
            if len(checks) >= 3 and all(c["pain"] == 0 for c in checks[-3:]):
                level = "return"
        days_since_check = (today - date.fromisoformat(latest["date"])).days
        item = {**inj, "pain": latest["pain"], "last_check": latest["date"], "level": level,
                "affects_running": affects_running, "advice": LEVEL_TEXT.get(level, ""),
                "needs_check": not inj["resolved"] and days_since_check >= 2,
                "label": f"{(inj['side'].lower() + ' ') if inj.get('side') else ''}{inj['body_part'].lower()}".strip()}
        out.append(item)
        if affects_running and LEVELS.index(level) > LEVELS.index(worst):
            worst = level
    return {"injuries": out, "running_level": worst, "advice": LEVEL_TEXT.get(worst, "")}


# ── Weight ────────────────────────────────────────────────────────────────────

SAFE_WEEKLY_PCT = 1.0      # lose no more than ~1 % of body weight a week


def _avg(rows, end, days=7):
    start = (end - timedelta(days=days)).isoformat()
    vals = [r["weight_kg"] for r in rows if start < r["date"] <= end.isoformat()]
    return mean(vals) if vals else None


def weight_status():
    rows = db.get_weights(days=120)
    if not rows:
        return {"has_data": False}
    today = date.today()
    now = _avg(rows, today) or rows[-1]["weight_kg"]
    week_ago = _avg(rows, today - timedelta(days=7))
    weekly = round(now - week_ago, 2) if week_ago else None
    weekly_pct = round(weekly / week_ago * 100, 2) if weekly is not None else None
    out = {"has_data": True, "current": round(now, 1), "latest": rows[-1], "weekly_change": weekly,
           "weekly_pct": weekly_pct, "series": [{"date": r["date"], "kg": r["weight_kg"]} for r in rows]}

    fights = [e for e in db.get_events(include_past=False)
              if e["event_type"] == "fight" and e.get("target_weight_kg")]
    fights.sort(key=lambda e: e["event_date"])
    if fights:
        f = fights[0]
        weeks_left = max((date.fromisoformat(f["event_date"]) - today).days / 7, 0.1)
        to_lose = round(now - f["target_weight_kg"], 1)
        needed = to_lose / weeks_left if to_lose > 0 else 0
        safe = now * SAFE_WEEKLY_PCT / 100
        status, message = "on_track", ""
        if to_lose <= 0:
            status, message = "at_weight", "You're at or under fight weight — hold steady."
        elif needed > safe:
            status = "too_fast"
            message = (f"Needs {needed:.1f} kg/week — more than {SAFE_WEEKLY_PCT:.0f}% of body weight. "
                       "That's too fast to do safely; talk to your coach about the target or timeline.")
        elif weekly is not None and weekly_pct is not None and weekly_pct < -SAFE_WEEKLY_PCT:
            status, message = "losing_fast", "Losing more than 1% a week — eat a bit more to protect training."
        elif weekly is not None and -weekly < needed * 0.6:
            status, message = "behind", f"Aim for about {needed:.1f} kg a week to make weight comfortably."
        else:
            message = f"On track — about {needed:.1f} kg a week needed."
        out["fight"] = {"name": f["name"], "date": f["event_date"], "target": f["target_weight_kg"],
                        "to_lose": to_lose, "weeks_left": round(weeks_left, 1),
                        "needed_per_week": round(needed, 2), "safe_per_week": round(safe, 2),
                        "status": status, "message": message}
    return out


# ── Uni pressure ──────────────────────────────────────────────────────────────

EXAM_RE = re.compile(r"\b(exam|exams|examination|midterm|mid-term|viva|class test)\b", re.I)
DEADLINE_RE = re.compile(r"\b(deadline|due|submission|submit|coursework|assignment|presentation)\b", re.I)
_uni_cache = {}


def uni_events(start, end):
    """Exams and deadlines in [start, end) from your Outlook calendars (by title)."""
    key = (start.isoformat(), end.isoformat())
    hit = _uni_cache.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    out = []
    try:
        import outlook
        if outlook.is_connected():
            for ev in outlook.get_events_in_range(key[0], key[1]):
                subj = ev.get("subject") or ""
                if outlook.is_locked_calendar(ev.get("_calendar")) or subj.startswith("✅"):
                    continue
                kind = "exam" if EXAM_RE.search(subj) else "deadline" if DEADLINE_RE.search(subj) else None
                if kind:
                    st = (ev.get("start") or {}).get("dateTime") or ""
                    out.append({"date": st[:10], "time": None if ev.get("isAllDay") else st[11:16],
                                "title": subj, "kind": kind})
    except Exception as e:
        print(f"[uni] {e}")
    out.sort(key=lambda x: (x["date"], x["time"] or ""))
    _uni_cache[key] = (time.time(), out)
    return out


# ── Sleep consistency ─────────────────────────────────────────────────────────

def _minutes_from_6pm(ts):
    t = datetime.strptime(ts[11:16], "%H:%M")
    return ((t.hour * 60 + t.minute) - 18 * 60) % 1440


def _fmt_clock(mins_from_6pm):
    m = int(round(mins_from_6pm + 18 * 60)) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def sleep_consistency(end=None, nights=7):
    """How regular bed and wake times were over the last N nights (0–100)."""
    end = end or date.today()
    rows = db.get_wellness_range((end - timedelta(days=nights)).isoformat(), (end + timedelta(days=1)).isoformat())
    beds = [_minutes_from_6pm(r["sleep_start"]) for r in rows if r.get("sleep_start")]
    wakes = [_minutes_from_6pm(r["sleep_end"]) for r in rows if r.get("sleep_end")]
    if len(beds) < 3 or len(wakes) < 3:
        return None
    sd = (pstdev(beds) + pstdev(wakes)) / 2
    score = round(max(0, min(100, 100 - (sd - 20) * 1.0)))
    return {"score": score, "spread_min": round(sd), "nights": len(beds),
            "avg_bed": _fmt_clock(mean(beds)), "avg_wake": _fmt_clock(mean(wakes))}


# ── Weekly balance ────────────────────────────────────────────────────────────

def balance_week(monday):
    """Balance score (0–100) for one week across running, sessions, sleep and body."""
    import sessions as sess
    today = date.today()
    end = monday + timedelta(days=7)
    elapsed = 7 if end <= today else max((today - monday).days + 1, 1)
    target = int(db.get_setting("runs_per_week", "5") or 5)
    parts = {}

    runs = [r for r in db.get_activities_in_range(monday.isoformat(), end.isoformat()) if r.get("type") == "Run"]
    expected = target * elapsed / 7
    parts["running"] = round(min(len(runs) / expected, 1) * 100) if expected else None

    try:
        ss = [s for s in sess.get_sessions_with_assumptions(days=(today - monday).days + 8)
              if monday.isoformat() <= s["session_date"] < min(end, today + timedelta(days=1)).isoformat()]
        done = [s for s in ss if (s["attended"] if s.get("attended") is not None else s.get("assumed_attended"))]
        parts["sessions"] = round(len(done) / len(ss) * 100) if ss else None
    except Exception:
        parts["sessions"] = None

    wl = db.get_wellness_range(monday.isoformat(), end.isoformat())
    sl = [w["sleep_sec"] for w in wl if w.get("sleep_sec")]
    if sl:
        dur = min(mean(sl) / 3600 / 8, 1) * 100
        cons = sleep_consistency(min(end - timedelta(days=1), today))
        parts["sleep"] = round(dur * 0.7 + (cons["score"] if cons else dur) * 0.3)
    else:
        parts["sleep"] = None

    pains = []
    for inj in db.get_injuries(include_resolved_days=400):
        for c in inj["checks"]:
            if monday.isoformat() <= c["date"] < end.isoformat():
                pains.append(c["pain"])
    parts["body"] = round(100 - max(pains) * 10) if pains else 100

    vals = [v for v in parts.values() if v is not None]
    uni = uni_events(monday, end) if monday <= today + timedelta(days=60) else []
    return {"week_start": monday.isoformat(), "score": round(mean(vals)) if vals else None,
            "parts": parts, "uni_count": len(uni), "partial": end > today}


def balance(weeks=8):
    monday = date.today() - timedelta(days=date.today().weekday())
    return [balance_week(monday - timedelta(weeks=i)) for i in range(weeks - 1, -1, -1)]
