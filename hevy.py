"""
Hevy (strength workout app) via its public API: https://api.hevyapp.com/v1, header `api-key`.
The key comes from Hevy → Settings → Developer (needs Hevy Pro); it's saved in Settings
(`hevy_api_key`) or `.env` (HEVY_API_KEY).

Two sync steps:
  hevy_workouts   your Hevy workouts → the `lifts` table (source "hevy_api"), so ratings,
                  progression targets and the strength plan see them. The first sync reads
                  every workout; later ones only what changed (/workouts/events since the last
                  sync), and workouts deleted in Hevy are removed. A day with API workouts
                  replaces Hevy CSV rows for that day, so nothing counts twice.
  hevy_routines   the next planned Strength A and B sessions → two routines in a Hevy folder
                  named after the app, with the plan's sets, reps and target weights.
                  Updated in place whenever the plan changes (Settings toggle `hevy_push_plan`).
                  Exercises Hevy has no match for go in the routine notes.
"""

import hashlib
import json
from datetime import date, datetime, timedelta, timezone

import requests

import database as db

BASE = "https://api.hevyapp.com/v1"

# Plan exercise → (Hevy exercise template id, Hevy exercise type). Ids are Hevy's built-in ones.
TEMPLATES = {
    "Box jumps": ("56092DD1", "reps_only"),
    "Trap-bar deadlift": ("B923B230", "weight_reps"),
    "Rear-foot-elevated split squat": ("0F24286A", "weight_reps"),
    "Push press": ("542F3CD5", "weight_reps"),
    "Weighted pull-ups": ("729237D1", "bodyweight_weighted"),
    "Single-leg RDL": ("937292AB", "weight_reps"),
    "Bent-knee calf raise (soleus)": ("062AB91A", "weight_reps"),
    "Nordic hamstring curl": ("108D7A14", "reps_only"),
    "Pallof press": ("CC55119B", "weight_reps"),
    "Neck harness / band neck work": ("22FEDCA4", "reps_only"),
    "Hip thrust": ("D57C2EC7", "weight_reps"),
    "Leg press": ("C7973E0E", "weight_reps"),
    "Landmine press": ("1837BA23", "weight_reps"),
    "Glute bridge": ("CDA23948", "reps_only"),
    "Back extension": ("4F5866F8", "reps_only"),
    "Front squat": ("5046D0A9", "weight_reps"),
    "Standing calf raise": ("E53CCBE5", "weight_reps"),
    "Ab wheel rollout": ("99D5F10E", "reps_only"),
    "Chest-supported row": ("914F3A96", "weight_reps"),
    "Dumbbell bench press": ("3601968B", "weight_reps"),
    "Weighted dips": ("10347BAC", "bodyweight_weighted"),
    "Chin-ups": ("29083183", "reps_only"),
    "Farmer's carry": ("50C613D0", "short_distance_weight"),
}


def api_key():
    import config
    return (db.get_setting("hevy_api_key", "") or "").strip() or config._env("HEVY_API_KEY")


def is_connected():
    return bool(api_key())


def push_enabled():
    return db.get_setting("hevy_push_plan", "1") == "1"


def set_push_enabled(on):
    db.set_setting("hevy_push_plan", "1" if on else "0")


def _req(method, path, key=None, **kw):
    import time
    for attempt in range(4):
        r = requests.request(method, BASE + path, headers={"api-key": key or api_key(), "accept": "application/json"},
                             timeout=20, **kw)
        if r.status_code != 429 or attempt == 3:
            break
        time.sleep(min(float(r.headers.get("Retry-After") or 0) or 2 ** attempt, 10))
    if r.status_code == 401:
        raise RuntimeError("Hevy refused the API key (check it in Settings; the API needs Hevy Pro)")
    if r.status_code >= 400:
        raise RuntimeError(f"Hevy {method} {path}: {r.status_code} {r.text[:200]}")
    return r.json() if r.content else {}


def connect(key):
    """Check the key works, then save it."""
    key = (key or "").strip()
    if not key:
        raise ValueError("Paste your Hevy API key")
    _req("GET", "/workouts", key=key, params={"page": 1, "pageSize": 1})
    db.set_setting("hevy_api_key", key)
    db.delete_setting("hevy_last_sync")


def disconnect():
    for k in ("hevy_api_key", "hevy_last_sync", "hevy_unknown"):
        db.delete_setting(k)


# ── Workouts → lifts ──────────────────────────────────────────────────────────

def _local_date(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().date().isoformat()


def _rows(w):
    import strength
    day, rows, unknown = _local_date(w["start_time"]), [], set()
    for ex in w.get("exercises") or []:
        title = ex.get("title") or ""
        key = strength.match_exercise(title) or strength.lift_for_name(title)
        if not key:
            unknown.add(title)
            continue
        sign = -1 if "assisted" in title.lower() else 1
        for s in ex.get("sets") or []:
            if (s.get("type") or "normal") == "warmup" or not s.get("reps"):
                continue
            rows.append({"date": day, "lift": key, "weight_kg": sign * float(s.get("weight_kg") or 0),
                         "reps": int(s["reps"]), "sets": 1,
                         "raw": f"hevy:{w['id']}:{ex.get('index', 0)}:{s.get('index', 0)}"})
    return day, rows, unknown


def _forget(conn, workout_id):
    conn.execute("DELETE FROM lifts WHERE source = 'hevy_api' AND raw LIKE ?", (f"hevy:{workout_id}:%",))


def _store(workouts):
    import strength
    added, unknown = 0, set()
    for w in workouts:
        day, rows, unk = _rows(w)
        unknown |= unk
        conn = db.get_db()
        _forget(conn, w["id"])
        if rows:   # the API now owns this day: drop CSV-imported Hevy rows for it
            conn.execute("DELETE FROM lifts WHERE source = 'hevy' AND date = ?", (day,))
        conn.commit()
        conn.close()
        added += strength.add_sets(rows, source="hevy_api")
    return added, unknown


def _pages(path, field, params=None):
    page = 1
    while True:
        data = _req("GET", path, params={**(params or {}), "page": page, "pageSize": 10})
        yield from data.get(field) or []
        if page >= (data.get("page_count") or 1):
            break
        page += 1


def sync(full=False):
    """Pull new / changed / deleted Hevy workouts into the lift log."""
    if not is_connected():
        return {"skipped": "Hevy not connected"}
    started = datetime.now(timezone.utc)
    since = db.get_setting("hevy_last_sync", "")
    workouts, deleted = [], 0
    if full or not since:
        workouts = list(_pages("/workouts", "workouts"))
    else:
        since_dt = datetime.fromisoformat(since) - timedelta(hours=1)
        for ev in _pages("/workouts/events", "events", {"since": since_dt.strftime("%Y-%m-%dT%H:%M:%SZ")}):
            if ev.get("type") == "deleted" and ev.get("id"):
                conn = db.get_db()
                _forget(conn, ev["id"])
                conn.commit()
                conn.close()
                deleted += 1
            elif ev.get("workout"):
                workouts.append(ev["workout"])
    added, unknown = _store(workouts)
    db.set_setting("hevy_last_sync", started.isoformat())
    old = set(json.loads(db.get_setting("hevy_unknown", "[]") or "[]"))
    db.set_setting("hevy_unknown", json.dumps(sorted(old | unknown)))
    return {"workouts": len(workouts), "sets_added": added, "deleted": deleted, "unknown": sorted(unknown)}


# ── Plan → routines ───────────────────────────────────────────────────────────

def _sets(ex, kind):
    import strength
    parsed = strength.parse_dose(ex["dose"])
    if not parsed:
        return None
    n, lo, hi = parsed
    t = (ex.get("target") or {}).get("target") or {}
    weight = t.get("weight_kg") if kind in ("weight_reps", "bodyweight_weighted") else None
    if kind == "bodyweight_weighted" and weight is None:
        weight = 0
    reps = t.get("reps") or lo
    s = {"type": "normal", "weight_kg": weight, "reps": reps, "distance_meters": None, "duration_seconds": None,
         "custom_metric": None, "rep_range": {"start": lo, "end": hi} if hi != lo else None}
    if kind == "short_distance_weight":
        s.update(reps=None, rep_range=None, distance_meters=hi)
    return [dict(s) for _ in range(n)]


def routine_for(day, s, app_name):
    """Hevy routine body for a planned strength session."""
    exercises, extra = [], []
    for ex in s.get("exercises") or []:
        tpl = TEMPLATES.get(ex["name"])
        sets = _sets(ex, tpl[1]) if tpl else None
        if not sets:
            extra.append(f"• {ex['name']} — {ex['dose']}")
            continue
        note = ex["dose"] + (f" · target {ex['target']['target']['text']} ({ex['target']['rule']})" if ex.get("target") else "")
        exercises.append({"exercise_template_id": tpl[0], "superset_id": None, "rest_seconds": 150 if s["kind"] == "A" else 75,
                          "notes": note, "sets": sets})
    notes = f"Planned for {date.fromisoformat(day).strftime('%a %d %b')}. {s.get('description') or ''}"
    if extra:
        notes += "\n\nAlso (not in Hevy's exercise list):\n" + "\n".join(extra)
    if s.get("why"):
        notes += f"\n\nWhy this day: {s['why']}."
    return {"title": f"{app_name} · {s['type']}", "notes": notes.strip(), "exercises": exercises}


def _first(data, field):
    v = data.get(field)
    return (v[0] if isinstance(v, list) and v else v) or {}


def _folder_id(app_name):
    fid = db.get_setting("hevy_folder_id", "")
    if fid:
        return int(fid)
    for f in _pages("/routine_folders", "routine_folders"):
        if f.get("title") == app_name:
            db.set_setting("hevy_folder_id", str(f["id"]))
            return int(f["id"])
    f = _first(_req("POST", "/routine_folders", json={"routine_folder": {"title": app_name}}), "routine_folder")
    db.set_setting("hevy_folder_id", str(f["id"]))
    return int(f["id"])


def push_plan():
    """Create or update the 'Strength A' / 'Strength B' routines from the next planned sessions."""
    if not is_connected():
        return {"skipped": "Hevy not connected"}
    if not push_enabled():
        return {"skipped": "turned off in Settings"}
    import plan
    app_name = db.get_setting("app_name", "") or "My Runs"
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    nxt = {}
    for w in range(2):
        for x in (plan.week_plan(monday + timedelta(days=7 * w)) or {}).get("days", []):
            s = x.get("strength")
            if s and x["date"] >= today.isoformat() and s["kind"] not in nxt:
                nxt[s["kind"]] = (x["date"], s)
    try:
        saved = json.loads(db.get_setting("hevy_routines", "{}") or "{}")
    except ValueError:
        saved = {}
    out = {"created": 0, "updated": 0, "unchanged": 0}
    for kind, (day, s) in sorted(nxt.items()):
        body = routine_for(day, s, app_name)
        if not body["exercises"]:
            continue
        digest = hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()
        cur = saved.get(kind) or {}
        if cur.get("hash") == digest:
            out["unchanged"] += 1
            continue
        rid = cur.get("id")
        if rid:
            try:
                _req("PUT", f"/routines/{rid}", json={"routine": body})
                out["updated"] += 1
                saved[kind] = {"id": rid, "hash": digest}
                continue
            except RuntimeError as e:
                if " 404 " not in str(e):
                    raise
        try:
            r = _req("POST", "/routines", json={"routine": {**body, "folder_id": _folder_id(app_name)}})
        except RuntimeError:          # the folder may have been deleted in Hevy: make a new one
            db.delete_setting("hevy_folder_id")
            r = _req("POST", "/routines", json={"routine": {**body, "folder_id": _folder_id(app_name)}})
        r = _first(r, "routine")
        saved[kind] = {"id": r.get("id"), "hash": digest}
        out["created"] += 1
    db.set_setting("hevy_routines", json.dumps(saved))
    return out
