"""
MCP server: lets Claude (Claude Code, the Claude desktop app) read your training, plan, readiness,
fuelling, uni and shoes from this app — the derived picture, not just raw activities.

Local only: Claude starts it over stdio (`.mcp.json` / tools/mcp.sh); nothing listens on the network.
Read-only: no tool syncs, renames, creates or deletes anything in Strava, Garmin, Outlook or Hevy,
and none returns settings, tokens or mail. It reads the same running.db as the website, so the
website doesn't need to be running.

The protocol (MCP over stdio: newline-delimited JSON-RPC 2.0 — initialize, tools/list, tools/call,
ping) is implemented here directly, so there's no extra dependency. Module print()s go to stderr,
because stdout is the protocol channel.

A sport plugin can add tools: `MCP_TOOLS = [(name, description, input_schema, fn(**args) -> str)]`.
"""

import json
import os
import sys
import traceback
from datetime import date, timedelta

OUT = sys.stdout
sys.stdout = sys.stderr                 # stray prints from the app's modules must not reach the protocol
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.getcwd())

SERVER = {"name": "training-app", "version": "1.0"}
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")


# ── formatting ────────────────────────────────────────────────────────────────

def _pace(sec):
    return f"{int(sec) // 60}:{int(sec) % 60:02d}" if sec else "—"


def _dur(sec):
    sec = int(sec or 0)
    h, m = divmod(sec // 60, 60)
    return f"{h}:{m:02d}:{sec % 60:02d}" if h else f"{m}:{sec % 60:02d}"


def _hms(sec):
    sec = int(sec or 0)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def _d(iso):
    return date.fromisoformat(iso[:10]).strftime("%a %d %b")


def _workout(w):
    if not w:
        return "no run"
    bits = [f"{w.get('type')} {w.get('distance_km')} km"]
    if w.get("duration_min"):
        bits.append(f"~{w['duration_min']} min")
    if w.get("target_pace"):
        bits.append(w["target_pace"])
    if w.get("target_hr"):
        bits.append(f"HR {w['target_hr']}")
    if w.get("hard"):
        bits.append("quality")
    try:
        import workout_steps
        if w.get("steps"):
            bits.append("steps: " + workout_steps.text(w["steps"]))
    except Exception:
        pass
    return " · ".join(str(b) for b in bits)


# ── tools ─────────────────────────────────────────────────────────────────────

def t_today():
    import briefing
    import readiness
    import recovery
    out = []
    r = readiness.get_readiness()
    out.append(f"Readiness {r.get('score')} ({r.get('label')}): {r.get('advice')}")
    if r.get("flags"):
        out.append("Red flags: " + "; ".join(r["flags"]))
    if r.get("why"):
        out.append("Why: " + r["why"])
    b = briefing.build()
    if b["items"]:
        out.append("\nToday:")
        for i in b["items"]:
            out.append(f"  {i['start']}–{i['end']} {i['title']}" + (f" @ {i['where']}" if i.get("where") else "")
                       + (f" (leave {i['leave']})" if i.get("leave") else "") + (f" ⚠ {i['clash']}" if i.get("clash") else ""))
    for line in b["lines"]:
        out.append(f"{line['icon']} {line['text']}")
    p = recovery.prompt()
    if p:
        out.append(f"\nSuggested swap ({p['when']}, {p['planned']}): " + "; ".join(p["reasons"]) + " → options: "
                   + ", ".join(o["label"] for o in p["options"]))
    return "\n".join(out)


def t_readiness():
    import readiness
    r = readiness.get_readiness()
    out = [f"Readiness {r.get('score')} ({r.get('label')}, {r.get('style')}: ready ≥{r.get('ready_at')}, low <{r.get('low_at')})",
           f"Advice: {r.get('advice')}"]
    for p in r.get("parts", []):
        out.append(f"  {p['name']}: {p['score']} — {p['detail']}")
    if r.get("flags"):
        out.append("Red flags: " + "; ".join(r["flags"]))
    out.append(f"7-day relative effort {r.get('acute_load')} vs usual {r.get('chronic_week_load')}/wk")
    if r.get("injuries"):
        out.append("Injuries: " + ", ".join(r["injuries"]))
    return "\n".join(out)


def t_week_plan(weeks_ahead=0):
    import plan
    monday = date.today() - timedelta(days=date.today().weekday()) + timedelta(weeks=int(weeks_ahead or 0))
    wp = plan.week_plan(monday)
    if not wp:
        return "No plan for that week."
    out = [f"Week of {_d(wp['week_start'])}" + (f" · {wp.get('event')} in {wp.get('weeks_to_go')} weeks ({wp.get('phase_label')})" if wp.get("event") else ""),
           f"Planned {wp.get('planned_km')} km · long run {wp.get('long_km')} km · {wp.get('quality_runs')} quality run(s)"]
    for n in wp.get("notes", []):
        out.append(f"Note: {n}")
    for x in wp["days"]:
        bits = [_workout(x.get("workout"))]
        st = x.get("strength")
        if st:
            bits.append(f"Strength {st.get('kind')}{' (done)' if st.get('done') else ''}"
                        + (f" at {st['gym_time']['time']}" if (st.get("gym_time") or {}).get("time") else ""))
        cls = [s.get("title") for s in x.get("sessions") or []]
        if cls:
            bits.append("classes: " + ", ".join(c for c in cls if c))
        out.append(f"  {_d(x['date'])}: " + " | ".join(bits))
    if wp.get("why"):
        out.append("Why: " + " · ".join(wp["why"]))
    return "\n".join(out)


def t_recent_runs(days=14):
    import database as db
    import intensity
    runs = [dict(r) for r in db.get_recent_runs(days=int(days or 14))]
    intensity.annotate(runs)
    if not runs:
        return "No runs in that time."
    out = []
    for r in sorted(runs, key=lambda r: (r["date"], r.get("start_time") or "")):
        out.append(f"#{r['id']} {_d(r['date'])} {r.get('start_time') or ''} {r['name']}: {r['distance_km']} km in {_dur(r['duration_sec'])}"
                   f" ({_pace(r.get('avg_pace_sec_km'))}/km), HR {r.get('avg_hr') or '—'}, {r.get('run_kind') or '?'}"
                   + (f"/{r['run_type']}" if r.get("run_type") else "") + (f", rel. effort {r['relative_effort']}" if r.get("relative_effort") else ""))
    return "\n".join(out)


def t_run(run_id):
    import run_detail
    import intensity
    d = run_detail.detail(int(run_id))
    a = d["activity"]
    intensity.annotate([a])
    out = [f"{a['name']} · {_d(a['date'])} {a.get('start_time') or ''} · {a['distance_km']} km in {_dur(a['duration_sec'])}"
           f" ({_pace(a.get('avg_pace_sec_km'))}/km), HR {a.get('avg_hr') or '—'}/{a.get('max_hr') or '—'}, {a.get('run_kind') or ''}"
           + (f" — {a['run_kind_why']}" if a.get("run_kind_why") else "")]
    if d.get("segments"):
        out.append(f"Splits ({d.get('auto_splits')}):")
        for s in d["segments"]:
            out.append(f"  {s['label']}: {s['distance']} m in {_dur(s['sec'])} ({_pace(s['pace'])}/km), HR {s.get('hr') or '—'}")
    elif d.get("splits"):
        out.append("Per km: " + ", ".join(f"{_pace(s['pace'])}" + (f"@{s['hr']}" if s.get("hr") else "") for s in d["splits"]))
    w = d.get("weather") or {}
    if w.get("temp") is not None:
        out.append(f"Weather: {w.get('temp')}°C, feels {w.get('feels')}°C, wind {w.get('wind')} km/h")
    if d.get("best_efforts"):
        out.append("Best efforts: " + ", ".join(f"{e['name']} {_dur(e['sec'])}" + (" PB" if e.get("pr_rank") == 1 else "")
                                              for e in d["best_efforts"][:6]))
    return "\n".join(out)


def t_weekly_review(weeks=4):
    import review
    out = []
    for w in review.weeks(max(1, min(int(weeks or 4), 12))):
        out.append(f"{'This week (so far)' if w['current'] else _d(w['week_start'])}: {w['km']} km / {w['runs']} runs "
                   f"(quality {w['quality_runs']}, easy {w['easy_runs']}, speed {w['speed_runs']}, junk {w['junk_runs']}), "
                   f"longest {w['longest_km']} km · relative effort {w['load']['total']} (usual {w.get('chronic_load')}) · "
                   f"classes {w['sessions']} ({w['sessions_hard']} hard) · strength {w['strength_days']} · "
                   f"sleep {w.get('sleep_h') or '—'} h (debt {w.get('sleep_debt_h') or 0} h) · weight {w.get('weight_kg') or '—'} kg")
        if w.get("food"):
            f = w["food"]
            out.append(f"   food: {f['kcal']} kcal (target {f['kcal_target']}), carbs {f['carbs_gkg']}/{f['carbs_target']} g/kg, protein {f['protein_gkg']} g/kg")
        for c in w.get("changes", []):
            out.append(f"   tip: {c}")
        if w.get("next_week"):
            n = w["next_week"]
            out.append(f"   next week: {n.get('km')} km, {n.get('quality_runs')} quality, long {n.get('long_km')} km")
            for c in n.get("check", []):
                out.append(f"   check: {c}")
    return "\n".join(out)


def t_race():
    import marathon
    import pacing
    import plan
    ev = plan.target_event()
    out = []
    if ev:
        out.append(f"Target: {ev['name']} on {_d(ev['event_date'])} ({(date.fromisoformat(ev['event_date']) - date.today()).days} days), goal {ev.get('goal_time') or '—'}")
    best, sources, _ = marathon.estimate()
    if best:
        out.append(f"Marathon estimate {_hms(best)}")
        for s in sources:
            out.append(f"  {s['label']}: {_hms(s['seconds'])} (weight {s['weight']}) — {s.get('from', '')}")
    for which in ("goal", "predicted"):
        p = pacing.for_target(which)
        if p.get("ok"):
            out.append(f"Pacing ({which} {p['total']}): {p['avg_pace']}/km, watch {p['watch_pace']}/km; checkpoints "
                       + ", ".join(f"{c.get('label')}: {c.get('time')}" for c in p.get("checkpoints", [])[:9]))
    return "\n".join(out) or "No target race set."


def t_fuelling(days=7):
    import cronometer
    import fuelling
    if not cronometer.is_connected():
        t = fuelling.targets(date.today())
        return ("Cronometer isn't connected. " + (f"Today's targets: {t['carbs_g']} g carbs ({t['carbs_gkg']} g/kg, {t['label']}), "
                                                   f"{t['protein_g']} g protein, ~{t['kcal']} kcal" if t else ""))
    out = []
    for r in fuelling.history(max(1, min(int(days or 7), 30))):
        t, e = r["target"] or {}, r.get("eaten")
        out.append(f"{_d(r['date'])}{' (so far)' if r['today'] else ''} [{t.get('label')}]: "
                   + (f"{round(e['kcal'] or 0)}/{t.get('kcal')} kcal, carbs {r['carbs_gkg']}/{t.get('carbs_gkg')} g/kg, protein {r['protein_gkg']} g/kg"
                      + (" — short on carbs" if r.get("under") else "") if e else "nothing logged")
                   + (f" · {t['cut']}" if t.get("cut") else ""))
    return "\n".join(out)


def t_uni():
    import study
    import uni
    out = []
    p, nd = uni.period(date.today()), uni.next_diet()
    if p:
        out.append(f"Now: {p['label']} (to {_d(p['end'])})")
    if nd:
        out.append(f"Next exams: {nd['label']} {_d(nd['start'])}–{_d(nd['end'])}")
    for e in study.overview():
        out.append(f"Exam: {e['course']}{' (' + e['code'] + ')' if e.get('code') else ''} on {_d(e['date'])}"
                   f"{' ' + e['time'] if e.get('time') else ''} — in {e['days_left']} days; "
                   + (f"{e['done_n']}/{len(e['topics'])} topics revised; next: "
                      + ", ".join(t["topic"] for t in e["topics"] if not t.get("done"))[:300] if e["topics"] else "no notes folder matched"))
    return "\n".join(out) or "No university set (Settings → University)."


def t_strength():
    import plan
    import strength
    out = []
    monday = date.today() - timedelta(days=date.today().weekday())
    for wk in (monday, monday + timedelta(weeks=1)):
        for x in (plan.week_plan(wk) or {}).get("days", []):
            st = x.get("strength")
            if st:
                ex = ", ".join(f"{e['name']} {e['dose']}" for e in st.get("exercises", [])) if not st.get("done") else \
                    "; ".join((st.get("workout") or {}).get("lines") or [])
                out.append(f"{_d(x['date'])}: {st.get('type')}" + (f" at {st['gym_time']['time']}" if (st.get("gym_time") or {}).get("time") else "")
                           + f" — {ex}")
    t = strength.targets()
    if t:
        out.append("Next-session targets: " + "; ".join(f"{x['name']} {x['target']['text']} ({x['rule']})" for x in t if x.get("target")))
    return "\n".join(out) or "No strength sessions planned."


def t_shoes():
    import shoes
    a = shoes.advice()
    out = [f"{s['name']} ({s['model'] or '?'}): {s['km']} km, {s['left']} km left, {s['per_week']} km/wk, {s['share']}% of km"
           + (f", wears out ~{_d(s['wears_out'])}" if s.get("wears_out") and (s.get("weeks_left") or 99) < 52 else "")
           for s in a["shoes"]]
    out += [f"Advice: {n}" for n in a["notes"]]
    return "\n".join(out) or "No shoes."


TOOLS = [
    ("today", "Today at a glance: readiness score and red flags, today's timeline (classes, lectures, planned run, gym, "
              "trains, meals, leave-by times), what to wear, fuelling target, sleep debt, and any suggested swap.", {}, t_today),
    ("readiness", "Readiness in detail: each part (sleep, Body Battery, HR/HRV, relative effort, Garmin), red flags, injuries.",
     {}, t_readiness),
    ("week_plan", "The training plan for a week: each day's run (type, km, pace/HR targets, steps), strength, classes, notes and why.",
     {"weeks_ahead": {"type": "integer", "description": "0 = this week, 1 = next week, …", "default": 0}}, t_week_plan),
    ("recent_runs", "Recent runs with id, distance, time, pace, HR, kind (quality / easy / speed / junk) and relative effort.",
     {"days": {"type": "integer", "description": "How many days back (default 14)", "default": 14}}, t_recent_runs),
    ("run", "One run in detail: auto splits (warm-up / reps / recoveries, loops or per km), weather, best efforts.",
     {"run_id": {"type": "integer", "description": "The run's id (from recent_runs)"}}, t_run),
    ("weekly_review", "Week-by-week review: km, run mix, longest run, relative effort vs usual, classes, strength, sleep, "
                      "food, tips, and next week's plan with things to check.",
     {"weeks": {"type": "integer", "description": "How many weeks (1–12, default 4)", "default": 4}}, t_weekly_review),
    ("race", "Target race, marathon estimate and its sources, and the pacing plan for the goal and predicted times.", {}, t_race),
    ("fuelling", "Food (Cronometer) vs each day's carb / protein / kcal targets from training, incl. fight-week targets.",
     {"days": {"type": "integer", "description": "How many days back (default 7)", "default": 7}}, t_fuelling),
    ("uni", "University: current term period, next exam diet, exams and revision progress by topic.", {}, t_uni),
    ("strength", "Strength sessions planned or done this week and next (exercises, gym time) and next-session targets.",
     {}, t_strength),
    ("shoes", "Running shoes: km, km left, weekly use, when each wears out, and what to buy.", {}, t_shoes),
]
REQUIRED = {"run": ["run_id"]}


def _all_tools():
    tools = list(TOOLS)
    try:
        import sports
        tools += list(sports.get("MCP_TOOLS", []) or [])
    except Exception as e:
        print(f"[mcp] plugin tools: {e}")
    return tools


def _schema(props, name):
    return {"type": "object", "properties": props, **({"required": REQUIRED[name]} if name in REQUIRED else {})}


# ── JSON-RPC over stdio ───────────────────────────────────────────────────────

def _send(msg):
    OUT.write(json.dumps(msg, ensure_ascii=False) + "\n")
    OUT.flush()


def handle(req):
    method, rid = req.get("method"), req.get("id")
    params = req.get("params") or {}
    if method == "initialize":
        v = params.get("protocolVersion")
        return {"protocolVersion": v if v in PROTOCOLS else PROTOCOLS[0], "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER,
                "instructions": "Read-only access to the user's training app: plan, readiness, runs, review, race, "
                                "fuelling, uni and shoes. Use `today` first for a quick picture."}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": n, "description": d, "inputSchema": _schema(p, n), "annotations": {"readOnlyHint": True}}
                          for n, d, p, _ in _all_tools()]}
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        fn = next((f for n, _, _, f in _all_tools() if n == name), None)
        if not fn:
            raise ValueError(f"Unknown tool {name}")
        try:
            text = fn(**args)
            return {"content": [{"type": "text", "text": text or "(nothing)"}], "isError": False}
        except Exception as e:
            traceback.print_exc()
            return {"content": [{"type": "text", "text": f"Couldn't do that: {e}"}], "isError": True}
    if rid is None:
        return None                               # a notification (e.g. notifications/initialized)
    raise LookupError(f"Method not found: {method}")


def main():
    import database as db
    db.init_db()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            _send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            continue
        try:
            res = handle(req)
            if req.get("id") is not None:
                _send({"jsonrpc": "2.0", "id": req["id"], "result": res if res is not None else {}})
        except LookupError as e:
            if req.get("id") is not None:
                _send({"jsonrpc": "2.0", "id": req["id"], "error": {"code": -32601, "message": str(e)}})
        except Exception as e:
            if req.get("id") is not None:
                _send({"jsonrpc": "2.0", "id": req["id"], "error": {"code": -32603, "message": str(e)}})


if __name__ == "__main__":
    main()
