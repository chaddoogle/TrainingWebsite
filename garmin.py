import json
from datetime import date, datetime, timedelta
import database as db


_client = {"c": None, "email": None, "at": 0.0}
_client_lock = __import__("threading").Lock()
TOKEN_DIR = __import__("os").path.join(__import__("os").path.dirname(__file__), ".garmin_tokens")   # git-ignored
CLIENT_TTL = 3600     # reuse one login for an hour (a fresh login takes ~8 s, and every step used to log in)


def _get_client():
    """A logged-in Garmin client, shared between sync steps (garth refreshes its own tokens)."""
    import time
    from garminconnect import Garmin
    email = db.get_setting("garmin_email")
    password = db.get_setting("garmin_password")
    if not email or not password:
        raise RuntimeError("Garmin credentials not configured")
    with _client_lock:
        if _client["c"] and _client["email"] == email and time.time() - _client["at"] < CLIENT_TTL:
            return _client["c"]
        client = Garmin(email, password)
        try:
            client.login(tokenstore=TOKEN_DIR)       # saved tokens: no password login after a restart
        except Exception as e:
            print(f"[garmin] saved login didn't work ({e}); logging in again")
            client = Garmin(email, password)
            client.login()
        _client.update(c=client, email=email, at=time.time())
        return client


def reset_client():
    """Forget the login (also the saved tokens, e.g. on disconnect or new credentials)."""
    import shutil
    _client.update(c=None, email=None, at=0.0)
    shutil.rmtree(TOKEN_DIR, ignore_errors=True)


def is_connected():
    return bool(db.get_setting("garmin_email") and db.get_setting("garmin_password"))


def save_credentials(email, password):
    """Test login then persist credentials. Raises on bad credentials."""
    from garminconnect import Garmin
    client = Garmin(email, password)
    client.login()
    db.set_setting("garmin_email", email)
    db.set_setting("garmin_password", password)
    reset_client()


def disconnect():
    reset_client()
    for key in ("garmin_email", "garmin_password"):
        db.delete_setting(key)


def sync_activities(since=None):
    """Sync Garmin running activities into the shared activities table: the last year, or from
    `since` (a date, for the quick sync)."""
    client = _get_client()
    end = date.today()
    start = since or end - timedelta(days=365)
    activities = client.get_activities_by_date(
        start.isoformat(), end.isoformat(), "running"
    )
    added = 0
    for a in activities:
        distance_m = a.get("distance") or 0
        distance_km = round(distance_m / 1000, 2)
        duration_sec = int(a.get("movingDuration") or a.get("duration") or 0)
        avg_pace = int(duration_sec / distance_km) if distance_km > 0 else 0
        inserted = db.upsert_garmin_activity({
            "garmin_id": a.get("activityId"),
            "name": a.get("activityName") or "Run",
            "date": (a.get("startTimeLocal") or "")[:10],
            "start_time": (a.get("startTimeLocal") or "")[11:16] or None,
            "distance_km": distance_km,
            "duration_sec": duration_sec,
            "avg_pace_sec_km": avg_pace,
            "elevation_m": round(a.get("elevationGain") or 0, 1),
            "avg_hr": int(a["averageHR"]) if a.get("averageHR") else None,
            "max_hr": int(a["maxHR"]) if a.get("maxHR") else None,
            # Garmin's own per-activity numbers, used to work out a Relative Effort-style load
            "hr_zone_secs": ",".join(str(int(a.get(f"hrTimeInZone_{z}") or 0)) for z in range(1, 6))
                            if any(a.get(f"hrTimeInZone_{z}") for z in range(1, 6)) else None,
            "garmin_load": round(a["activityTrainingLoad"]) if a.get("activityTrainingLoad") else None,
            "type": "Run",
            "source": "garmin",
        })
        if inserted:
            added += 1
    # Running form (cadence, stride, ground contact, vertical oscillation / ratio, power) for Running → Analysis
    try:
        num = lambda v: round(float(v), 1) if v not in (None, "", 0) else None
        conn = db.get_db()
        conn.executemany(
            "UPDATE activities SET avg_cadence = ?, stride_cm = ?, gct_ms = ?, vo_cm = ?, vert_ratio = ?, avg_power = ? WHERE garmin_id = ?",
            [(num(a.get("averageRunningCadenceInStepsPerMinute")), num(a.get("avgStrideLength")), num(a.get("avgGroundContactTime")),
              num(a.get("avgVerticalOscillation")), num(a.get("avgVerticalRatio")), num(a.get("avgPower")), a.get("activityId"))
             for a in activities if a.get("activityId")])
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[garmin] form: {e}")
    # Garmin's own name for each run, so names.py can make it match Strava's
    try:
        conn = db.get_db()
        conn.executemany("UPDATE activities SET garmin_name = ? WHERE garmin_id = ?",
                         [(a.get("activityName") or "", a.get("activityId")) for a in activities if a.get("activityId")])
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[garmin] names: {e}")
    try:                        # the sport plugin's own activities (e.g. triathlon swims and rides)
        import sports
        added += sports.hook("after_garmin_sync", default=0) or 0
    except Exception as e:
        print(f"[sports] garmin: {e}")
    return added


def sync_race_predictions():
    """Garmin's own race predictor (from VO2max). Cached in user_settings as JSON
    with the marathon time in seconds; marathon.py shows it as one estimate."""
    import json
    client = _get_client()
    data = client.get_race_predictions() or {}
    if isinstance(data, list):
        data = data[-1] if data else {}
    marathon = data.get("timeMarathon")
    if not marathon:
        return None
    snap = {"date": data.get("calendarDate") or date.today().isoformat(), "marathon": int(marathon),
            "half": data.get("timeHalfMarathon"), "10k": data.get("time10K"), "5k": data.get("time5K")}
    db.set_setting("garmin_race_predictions", json.dumps(snap))
    # Dated history, so Running → Predictions can chart how each prediction has changed
    try:
        hist = json.loads(db.get_setting("garmin_race_predictions_history") or "{}")
    except ValueError:
        hist = {}
    hist[snap["date"][:10]] = {k: snap[k] for k in ("5k", "10k", "half", "marathon")}
    # Once a week, fill in Garmin's daily predictions for the past year (for the Predictions charts)
    if float(db.get_setting("garmin_pred_backfill_at", "0") or 0) < __import__("time").time() - 7 * 86400:
        try:
            rows = client.get_race_predictions((date.today() - timedelta(days=364)).isoformat(),
                                               date.today().isoformat(), "daily") or []
            for r in rows if isinstance(rows, list) else []:
                d = (r.get("calendarDate") or "")[:10]
                if d and r.get("timeMarathon"):
                    hist[d] = {"5k": r.get("time5K"), "10k": r.get("time10K"),
                               "half": r.get("timeHalfMarathon"), "marathon": r.get("timeMarathon")}
            db.set_setting("garmin_pred_backfill_at", str(__import__("time").time()))
        except Exception as e:
            print(f"[garmin] prediction history: {e}")
    cutoff = (date.today() - timedelta(days=400)).isoformat()
    db.set_setting("garmin_race_predictions_history", json.dumps({k: v for k, v in sorted(hist.items()) if k >= cutoff}))
    return int(marathon)


def sync_wellness(days=None):
    """Sync daily wellness data into garmin_daily table. Past days rarely change, so normally
    only the last 3 days are read (4 calls a day); the last 30 once a day."""
    import time as _t
    full = float(db.get_setting("garmin_wellness_full_at", "0") or 0) < _t.time() - 86400
    if days is None:
        days = 30 if full else 3
    client = _get_client()
    today = date.today()
    end_str = today.isoformat()
    start_str = (today - timedelta(days=days - 1)).isoformat()

    # Body battery: fetch whole range in one call
    bb_by_date = {}
    try:
        bb_data = client.get_body_battery(start_str, end_str)
        for entry in (bb_data or []):
            # entry may be {"date": "...", "charged": 85} or similar
            d = str(entry.get("date") or "")[:10]
            val = entry.get("charged") or entry.get("value")
            if d and val is not None:
                bb_by_date[d] = max(bb_by_date.get(d, 0), int(val))
    except Exception:
        pass

    added = 0
    for i in range(days):
        d = (today - timedelta(days=i)).isoformat()
        row = {"date": d}

        try:
            stats = client.get_stats(d)
            row["steps"] = stats.get("totalSteps")
            row["avg_stress"] = stats.get("averageStressLevel")
            if not row.get("resting_hr"):
                row["resting_hr"] = stats.get("restingHeartRate")
        except Exception:
            pass

        try:
            hr = client.get_heart_rates(d)
            row["resting_hr"] = hr.get("restingHeartRate")
        except Exception:
            pass

        try:
            sleep = client.get_sleep_data(d)
            dto = (sleep or {}).get("dailySleepDTO") or {}
            row["sleep_sec"] = dto.get("sleepTimeSeconds")
            row["deep_sleep_sec"] = dto.get("deepSleepSeconds")
            row["rem_sleep_sec"] = dto.get("remSleepSeconds")
            row["light_sleep_sec"] = dto.get("lightSleepSeconds")
            row["awake_sleep_sec"] = dto.get("awakeSleepSeconds")
            row["sleep_score"] = (((dto.get("sleepScores") or {}).get("overall") or {}).get("value"))
            row["avg_respiration"] = dto.get("averageRespirationValue")
            row["avg_spo2"] = dto.get("averageSpO2Value")
            row["avg_sleep_stress"] = dto.get("avgSleepStress")
            row["restless_moments"] = (sleep or {}).get("restlessMomentsCount")
            # Bed / wake times (Garmin gives local time as epoch ms) — for sleep consistency
            for key, field in (("sleep_start", "sleepStartTimestampLocal"), ("sleep_end", "sleepEndTimestampLocal")):
                if dto.get(field):
                    row[key] = datetime.utcfromtimestamp(dto[field] / 1000).strftime("%Y-%m-%d %H:%M")
        except Exception:
            pass

        try:
            hrv = client.get_hrv_data(d)
            summary = (hrv or {}).get("hrvSummary") or {}
            row["hrv_weekly_avg"] = summary.get("weeklyAvg") or summary.get("lastNight")
            row["hrv_last_night"] = summary.get("lastNightAvg") or summary.get("lastNight")
        except Exception:
            pass

        row["body_battery_high"] = bb_by_date.get(d)
        if db.upsert_wellness(row):
            added += 1

    if days >= 30:
        db.set_setting("garmin_wellness_full_at", str(_t.time()))
    return added


def sync_weight(days=120):
    """Weigh-ins from your Garmin scale (Index etc.) into the weights table."""
    client = _get_client()
    end = date.today()
    start = end - timedelta(days=days)
    data = client.get_body_composition(start.isoformat(), end.isoformat()) or {}
    added = 0
    for w in data.get("dateWeightList") or []:
        grams = w.get("weight")
        d = w.get("calendarDate") or (datetime.utcfromtimestamp(w["date"] / 1000).strftime("%Y-%m-%d") if w.get("date") else None)
        if not grams or not d:
            continue
        db.upsert_weight(d[:10], round(grams / 1000, 2), w.get("bodyFat"))
        added += 1
    return added


def fetch_hr_zones():
    """Heart-rate zones set in Garmin Connect (the ones your watch uses).
    Prefers the running zones, else the default zones. Cached in settings."""
    client = _get_client()
    data = client.connectapi("/biometric-service/heartRateZones") or []
    if isinstance(data, dict):
        data = [data]
    pick = (next((z for z in data if (z.get("sport") or "").upper() == "RUNNING"), None)
            or next((z for z in data if (z.get("sport") or "").upper() == "DEFAULT"), None)
            or (data[0] if data else None))
    if not pick or not pick.get("zone1Floor"):
        return None
    floors = [int(pick[f"zone{i}Floor"]) for i in range(1, 6)]
    max_hr = int(pick.get("maxHeartRateUsed") or floors[4] + 15)
    names = ["Warm up", "Easy", "Aerobic", "Threshold", "Maximum"]
    zones = [{"zone": i + 1, "name": names[i], "low": floors[i],
              "high": (floors[i + 1] - 1) if i < 4 else max_hr} for i in range(5)]
    db.set_setting("garmin_hr_zones", json.dumps({
        "zones": zones, "max_hr": max_hr, "rest_hr": pick.get("restingHeartRateUsed"),
        "method": pick.get("trainingMethod")}))
    return zones


def get_cached_hr_zones():
    raw = db.get_setting("garmin_hr_zones")
    try:
        return json.loads(raw) if raw else None
    except Exception:
        return None
