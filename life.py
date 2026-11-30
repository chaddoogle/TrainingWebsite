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
    "reduce": "Easy runs only, shorter, and no long or quality runs.",
    "caution": "Easy running is fine; skip quality sessions.",
    "return": "Coming back: a lighter week with no quality sessions.",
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
        out["fight"] = _fight_weight(fights[0], now, weekly, weekly_pct, latest=rows[-1])
        if out["fight"].get("basis") == "latest":
            # In fight week the scale today is what counts, not a lagging average
            out["current"] = out["fight"]["current"]
            out["current_basis"] = "latest"
    out.setdefault("current_basis", "avg7")
    return out


# ── Fight weight & fight week ─────────────────────────────────────────────────
# How much can come off in fight week (water / gut contents / glycogen) depends
# on recovery time between weigh-in and fight. Conservative limits:
ACUTE_LIMIT_PCT = {"day_before": 3.0, "day_of": 1.5}


LATEST_MAX_AGE_DAYS = 2    # in fight week, trust the latest weigh-in if it's this recent


def _fight_weight(f, now, weekly, weekly_pct, latest=None):
    today = date.today()
    fight_day = date.fromisoformat(f["event_date"])
    weigh_in = f.get("weigh_in")
    weigh_day = fight_day - timedelta(days=1) if weigh_in == "day_before" else fight_day
    target = f["target_weight_kg"]
    acute_pct = ACUTE_LIMIT_PCT.get(weigh_in, ACUTE_LIMIT_PCT["day_of"])
    walk_around = round(target * (1 + acute_pct / 100), 1)   # where to be at the start of fight week
    fight_week_start = weigh_day - timedelta(days=6)
    # Weeks out, the 7-day average smooths out day-to-day water swings. In fight
    # week weight moves fast on purpose (water loading, low residue, taper), and
    # an average lags 3-4 days behind, so use the latest weigh-in instead.
    basis = "avg7"
    if latest and today >= fight_week_start:
        age = (today - date.fromisoformat(latest["date"])).days
        if age <= LATEST_MAX_AGE_DAYS:
            now, basis = latest["weight_kg"], "latest"
    weeks_left = max((fight_week_start - today).days / 7, 0.1)
    to_lose = round(now - walk_around, 1)
    needed = to_lose / weeks_left if to_lose > 0 and today < fight_week_start else 0
    safe = now * SAFE_WEEKLY_PCT / 100

    status, message = "on_track", ""
    if today >= fight_week_start:
        status, message = "fight_week", "Fight week — follow the day-by-day plan below."
        if now - target > target * acute_pct / 100 + 0.3:
            status = "too_fast"
            message = (f"You're {now - target:.1f} kg over with fight week started — more than the "
                       f"{acute_pct:g}% that's safe to cut for a {'day-before' if weigh_in == 'day_before' else 'same-day'} weigh-in. "
                       "Talk to your coach about the weight class.")
    elif to_lose <= 0:
        status, message = "at_weight", f"You're within the fight-week cut already — hold around {walk_around} kg."
    elif needed > safe:
        status = "too_fast"
        message = (f"Needs {needed:.1f} kg/week to reach {walk_around} kg by fight week — more than "
                   f"{SAFE_WEEKLY_PCT:.0f}% of body weight. Too fast to do safely; talk to your coach.")
    elif weekly is not None and weekly_pct is not None and weekly_pct < -SAFE_WEEKLY_PCT:
        status, message = "losing_fast", "Losing more than 1% a week — eat a bit more to protect training."
    elif weekly is not None and -weekly < needed * 0.6:
        status, message = "behind", f"Aim for about {needed:.1f} kg a week to reach {walk_around} kg by fight week."
    else:
        message = f"On track — about {needed:.1f} kg a week to reach {walk_around} kg by fight week."

    if today >= fight_week_start and basis != "latest":
        message += " No weigh-in in the last 2 days — weigh yourself each morning this week so the plan uses today's weight."

    res = {"id": f["id"], "name": f["name"], "date": f["event_date"], "target": target,
           "weigh_in": weigh_in, "weigh_in_time": f.get("weigh_in_time"), "weigh_in_date": weigh_day.isoformat(),
           "acute_limit_pct": acute_pct, "walk_around": walk_around, "to_lose": to_lose,
           "weeks_left": round(weeks_left, 1), "needed_per_week": round(needed, 2), "safe_per_week": round(safe, 2),
           "status": status, "message": message, "needs_weigh_in_info": not weigh_in,
           "current": round(now, 1), "basis": basis}
    if weigh_in and (weigh_day - today).days <= 13:
        res["fight_week"] = fight_week_plan(res, now)
    return res


def fight_week_plan(f, now):
    """Day-by-day plan for the 6 days before weigh-in, weigh-in day and rehydration.
    Water is only manipulated if the remaining cut needs it."""
    weigh_day = date.fromisoformat(f["weigh_in_date"])
    target = f["target"]
    over = max(now - target, 0)
    over_pct = over / now * 100 if now else 0
    day_before = f["weigh_in"] == "day_before"
    limit_pct = f["acute_limit_pct"]
    # Never plan a cut bigger than the safe limit for this weigh-in format
    exceeds_safe = over_pct > limit_pct + 0.3
    plan_pct = min(over_pct, limit_pct)
    plan_kg = now * plan_pct / 100
    use_water = plan_pct > 1.0                 # under ~1 %: gut/salt/carb changes are enough
    water_load = use_water and day_before      # same-day weigh-in: no water loading, only a mild taper
    low_carb = plan_pct > 2.0
    t = f.get("weigh_in_time") or ("evening" if day_before else "morning")

    def L(ml_per_kg):
        return f"{now * ml_per_kg / 1000:.1f} L"

    days = []
    for offset in range(-6, 1):
        d = weigh_day + timedelta(days=offset)
        items = []
        if offset <= -4:
            label = "Normal eating"
            items.append("Eat normally, plenty of veg and protein. Keep training light-moderate.")
            if water_load:
                label = "Water loading"
                items.insert(0, f"Drink about {L(80)} of water spread through the day (~80 ml per kg).")
            items.append("Normal salt.")
        elif offset in (-3, -2):
            label = "Low residue"
            items.append("Low-fibre foods: white rice, white bread, eggs, chicken/fish, yoghurt. Skip veg, beans, oats, wholegrains (aim under ~10 g fibre).")
            items.append("No added salt; avoid processed/salty foods.")
            if water_load:
                items.insert(0, f"Keep water high: about {L(80 if offset == -3 else 60)}.")
            if low_carb:
                items.append("Lower carbs (roughly 50–100 g) to let some glycogen-bound water go.")
        elif offset == -1:
            label = "Taper water" if use_water else "Low residue"
            if water_load:
                items.append(f"Cut water to about {L(15)} (~15 ml per kg), sipped through the day.")
            elif use_water:
                items.append(f"Slightly less water than usual — about {L(30)} — and stop drinking large amounts in the evening.")
            items.append("Small, low-fibre, low-salt meals. Light shakeout only.")
            items.append("Weigh yourself in the evening and the morning to see where you are.")
        else:
            label = "Weigh-in day"
            items.append(f"Weigh-in: {t}. Sip only small amounts before it if you're still over.")
            items.append("Small low-residue breakfast if there's room under the limit.")
        days.append({"date": d.isoformat(), "offset": offset, "label": label, "items": items})

    lost_est = round(max(plan_kg, 0), 1)
    rehydrate = (
        [f"Straight after weigh-in: drink about {max(lost_est, 0.5) * 1.5:.1f} L (150% of what you cut) over the next 4–6 hours, "
         "with electrolytes/sodium (e.g. a rehydration drink).",
         "Then carb-rich, low-fibre meals (rice, pasta, bagels, fruit juice) — around 5–8 g carbs per kg before the fight.",
         "Normal salt again. Avoid big fatty or high-fibre meals.",
         "Sleep well and keep sipping fluids up to the fight."]
        if day_before else
        [f"Straight after weigh-in: drink about {max(lost_est, 0.5) * 1.5:.1f} L with electrolytes, sipped steadily.",
         "Small, easy carb snacks (bananas, rice cakes, sports drink) rather than a big meal.",
         "Little recovery time — don't cut more than planned."])
    return {
        "days": days,
        "rehydrate": rehydrate,
        "over_kg": round(over, 1), "over_pct": round(over_pct, 1),
        "plan_kg": round(plan_kg, 1), "limit_pct": limit_pct,
        "exceeds_safe": exceeds_safe,
        "warning": (f"You're {over:.1f} kg ({over_pct:.1f}%) over — more than the {limit_pct:g}% that's safe to cut for a "
                    f"{'day-before' if day_before else 'same-day'} weigh-in. This plan only covers {plan_kg:.1f} kg. "
                    "Don't try to cut the rest — talk to your coach about the weight class or the fight.")
                   if exceeds_safe else None,
        "uses_water_cut": use_water,
        "safety": ("General guidance — check it with your coach. Don't use saunas, sweat suits, diuretics or laxatives. "
                   "Stop and get help if you feel dizzy, confused, have a racing heart or stop needing to pee."),
    }


# ── Uni pressure ──────────────────────────────────────────────────────────────

EXAM_RE = re.compile(r"\b(exam|exams|examination|midterm|mid-term|viva|class test)\b", re.I)
DEADLINE_RE = re.compile(r"\b(deadline|due|submission|submit|coursework|assignment|presentation)\b", re.I)
_uni_cache = {}


def pretty_title(subj):
    """University exam-timetable titles ("2026/7_10_PHYS09055_SV1_001_SEM1 - PHYS09055: Fourier … - December")
    → "Fourier … exam (PHYS09055)"; anything else unchanged."""
    m = re.search(r"\b([A-Z]{3,4}\d{5}): (.+?)(?: - (?:December|April|May|August|Resit).*)?$", subj or "")
    return f"{m.group(2)} exam ({m.group(1)})" if m and re.search(r"_SEM\d|_S[VE]\d_", subj) else subj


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
                body = ev.get("bodyPreview") or ""
                kind = ("exam" if EXAM_RE.search(subj) or re.search(r"\bexam diet\b|^\s*exam\b", body, re.I)
                        else "deadline" if DEADLINE_RE.search(subj) else None)
                m = re.search(r"\b([A-Z]{3,4}\d{5}): (.+?)(?: - (?:December|April|May|August|Resit).*)?$", subj)
                if kind == "exam" and m:
                    subj = f"{m.group(2)} exam ({m.group(1)})"     # "2026/7_10_PHYS09055_SV1… - PHYS09055: Fourier…" → readable
                if kind:
                    st = (ev.get("start") or {}).get("dateTime") or ""
                    out.append({"date": st[:10], "time": None if ev.get("isAllDay") else st[11:16],
                                "title": subj, "kind": kind, "source": "calendar",
                                "location": (ev.get("location") or {}).get("displayName") or ""})
    except Exception as e:
        print(f"[uni] {e}")
    # Exams you added by hand (Events → Exams)
    try:
        import uni
        have = {(u["date"], u["title"].lower()) for u in out}
        for e in uni.manual_exams():
            if key[0] <= e["date"] < key[1]:
                title = f"{e['course'] or 'Exam'} exam" + (f" ({e['code']})" if e.get("code") else "")
                if not any(u["date"] == e["date"] and e.get("code") and e["code"] in u["title"] for u in out) \
                        and (e["date"], title.lower()) not in have:
                    out.append({"date": e["date"], "time": e.get("time"), "title": title, "kind": "exam",
                                "source": "manual", "id": e["id"], "location": e.get("place") or ""})
    except Exception as e:
        print(f"[uni] manual exams: {e}")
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


# ── Sleep detail ──────────────────────────────────────────────────────────────

NIGHT_KEYS = ("date", "sleep_sec", "sleep_score", "sleep_start", "sleep_end", "avg_respiration", "avg_spo2", "avg_sleep_stress", "restless_moments", "hrv_last_night", "resting_hr", "body_battery_high", "avg_stress")


def sleep_report(nights=14, target_h=8.0):
    """Last night in detail, recent nights for a chart, averages and sleep debt."""
    end = date.today()
    rows = [r for r in db.get_wellness_range((end - timedelta(days=nights - 1)).isoformat(),
                                             (end + timedelta(days=1)).isoformat()) if r.get("sleep_sec")]
    if not rows:
        return {"has_data": False}
    last = rows[-1]

    def stages(r):
        return {k: r.get(f"{k}_sleep_sec") or 0 for k in ("deep", "light", "rem", "awake")}

    week = rows[-7:]
    avg = lambda key: (round(mean([r[key] for r in week if r.get(key) is not None]), 1)
                       if any(r.get(key) is not None for r in week) else None)
    debt_h = round(sum(max(target_h - r["sleep_sec"] / 3600, 0) for r in week), 1)
    return {
        "has_data": True,
        "last": {**{k: last.get(k) for k in NIGHT_KEYS}, "stages": stages(last)},
        "nights": [{**{k: r.get(k) for k in NIGHT_KEYS}, "score": r.get("sleep_score"), "stages": stages(r)}
                   for r in rows],
        "avg7": {"sleep_h": round(mean([r["sleep_sec"] for r in week]) / 3600, 2), "score": avg("sleep_score"),
                 "respiration": avg("avg_respiration"), "spo2": avg("avg_spo2")},
        "debt_h": debt_h, "target_h": target_h,
        "consistency": sleep_consistency(),
    }
