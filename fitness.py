"""
Garmin's own fitness numbers, fetched in the Garmin health sync and cached in
user_settings["garmin_fitness"] (VO2 max history in "garmin_vo2_history"):

  - Training Readiness (today's score, level, Garmin's feedback) → a part of the readiness score
  - Training Status (productive / maintaining / ...), acute load and ACWR
  - VO2 max (running)
  - HRV status (balanced / unbalanced / low) with last night and the 7-day average
  - Lactate threshold heart rate and pace → a marathon estimate (LT pace × LT_TO_MARATHON)
  - Endurance Score and Hill Score

Garmin's responses aren't documented, so every value is looked for defensively;
whatever's missing is simply left out.
"""

import json
from datetime import date, timedelta

import database as db

LT_TO_MARATHON = 1.07    # marathon pace ≈ 7 % slower than lactate-threshold pace for a club runner


def _first(d, *keys, default=None):
    """First non-empty value found under any of `keys`, searching nested dicts/lists."""
    if isinstance(d, list):
        for x in d:
            v = _first(x, *keys)
            if v not in (None, "", [], {}):
                return v
        return default
    if not isinstance(d, dict):
        return default
    for k in keys:
        if d.get(k) not in (None, "", [], {}):
            return d[k]
    for v in d.values():
        if isinstance(v, (dict, list)):
            r = _first(v, *keys)
            if r not in (None, "", [], {}):
                return r
    return default


def _phrase(s):
    """'PRODUCTIVE_1' → 'Productive'."""
    if not s or not isinstance(s, str):
        return None
    return s.split("_")[0].replace("NO STATUS", "No status").capitalize().replace("Detraining", "Detraining")


def _lt_pace(speed):
    """Garmin's LT speed → sec/km, picking the unit that gives a believable pace."""
    if not speed:
        return None
    for mps in (speed, speed * 10):
        pace = 1000 / mps if mps else 0
        if 150 <= pace <= 480:
            return round(pace)
    return None


def _vo2_readings(c):
    """{date: VO2 max} over the last year. Garmin only has a reading on days with a run it could judge,
    so asking about today alone misses nearly all of them. 28 days per request, Garmin's limit."""
    out, end = {}, date.today()
    known = vo2_history()
    back = 364 if len(known) < 10 else 56      # the whole year once, then only what's recent
    while back > 0:
        start = end - timedelta(days=27)
        for r in c.connectapi(f"{c.garmin_connect_metrics_url}/{start}/{end}") or []:
            g = r.get("generic") or {}
            v = g.get("vo2MaxPreciseValue") or g.get("vo2MaxValue")
            if v and g.get("calendarDate"):
                out[g["calendarDate"]] = v
        end, back = start - timedelta(days=1), back - 28
    return out


def sync():
    """Fetch everything Garmin has for today. Returns the stored snapshot."""
    import garmin
    c = garmin._get_client()
    today = date.today().isoformat()
    snap = {"date": today}

    def grab(name, fn):
        try:
            return fn()
        except Exception as e:
            snap.setdefault("errors", {})[name] = str(e)[:120]
            return None

    tr = grab("readiness", lambda: c.get_training_readiness(today))
    if tr:
        entry = tr[0] if isinstance(tr, list) else tr
        snap["readiness"] = {"score": _first(entry, "score"), "level": _phrase(_first(entry, "level")),
                             "feedback": _first(entry, "feedbackShort", "feedbackLong"),
                             "recovery_h": round((_first(entry, "recoveryTime") or 0) / 60) or None}

    ts = grab("status", lambda: c.get_training_status(today))
    if ts:
        snap["vo2max"] = _first(ts.get("mostRecentVO2Max") if isinstance(ts, dict) else ts, "vo2MaxPreciseValue", "vo2MaxValue")
        status = _first(ts, "latestTrainingStatusData")
        dev = next(iter(status.values()), {}) if isinstance(status, dict) else {}
        acute = dev.get("acuteTrainingLoadDTO") or {}
        snap["status"] = {"label": _phrase(dev.get("trainingStatusFeedbackPhrase")) or None,
                          "acute": acute.get("dailyTrainingLoadAcute"), "chronic": acute.get("dailyTrainingLoadChronic"),
                          "acwr": acute.get("dailyAcuteChronicWorkloadRatio") or (acute.get("acwrPercent") and acute["acwrPercent"] / 100)}
        bal = _first(ts, "trainingBalanceFeedbackPhrase")
        if bal:
            snap["status"]["balance"] = bal.replace("_", " ").capitalize()
    hist = {**vo2_history(), **(grab("vo2max", lambda: _vo2_readings(c)) or {})}
    if hist and not snap.get("vo2max"):
        snap["vo2max"] = hist[max(hist)]

    hrv = grab("hrv", lambda: c.get_hrv_data(today))
    if hrv:
        s = hrv.get("hrvSummary") if isinstance(hrv, dict) else None
        s = s or {}
        base = s.get("baseline") or {}
        snap["hrv"] = {"status": _phrase(s.get("status")), "last_night": s.get("lastNightAvg"), "week_avg": s.get("weeklyAvg"),
                       "low": base.get("balancedLow"), "high": base.get("balancedUpper")}

    lt = grab("lactate", lambda: c.get_lactate_threshold())
    if lt:
        sh = lt.get("speed_and_heart_rate") if isinstance(lt, dict) else None
        sh = sh or lt
        pace = _lt_pace(_first(sh, "speed"))
        hr = _first(sh, "heartRate", "hearRate")
        if pace or hr:
            snap["lactate"] = {"pace": pace, "hr": hr, "date": _first(sh, "calendarDate")}

    es = grab("endurance", lambda: c.get_endurance_score(today))
    if es:
        snap["endurance"] = {"score": _first(es, "overallScore", "enduranceScore"),
                             "level": _phrase(str(_first(es, "classification") or "")) if isinstance(_first(es, "classification"), str) else None}
    hs = grab("hill", lambda: c.get_hill_score(today))
    if hs:
        snap["hill"] = {"score": _first(hs, "overallScore", "hillScore")}

    db.set_setting("garmin_fitness", json.dumps(snap))
    if (snap.get("lactate") or {}).get("pace"):     # dated history for Running → Predictions
        try:
            lh = json.loads(db.get_setting("garmin_lt_history") or "{}")
        except ValueError:
            lh = {}
        lh[today] = snap["lactate"]["pace"]
        cutoff = (date.today() - timedelta(days=400)).isoformat()
        db.set_setting("garmin_lt_history", json.dumps({k: v for k, v in sorted(lh.items()) if k >= cutoff}))
    if hist:
        cutoff = (date.today() - timedelta(days=400)).isoformat()
        db.set_setting("garmin_vo2_history", json.dumps({k: v for k, v in sorted(hist.items()) if k >= cutoff}))
    return snap


def latest(max_age_days=2):
    """The cached snapshot if it's recent, else None."""
    try:
        snap = json.loads(db.get_setting("garmin_fitness") or "null")
    except ValueError:
        return None
    if not snap or (date.today() - date.fromisoformat(snap["date"])).days > max_age_days:
        return None
    return snap


def vo2_history():
    try:
        return json.loads(db.get_setting("garmin_vo2_history") or "{}")
    except ValueError:
        return {}


def lt_marathon_source():
    """A marathon estimate from Garmin's lactate-threshold pace, for marathon.estimate()."""
    snap = latest(max_age_days=30)
    pace = snap and (snap.get("lactate") or {}).get("pace")
    if not pace:
        return None
    m = pace * LT_TO_MARATHON
    return {"key": "lactate", "label": "Lactate threshold (Garmin)", "seconds": m * 42.195, "weight": 1.0,
            "from": f"threshold pace {pace // 60}:{pace % 60:02d}/km"
                    + (f" at {snap['lactate']['hr']} bpm" if snap["lactate"].get("hr") else "")
                    + f" → marathon pace ~{round(m) // 60}:{round(m) % 60:02d}/km"}
