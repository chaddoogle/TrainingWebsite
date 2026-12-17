"""
Workout suggestion engine.

Every pace and distance is derived from your own recent runs (last 8 weeks):
  - Current fitness: your best recent effort, converted to an equivalent 5K
    time with Riegel's formula. Training paces are set relative to that.
  - Easy pace is also anchored to the pace you actually run most of your runs at.
  - Distances come from your typical (median) run, your longest recent run and
    your average weekly volume, with at most ~10 % progression.
"""

from datetime import date, datetime, timedelta
from statistics import median
import database as db
import workout_steps as ws
import readiness as rd
import training_style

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


def _usual_long_km(runs, weeks=6):
    """Your typical long run: the median of each week's longest run over the last
    few weeks — so a one-off 20 miler doesn't set the level for every long run."""
    today = date.today()
    weekly_max = []
    for w in range(weeks):
        end = today - timedelta(days=7 * w)
        start = end - timedelta(days=7)
        wk = [r["distance_km"] for r in runs if start.isoformat() < r["date"] <= end.isoformat()]
        if wk:
            weekly_max.append(max(wk))
    return median(weekly_max) if weekly_max else max(r["distance_km"] for r in runs)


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
        "usual_long_km": _usual_long_km(runs),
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


# ── Day context: readiness + Muay Thai ────────────────────────────────────────

def _expected_session_re(ev, stats):
    """Expected effort score for a scheduled (not yet rated) Muay Thai session,
    using your average rating for that calendar (6/10 if unknown)."""
    rating = (stats.get(ev.get("_calendar"), {}) or {}).get("avg_rating") or 6
    try:
        s = datetime.strptime(ev["start"]["dateTime"][:19], "%Y-%m-%dT%H:%M:%S")
        e = datetime.strptime(ev["end"]["dateTime"][:19], "%Y-%m-%dT%H:%M:%S")
        minutes = (e - s).total_seconds() / 60
    except Exception:
        minutes = 60
    return rating / 10 * minutes / 60 * 100 * rd.class_factor(db.session_kind_for(ev.get("_calendar")))


def _hard_mt_days(day):
    """Return ([kinds hard the day before], [kinds hard on the day]) — Muay Thai,
    kickboxing, or a gym session rated 8/10+."""
    prev, same = (day - timedelta(days=1)).isoformat(), day.isoformat()
    hard = {prev: set(), same: set()}
    # Sessions already done (rated or assumed) from the Sessions tracker
    for d, x in rd.daily_loads(days=max(3, (date.today() - day).days + 3)).items():
        if d in hard:
            hard[d].update(x.get("hard_kinds", []))
    # Scheduled sessions from Outlook (today / future), using your average rating per calendar
    if day >= date.today() - timedelta(days=1):
        try:
            import outlook
            if outlook.is_connected():
                stats = db.get_session_manual_stats()
                for ev in outlook.get_events_in_range(prev, (day + timedelta(days=1)).isoformat()):
                    start = (ev.get("start") or {}).get("dateTime") or ""
                    kind = db.session_kind_for(ev.get("_calendar"))
                    if start[:10] not in hard or not kind or outlook.is_run_title(ev.get("subject")):
                        continue
                    avg = (stats.get(ev.get("_calendar"), {}) or {}).get("avg_rating") or 6
                    if rd.is_hard_session(kind, _expected_session_re(ev, stats), avg):
                        hard[start[:10]].add(kind)
        except Exception:
            pass
    return sorted(hard[prev]), sorted(hard[same])


def _day_context(day):
    today = date.today()
    ctx = {"date": day.isoformat(), "readiness": None, "notes": [],
           "same_week": day - timedelta(days=day.weekday()) == today - timedelta(days=today.weekday())}
    st = training_style.current()
    ctx["style"] = st
    if day == date.today():
        try:
            r = rd.get_readiness()
            ctx["readiness"] = r["score"]
            if r["score"] is not None:
                ctx["notes"].append(f"Readiness {r['score']} ({r['label'].lower()})")
                ctx["readiness_why"] = r.get("why")
        except Exception:
            pass
    if day <= today + timedelta(days=13):
        try:
            import life
            ctx["injury_level"] = life.injury_status()["running_level"]
            if ctx["injury_level"] != "none":
                ctx["notes"].append({"stop": "injury — no running", "reduce": "injury — easy only",
                                     "caution": "niggle — nothing hard", "return": "returning from injury"}[ctx["injury_level"]])
        except Exception:
            ctx["injury_level"] = "none"
    prev_hard, same_hard = _hard_mt_days(day)
    label = lambda kinds: " & ".join(
        ("heavy gym" if k == "gym" else "hard " + db.SESSION_KINDS[k]["label"].replace("Kickboxing", "kickboxing"))
        for k in kinds)
    ready = ctx["readiness"] is None or ctx["readiness"] >= st["ready"]
    # Hard days hard, easy days easy: in Balanced/Aggressive a hard class the
    # same day doesn't stop a quality run — it makes that day the hard day.
    block_same = bool(same_hard) and not st["same_day_hard_ok"]
    after = st["day_after_hard_ok"]
    block_prev = bool(prev_hard) and not (after is True or (after == "if_ready" and ready and not same_hard))
    if prev_hard:
        ctx["notes"].append(f"{label(prev_hard)} the day before")
    if same_hard:
        ctx["notes"].append(f"{label(same_hard)} that day")
    ctx["mt_block"] = block_same or block_prev
    ctx["prev_hard"], ctx["same_hard"] = label(prev_hard), label(same_hard)
    ctx["hard_day"] = bool(same_hard) and not block_same      # pair a quality run with the class
    return ctx


# ── Main entry point ───────────────────────────────────────────────────────────

def get_suggestions(for_date=None):
    return get_suggestions_with_context(for_date)["suggestions"]


def get_suggestions_with_context(for_date=None):
    """Suggestions tailored to a day: readiness (today only), Muay Thai the day
    before / same day, quality sessions already done this week, HR targets."""
    day = date.fromisoformat(for_date) if for_date else date.today()
    ctx = _day_context(day)
    base = _base_suggestions()
    if not base or base[0].get("type", "").startswith("Start Here"):
        return {"suggestions": base, "context": ctx}
    try:
        import plan
        workout, label = plan.workout_for(day)
    except Exception as e:
        print(f"[suggestions] plan unavailable: {e}")
        workout, label = None, None
    if label:
        ctx["plan"] = label
        # The week's plan decides how many quality runs there are
        try:
            wp = plan.week_plan(day)
            ctx["plan_quality_runs"] = wp.get("quality_runs") if wp else None
            ctx["plan_rest"] = bool(wp) and not workout and any(
                x["date"] == day.isoformat() and x["rest"] for x in wp["days"])
        except Exception:
            pass
    if workout and workout.get("pace_sec_km"):
        workout = {**workout, "type": workout["type"], "tips": list(workout.get("tips", [])),
                   "description": f"Plan: {workout['description']}"}
        base = [workout] + [b for b in base if b["type"] != workout["type"]]
    return {"suggestions": _adjust(base, ctx), "context": ctx}


def _adjust(suggestions, ctx):
    hr = rd.hr_profile()
    z = {zn["zone"]: zn for zn in hr["zones"]} if hr else None
    hr_targets = {
        "Recovery Run": f"under {z[1]['high']} bpm" if z else None,
        "Easy Run": f"under {z[2]['high']} bpm" if z else None,
        "Long Run": (lambda b: f"{b[0]}–{b[1]} bpm (60–75 % of max)" if b else None)(rd.maxhr_bpm(*rd.LONG_MAXHR)),
        "Mileage Builder": f"under {z[2]['high']} bpm" if z else None,
        "Tempo Run": f"{z[4]['low']}–{z[4]['high']} bpm" if z else None,
        "Interval Session": f"{z[4]['high']}+ bpm by the end of each rep" if z else None,
    }
    score = ctx["readiness"]
    injury = ctx.get("injury_level", "none")
    if injury == "stop":
        return [{"type": "Rest from running", "icon": "🩹", "distance_km": 0, "target_pace": "—", "pace_sec_km": None,
                 "effort": "Recovery", "priority": 0, "tips": ["Bike, swim or mobility if it doesn't hurt",
                                                               "Log how it feels so the plan knows when to build back"],
                 "description": "Your injury needs rest from running. Low-impact cardio is fine if it's pain-free.",
                 "context": "; ".join(ctx["notes"])}]
    st = ctx.get("style") or training_style.current()
    low = ctx["mt_block"] or (score is not None and score < st["low"]) or injury in ("caution", "reduce", "return")
    moderate = not low and score is not None and score < st["ready"]
    # "This week" rules only make sense for days in the current week
    quality_done = _quality_runs_this_week() if ctx.get("same_week") else 0
    quality_cap = ctx["plan_quality_runs"] if ctx.get("plan_quality_runs") is not None else st["quality_runs"]
    if ctx.get("plan_rest"):
        low = True               # the plan has a rest day here: offer easy options only
    why = _why_line(ctx, low, moderate, quality_done, quality_cap, injury)

    out = []
    for s in suggestions:
        s = dict(s)
        s.setdefault("tips", [])
        hard = s["type"] in ("Tempo Run", "Interval Session") or bool(s.get("hard"))
        if hard and low:
            continue
        if s["type"] == "Interval Session" and moderate:
            continue
        if s["type"] == "Mileage Builder" and (low or not ctx.get("same_week")):
            continue
        if injury == "reduce" and s["type"] == "Long Run":
            continue
        if injury == "reduce" and s.get("distance_km"):
            s["distance_km"] = min(s["distance_km"], 6.0)
        if hard and quality_done >= quality_cap and not s.get("from_plan"):
            s["priority"] += 3
            s["tips"] = [f"You've already done {quality_done} quality run{'s' if quality_done > 1 else ''} this week — "
                         f"{quality_cap} is the target ({st['label']})"] + s["tips"]
        if hard and ctx.get("hard_day") and not quality_done >= quality_cap:
            s["priority"] -= 0.5           # pair it with the class: run in the morning, class in the evening
            s["tips"] = ["Run it in the morning and keep tomorrow easy"] + s["tips"]
        if s["type"] == "Long Run" and low:
            s["distance_km"] = _round_km(max(s["distance_km"] * 0.75, 3))
            s["description"] = f"Shortened to {s['distance_km']} km today — keep it fully easy."
            s["priority"] += 2
        if not s.get("target_hr") and hr_targets.get(s["type"]):
            s["target_hr"] = hr_targets[s["type"]]
        if s.get("target_hr"):
            s["tips"] = [f"Heart rate: {s['target_hr']}"] + [t for t in s["tips"] if not t.startswith("Heart rate:")]
        out.append(s)

    if low:
        easy = next((s for s in out if s["type"] == "Easy Run"), None)
        if easy:
            rec_km = _round_km(max(easy["distance_km"] * 0.6, 3))
            slow_pace = easy["pace_sec_km"] + 15
            out.insert(0, {
                **easy,
                "type": "Recovery Run",
                "icon": "💤",
                "distance_km": rec_km,
                "target_pace": f"{_fmt_pace(slow_pace)[:-4]} or slower /km",
                "pace_sec_km": slow_pace,
                "effort": "Very easy (3/10)", "intensity_level": 1, "time_based": False,
                "description": f"Short and very easy — {', '.join(ctx['notes'])}. Rest is also fine.",
                "tips": ([f"Heart rate: {hr_targets['Recovery Run']}"] if hr_targets["Recovery Run"] else [])
                        + ["No watch-checking for pace — go by feel"],
                "target_hr": hr_targets["Recovery Run"],
                "steps": [ws.step("easy", ws.km(rec_km), f"{_fmt_pace(slow_pace)[:-4]} or slower /km", label="Very easy")],
                "priority": 0,
            })
    for s in out:
        if ctx["notes"]:
            s["context"] = "; ".join(ctx["notes"])
        s["why"] = " · ".join(x for x in (s.get("why"), why) if x) if s.get("from_plan") else (s.get("why") or why)
    seen, uniq = set(), []
    for sg in sorted(out, key=lambda x: x["priority"]):
        if sg["type"] in seen:
            continue
        seen.add(sg["type"])
        _finish(sg)
        uniq.append(sg)
    import workout_library
    return uniq[:16 + len(workout_library.saved())]   # your imported workouts on top of the usual 16


def _why_line(ctx, low, moderate, quality_done, quality_cap, injury):
    """Plain-English reason for today's suggestions."""
    st = ctx.get("style") or training_style.current()
    bits = []
    score = ctx.get("readiness")
    if injury != "none":
        bits.append({"stop": "Injury: no running", "reduce": "Injury: easy only", "caution": "Niggle: nothing hard",
                     "return": "Building back from injury"}[injury])
    if ctx.get("mt_block"):
        what = ctx.get("same_hard") if ctx.get("same_hard") and not st["same_day_hard_ok"] else ctx.get("prev_hard")
        when = "today" if what == ctx.get("same_hard") and ctx.get("same_hard") else "yesterday"
        bits.append(f"Easy: {what} {when}" + (" and readiness isn't at Ready" if when == "yesterday" and st["day_after_hard_ok"] == "if_ready" else ""))
    elif ctx.get("hard_day"):
        bits.append(f"{ctx['same_hard'].capitalize()} today, so this is a hard day: quality run in the morning, easy tomorrow")
    elif ctx.get("prev_hard"):
        bits.append(f"{ctx['prev_hard'].capitalize()} yesterday, but readiness is good, so a quality run is fine")
    if ctx.get("plan_rest"):
        bits.append("Rest day in your plan: rest, or something very easy if you want to move")
    if score is not None:
        if low and not ctx.get("mt_block") and injury == "none" and not ctx.get("plan_rest"):
            bits.append(f"Readiness {score} is under {st['low']}")
        elif moderate:
            bits.append(f"Readiness {score}: steady sessions OK, intervals held back")
        elif not low:
            bits.append(f"Readiness {score} is Ready")
    if ctx.get("same_week"):
        bits.append(f"{quality_done}/{quality_cap} quality runs done this week" if quality_cap else
                    f"{quality_done} quality run{'s' if quality_done != 1 else ''} done; no more planned this week")
    return " · ".join(bits) + (f" ({st['label']})" if bits else "")


def _quality_runs_this_week():
    """Runs this week that were hard (tempo/interval effort)."""
    monday = (date.today() - timedelta(days=date.today().weekday())).isoformat()
    runs = [r for r in db.get_recent_runs(days=8) if r["date"] >= monday]
    if not runs:
        return 0
    hr = rd.hr_profile()
    paces = [r["avg_pace_sec_km"] for r in db.get_recent_runs(days=56) if r.get("avg_pace_sec_km")]
    typical = median(paces) if paces else None
    return sum(1 for r in runs if rd.is_quality_run(r, hr, typical))


def runner_profile():
    """(profile, pace zones) from the last 8 weeks of runs, or (None, None)."""
    runs = [r for r in db.get_recent_runs(days=HISTORY_DAYS)
            if (r.get("distance_km") or 0) >= MIN_RUN_KM and r.get("duration_sec")
            and PACE_SANE[0] <= (r.get("avg_pace_sec_km") or 0) <= PACE_SANE[1]]
    if len(runs) < 2:
        return None, None
    p = _profile(runs)
    return p, _paces(p)


def _base_suggestions():
    goal = db.get_setting("goal_type", "general")
    runs = [r for r in db.get_recent_runs(days=HISTORY_DAYS)
            if (r.get("distance_km") or 0) >= MIN_RUN_KM and r.get("duration_sec")
            and PACE_SANE[0] <= (r.get("avg_pace_sec_km") or 0) <= PACE_SANE[1]]
    if len(runs) < 2:
        return _default_suggestions(goal)

    p = _profile(runs)
    z = _paces(p)
    basis = (f"Based on your {p['n']} runs in the last 8 weeks: usually {p['typical_km']:.1f} km "
             f"at {_fmt_pace(p['typical_pace'])}, long runs usually {p['usual_long_km']:.1f} km, "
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
        "steps": [ws.step("easy", ws.km(easy_km), _fmt_range(*z["easy"]))],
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
            "steps": [ws.step("warm", ws.km(wu), _fmt_range(*z["easy"])),
                      ws.step("work", ws.km(tempo_block), _fmt_range(*z["tempo"]), label="Tempo"),
                      ws.step("cool", ws.km(cd), _fmt_range(*z["easy"]))],
            "tips": [
                "Tempo pace should feel controlled — you could hold it for about an hour",
                "If the last km is a struggle, start the next tempo 5 s/km slower",
            ],
            "basis": basis,
            "priority": 1 if fresh else 3,
        })

    # 3 — Long run: ~10 % past your longest recent run
    usual = p["usual_long_km"]
    long_km = _round_km(_clamp(max(usual * 1.25, p["typical_km"] * 1.6),
                               usual, min(max(usual + 4, p["typical_km"] * 1.6), _long_run_cap(goal),
                                          max(p["weekly_km"] * 0.45, 10))))
    suggestions.append({
        "type": "Long Run",
        "icon": "🔵",
        "distance_km": long_km,
        "target_pace": _long_target(z).split(" · ")[0],
        "pace_sec_km": round(sum(z["long"]) / 2),
        "effort": "Easy, steady (5/10)",
        "description": (f"Your long runs are usually about {usual:.1f} km — this nudges it to {long_km} km at easy pace."
                        if long_km > usual else f"A steady {long_km} km at easy pace."),
        "steps": [ws.step("easy", ws.km(long_km), _long_target(z), label="Long run, RPE 3 → 4–5")],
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
            "steps": [ws.step("warm", ws.km(wu), _fmt_range(*z["easy"])),
                      ws.step("work", "800 m", f"{_fmt_range(*z['interval'])} ({_fmt_time(0.8 * z['interval'][0])}–{_fmt_time(0.8 * z['interval'][1])})",
                              label="Reps", reps=reps, recovery=f"{int(jog * 1000)} m jog"),
                      ws.step("cool", ws.km(cd), _fmt_range(*z["easy"]))],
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
            "steps": [ws.step("easy", ws.km(km), _fmt_range(*z["easy"]))],
            "basis": basis,
            "priority": 3,
        })

    suggestions += _variants(p, z, basis)
    for sg in suggestions:
        _finish(sg)
    suggestions.sort(key=lambda x: x["priority"])
    return suggestions


def _long_target(z):
    """Long-run target (same as the plan's): ≥ 90 s/mile slower than goal marathon pace, 60–75 % of max HR."""
    try:
        import plan
        ev = plan.target_event()
        gs, d = plan.goal_seconds(ev), plan.race_distance(ev) if ev else None
        mp = gs / d if gs and d and d >= 42 else None
    except Exception:
        mp = None
    slow = max(mp + rd.LONG_SLOWER_THAN_MP, z["long"][0]) if mp else z["long"][0]
    band = rd.maxhr_bpm(*rd.LONG_MAXHR)
    return f"{_fmt_pace(slow)[:-4]} /km or slower" + (f" · {band[0]}–{band[1]} bpm" if band else "")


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


# ── More options: different lengths, times and intensities ────────────────────

INTENSITY = {1: "Very easy", 2: "Easy", 3: "Moderate", 4: "Hard", 5: "Very hard"}
TYPE_INTENSITY = {"Recovery Run": 1, "Easy Run": 2, "Long Run": 2, "Mileage Builder": 2, "Shakeout": 1,
                  "Club Run": 2, "Hills & Strides": 3, "Marathon-pace Run": 3, "Marathon-pace Long Run": 3,
                  "Threshold Intervals": 4, "Tempo Run": 4,
                  "Interval Session": 5, "Fight Conditioning": 5}


def _finish(sg):
    """Every suggestion gets a duration, an intensity level and steps."""
    if not sg.get("steps") and sg.get("distance_km"):
        sg["steps"] = [ws.step("easy", ws.km(sg["distance_km"]), sg.get("target_pace") or "easy")]
    if sg.get("distance_km") and sg.get("pace_sec_km") and not sg.get("time_based"):
        sg["duration_min"] = round(sg["distance_km"] * sg["pace_sec_km"] / 60)
    if sg.get("steps") and sg.get("pace_sec_km"):          # structured runs: the steps say how long it takes
        mins = ws.duration_min(sg["steps"], sg["pace_sec_km"])
        if mins:
            sg["duration_min"] = mins
    lvl = sg.get("intensity_level") or TYPE_INTENSITY.get(sg["type"], 2)
    sg["intensity_level"], sg["intensity"] = lvl, INTENSITY[lvl]


def _variants(p, z, basis):
    """Extra choices around your usual runs: time-based easy runs, and a range of
    quality sessions, all from your own paces."""
    easy_mid = sum(z["easy"]) / 2
    tempo_mid = sum(z["tempo"]) / 2
    int_mid = sum(z["interval"]) / 2
    km_for = lambda minutes, pace: _round_km(minutes * 60 / pace)
    out = []

    E, T, I = _fmt_range(*z["easy"]), _fmt_range(*z["tempo"]), _fmt_range(*z["interval"])

    def add(type_, icon, minutes, pace_mid, target, level, desc, tips, prio, hard=False, km=None, steps=None):
        km = km or km_for(minutes, pace_mid)
        out.append({"type": type_, "icon": icon, "distance_km": km, "duration_min": minutes, "time_based": True,
                    "steps": steps or [ws.step("easy", ws.mins(minutes), target)],
                    "target_pace": target, "pace_sec_km": round(minutes * 60 / km) if km else round(pace_mid),
                    "effort": INTENSITY[level], "intensity_level": level, "hard": hard,
                    "description": desc, "tips": tips, "basis": basis, "priority": prio})

    add("Recovery Run", "💤", 25, easy_mid + 20, f"{_fmt_pace(easy_mid + 20)[:-4]} or slower /km", 1,
        "25 minutes very easy — for the day after a quality session.", ["Go by feel, not pace"], 6)
    add("Easy 30 min", "🟢", 30, easy_mid, _fmt_range(*z["easy"]), 2,
        "A short easy run when you're busy.", ["Conversational the whole way"], 6)
    add("Easy 45 min", "🟢", 45, easy_mid, _fmt_range(*z["easy"]), 2,
        "45 minutes at easy pace — the bread and butter of marathon training.", ["Relaxed, steady rhythm"], 6)
    add("Easy 60 min", "🟢", 60, easy_mid, _fmt_range(*z["easy"]), 2,
        "An hour easy for extra aerobic volume.", ["Take water if it's warm"], 7)
    add("Easy + Strides", "🟢", 40, easy_mid, _fmt_range(*z["easy"]), 2,
        "35 minutes easy, then 6 × 20 s relaxed fast strides with full recovery.",
        ["Strides are quick but smooth, not sprints"], 7,
        steps=[ws.step("easy", "35 min", E), ws.step("strides", "20 s", "quick, relaxed", reps=6, recovery="walk back")])

    prog_km = _round_km(_clamp(p["typical_km"], 5, 12))
    add("Progression Run", "🟠", round(prog_km * (easy_mid + tempo_mid) / 2 / 60), (easy_mid + tempo_mid) / 2,
        f"{_fmt_pace(z['easy'][1])[:-4]} → {_fmt_pace(z['tempo'][0])}", 3,
        f"{prog_km} km starting easy and finishing the last third at tempo pace.",
        ["Each third a little quicker", "Should finish strong, not wrecked"], 8, hard=True, km=prog_km,
        steps=[ws.step("easy", ws.km(prog_km / 3), E), ws.step("steady", ws.km(prog_km / 3), _fmt_pace((z["easy"][0] + z["tempo"][1]) / 2)),
               ws.step("work", ws.km(prog_km / 3), T, label="Tempo")])
    add("Fartlek", "🟠", 40, easy_mid * 0.92, f"easy / {_fmt_pace(int_mid)}", 4,
        "40 minutes: 10 min easy, then 8 × (1 min fast / 1 min easy), then easy to finish.",
        ["Fast = about 5K effort", "Great for fighters — it's like rounds"], 9, hard=True,
        steps=[ws.step("warm", "10 min", E), ws.step("work", "1 min", f"5K effort · {_fmt_pace(int_mid)}", label="Fast", reps=8, recovery="1 min easy"),
               ws.step("cool", "14 min", E)])
    add("Hill Repeats", "🟠", 40, easy_mid, "hard uphill effort", 4,
        "Warm up 15 min, 8 × 60 s hard up a hill, jog down to recover, cool down.",
        ["Drive the arms, stay tall", "Builds strength and power"], 9, hard=True,
        steps=[ws.step("warm", "15 min", E), ws.step("work", "60 s", "hard uphill", label="Hill reps", reps=8, recovery="jog back down"),
               ws.step("cool", "10 min", E)])
    cruise = 3 * 10 * 60 / tempo_mid
    add("Cruise Intervals", "🟠", 55, (cruise * tempo_mid + (55 * 60 - cruise * tempo_mid)) / (cruise + (55 * 60 - cruise * tempo_mid) / easy_mid),
        _fmt_range(*z["tempo"]), 4,
        f"Warm up, 3 × 10 min at threshold ({_fmt_range(*z['tempo'])}) with 2 min jog, cool down.",
        ["Easier to hold than one long tempo"], 10, hard=True,
        steps=[ws.step("warm", "15 min", E), ws.step("work", "10 min", T, label="Threshold", reps=3, recovery="2 min jog"),
               ws.step("cool", "10 min", E)])
    add("400s", "🔴", 45, easy_mid * 0.95, _fmt_pace(int_mid * 0.97), 5,
        f"Warm up, 10 × 400 m at {_fmt_pace(int_mid * 0.97)} with 200 m jog, cool down.",
        ["Fast but controlled — same pace every rep"], 11, hard=True,
        steps=[ws.step("warm", "15 min", E), ws.step("work", "400 m", f"{_fmt_pace(int_mid * 0.97)} ({_fmt_time(0.4 * int_mid * 0.97)})", label="Reps", reps=10, recovery="200 m jog"),
               ws.step("cool", "10 min", E)])
    add("1 km Repeats", "🔴", 50, easy_mid * 0.95, _fmt_range(*z["interval"]), 5,
        f"Warm up, 5 × 1 km at {_fmt_range(*z['interval'])} with 2 min jog, cool down.",
        ["Classic 5K/10K session"], 11, hard=True,
        steps=[ws.step("warm", "15 min", E), ws.step("work", "1 km", I, label="Reps", reps=5, recovery="2 min jog"),
               ws.step("cool", "10 min", E)])
    long_fast = _round_km(_clamp(p["usual_long_km"], 10, 30))
    try:
        import plan as _plan
        ev = _plan.target_event()
        gs = _plan.goal_seconds(ev)
        mp_finish = gs / _plan.race_distance(ev) if gs else tempo_mid * 1.05
    except Exception:
        mp_finish = tempo_mid * 1.05
    add("Long Run, Fast Finish", "🔵", round(long_fast * easy_mid / 60), easy_mid, f"easy → last 3 km at {_fmt_pace(mp_finish)}", 3,
        f"{long_fast} km easy with the final 3 km at marathon pace ({_fmt_pace(mp_finish)}).",
        ["Only if your legs feel good at halfway"], 12, hard=True, km=long_fast,
        steps=[ws.step("easy", ws.km(long_fast - 3), _fmt_range(*z["long"])), ws.step("work", "3 km", _fmt_pace(mp_finish), label="Marathon pace")])

    # Your own workouts, imported from intervals.icu (workout_library.py), with targets from your paces
    import workout_library as wl
    targets = {"easy": E, "steady": _fmt_pace((z["easy"][0] + z["tempo"][1]) / 2), "tempo": T, "interval": I}
    taken = {o["type"] for o in out}
    for w in wl.saved():
        steps = wl.suggestion_steps(w, targets)
        lvl = wl.level(w)
        km = ws.distance_km(steps, easy_mid)
        minutes = ws.duration_min(steps, easy_mid)
        if not km or not minutes:
            continue
        name = w["name"] if w["name"] not in taken else f"{w['name']} (yours)"
        add(name, {2: "🟢", 3: "🟠", 4: "🟠", 5: "🔴"}[lvl], minutes, minutes * 60 / km,
            targets[{2: "easy", 3: "steady", 4: "tempo", 5: "interval"}[lvl]], lvl,
            f"From your intervals.icu library. {w['description']}".strip(), ["Targets come from your current paces"],
            13, hard=lvl >= 3, km=km, steps=steps)
    return out
