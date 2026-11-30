import time
import json
import requests
import config
import database as db


STRAVA_AUTH_URL = "https://www.strava.com/oauth/authorize"
STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"
STRAVA_API_BASE = "https://www.strava.com/api/v3"


def get_auth_url():
    params = (
        f"client_id={config.STRAVA_CLIENT_ID}"
        f"&redirect_uri={config.STRAVA_REDIRECT_URI}"
        f"&response_type=code"
        f"&approval_prompt=auto"
        # activity:write lets the Shoes feature change which shoe a run used; profile:read_all lists your shoes
        f"&scope=read,activity:read_all,activity:write,profile:read_all"
    )
    return f"{STRAVA_AUTH_URL}?{params}"


def exchange_code(code):
    """Exchange OAuth code for tokens. Returns athlete dict or raises."""
    resp = requests.post(STRAVA_TOKEN_URL, data={
        "client_id": config.STRAVA_CLIENT_ID,
        "client_secret": config.STRAVA_CLIENT_SECRET,
        "code": code,
        "grant_type": "authorization_code",
    }, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    _save_tokens(data)
    return data.get("athlete", {})


def _save_tokens(data):
    db.set_setting("access_token", data["access_token"])
    db.set_setting("refresh_token", data["refresh_token"])
    db.set_setting("expires_at", str(data["expires_at"]))
    if "athlete" in data:
        athlete = data["athlete"]
        db.set_setting("athlete_name", f"{athlete.get('firstname','')} {athlete.get('lastname','')}".strip())
        db.set_setting("athlete_id", str(athlete.get("id", "")))


def _refresh_token_if_needed():
    expires_at = db.get_setting("expires_at")
    if not expires_at:
        return None
    if int(expires_at) > time.time() + 60:
        return db.get_setting("access_token")

    refresh_token = db.get_setting("refresh_token")
    if not refresh_token:
        return None

    resp = requests.post(STRAVA_TOKEN_URL, data={
        "client_id": config.STRAVA_CLIENT_ID,
        "client_secret": config.STRAVA_CLIENT_SECRET,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    _save_tokens(data)
    return data["access_token"]


def is_connected():
    return bool(db.get_setting("access_token"))


def disconnect():
    for key in ("access_token", "refresh_token", "expires_at", "athlete_name", "athlete_id", "strava_scope"):
        db.delete_setting(key)


def sync_activities(after=None):
    """Fetch activities from Strava and upsert into DB (all history, or only those starting after
    `after`, an epoch, for the quick sync). Returns the number added."""
    token = _refresh_token_if_needed()
    if not token:
        raise RuntimeError("Not connected to Strava")

    headers = {"Authorization": f"Bearer {token}"}
    added = 0
    page = 1
    gear = []   # (gear_id, strava_id): which shoe each run used, for the Shoes feature

    while True:
        resp = requests.get(
            f"{STRAVA_API_BASE}/athlete/activities",
            headers=headers,
            params={"per_page": 100, "page": page, **({"after": int(after)} if after else {})},
            timeout=15,
        )
        resp.raise_for_status()
        activities = resp.json()
        if not activities:
            break

        for a in activities:
            # Runs go in activities; anything else is offered to the sport plugin (e.g. triathlon swims/rides)
            if a.get("type") not in ("Run", "TrailRun", "VirtualRun"):
                try:
                    import sports
                    sports.hook("store_strava", a)
                except Exception as e:
                    print(f"[sports] strava: {e}")
                continue

            distance_km = round(a.get("distance", 0) / 1000, 2)
            duration_sec = a.get("moving_time", 0)
            avg_pace = int(duration_sec / distance_km) if distance_km > 0 else 0

            inserted = db.upsert_activity({
                "strava_id": a["id"],
                "name": a.get("name", "Run"),
                "date": a.get("start_date_local", "")[:10],
                "start_time": a.get("start_date_local", "")[11:16] or None,
                "distance_km": distance_km,
                "duration_sec": duration_sec,
                "avg_pace_sec_km": avg_pace,
                "elevation_m": round(a.get("total_elevation_gain", 0), 1),
                "avg_hr": int(a["average_heartrate"]) if a.get("average_heartrate") else None,
                "max_hr": int(a["max_heartrate"]) if a.get("max_heartrate") else None,
                # Strava "Relative Effort" (API field suffer_score) — used as the run's training load
                "relative_effort": int(a["suffer_score"]) if a.get("suffer_score") is not None else None,
                "type": "Run",
                "source": "strava",
            })
            if inserted:
                added += 1
            gear.append((a.get("gear_id"), a["id"]))

        if len(activities) < 100:
            break
        page += 1

    try:
        conn = db.get_db()
        conn.executemany("UPDATE activities SET strava_gear_id = ? WHERE strava_id = ?", gear)
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[strava] gear: {e}")

    # Refresh cached HR zones on every full sync
    if not after:
        try:
            fetch_hr_zones()
        except Exception:
            pass

    return added


def fetch_hr_zones():
    """Fetch the athlete's HR zones from Strava and cache in user_settings.
    Returns list of 5 zone dicts with keys: zone, name, low, high.
    Returns None if not connected or Strava has no zones configured."""
    token = _refresh_token_if_needed()
    if not token:
        return None
    resp = requests.get(
        f"{STRAVA_API_BASE}/athlete/zones",
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    if not resp.ok:
        return None
    data = resp.json()
    raw = (data.get("heart_rate") or {}).get("zones") or []
    if len(raw) < 5:
        return None   # no zones configured on this Strava account

    names = ["Recovery", "Easy", "Steady", "Threshold", "Max"]
    zones = []
    for i, z in enumerate(raw[:5]):
        low  = z.get("min", 0)
        high = z.get("max", -1)
        if high == -1:                       # Strava uses -1 for "no upper limit"
            high = low + 20                  # give it a sensible ceiling
        zones.append({"zone": i + 1, "name": names[i], "low": low, "high": high})

    db.set_setting("strava_hr_zones", json.dumps(zones))
    return zones


def get_cached_hr_zones():
    """Return the last fetched Strava HR zones, or None."""
    raw = db.get_setting("strava_hr_zones")
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None
