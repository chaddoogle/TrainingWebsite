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
    r"|(?:treadmill|indoor|track) running"
    r"|(?:morning|afternoon|evening|night|lunch) treadmill run)$", re.I)                 # treadmill.py's rename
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

    # 0. Runs with a default name get one from what you did (Norwegian 4x4, Threshold · 3 × 10 min…)
    try:
        r = auto_sync()
        out["auto_named"] = r["named"]
        out["errors"] += r["errors"][:3]
    except Exception as e:
        out["errors"].append(f"auto names: {e}")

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


# ── Rename from the website (both apps) ───────────────────────────────────────

def rename(activity_id, name):
    """Rename a run on Strava and Garmin (whichever it's on) and here. Returns where it changed."""
    import garmin
    import shoes
    name = (name or "").strip()[:120]
    if not name:
        raise ValueError("Give it a name")
    a = db.get_activity(activity_id)
    if not a:
        raise ValueError("Run not found")
    done, errors = [], []
    if a.get("strava_id"):
        try:
            _strava_rename(a["strava_id"], name)
            done.append("Strava")
        except Exception as e:
            errors.append(f"Strava: {e}")
    if a.get("garmin_id") and garmin.is_connected():
        try:
            shoes._garmin().set_activity_name(a["garmin_id"], name)
            done.append("Garmin")
        except Exception as e:
            errors.append(f"Garmin: {e}")
    if done:
        conn = db.get_db()
        conn.execute("UPDATE activities SET name = ?, garmin_name = CASE WHEN garmin_id IS NOT NULL THEN ? ELSE garmin_name END "
                     "WHERE id = ?", (name, name if "Garmin" in done else a.get("garmin_name"), activity_id))
        conn.commit()
        conn.close()
        mine = _auto_done()
        mine[str(activity_id)] = {"name": name, "by": "you"}      # never auto-renamed after this
        db.set_setting(AUTO_KEY, json.dumps(mine))
    return {"renamed": done, "errors": errors}


# ── Names from what you actually did ──────────────────────────────────────────
# Laps (or, with too few laps, the pace stream) are split into fast reps and slow recoveries:
#   4 × ~4 min hard with ~3 min easy        → "Norwegian 4x4"
#   reps that are a round distance          → "VO2 Max · 5 × 1 km" / "Intervals · 8 × 400 m"
#   reps under 90 s                         → "Speed · 8 × 30 s"
#   reps 2–6 min                            → "VO2 Max · 5 × 3 min"
#   reps 6–15 min                           → "Threshold · 3 × 10 min"
#   one block 15+ min                       → "Tempo · 25 min"
# otherwise from the run's kind: "Long Run · 18 km", "Easy Run · 8 km", "Shakeout · 3 km", "Tempo Run · 8 km".
# "Treadmill" goes in front for treadmill runs. Only default names ("Morning Run", "Edinburgh Running",
# Technogym's "… Custom exercise") or ones the app gave are changed; club runs keep their club names.
import json

AUTO_KEY = "auto_named"
AUTO_DAYS = 14
AUTO_PER_SYNC = 15
MACHINE_NAME = re.compile(r"custom exercise|excite|technogym|mywellness|run \d{3,4}\b", re.I)
ROUND_M = (200, 300, 400, 600, 800, 1000, 1200, 1500, 1600, 2000, 3000)


def _auto_done():
    try:
        return json.loads(db.get_setting(AUTO_KEY, "{}") or "{}")
    except ValueError:
        return {}


def _mm(sec):
    m = sec / 60
    return f"{round(m)} min" if m >= 1.5 else f"{round(sec / 15) * 15} s"


def _blocks_from_laps(laps):
    """[(fast?, sec, metres)] from laps, fast = clearly quicker than the slow laps around it."""
    laps = [l for l in laps if l.get("sec") and l.get("distance")]
    if len(laps) < 4:
        return None
    pace = [l["sec"] / (l["distance"] / 1000) for l in laps]
    srt = sorted(pace)
    fast_p, slow_p = srt[len(srt) // 4], srt[-(len(srt) // 4) - 1]
    if slow_p < fast_p * 1.10:           # no real difference: steady run
        return None
    cut = (fast_p + slow_p) / 2
    out = []
    for p, l in zip(pace, laps):           # back-to-back fast laps are one block (e.g. 3 km at tempo)
        fast = p < cut
        if out and out[-1][0] == fast:
            out[-1] = (fast, out[-1][1] + l["sec"], out[-1][2] + l["distance"])
        else:
            out.append((fast, l["sec"], l["distance"]))
    return out


def _blocks_from_stream(stream):
    """[(fast?, sec, metres)] from the pace stream ([km, sec/km, hr, alt] rows), smoothed."""
    rows = [r for r in stream or [] if r[1]]
    if len(rows) < 40:
        return None
    paces = sorted(r[1] for r in rows)
    fast_p, slow_p = paces[len(paces) // 5], paces[-len(paces) // 5]
    if slow_p < fast_p * 1.12:
        return None
    cut = (fast_p + slow_p) / 2
    out, cur = [], None
    for i in range(1, len(rows)):
        d = (rows[i][0] - rows[i - 1][0]) * 1000
        sec = d * rows[i][1] / 1000
        fast = rows[i][1] < cut
        if cur and cur[0] == fast:
            cur[1] += sec
            cur[2] += d
        else:
            cur = [fast, sec, d]
            out.append(cur)
    # merge blips under 20 s into their neighbours
    merged = []
    for b in out:
        if merged and (b[1] < 20 or merged[-1][0] == b[0]):
            merged[-1][1] += b[1]
            merged[-1][2] += b[2]
        else:
            merged.append(list(b))
    return [tuple(b) for b in merged]


def name_from_blocks(blocks):
    if not blocks:
        return None
    # warm-up / cool-down: drop slow ends; reps = the fast blocks
    while blocks and not blocks[0][0]:
        blocks = blocks[1:]
    while blocks and not blocks[-1][0]:
        blocks = blocks[:-1]
    reps = [b for b in blocks if b[0] and b[1] >= 10]
    recs = [b for b in blocks if not b[0]]
    if not reps:
        return None
    n = len(reps)
    sec = sorted(r[1] for r in reps)[n // 2]
    metres = sorted(r[2] for r in reps)[n // 2]
    rec = sorted(r[1] for r in recs)[len(recs) // 2] if recs else 0
    if n == 1:
        if sec < 8 * 60:
            return None
        rd = round(metres / 1000)
        return f"Tempo · {rd} km" if rd and abs(metres - rd * 1000) <= 60 else f"Tempo · {_mm(sec)}"
    durs = [r[1] for r in reps]
    if max(durs) > min(durs) * 1.6:
        return None                       # uneven: traffic lights, hills, not a session
    if n == 4 and 210 <= sec <= 270 and 120 <= rec <= 240:
        return "Norwegian 4x4"
    rd = next((m for m in ROUND_M if abs(metres - m) <= m * 0.04), None)
    reps_txt = f"{n} × {rd / 1000:g} km" if rd and rd >= 1000 else f"{n} × {rd} m" if rd else f"{n} × {_mm(sec)}"
    if sec < 90:
        return f"Speed · {reps_txt}"
    if sec <= 6 * 60 and not (sec >= 4 * 60 and rec and rec < sec * 0.4):
        return f"VO2 Max · {reps_txt}"
    if sec <= 15 * 60:
        return f"Threshold · {reps_txt}"
    return f"Tempo · {reps_txt}"


def suggest_name(a, detail):
    """A name for a run from its laps / pace and its kind."""
    nm = name_from_blocks(_blocks_from_laps(detail.get("laps") or [])) \
        or name_from_blocks(_blocks_from_stream(detail.get("stream")))
    km = a.get("distance_km") or 0
    if not nm:
        try:
            import intensity
            k = intensity.run_kind(a)
            kind = k["kind"] if isinstance(k, dict) else k
        except Exception:
            kind = None
        mins = (a.get("duration_sec") or 0) / 60
        if mins >= 75 or km >= 16:
            nm = f"Long Run · {km:.0f} km"
        elif km < 3.5:
            nm = f"Shakeout · {km:.1f} km"
        elif kind == "quality":
            nm = f"Tempo Run · {km:.0f} km"
        else:
            nm = f"Easy Run · {km:.0f} km"
    treadmill = "treadmill" in (a.get("name") or "").lower() or MACHINE_NAME.search(a.get("name") or "") \
        or "trainer" in str(detail.get("device") or "").lower()
    return ("Treadmill " + nm) if treadmill and not nm.startswith("Treadmill") else nm


def auto_sync():
    """Name recent runs that still have a default name after what you did. Returns counts."""
    import run_detail
    from datetime import date, timedelta
    out = {"named": 0, "errors": []}
    since = (date.today() - timedelta(days=AUTO_DAYS)).isoformat()
    mine = _auto_done()
    conn = db.get_db()
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM activities WHERE type = 'Run' AND date >= ? AND club_run IS NULL ORDER BY date DESC", (since,))]
    conn.close()
    n = 0
    for a in rows:
        prev = mine.get(str(a["id"]))
        if prev and (prev.get("by") == "you" or prev.get("name") != a["name"]):
            continue                                    # you named it (here or in Strava / Garmin)
        if not prev and not (is_default_name(a["name"]) or MACHINE_NAME.search(a["name"] or "")):
            continue
        if n >= AUTO_PER_SYNC:
            break
        n += 1
        try:
            d = run_detail.detail(a["id"])
            want = suggest_name(a, d)
            if want and want != a["name"]:
                r = rename(a["id"], want)
                mine = _auto_done()
                mine[str(a["id"])] = {"name": want, "by": "app"}
                db.set_setting(AUTO_KEY, json.dumps(mine))
                if r["renamed"]:
                    out["named"] += 1
                out["errors"] += r["errors"]
        except Exception as e:
            out["errors"].append(f"{a['date']}: {str(e)[:80]}")
    return out
