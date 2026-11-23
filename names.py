"""
Run names: Strava is the accurate record.

1. Muay Thai club runs (runs linked to a club-run event in a Muay Thai calendar, e.g.
   "Muay Thai Run 5k") get a proper name on Strava — "5k with Muay Thai" or
   "Hill Sprints with Muay Thai" — but only while they still have a default name
   ("Morning Run", "London Running", ...). A name you typed yourself is never overwritten.
2. Garmin follows Strava: if a run's Garmin name differs from its Strava name, the
   Garmin activity is renamed (newest first, NAMES_PER_SYNC per sync).
"""

import re

import database as db

NAMES_PER_SYNC = 60
DEFAULT_NAME = re.compile(
    r"^(?:(?:morning|afternoon|evening|night|lunch)(?: trail)? run"   # Strava defaults
    r"|run|running|[\w .,'()-]+ running"                               # Garmin: "London Running"
    r"|(?:treadmill|indoor|track) running)$", re.I)
CLUB_NAMES = [   # (words in the Outlook club-run title, name to give the run)
    (re.compile(r"hill", re.I), "Hill Sprints with Muay Thai"),
    (re.compile(r"\b5\s?k\b", re.I), "5k with Muay Thai"),
]


def init_table():
    conn = db.get_db()
    for sql in ("ALTER TABLE activities ADD COLUMN garmin_name TEXT",
                "ALTER TABLE activities ADD COLUMN club_run TEXT"):
        try:
            conn.execute(sql)
        except Exception:
            pass
    conn.commit()
    conn.close()


def is_default_name(name):
    return bool(DEFAULT_NAME.match((name or "").strip()))


def club_name(club_title):
    """Name for a club run from its Outlook title, or None if it isn't one we name."""
    return next((n for rx, n in CLUB_NAMES if rx.search(club_title or "")), None)


def _club_titles(rows):
    """Fill in club_run (the Outlook title) for linked club runs that don't have it yet."""
    import outlook
    if not outlook.is_connected():
        return
    by_date = {}
    for a in rows:
        if a["club_run"] or not a["outlook_event_id"]:
            continue
        evs = by_date.setdefault(a["date"], None) or outlook._events_on(a["date"])
        by_date[a["date"]] = evs
        ev = next((e for e in evs if e["id"] == a["outlook_event_id"]), None)
        if ev:
            a["club_run"] = ev.get("subject") or ""
            conn = db.get_db()
            conn.execute("UPDATE activities SET club_run = ? WHERE id = ?", (a["club_run"], a["id"]))
            conn.commit()
            conn.close()


def _strava_rename(strava_id, name):
    import requests
    import strava
    import shoes
    if not shoes.strava_can_write():
        raise RuntimeError("reconnect Strava to allow editing runs")
    tok = strava._refresh_token_if_needed()
    r = requests.put(f"{strava.STRAVA_API_BASE}/activities/{strava_id}",
                     headers={"Authorization": f"Bearer {tok}"}, json={"name": name}, timeout=15)
    r.raise_for_status()


def sync(full=False):
    """Name club runs on Strava, then copy Strava names to Garmin. Returns counts."""
    import strava
    import garmin
    out = {"club_named": 0, "garmin_renamed": 0, "errors": []}
    if not strava.is_connected():
        return out
    limit = 500 if full else NAMES_PER_SYNC

    # 1. Club runs
    conn = db.get_db()
    clubs = [dict(r) for r in conn.execute(
        """SELECT id, strava_id, name, date, outlook_event_id, club_run FROM activities
           WHERE (club_run IS NOT NULL OR outlook_synced = 'locked') AND strava_id IS NOT NULL
           ORDER BY date DESC LIMIT ?""", (limit,))]
    conn.close()
    try:
        _club_titles(clubs)
    except Exception as e:
        out["errors"].append(f"club runs: {e}")
    for a in clubs:
        want = club_name(a["club_run"])
        if not want or a["name"] == want or not is_default_name(a["name"]):
            continue          # not a named club run, already named, or you named it yourself
        try:
            _strava_rename(a["strava_id"], want)
            conn = db.get_db()
            conn.execute("UPDATE activities SET name = ? WHERE id = ?", (want, a["id"]))
            conn.commit()
            conn.close()
            out["club_named"] += 1
        except Exception as e:
            out["errors"].append(f"{a['date']} club run: {e}")
            if "reconnect Strava" in str(e):
                break

    # 2. Garmin follows Strava
    if garmin.is_connected():
        conn = db.get_db()
        rows = conn.execute(
            """SELECT id, garmin_id, name, date FROM activities
               WHERE strava_id IS NOT NULL AND garmin_id IS NOT NULL AND garmin_name IS NOT NULL
                 AND garmin_name != name ORDER BY date DESC LIMIT ?""", (limit,)).fetchall()
        conn.close()
        if rows:
            import shoes
            try:
                c = shoes._garmin()
            except Exception as e:
                out["errors"].append(f"Garmin login: {e}")
                return out
            for r in rows:
                try:
                    c.set_activity_name(r["garmin_id"], r["name"])
                    conn = db.get_db()
                    conn.execute("UPDATE activities SET garmin_name = ? WHERE id = ?", (r["name"], r["id"]))
                    conn.commit()
                    conn.close()
                    out["garmin_renamed"] += 1
                except Exception as e:
                    out["errors"].append(f"{r['date']} Garmin rename: {e}")
    return out
