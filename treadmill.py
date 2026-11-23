"""
Technogym treadmill runs: the Technogym / mywellness app uploads them to Strava with a
promo name and description. Sync step `treadmill`:

  1. Renames them on Strava to "<Morning|Afternoon|Evening|Night> Treadmill Run" and clears
     the promo description (only while the name / description is still Technogym's).
  2. Copies the session to Garmin Connect (if Garmin doesn't already have it): a TCX file
     built from Strava's streams (time, distance, heart rate, cadence) is uploaded, marked
     as treadmill running and given the same name — so it counts in Garmin's training load.

Each run is handled once (user_settings["treadmill_done"]). Needs the Strava
activity:write permission (same as Shoes).
"""

import json
import os
import re
import tempfile
import time
from datetime import datetime, timedelta, timezone

import requests

import database as db

PROMO = re.compile(r"technogym|mywellness|my wellness|skillrun|skill run|run personal|excite run", re.I)
LOOKBACK_DAYS = 14
DETAIL_CHECKS = 10        # trainer runs whose description is checked per sync (API calls)


def _done():
    try:
        return json.loads(db.get_setting("treadmill_done") or "{}")
    except ValueError:
        return {}


def _save_done(d):
    db.set_setting("treadmill_done", json.dumps(d))


def _name_for(start_local):
    h = int(start_local[11:13]) if len(start_local) >= 13 else 12
    part = "Morning" if 5 <= h < 12 else "Afternoon" if 12 <= h < 17 else "Evening" if 17 <= h < 21 else "Night"
    return f"{part} Treadmill Run"


def _strava(method, path, **kw):
    import strava
    tok = strava._refresh_token_if_needed()
    r = requests.request(method, f"{strava.STRAVA_API_BASE}{path}", headers={"Authorization": f"Bearer {tok}"},
                         timeout=20, **kw)
    if r.status_code == 429:
        raise RuntimeError("Strava's request limit reached — next sync")
    r.raise_for_status()
    return r.json()


def is_technogym(summary, detail=None):
    bits = [summary.get("name"), summary.get("external_id")]
    if detail:
        bits += [detail.get("description"), detail.get("device_name")]
    return any(PROMO.search(b or "") for b in bits)


# ── TCX for Garmin ────────────────────────────────────────────────────────────

def build_tcx(detail, streams):
    """A TCX file (string) from a Strava activity + its streams."""
    start = datetime.fromisoformat(detail["start_date"].replace("Z", "+00:00"))
    t = (streams.get("time") or {}).get("data") or []
    dist = (streams.get("distance") or {}).get("data") or []
    hr = (streams.get("heartrate") or {}).get("data") or []
    cad = (streams.get("cadence") or {}).get("data") or []
    iso = lambda dt: dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    pts = []
    for i, sec in enumerate(t):
        p = [f"<Time>{iso(start + timedelta(seconds=sec))}</Time>"]
        if i < len(dist):
            p.append(f"<DistanceMeters>{dist[i]:.1f}</DistanceMeters>")
        if i < len(hr) and hr[i]:
            p.append(f"<HeartRateBpm><Value>{int(hr[i])}</Value></HeartRateBpm>")
        if i < len(cad) and cad[i]:
            p.append(f"<Cadence>{int(cad[i])}</Cadence>")
        pts.append("<Trackpoint>" + "".join(p) + "</Trackpoint>")
    total_t = detail.get("elapsed_time") or (t[-1] if t else detail.get("moving_time") or 0)
    avg_hr = detail.get("average_heartrate")
    max_hr = detail.get("max_heartrate")
    lap = (f'<Lap StartTime="{iso(start)}"><TotalTimeSeconds>{total_t}</TotalTimeSeconds>'
           f'<DistanceMeters>{detail.get("distance") or 0:.1f}</DistanceMeters><Calories>{int(detail.get("calories") or 0)}</Calories>'
           + (f"<AverageHeartRateBpm><Value>{int(avg_hr)}</Value></AverageHeartRateBpm>" if avg_hr else "")
           + (f"<MaximumHeartRateBpm><Value>{int(max_hr)}</Value></MaximumHeartRateBpm>" if max_hr else "")
           + "<Intensity>Active</Intensity><TriggerMethod>Manual</TriggerMethod>"
           f"<Track>{''.join(pts)}</Track></Lap>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">'
            f'<Activities><Activity Sport="Running"><Id>{iso(start)}</Id>{lap}</Activity></Activities>'
            '</TrainingCenterDatabase>')


def _garmin_has(day, km):
    conn = db.get_db()
    row = conn.execute("SELECT garmin_id FROM activities WHERE date = ? AND garmin_id IS NOT NULL AND ABS(distance_km - ?) < 0.2",
                       (day, km)).fetchone()
    conn.close()
    return bool(row)


def _to_garmin(detail, name):
    import shoes
    streams = _strava("GET", f"/activities/{detail['id']}/streams",
                      params={"keys": "time,distance,heartrate,cadence", "key_by_type": "true"})
    if not (streams.get("time") or {}).get("data"):
        raise RuntimeError("Strava has no streams for this run")
    c = shoes._garmin()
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
    for fn, args in (("set_activity_name", (gid, name)),
                     ("set_activity_type", (gid, 18, "treadmill_running", 1))):
        try:
            getattr(c, fn)(*args)
        except Exception as e:
            print(f"[treadmill] {fn}: {e}")
    return gid


# ── sync step ────────────────────────────────────────────────────────────────

def sync():
    import strava
    import garmin
    import shoes
    out = {"renamed": 0, "to_garmin": 0, "errors": []}
    if not strava.is_connected():
        return out
    can_write = shoes.strava_can_write()
    done = _done()
    after = int(time.time()) - LOOKBACK_DAYS * 86400
    acts = _strava("GET", "/athlete/activities", params={"after": after, "per_page": 100})
    checks = 0
    for a in acts:
        if a.get("type") not in ("Run", "VirtualRun") or str(a["id"]) in done:
            continue
        detail = None
        if not is_technogym(a):
            if not a.get("trainer") or checks >= DETAIL_CHECKS:
                continue
            checks += 1
            detail = _strava("GET", f"/activities/{a['id']}")
            if not is_technogym(a, detail):
                done[str(a["id"])] = {"technogym": False}
                continue
        detail = detail or _strava("GET", f"/activities/{a['id']}")
        rec = {"technogym": True}
        name = a.get("name") or ""
        try:
            if PROMO.search(name) or PROMO.search(detail.get("description") or ""):
                if not can_write:
                    out["errors"].append("reconnect Strava to allow editing runs")
                    break
                new = _name_for(a.get("start_date_local") or "")
                body = {"description": ""} if PROMO.search(detail.get("description") or "") else {}
                if PROMO.search(name):
                    body["name"] = new
                    name = new
                _strava("PUT", f"/activities/{a['id']}", json=body)
                conn = db.get_db()
                conn.execute("UPDATE activities SET name = ? WHERE strava_id = ?", (name, a["id"]))
                conn.commit()
                conn.close()
                out["renamed"] += 1
            rec["name"] = name
            if garmin.is_connected():
                day = (a.get("start_date_local") or "")[:10]
                km = round((a.get("distance") or 0) / 1000, 2)
                if _garmin_has(day, km):
                    rec["garmin"] = "already on Garmin"
                else:
                    rec["garmin"] = _to_garmin(detail, name)
                    if rec["garmin"] != "already on Garmin":
                        out["to_garmin"] += 1
            done[str(a["id"])] = rec
        except Exception as e:
            out["errors"].append(f"{(a.get('start_date_local') or '')[:10]}: {e}")
    _save_done(done)
    return out
