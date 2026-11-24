"""
Lifting sessions → Garmin Connect, via Strava.

Hevy posts each workout to Strava (as Weight Training, with heart rate when the Hevy app on
your Garmin watch recorded it). This sync step copies those to Garmin Connect as Strength
Training activities: same name and times, heart rate from Strava's streams, and the sets in
the description (the Hevy workout from strength_workouts when we have it, else Strava's own
description). Last 14 days, each handled once (`strength_garmin_done`: Strava id → Garmin id
or why it was skipped).

Skipped when Garmin already has an activity overlapping it (e.g. you recorded it on the
watch as a Garmin activity), and for Strava activities that came from a Garmin device.
"""

import json
import os
import tempfile
from datetime import datetime, timedelta, timezone

import database as db

KEY = "strength_garmin_done"
DAYS = 14
TYPES = {"WeightTraining", "Workout", "Crossfit"}


def _done():
    try:
        return json.loads(db.get_setting(KEY, "{}") or "{}")
    except ValueError:
        return {}


def _save(d):
    db.set_setting(KEY, json.dumps(d))


def build_tcx(detail, streams):
    """A strength TCX (time + heart rate) from a Strava activity and its streams."""
    start = datetime.fromisoformat(detail["start_date"].replace("Z", "+00:00"))
    iso = lambda dt: dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    total = int(detail.get("elapsed_time") or detail.get("moving_time") or 0)
    t = (streams.get("time") or {}).get("data") or []
    hr = (streams.get("heartrate") or {}).get("data") or []
    if not t:
        t = [0, total]
    pts = []
    for i, sec in enumerate(t):
        p = f"<Time>{iso(start + timedelta(seconds=sec))}</Time>"
        if i < len(hr) and hr[i]:
            p += f"<HeartRateBpm><Value>{int(hr[i])}</Value></HeartRateBpm>"
        pts.append(f"<Trackpoint>{p}</Trackpoint>")
    avg, mx = detail.get("average_heartrate"), detail.get("max_heartrate")
    lap = (f'<Lap StartTime="{iso(start)}"><TotalTimeSeconds>{total}</TotalTimeSeconds><DistanceMeters>0</DistanceMeters>'
           f'<Calories>{int(detail.get("calories") or 0)}</Calories>'
           + (f"<AverageHeartRateBpm><Value>{int(avg)}</Value></AverageHeartRateBpm>" if avg else "")
           + (f"<MaximumHeartRateBpm><Value>{int(mx)}</Value></MaximumHeartRateBpm>" if mx else "")
           + f"<Intensity>Active</Intensity><TriggerMethod>Manual</TriggerMethod><Track>{''.join(pts)}</Track></Lap>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">'
            f'<Activities><Activity Sport="Other"><Id>{iso(start)}</Id>{lap}</Activity></Activities>'
            '</TrainingCenterDatabase>')


def _garmin_overlaps(c, detail):
    """True if Garmin already has an activity overlapping this one."""
    start = datetime.fromisoformat(detail["start_date_local"].replace("Z", ""))
    end = start + timedelta(seconds=int(detail.get("elapsed_time") or 0))
    day = start.date().isoformat()
    for a in c.get_activities_by_date(day, day) or []:
        try:
            s = datetime.fromisoformat(a["startTimeLocal"])
        except (KeyError, ValueError):
            continue
        e = s + timedelta(seconds=float(a.get("duration") or 0))
        if s < end + timedelta(minutes=10) and e > start - timedelta(minutes=10):
            return True
    return False


def _description(detail):
    """The sets: our Hevy workout for that start time if we have it, else Strava's description."""
    import strength
    start = datetime.fromisoformat(detail["start_date_local"].replace("Z", ""))
    day = start.date().isoformat()
    for w in strength.get_workouts(day, (start.date() + timedelta(days=1)).isoformat()):
        if w.get("start"):
            h, m = map(int, w["start"].split(":"))
            if abs((h * 60 + m) - (start.hour * 60 + start.minute)) <= 30 and w.get("summary"):
                return w["summary"] + "\n\nFrom Hevy (copied by the app via Strava)."
    return (detail.get("description") or "").strip() or "From Hevy (copied by the app via Strava)."


def _upload(c, detail, streams):
    fd, path = tempfile.mkstemp(suffix=".tcx")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(build_tcx(detail, streams))
        res = c.upload_activity(path)
    finally:
        os.remove(path)
    try:
        res = res.json() if hasattr(res, "json") else res
    except Exception:
        res = {}
    imp = (res or {}).get("detailedImportResult") or {}
    gid = next((s.get("internalId") for s in imp.get("successes") or [] if s.get("internalId")), None)
    if not gid:
        fail = next(iter(imp.get("failures") or []), None)
        msgs = " ".join(m.get("content", "") for m in (fail or {}).get("messages") or [])
        if "duplicate" in msgs.lower() or "already" in msgs.lower():
            return "already on Garmin"
        raise RuntimeError(msgs or "Garmin didn't accept the upload")
    for fn, args in (("set_activity_name", (gid, detail.get("name") or "Strength")),
                     ("set_activity_type", (gid, 13, "strength_training", 29)),
                     ("set_activity_description", (gid, _description(detail)))):
        try:
            getattr(c, fn)(*args)
        except Exception as e:
            print(f"[strength_garmin] {fn}: {e}")
    return gid


def sync():
    """Copy recent Strava weight-training sessions (from Hevy) to Garmin. Returns counts."""
    import garmin
    import shoes
    import treadmill
    if not garmin.is_connected():
        return {"skipped": "Garmin not connected"}
    after = int((datetime.now(timezone.utc) - timedelta(days=DAYS)).timestamp())
    acts = treadmill._strava("GET", "/athlete/activities", params={"after": after, "per_page": 100})
    done = _done()
    todo = [a for a in acts if a.get("sport_type") in TYPES and str(a["id"]) not in done]
    out = {"copied": 0, "skipped": 0, "errors": []}
    if not todo:
        return out
    c = shoes._garmin()
    for a in todo:
        sid = str(a["id"])
        try:
            if "garmin" in (a.get("device_name") or "").lower():
                done[sid] = "recorded on a Garmin"
                out["skipped"] += 1
                continue
            detail = treadmill._strava("GET", f"/activities/{a['id']}")
            if _garmin_overlaps(c, detail):
                done[sid] = "already on Garmin"
                out["skipped"] += 1
                continue
            streams = {}
            if detail.get("has_heartrate"):
                streams = treadmill._strava("GET", f"/activities/{a['id']}/streams",
                                            params={"keys": "time,heartrate", "key_by_type": "true"})
            gid = _upload(c, detail, streams)
            done[sid] = gid
            out["copied" if gid != "already on Garmin" else "skipped"] += 1
        except Exception as e:
            out["errors"].append(f"{a.get('name')}: {e}")
            if "request limit" in str(e):
                break
    _save(done)
    return out
