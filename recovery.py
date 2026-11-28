"""
"Consider swapping" prompts when recovery looks poor (Today, under readiness).

Reasons come from readiness and last night's Garmin data:
  - readiness under the training style's "low" threshold
  - sleep under 6 h last night
  - HRV ≥ 10 % under its 7-night baseline two nights running
  - resting HR ≥ 5 bpm over its baseline
  - 7-day relative effort ≥ 1.5 × your usual week
  - (fuelling.py) two quality / long days in a row well under your carb target
The prompt is for the first of today / tomorrow that has a quality run or a strength A/B planned,
and offers (George's picks): an easy run instead, moving the quality run to a later easy day this
week, and the lighter strength session. Nothing changes until you pick one; "Not today" hides it
(`recovery_dismissed`). Picks use the same stores as the day card: `run_choice` (plan.set_run_choice)
and `strength_choice` (strength_plan.set_choice), so "↩ Back to the plan's run" undoes them.
"""

import json
from datetime import date, timedelta
from statistics import mean

import database as db

DISMISS_KEY = "recovery_dismissed"


def reasons():
    import readiness
    out = []
    try:
        r = readiness.get_readiness()
    except Exception:
        r = {}
    if r.get("score") is not None and r.get("low_at") and r["score"] < r["low_at"]:
        out.append(f"readiness {r['score']} (low under {r['low_at']})")
    rows = [w for w in db.get_wellness(14) if w["date"] <= date.today().isoformat()]
    if rows:
        last = rows[-1] if rows[-1]["date"] >= (date.today() - timedelta(days=1)).isoformat() else None
        if last and last.get("sleep_sec") and last["sleep_sec"] < 6 * 3600:
            h = last["sleep_sec"] / 3600
            out.append(f"{int(h)} h {round(h % 1 * 60):02d} sleep")
        hrv = [(w["date"], w["hrv_last_night"]) for w in rows if w.get("hrv_last_night")]
        if len(hrv) >= 6:
            base = mean(v for _, v in hrv[-9:-2])
            if all(v <= base * 0.9 for _, v in hrv[-2:]) and hrv[-1][0] >= (date.today() - timedelta(days=1)).isoformat():
                out.append(f"HRV {round(hrv[-1][1])} vs usual {round(base)} two nights running")
        rhr = [w["resting_hr"] for w in rows if w.get("resting_hr")]
        if len(rhr) >= 6 and last and last.get("resting_hr"):
            base = mean(rhr[-8:-1])
            if last["resting_hr"] >= base + 5:
                out.append(f"resting HR {last['resting_hr']} vs usual {round(base)}")
    if r.get("acute_load") and r.get("chronic_week_load") and r["acute_load"] >= 1.5 * r["chronic_week_load"]:
        out.append(f"relative effort {r['acute_load']} this week vs usual {r['chronic_week_load']}")
    try:
        import fuelling
        f = fuelling.underfuelled_streak()
        if f:
            out.append(f)
    except Exception:
        pass
    return out


def _dismissed():
    try:
        return set(json.loads(db.get_setting(DISMISS_KEY, "[]") or "[]"))
    except ValueError:
        return set()


def dismiss(day):
    db.set_setting(DISMISS_KEY, json.dumps(sorted(_dismissed() | {day})[-30:]))


def _plan_day(day):
    import plan
    wp = plan.week_plan(day) or {}
    return wp, next((x for x in wp.get("days", []) if x["date"] == day.isoformat()), None)


def _easy_for(day, minutes):
    """The easy option for `day` closest to `minutes` long (from the day's suggestions)."""
    import suggestions
    opts = [x for x in suggestions.get_suggestions_with_context(day.isoformat())["suggestions"]
            if x["type"].startswith("Easy") and "Strides" not in x["type"]]
    return min(opts, key=lambda x: abs((x.get("duration_min") or 40) - (minutes or 40)), default=None)


def _later_day(wp, day):
    """A later day this week for the quality run: an easy run or no run, not before the long run,
    not after a hard class, not straight after another quality run."""
    days = wp.get("days", [])
    for i, x in enumerate(days):
        if x["date"] <= day.isoformat():
            continue
        w = x.get("workout") or {}
        if w and w.get("type") not in ("Easy Run",) or w.get("chosen"):
            continue
        nxt = days[i + 1] if i + 1 < len(days) else None
        prev = days[i - 1]
        if nxt and ((nxt.get("workout") or {}).get("type") == "Long Run" or (nxt.get("workout") or {}).get("hard")):
            continue
        if prev["date"] != day.isoformat() and (any(s.get("hard") for s in prev.get("sessions") or [])
                                                or (prev.get("workout") or {}).get("hard")):
            continue
        return x["date"]
    return None


def prompt():
    """The swap prompt for today / tomorrow, or None."""
    why = reasons()
    if not why:
        return None
    import plan
    import strength_plan
    done = _dismissed()
    for k in (0, 1):
        day = date.today() + timedelta(days=k)
        ds = day.isoformat()
        if ds in done:
            continue
        wp, x = _plan_day(day)
        if not x:
            continue
        w, st = x.get("workout") or {}, x.get("strength") or {}
        options = []
        if w.get("hard") and not w.get("chosen") and not x.get("done"):
            easy = _easy_for(day, w.get("duration_min"))
            if easy:
                options.append({"id": "easy", "label": f"{easy['type']} instead",
                                "detail": f"{easy.get('distance_km')} km easy, no {w['type'].lower()} this time"})
                later = _later_day(wp, day)
                if later:
                    options.append({"id": "move", "label": f"Move it to {date.fromisoformat(later).strftime('%A')}",
                                    "detail": f"easy today, {w['type'].lower()} on {date.fromisoformat(later).strftime('%a %d %b')}",
                                    "later": later})
        if st.get("kind") in ("A", "B") and not st.get("done") and not (strength_plan.choices().get(ds) or {}).get("light"):
            options.append({"id": "light", "label": f"Short Strength {st['kind']}",
                            "detail": "~25 min, main lifts only, a set fewer"})
        if options:
            return {"day": ds, "when": "today" if k == 0 else "tomorrow", "reasons": why,
                    "planned": " + ".join(t for t in (w.get("type") if w.get("hard") else None,
                                                      f"Strength {st['kind']}" if st.get("kind") else None) if t),
                    "options": options}
    return None


def accept(day, option):
    """Apply a prompt option. Returns the days whose Outlook events need a resync."""
    import plan
    import strength_plan
    d = date.fromisoformat(day)
    if option == "dismiss":
        dismiss(day)
        return []
    wp, x = _plan_day(d)
    if not x:
        raise ValueError("Nothing planned that day")
    w, st = x.get("workout") or {}, x.get("strength") or {}
    if option in ("easy", "move"):
        easy = _easy_for(d, w.get("duration_min"))
        if not easy or not w.get("hard"):
            raise ValueError("No quality run to swap that day")
        if option == "move":
            later = _later_day(wp, d)
            if not later:
                raise ValueError("No easy day left this week to move it to")
            plan.set_run_choice(later, {**w, "why": f"Moved from {d.strftime('%A')} (recovery)"})
            plan.set_run_choice(day, easy)
            return [day, later]
        plan.set_run_choice(day, easy)
        return [day]
    if option == "light" and st.get("kind") in ("A", "B"):
        strength_plan.set_choice(day, st["kind"], light=True)
        return ["gym"]
    raise ValueError("Unknown option")
