"""
Hevy workouts from Strava (no Hevy Pro needed): Hevy posts each workout to Strava as a Weight
Training activity whose description lists every exercise and set:

    Logged with hevyapp.com

    Deadlift (Barbell)
    Set 1: 80 kg x 5
    ...
    Pull Up
    Set 1: 7 reps

Sync step `hevy_strava` (quick sync: new activities since the last run; full sync: the last
FULL_DAYS days) reads those descriptions into the lift log (`lifts`, source "hevy_strava", raw
"strava:<id>:<exercise>:<set>") and whole workouts (`strength_workouts`, id "strava:<id>", real start
and end time), so progression targets, done sessions, Outlook and the effort numbers all see them
without a CSV export. Each activity is read once (`hevy_strava_done`). Days that already have sets
from a Hevy CSV or the Hevy API are left alone; a later CSV import replaces these rows for its days.
"""

import json
import re
from datetime import datetime, timedelta, timezone

import database as db

TYPES = {"WeightTraining", "Workout", "Crossfit"}
DEFAULT_WORKOUT = re.compile(r"^\W*(morning|afternoon|evening|night|lunch)\s+(workout|weight training|strength)\W*$", re.I)
RENAMED_KEY = "hevy_strava_renamed"
DONE_KEY = "hevy_strava_done"
FULL_DAYS = 120
LB = 0.45359237
SET_RE = re.compile(r"^Set\s+(\d+)\s*(?:\(([^)]*)\))?\s*:\s*(.+?)\s*$", re.I)


def parse(description):
    """[(exercise title, [(weight kg, reps, kind)])] from a Hevy description, or [] if it isn't one."""
    text = (description or "").replace("\r", "")
    if "hevy" not in text.lower() and not re.search(r"^Set\s+\d+\s*(?:\([^)]*\))?\s*:", text, re.I | re.M):
        return []                                  # (the Hevy line may have been removed: sets are enough)
    out, cur = [], None
    for line in text.split("\n"):
        line = line.strip()
        if not line or line.lower().startswith("logged with"):
            continue
        m = SET_RE.match(line)
        if not m:
            cur = (line, [])
            out.append(cur)
            continue
        if cur is None:
            continue
        kind = "warmup" if (m.group(2) or "").lower().startswith("warm") else "normal"
        body = m.group(3).lower()
        w = re.search(r"([+-]?\d+(?:\.\d+)?)\s*(kg|lbs?)", body)
        r = re.search(r"(?:x|×)\s*(\d+)|(\d+)\s*reps?", body)
        weight = float(w.group(1)) * (LB if w and w.group(2).startswith("lb") else 1) if w else 0.0
        reps = int(r.group(1) or r.group(2)) if r else 0
        cur[1].append((round(weight, 2), reps, kind))
    return [(t, s) for t, s in out if s]


def _done():
    try:
        return json.loads(db.get_setting(DONE_KEY, "{}") or "{}")
    except ValueError:
        return {}


def _hevy_days(days):
    """Days (of `days`) that already have sets from a Hevy CSV or the Hevy API."""
    if not days:
        return set()
    conn = db.get_db()
    q = ",".join("?" * len(days))
    rows = conn.execute(f"SELECT DISTINCT date FROM lifts WHERE source IN ('hevy', 'hevy_api') AND date IN ({q})",
                        list(days)).fetchall()
    conn.close()
    return {r[0] for r in rows}


def sync(after=None):
    """Read new Hevy workouts from Strava. `after`: epoch to look from (default FULL_DAYS ago)."""
    import strength
    import strava
    import treadmill
    if not strava.is_connected():
        return {"skipped": "Strava not connected"}
    after = int(after or (datetime.now(timezone.utc) - timedelta(days=FULL_DAYS)).timestamp())
    acts, page = [], 1
    while True:
        batch = treadmill._strava("GET", "/athlete/activities", params={"after": after, "per_page": 100, "page": page})
        acts += batch
        if len(batch) < 100:
            break
        page += 1
    done = _done()
    todo = [a for a in acts if a.get("sport_type") in TYPES or a.get("type") in TYPES]
    todo = [a for a in todo if str(a["id"]) not in done]
    out = {"workouts": 0, "sets": 0, "skipped": 0, "unknown": [], "errors": []}
    for a in todo:
        sid = str(a["id"])
        try:
            detail = treadmill._strava("GET", f"/activities/{a['id']}")
            ex = parse(detail.get("description"))
            if not ex:
                done[sid] = "not a Hevy workout"
                continue
            start = datetime.fromisoformat(detail["start_date_local"].replace("Z", ""))
            end = start + timedelta(seconds=detail.get("elapsed_time") or 0)
            day = start.date().isoformat()
            if day in _hevy_days([day]):
                done[sid] = "already from Hevy"
                out["skipped"] += 1
                continue
            same = [w for w in strength.get_workouts(day, (start.date() + timedelta(days=1)).isoformat())
                    if w.get("start") and abs((datetime.strptime(w["start"], "%H:%M") -
                                                datetime.strptime(start.strftime("%H:%M"), "%H:%M")).total_seconds()) <= 600
                    and not w["id"].startswith("strava:")]
            rows = []
            for title, sets in ex:
                key = strength.lift_for_name(title)
                if not key:
                    out["unknown"].append(title)
                for i, (w, r, kind) in enumerate(sets):
                    if key and kind != "warmup" and r > 0:
                        rows.append({"date": day, "lift": key, "weight_kg": w, "reps": r, "sets": 1,
                                     "raw": f"strava:{sid}:{title}:{i}"})
            out["sets"] += strength.add_sets(rows, source="hevy_strava")
            if not same:
                strength.save_workouts([{"id": f"strava:{sid}", "date": day, "start": start.strftime("%H:%M"),
                                         "end_time": end.strftime("%H:%M") if end.date() == start.date() else None,
                                         "title": detail.get("name") or "Workout",
                                         "summary": strength.summarise(ex), "source": "hevy_strava"}])
            done[sid] = day
            out["workouts"] += 1
        except Exception as e:
            out["errors"].append(f"{a.get('name')}: {str(e)[:80]}")
            if "rate limit" in str(e).lower() or "request limit" in str(e).lower():
                break
    db.set_setting(DONE_KEY, json.dumps(done))
    out["unknown"] = sorted(set(out["unknown"]))
    try:
        out["cleaned"] = clean_descriptions()
    except Exception as e:
        out["errors"].append(f"notes: {str(e)[:80]}")
    try:
        out["renamed"] = rename_workouts()
    except Exception as e:
        out["errors"].append(f"rename: {str(e)[:80]}")
    return out


HEVY_LINE = re.compile(r"^\s*logged with (?:hevy|hevyapp\.com|the hevy app)\b.*$", re.I | re.M)
CLEANED_KEY = "hevy_strava_cleaned"


def clean_descriptions():
    """Take "Logged with hevyapp.com" out of the Strava notes of Hevy workouts (the sets stay). Once each."""
    import treadmill
    try:
        cleaned = set(json.loads(db.get_setting(CLEANED_KEY, "[]") or "[]"))
    except ValueError:
        cleaned = set()
    n = 0
    for sid, v in _done().items():
        if sid in cleaned or not re.match(r"\d{4}-\d{2}-\d{2}$", str(v)):
            continue                                   # only workouts we read as Hevy ones
        d = treadmill._strava("GET", f"/activities/{sid}")
        desc = d.get("description") or ""
        new = re.sub(r"\n{3,}", "\n\n", HEVY_LINE.sub("", desc)).strip()
        if new != desc.strip():
            treadmill._strava("PUT", f"/activities/{sid}", json={"description": new})
            n += 1
        cleaned.add(sid)
    db.set_setting(CLEANED_KEY, json.dumps(sorted(cleaned)))
    return n


def weights_name(day_iso):
    from datetime import date
    return f"{date.fromisoformat(day_iso).strftime('%A')} Weights"


def _garmin_strength_on(c, day, start_hhmm):
    """The Garmin strength activity that day starting within 20 min of `start_hhmm`, or None."""
    acts = c.get_activities_by_date(day, day) or []
    t0 = datetime.strptime(start_hhmm, "%H:%M")
    for a in acts:
        tk = ((a.get("activityType") or {}).get("typeKey") or "")
        st = (a.get("startTimeLocal") or "")[11:16]
        if any(k in tk for k in ("strength", "other", "fitness_equipment", "indoor_cardio", "training")) and st and abs((datetime.strptime(st, "%H:%M") - t0).total_seconds()) <= 1200:
            return a
    return None


def rename_workouts():
    """Hevy's "Evening workout 🏋️" → "Tuesday Weights" on Strava, Garmin and here (default names only, once each)."""
    import garmin
    import names
    import strength
    try:
        renamed = json.loads(db.get_setting(RENAMED_KEY, "{}") or "{}")
    except ValueError:
        renamed = {}
    n = 0
    since = (datetime.now() - timedelta(days=FULL_DAYS)).date().isoformat()
    for w in strength.get_workouts(since):
        if not w["id"].startswith("strava:") or w["id"] in renamed or not DEFAULT_WORKOUT.match(w.get("title") or ""):
            continue
        sid, want = w["id"].split(":", 1)[1], weights_name(w["date"])
        names._strava_rename(sid, want)
        if garmin.is_connected() and w.get("start"):
            try:
                import shoes
                c = shoes._garmin()
                ga = _garmin_strength_on(c, w["date"], w["start"])
                if ga and ga.get("activityName") != want:
                    c.set_activity_name(ga["activityId"], want)
                if ga and "strength" not in ((ga.get("activityType") or {}).get("typeKey") or ""):
                    c.set_activity_type(ga["activityId"], 13, "strength_training", 29)   # Hevy sends it as "Other"
                if ga and w.get("summary"):
                    c.set_activity_description(ga["activityId"], w["summary"])
            except Exception as e:
                print(f"[hevy strava] Garmin rename: {e}")
        conn = db.get_db()
        conn.execute("UPDATE strength_workouts SET title = ? WHERE id = ?", (want, w["id"]))
        conn.commit()
        conn.close()
        renamed[w["id"]] = want
        n += 1
    db.set_setting(RENAMED_KEY, json.dumps(renamed))
    return n


def drop_days(days):
    """A Hevy CSV import covers these days: remove the Strava-read sets and workouts for them."""
    if not days:
        return
    conn = db.get_db()
    q = ",".join("?" * len(days))
    conn.execute(f"DELETE FROM lifts WHERE source = 'hevy_strava' AND date IN ({q})", list(days))
    conn.execute(f"DELETE FROM strength_workouts WHERE id LIKE 'strava:%' AND date IN ({q}) AND outlook_event_id IS NULL",
                 list(days))
    conn.commit()
    conn.close()
