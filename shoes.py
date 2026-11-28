"""
Running shoes: one list across Strava and Garmin, mileage per pair, and changing
which shoe a run used — on Strava and Garmin at once — from the website.

- `shoes` table: one row per physical pair, linked to its Strava gear id and/or
  Garmin gear UUID (matched by name on sync; pair them by hand in the Shoes card
  if the names differ), plus your colours, a photo and a retire-at distance.
- activities.strava_gear_id / garmin_gear_uuid: which shoe each run used, as each
  service has it (Strava from the activity list, Garmin from each shoe's activities).
- Changing a run's shoe needs the Strava "activity:write" permission (reconnect
  Strava once) and uses garminconnect's (unofficial) gear link/unlink calls.
- Photos live in shoe_photos/ (git-ignored): uploaded, or fetched once from a
  pasted image link (e.g. the brand's product photo for your colourway).
"""

import os
import re
from datetime import date, timedelta
import time
import requests

import database as db

PHOTO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shoe_photos")
PHOTO_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif", "image/avif": "avif"}
MAX_PHOTO = 8 * 1024 * 1024
DEFAULT_RETIRE_KM = 700


def init_table():
    conn = db.get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS shoes (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            name            TEXT NOT NULL,
            strava_gear_id  TEXT UNIQUE,
            garmin_uuid     TEXT UNIQUE,
            strava_name     TEXT,
            garmin_name     TEXT,
            strava_km       REAL,
            garmin_km       REAL,
            retired         INTEGER DEFAULT 0,
            color1          TEXT DEFAULT '#3b82f6',
            color2          TEXT DEFAULT '#f8fafc',
            photo           TEXT,
            retire_km       INTEGER DEFAULT 700
        );
    """)
    for sql in ("ALTER TABLE activities ADD COLUMN strava_gear_id TEXT",
                "ALTER TABLE activities ADD COLUMN garmin_gear_uuid TEXT",
                "ALTER TABLE activities ADD COLUMN shoe_other INTEGER DEFAULT 0",
                "ALTER TABLE shoes ADD COLUMN keep_bg INTEGER DEFAULT 0",    # 1 = show the photo as it is
                "ALTER TABLE shoes ADD COLUMN roles TEXT"):                  # what the pair is for (see ROLES)   # wore something not in the list
        try:
            conn.execute(sql)
        except Exception:
            pass
    conn.commit()
    conn.close()


# Known colourways: icon colours until a photo is added (only applied while the colours are still the defaults)
MY_COLOURWAYS = [
    ("novablast", "#1c2541", "#22d3c5"),   # ASICS Novablast 6 — Midnight / Energy Aqua
    ("ghost",     "#1e2a47", "#c4f03a"),   # Brooks Ghost 17 — Peacoat / Lime / Blue
    ("prodigio",  "#f2d21b", "#111111"),   # La Sportiva Prodigio 2 — Yellow / Black
    ("prodigo",   "#f2d21b", "#111111"),
]


def _apply_colourways(conn):
    for r in conn.execute("SELECT id, name, strava_name, garmin_name FROM shoes WHERE color1 = '#3b82f6' AND color2 = '#f8fafc'").fetchall():
        names = " ".join(_norm(x) for x in (r["name"], r["strava_name"], r["garmin_name"]) if x)
        hit = next((c for c in MY_COLOURWAYS if c[0] in names), None)
        if hit:
            conn.execute("UPDATE shoes SET color1 = ?, color2 = ? WHERE id = ?", (hit[1], hit[2], r["id"]))


def _norm(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def _same_pair(strava_name, strava_nick, garmin_name):
    """Strava says "ASICS Novablast 6 Toothless", Garmin just "Toothless": same pair if the names
    match, Garmin's is Strava's nickname, or one name contains the other (4+ letters)."""
    s, n, g = _norm(strava_name), _norm(strava_nick), _norm(garmin_name)
    if not g or not s:
        return False
    if s == g or (n and n == g):
        return True
    short, long_ = sorted((s, g), key=len)
    return len(short) >= 4 and short in long_


# ── Strava ───────────────────────────────────────────────────────────────────

def strava_can_write():
    scope = db.get_setting("strava_scope", "") or ""
    return "activity:write" in scope


def _strava_token():
    import strava
    return strava._refresh_token_if_needed()


def _strava_shoes():
    """[{id, name, km, retired}] from your Strava profile, plus any shoe seen on a run."""
    import strava
    tok = _strava_token()
    if not tok:
        return []
    h = {"Authorization": f"Bearer {tok}"}
    out = {}
    try:
        r = requests.get(f"{strava.STRAVA_API_BASE}/athlete", headers=h, timeout=15)
        r.raise_for_status()
        for s in r.json().get("shoes") or []:
            out[s["id"]] = {"id": s["id"], "name": s.get("name") or s.get("nickname") or "Shoe", "nick": s.get("nickname"),
                            "km": round((s.get("distance") or 0) / 1000, 1), "retired": bool(s.get("retired"))}
    except Exception as e:
        print(f"[shoes] strava athlete: {e}")
    conn = db.get_db()
    seen = [r[0] for r in conn.execute("SELECT DISTINCT strava_gear_id FROM activities WHERE strava_gear_id IS NOT NULL")]
    conn.close()
    for gid in seen:
        if gid in out or not str(gid).startswith("g"):
            continue
        try:
            r = requests.get(f"{strava.STRAVA_API_BASE}/gear/{gid}", headers=h, timeout=15)
            r.raise_for_status()
            g = r.json()
            out[gid] = {"id": gid, "name": g.get("name") or "Shoe", "nick": g.get("nickname"),
                        "km": round((g.get("distance") or 0) / 1000, 1),
                        "retired": bool(g.get("retired"))}
        except Exception as e:
            print(f"[shoes] strava gear {gid}: {e}")
    return list(out.values())


NEW_MARGIN_H = 6   # "Refresh new" looks back to the last refresh, minus this (late uploads)


def _new_since():
    """Epoch seconds "Refresh new" starts from: the last shoes refresh (a week ago if never)."""
    try:
        last = float(db.get_setting("shoes_last_sync") or 0)
    except ValueError:
        last = 0
    return (last - NEW_MARGIN_H * 3600) if last else time.time() - 7 * 86400


def _strava_backfill_gear(full=True):
    """Which shoe each Strava run used: every run (full), or runs since the last refresh."""
    import strava
    tok = _strava_token()
    if not tok:
        return 0
    h = {"Authorization": f"Bearer {tok}"}
    pairs, page = [], 1
    params = {"per_page": 200}
    if not full:
        params["after"] = int(_new_since())
    while True:
        r = requests.get(f"{strava.STRAVA_API_BASE}/athlete/activities", headers=h,
                         params={**params, "page": page}, timeout=20)
        r.raise_for_status()
        acts = r.json()
        pairs += [(a.get("gear_id"), a["id"]) for a in acts if a.get("type") in ("Run", "TrailRun", "VirtualRun")]
        if len(acts) < 200:
            break
        page += 1
    conn = db.get_db()
    conn.executemany("UPDATE activities SET strava_gear_id = ? WHERE strava_id = ?", pairs)
    conn.commit()
    conn.close()
    return sum(1 for g, _ in pairs if g)


def _strava_set_gear(strava_id, gear_id):
    import strava
    tok = _strava_token()
    r = requests.put(f"{strava.STRAVA_API_BASE}/activities/{strava_id}",
                     headers={"Authorization": f"Bearer {tok}"}, json={"gear_id": gear_id or "none"}, timeout=15)
    if r.status_code in (401, 403):
        raise RuntimeError("Strava needs permission to edit runs — reconnect Strava in Settings")
    r.raise_for_status()


# ── Garmin ───────────────────────────────────────────────────────────────────

_gc = {"client": None, "at": 0}


def _garmin():
    if not _gc["client"] or time.time() - _gc["at"] > 1800:
        import garmin
        _gc["client"] = garmin._get_client()
        _gc["at"] = time.time()
    return _gc["client"]


def _garmin_profile_pk(c):
    for attr in ("profile_id", "user_profile_pk"):
        if getattr(c, attr, None):
            return getattr(c, attr)
    for fn in ("get_user_profile_base", "get_device_last_used"):
        try:
            d = getattr(c, fn)()
            for k in ("userProfileNumber", "userProfilePK", "userProfilePk", "profileId", "id"):
                if d.get(k):
                    return d[k]
        except Exception:
            pass
    raise RuntimeError("Couldn't find your Garmin profile id (try: pip install -U garminconnect)")


def _garmin_shoes(full=True):
    """[{uuid, name, km, retired, activity_ids}] — running shoes in Garmin Connect
    (activity_ids: all of each shoe's runs if full, else its latest 10)."""
    import garmin
    if not garmin.is_connected():
        return []
    c = _garmin()
    gear = c.get_gear(_garmin_profile_pk(c)) or []
    out = []
    for g in gear:
        if (g.get("gearTypeName") or "").lower() not in ("shoes", "running shoes", "shoe"):
            continue
        uuid = g.get("uuid")
        name = g.get("displayName") or g.get("customMakeModel") or \
            " ".join(x for x in (g.get("gearMakeName"), g.get("gearModelName")) if x and x != "Other") or "Shoe"
        km = None
        try:
            km = round((c.get_gear_stats(uuid) or {}).get("totalDistance", 0) / 1000, 1)
        except Exception:
            pass
        ids = []
        try:
            ids = [a.get("activityId") for a in (c.get_gear_activities(uuid, 1000 if full else 10) or []) if a.get("activityId")]
        except Exception as e:
            print(f"[shoes] garmin activities for {name}: {e}")
        out.append({"uuid": uuid, "name": name, "km": km,
                    "retired": (g.get("gearStatusName") or "").lower() == "retired", "activity_ids": ids})
    return out


def _garmin_set_gear(garmin_id, uuid):
    c = _garmin()
    if not hasattr(c, "add_gear_to_activity"):
        raise RuntimeError("Your garminconnect is too old to change gear — run: pip install -U garminconnect")
    current = []
    try:
        current = [g.get("uuid") for g in (c.get_activity_gear(garmin_id) or []) if g.get("uuid")]
    except Exception:
        pass
    for old in current:
        if old != uuid:
            c.remove_gear_from_activity(old, garmin_id)
    if uuid and uuid not in current:
        c.add_gear_to_activity(uuid, garmin_id)


# ── Sync + list ──────────────────────────────────────────────────────────────

def sync(full=False):
    """Refresh shoe lists from Strava and Garmin and which runs used which shoe.
    full=False ("Refresh new", also the automatic sync): only runs since the last refresh.
    full=True ("Refresh history"): every run, and fix Garmin to match Strava across all of them."""
    import strava
    import garmin
    out = {"strava": 0, "garmin": 0}
    if strava.is_connected():
        try:
            out["strava_runs_with_shoe"] = _strava_backfill_gear(full)
        except Exception as e:
            print(f"[shoes] strava history: {e}")
    conn = db.get_db()
    if strava.is_connected():
        for s in _strava_shoes():
            row = conn.execute("SELECT id FROM shoes WHERE strava_gear_id = ?", (s["id"],)).fetchone()
            if not row:   # same pair as a Garmin-only shoe?
                row = next((r for r in conn.execute("SELECT id, garmin_name FROM shoes WHERE strava_gear_id IS NULL")
                            if _same_pair(s["name"], s.get("nick"), r["garmin_name"])), None)
            if row:
                conn.execute("UPDATE shoes SET strava_gear_id=?, strava_name=?, strava_km=?, "
                             "retired=CASE WHEN ? THEN 1 ELSE retired END WHERE id=?",
                             (s["id"], s["name"], s["km"], int(s["retired"]), row["id"]))
            else:
                conn.execute("INSERT INTO shoes (name, strava_gear_id, strava_name, strava_km, retired) VALUES (?,?,?,?,?)",
                             (s["name"], s["id"], s["name"], s["km"], int(s["retired"])))
            out["strava"] += 1
    if garmin.is_connected():
        for g in _garmin_shoes(full):
            row = conn.execute("SELECT id FROM shoes WHERE garmin_uuid = ?", (g["uuid"],)).fetchone()
            if not row:
                row = next((r for r in conn.execute("SELECT id, strava_name FROM shoes WHERE garmin_uuid IS NULL AND strava_gear_id IS NOT NULL")
                            if _same_pair(r["strava_name"], None, g["name"])), None)
            if row:
                conn.execute("UPDATE shoes SET garmin_uuid=?, garmin_name=?, garmin_km=COALESCE(?, garmin_km) WHERE id=?",
                             (g["uuid"], g["name"], g["km"], row["id"]))
            else:
                conn.execute("INSERT INTO shoes (name, garmin_uuid, garmin_name, garmin_km, retired) VALUES (?,?,?,?,?)",
                             (g["name"], g["uuid"], g["name"], g["km"], int(g["retired"])))
            if g["activity_ids"] and full:   # full list: runs not in it no longer use this shoe
                conn.execute("UPDATE activities SET garmin_gear_uuid = NULL WHERE garmin_gear_uuid = ?", (g["uuid"],))
            if g["activity_ids"]:
                conn.executemany("UPDATE activities SET garmin_gear_uuid = ? WHERE garmin_id = ?",
                                 [(g["uuid"], a) for a in g["activity_ids"]])
            out["garmin"] += 1
    _apply_colourways(conn)
    conn.commit()
    conn.close()
    out["paired"] = _auto_pair()
    if garmin.is_connected():
        db.set_setting("shoes_garmin_synced", "1")   # Garmin's side of each run is now known
        out["garmin_fixed"] = _strava_wins(full)
    out["since"] = None if full else time.strftime("%Y-%m-%d %H:%M", time.localtime(_new_since()))
    db.set_setting("shoes_last_sync", str(time.time()))
    return out


def _auto_pair():
    """Merge Strava-only and Garmin-only rows that are the same pair (e.g. from before name matching improved)."""
    conn = db.get_db()
    s_only = conn.execute("SELECT id, strava_name FROM shoes WHERE strava_gear_id IS NOT NULL AND garmin_uuid IS NULL").fetchall()
    g_only = conn.execute("SELECT id, garmin_name FROM shoes WHERE garmin_uuid IS NOT NULL AND strava_gear_id IS NULL").fetchall()
    conn.close()
    n, used = 0, set()
    for s in s_only:
        g = next((g for g in g_only if g["id"] not in used and _same_pair(s["strava_name"], None, g["garmin_name"])), None)
        if g:
            used.add(g["id"])
            update_shoe(s["id"], {"pair_with": g["id"]})
            n += 1
    return n


STRAVA_WINS_PER_SYNC = 60    # Garmin changes per quick sync (each takes a few calls)
STRAVA_WINS_HISTORY = 500    # ...and per "Refresh history"; the rest happen next time


def _strava_wins(full=False):
    """Strava is the more accurate record: where a run has a shoe on Strava and Garmin has a
    different one (or none), set Garmin to match. Recent runs only unless full.
    Returns how many runs were changed."""
    since = "0000-00-00" if full else time.strftime("%Y-%m-%d", time.localtime(_new_since()))
    conn = db.get_db()
    rows = conn.execute("""SELECT a.id, a.garmin_id, a.garmin_gear_uuid, s.garmin_uuid
                           FROM activities a JOIN shoes s ON s.strava_gear_id = a.strava_gear_id
                           WHERE a.garmin_id IS NOT NULL AND s.garmin_uuid IS NOT NULL AND a.date >= ?
                             AND (a.garmin_gear_uuid IS NULL OR a.garmin_gear_uuid != s.garmin_uuid)
                           ORDER BY a.date DESC LIMIT ?""",
                        (since, STRAVA_WINS_HISTORY if full else STRAVA_WINS_PER_SYNC)).fetchall()
    conn.close()
    fixed = 0
    for r in rows:
        try:
            _garmin_set_gear(r["garmin_id"], r["garmin_uuid"])
            _set_col(r["id"], "garmin_gear_uuid", r["garmin_uuid"])
            fixed += 1
        except Exception as e:
            print(f"[shoes] garmin fix for run {r['id']}: {e}")
    return fixed


def list_shoes():
    conn = db.get_db()
    rows = [dict(r) for r in conn.execute("SELECT * FROM shoes ORDER BY retired, name")]
    counts = {}
    for r in conn.execute("""SELECT s.id, COUNT(a.id) n, MAX(a.date) last FROM shoes s JOIN activities a
                             ON (a.strava_gear_id = s.strava_gear_id OR a.garmin_gear_uuid = s.garmin_uuid)
                             GROUP BY s.id"""):
        counts[r["id"]] = (r["n"], r["last"])
    conn.close()
    for s in rows:
        s["nick"], s["model"] = _split_name(s)
        s["roles_list"] = roles_for(s)
        s["km"] = max(s["strava_km"] or 0, s["garmin_km"] or 0)
        s["runs"], s["last_used"] = counts.get(s["id"], (0, None))
        # only if the file is really there (shoe_photos/ isn't in git): otherwise the icon placeholder
        s["photo_url"] = (f"/shoe-photo/{s['photo']}"
                          if s["photo"] and os.path.isfile(os.path.join(PHOTO_DIR, s["photo"])) else None)
        s["worn_out"] = bool(s["retire_km"] and s["km"] >= s["retire_km"])
    return rows


def _split_name(s):
    """("Toothless", "ASICS Novablast 6") from "ASICS Novablast 6 Toothless": the nickname is
    the Garmin name when it's part of the full name (Strava puts brand, model and nickname
    together). Without a separate nickname: (name, None)."""
    name = (s.get("name") or "").strip()
    nick = (s.get("garmin_name") or "").strip()
    if nick and nick.lower() != name.lower() and nick.lower() in name.lower():
        i = name.lower().index(nick.lower())
        model = (name[:i] + name[i + len(nick):]).strip(" -·–")
        return name[i:i + len(nick)], model or None
    return name, None


# ── Which shoes for which run ─────────────────────────────────────────────────
ROLES = {"easy": "Easy", "long": "Long", "speed": "Speed", "race": "Race", "trail": "Trail / grip"}
MODEL_ROLES = [   # first match wins; you can change a pair's roles under Edit
    (r"prodig|speedgoat|peregrine|cascadia|trabuco|terrex|hierro|torrent|mafate|xa pro|speedcross|sense ride|bushido|jackal|akasha|trail|gtx", "trail"),
    (r"vaporfly|alphafly|metaspeed|adios pro|endorphin pro|rc elite|hyperion elite|sc elite|fast-r|deviate elite|carbon x", "race,speed"),
    (r"novablast|boston|endorphin speed|tempo|rebel|magic speed|hyperion|pegasus plus|zoom fly|sc trainer|deviate nitro", "easy,long,speed"),
    (r"ghost|glycerin|nimbus|clifton|bondi|invincible|vomero|triumph|cumulus|ride|pegasus|kayano|gel|1080|more|adrenaline|ultraboost|supernova|evo sl", "easy,long"),
]
HARD_TYPES = re.compile(r"tempo|threshold|interval|race|marathon-pace|hill|stride|fartlek|sprint|speed", re.I)
LONG_TYPES = re.compile(r"long|mileage", re.I)
TRAIL_TYPES = re.compile(r"trail|off-road|cross.?country|fell", re.I)


def roles_for(s):
    if s.get("roles"):
        return [r for r in s["roles"].split(",") if r in ROLES]
    text = f"{s.get('strava_name') or ''} {s.get('garmin_name') or ''} {s.get('name') or ''}".lower()
    for rx, roles in MODEL_ROLES:
        if re.search(rx, text):
            return roles.split(",")
    return ["easy", "long"]


def _last_shoe_before(day):
    """The shoe on your most recent run before `day` (date), if any."""
    conn = db.get_db()
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM activities WHERE type = 'Run' AND date < ? ORDER BY date DESC, start_time DESC LIMIT 1",
        (day.isoformat(),))]
    conn.close()
    return annotate(rows)[0].get("shoe_id") if rows else None


def suggest_for(day, workout, clothing=None, prev_shoe=None):
    """Which pair to wear for a planned run: {"shoe_id", "name", "nick", "why"} or None.

    Quality sessions → your speed / race shoes; long runs → the most cushioned pair with
    miles left; easy runs → spread the miles (nearly-worn pairs only get short easy
    runs); ice or a wet long run → trail / grip shoes. Avoids yesterday's pair so the
    foam can recover, and never picks a retired or worn-out pair if there's another."""
    if not workout or not workout.get("distance_km"):
        return None
    pool = [s for s in list_shoes() if not s["retired"]]
    if not pool:
        return None
    kind = workout.get("type") or ""
    dist = workout.get("distance_km") or 0
    hard = bool(workout.get("hard")) or bool(HARD_TYPES.search(kind))
    long_run = bool(LONG_TYPES.search(kind)) or dist >= 16
    trail = bool(TRAIL_TYPES.search(kind))
    c = clothing or {}
    icy = c.get("feels") is not None and c["feels"] <= 0
    wet = (c.get("rain_chance") or 0) >= 60 or (c.get("rain_mm") or 0) >= 2
    if prev_shoe is None:
        prev_shoe = _last_shoe_before(day)

    def score(s):
        roles = roles_for(s)
        left = (s["retire_km"] or DEFAULT_RETIRE_KM) - s["km"]
        sc, why = 0.0, []
        if trail or icy:
            sc += 40 if "trail" in roles else -10
            if "trail" in roles:
                why.append("ice on the paths, so grip matters" if icy and not trail else "trail run")
        elif "trail" in roles and not (wet and long_run):
            sc -= 30            # trail shoes are slow and wear fast on roads
        if wet and long_run and "trail" in roles and not (trail or icy):
            sc += 20; why.append("wet long run, so extra grip")
        if hard:
            sc += 30 if ("speed" in roles or "race" in roles) else 0
            if "speed" in roles or "race" in roles:
                why.append(f"{'race' if 'race' in roles and 'race' in kind.lower() else 'faster'} session")
            if "race" in roles and "race" not in kind.lower():
                sc -= 12        # save the carbon racers for races and key sessions
        elif long_run:
            sc += 25 if "long" in roles else 0
            if "long" in roles:
                why.append("cushioned for the distance")
        else:
            sc += 20 if "easy" in roles else 0
            if "easy" in roles and left >= 150:
                why.append("an easy run in your everyday pair")
            if "race" in roles:
                sc -= 25
        # mileage left on the pair
        if left <= 0:
            sc -= 60; why.append("past its retire distance")
        elif left < 60:
            sc += (8 if not hard and not long_run and dist <= 8 else -25)
            why.append(f"only {round(left)} km left — {'fine for a short easy run' if not hard and not long_run and dist <= 8 else 'save it for short easy runs'}")
        else:
            sc += min(left, 600) / 60
        if s["id"] == prev_shoe:
            sc -= 12; why.append("worn on your last run")
        return sc, why

    ranked = sorted(((score(s), s) for s in pool), key=lambda x: -x[0][0])
    (sc, why), best = ranked[0]
    good = [w for w in why if not w.startswith("worn on your last") and not w.startswith("past its")]
    if ranked[1:] and best["id"] != prev_shoe and prev_shoe in {s["id"] for _, s in ranked}:
        good.append("gives yesterday's pair a rest")
    return {"shoe_id": best["id"], "name": best["name"], "nick": best["nick"], "model": best["model"],
            "photo_url": best["photo_url"], "color1": best["color1"],
            "why": (good[0][0].upper() + "; ".join(good)[1:]) if good else "Your best match for this run"}


def shoe_for_run(act, shoes_by=None):
    """The shoes row id a run used (as Strava or Garmin has it), or None."""
    shoes_by = shoes_by or _index()
    return shoes_by["strava"].get(act.get("strava_gear_id")) or shoes_by["garmin"].get(act.get("garmin_gear_uuid"))


def _index():
    conn = db.get_db()
    rows = conn.execute("SELECT id, strava_gear_id, garmin_uuid FROM shoes").fetchall()
    conn.close()
    return {"strava": {r["strava_gear_id"]: r["id"] for r in rows if r["strava_gear_id"]},
            "garmin": {r["garmin_uuid"]: r["id"] for r in rows if r["garmin_uuid"]}}


def annotate(activities):
    """Add shoe_id and shoe_issue to each activity dict.

    shoe_issue: "none"      — no shoe on Strava or Garmin
                "conflict"  — Strava and Garmin have different shoes
                "partial"   — the run is on both but only one has a shoe
                None        — fine
    Garmin's side only counts once the Shoes sync has read Garmin (shoes_garmin_synced)."""
    idx = _index()
    garmin_known = db.get_setting("shoes_garmin_synced") == "1"
    names = {s["id"]: s["name"] for s in _names()}
    for a in activities:
        st = idx["strava"].get(a.get("strava_gear_id"))
        gm = idx["garmin"].get(a.get("garmin_gear_uuid"))
        a["shoe_id"] = st or gm
        a["shoe_strava"], a["shoe_garmin"] = names.get(st), names.get(gm)
        on_strava, on_garmin = bool(a.get("strava_id")), bool(a.get("garmin_id")) and garmin_known
        issue = None
        if not (on_strava or a.get("garmin_id")):
            issue = None                                  # manual run: nothing to set
        elif not st and not gm:
            issue = None if a.get("shoe_other") else "none"
        elif st and gm and st != gm:
            issue = "conflict"
        elif on_strava and on_garmin and bool(st) != bool(gm):
            issue = "partial"
        a["shoe_issue"] = issue
    return activities


def _names():
    conn = db.get_db()
    rows = [dict(r) for r in conn.execute("SELECT id, name FROM shoes")]
    conn.close()
    return rows


def shoe_issue_counts():
    conn = db.get_db()
    rows = [dict(r) for r in conn.execute("SELECT * FROM activities WHERE type = 'Run'")]
    conn.close()
    out = {"none": 0, "conflict": 0, "partial": 0}
    for a in annotate(rows):
        if a["shoe_issue"]:
            out[a["shoe_issue"]] += 1
    return out


def set_run_shoe(activity_id, shoe_id, other=False):
    """Change the shoe on a run in Strava and Garmin. Returns {strava: ..., garmin: ...} per service.
    other=True: you wore something that isn't one of your listed shoes — clears the shoe on both
    and marks the run so it isn't flagged as missing a shoe."""
    if other:
        shoe_id = None
    conn = db.get_db()
    a = conn.execute("SELECT * FROM activities WHERE id = ?", (activity_id,)).fetchone()
    s = conn.execute("SELECT * FROM shoes WHERE id = ?", (shoe_id,)).fetchone() if shoe_id else None
    conn.close()
    if not a:
        raise ValueError("Run not found")
    if shoe_id and not s:
        raise ValueError("Shoe not found")
    res = {}
    if a["strava_id"]:
        if s and not s["strava_gear_id"]:
            res["strava"] = "skipped — this shoe isn't on Strava (pair it in the Shoes card)"
        elif not strava_can_write():
            res["strava"] = "skipped — reconnect Strava in Settings to allow editing runs"
        else:
            try:
                _strava_set_gear(a["strava_id"], s["strava_gear_id"] if s else None)
                _set_col(activity_id, "strava_gear_id", s["strava_gear_id"] if s else None)
                res["strava"] = "ok"
            except Exception as e:
                res["strava"] = f"failed — {e}"
    if a["garmin_id"]:
        if s and not s["garmin_uuid"]:
            res["garmin"] = "skipped — this shoe isn't on Garmin (pair it in the Shoes card)"
        else:
            try:
                _garmin_set_gear(a["garmin_id"], s["garmin_uuid"] if s else None)
                _set_col(activity_id, "garmin_gear_uuid", s["garmin_uuid"] if s else None)
                res["garmin"] = "ok"
            except Exception as e:
                res["garmin"] = f"failed — {e}"
    if not res:
        res["note"] = "This run isn't from Strava or Garmin, so there's nowhere to change it"
    conn = db.get_db()
    conn.execute("UPDATE activities SET shoe_other = ? WHERE id = ?", (1 if other else 0, activity_id))
    conn.commit()
    conn.close()
    if other and not any(v == "ok" for v in res.values()):
        res["app"] = "ok"   # at least it's marked as Other here
    return res


def _set_col(activity_id, col, val):
    assert col in ("strava_gear_id", "garmin_gear_uuid")
    conn = db.get_db()
    conn.execute(f"UPDATE activities SET {col} = ? WHERE id = ?", (val, activity_id))
    conn.commit()
    conn.close()


def update_shoe(shoe_id, data):
    """Edit name / colours / retire distance / retired, or pair with another shoe row (merge)."""
    conn = db.get_db()
    s = conn.execute("SELECT * FROM shoes WHERE id = ?", (shoe_id,)).fetchone()
    if not s:
        conn.close()
        raise ValueError("Shoe not found")
    fields = {}
    if "name" in data and str(data["name"]).strip():
        fields["name"] = str(data["name"]).strip()[:80]
    for k in ("color1", "color2"):
        if k in data and re.fullmatch(r"#[0-9a-fA-F]{6}", str(data[k])):
            fields[k] = data[k]
    if "retire_km" in data:
        fields["retire_km"] = max(100, min(3000, int(float(data["retire_km"]))))
    if "retired" in data:
        fields["retired"] = 1 if data["retired"] else 0
    if "keep_bg" in data:
        fields["keep_bg"] = 1 if data["keep_bg"] else 0
    if "roles" in data:
        fields["roles"] = ",".join(r for r in data["roles"] if r in ROLES) or None
    if fields:
        conn.execute(f"UPDATE shoes SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), shoe_id))
    if data.get("pair_with"):
        o = conn.execute("SELECT * FROM shoes WHERE id = ?", (int(data["pair_with"]),)).fetchone()
        if not o or o["id"] == shoe_id:
            conn.close()
            raise ValueError("Pick another shoe to pair with")
        if (s["strava_gear_id"] and o["strava_gear_id"]) or (s["garmin_uuid"] and o["garmin_uuid"]):
            conn.close()
            raise ValueError("Both are on the same app — pair a Strava shoe with a Garmin shoe")
        conn.execute("DELETE FROM shoes WHERE id = ?", (o["id"],))
        conn.execute("""UPDATE shoes SET strava_gear_id = COALESCE(strava_gear_id, ?), strava_name = COALESCE(strava_name, ?),
                        strava_km = COALESCE(strava_km, ?), garmin_uuid = COALESCE(garmin_uuid, ?),
                        garmin_name = COALESCE(garmin_name, ?), garmin_km = COALESCE(garmin_km, ?),
                        photo = COALESCE(photo, ?) WHERE id = ?""",
                     (o["strava_gear_id"], o["strava_name"], o["strava_km"], o["garmin_uuid"], o["garmin_name"],
                      o["garmin_km"], o["photo"], shoe_id))
    if data.get("unpair"):
        if not (s["strava_gear_id"] and s["garmin_uuid"]):
            conn.close()
            raise ValueError("This shoe isn't paired")
        conn.execute("UPDATE shoes SET garmin_uuid = NULL, garmin_name = NULL, garmin_km = NULL WHERE id = ?", (shoe_id,))
        conn.execute("INSERT INTO shoes (name, garmin_uuid, garmin_name, garmin_km) VALUES (?,?,?,?)",
                     (s["garmin_name"] or s["name"], s["garmin_uuid"], s["garmin_name"], s["garmin_km"]))
    conn.commit()
    conn.close()


# ── Photos ───────────────────────────────────────────────────────────────────

def _save_photo(shoe_id, content, ctype):
    ext = PHOTO_TYPES.get((ctype or "").split(";")[0].strip().lower())
    if not ext:
        raise ValueError("That isn't a JPEG, PNG, WebP, GIF or AVIF image")
    if len(content) > MAX_PHOTO:
        raise ValueError("Photo is over 8 MB")
    os.makedirs(PHOTO_DIR, exist_ok=True)
    conn = db.get_db()
    old = conn.execute("SELECT photo FROM shoes WHERE id = ?", (shoe_id,)).fetchone()
    if not old:
        conn.close()
        raise ValueError("Shoe not found")
    import uuid
    name = f"shoe{shoe_id}_{uuid.uuid4().hex[:12]}.{ext}"   # unique, so a quick second save can't delete it
    with open(os.path.join(PHOTO_DIR, name), "wb") as f:
        f.write(content)
    conn.execute("UPDATE shoes SET photo = ? WHERE id = ?", (name, shoe_id))
    conn.commit()
    conn.close()
    if old["photo"] and old["photo"] != name:
        try:
            os.remove(os.path.join(PHOTO_DIR, old["photo"]))
        except OSError:
            pass
    return name


def photo_from_upload(shoe_id, file_storage):
    return _save_photo(shoe_id, file_storage.read(MAX_PHOTO + 1), file_storage.mimetype)


def photo_from_url(shoe_id, url):
    """Fetch a product photo from a link you pasted and keep a copy here."""
    url = (url or "").strip()
    if not re.match(r"^https?://", url):
        raise ValueError("Paste a link starting with http:// or https://")
    r = requests.get(url, timeout=20, stream=True, headers={"User-Agent": "Mozilla/5.0 (George Runs shoe photo)"})
    r.raise_for_status()
    ctype = r.headers.get("Content-Type", "")
    if "image/" not in ctype:
        raise ValueError("That link is a web page, not an image — right-click the photo and copy the image address")
    content = b""
    for chunk in r.iter_content(64 * 1024):
        content += chunk
        if len(content) > MAX_PHOTO:
            raise ValueError("Photo is over 8 MB")
    return _save_photo(shoe_id, content, ctype)


def remove_photo(shoe_id):
    conn = db.get_db()
    row = conn.execute("SELECT photo FROM shoes WHERE id = ?", (shoe_id,)).fetchone()
    conn.execute("UPDATE shoes SET photo = NULL WHERE id = ?", (shoe_id,))
    conn.commit()
    conn.close()
    if row and row["photo"]:
        try:
            os.remove(os.path.join(PHOTO_DIR, row["photo"]))
        except OSError:
            pass


# ── Rotation advice (Running → Shoes card) ────────────────────────────────────
ADVICE_WEEKS = 6           # recent use measured over this many weeks
BUY_AHEAD_WEEKS = 4        # say "buy the next pair" this long before one wears out
RACE_SHOE_WEEKS = (12, 4)  # a race shoe: get it 12–4 weeks before a race so you can do a few long efforts in it


def advice():
    """{"shoes": [{id, name, km, left, per_week, weeks_left, wears_out}], "notes": [...]}: how fast each pair
    is wearing (last ADVICE_WEEKS weeks), when to buy the next one, roles nothing covers, and rotation balance."""
    active = [s for s in list_shoes() if not s["retired"]]
    if not active:
        return {"shoes": [], "notes": []}
    since = (date.today() - timedelta(weeks=ADVICE_WEEKS)).isoformat()
    conn = db.get_db()
    runs = [dict(r) for r in conn.execute(
        "SELECT id, date, distance_km, strava_gear_id, garmin_gear_uuid FROM activities WHERE type = 'Run' AND date >= ?", (since,))]
    conn.close()
    idx = _index()
    used, total = {}, 0.0
    for r in runs:
        sid = shoe_for_run(r, idx)
        total += r["distance_km"] or 0
        if sid:
            used[sid] = used.get(sid, 0) + (r["distance_km"] or 0)
    out, notes = [], []
    for s in active:
        per_week = used.get(s["id"], 0) / ADVICE_WEEKS
        left = (s["retire_km"] or DEFAULT_RETIRE_KM) - s["km"]
        weeks = left / per_week if per_week > 0.5 else None
        out.append({"id": s["id"], "name": s["nick"] or s["name"], "model": s["model"], "km": round(s["km"]),
                    "left": round(left), "per_week": round(per_week, 1), "share": round(100 * used.get(s["id"], 0) / total) if total else 0,
                    "roles": s["roles_list"],
                    "weeks_left": round(weeks, 1) if weeks is not None else None,
                    "wears_out": (date.today() + timedelta(weeks=weeks)).isoformat() if weeks is not None and left > 0 else None})
    road = [o for o in out if "trail" not in o["roles"] or len(o["roles"]) > 1]
    # Worn out / wearing out soon
    for o in sorted(out, key=lambda o: o["left"]):
        if o["left"] <= 0:
            notes.append(f"{o['name']} is past its {o['km'] - o['left']} km — retire it, or keep it for walking / the gym")
        elif o["weeks_left"] is not None and o["weeks_left"] <= BUY_AHEAD_WEEKS:
            others = [x for x in road if x["id"] != o["id"] and set(x["roles"]) & set(o["roles"]) and (x["left"] or 0) > 150]
            notes.append(f"{o['name']} has {o['left']} km left (~{max(round(o['weeks_left']), 1)} week{'s' if round(o['weeks_left']) != 1 else ''} at "
                         f"{o['per_week']} km/week) — buy its replacement now"
                         + (f"; {others[0]['name']} can take its runs meanwhile" if others else "")
                         + f". {o['model'] or 'The same model'} again if you've been happy in it")
    # Roles nothing covers
    have = {r for o in out if (o["left"] or 0) > 50 for r in o["roles"]}
    try:
        import plan
        ev = plan.target_event()
        weeks_to_race = (date.fromisoformat(ev["event_date"]) - date.today()).days / 7 if ev else None
    except Exception:
        ev, weeks_to_race = None, None
    if "race" not in have and ev and weeks_to_race is not None and weeks_to_race <= RACE_SHOE_WEEKS[0] + 8:
        when = ("now" if weeks_to_race <= RACE_SHOE_WEEKS[0]
                else f"around {(date.fromisoformat(ev['event_date']) - timedelta(weeks=RACE_SHOE_WEEKS[0])).strftime('%d %b')}")
        notes.append(f"No race shoe for {ev['name']}: get one {when}, so there's time for a few marathon-pace long runs in it "
                     f"(at least {RACE_SHOE_WEEKS[1]} weeks before)")
    if "speed" not in have:
        notes.append("Nothing light for intervals and tempo — a tempo trainer (e.g. Novablast, Boston, Endorphin Speed) would cover them")
    # Rotation balance
    busiest = max(out, key=lambda o: o["share"])
    if busiest["share"] >= 75 and len(road) >= 2:
        notes.append(f"{busiest['name']} did {busiest['share']} % of your last {ADVICE_WEEKS} weeks' km — rotate more, so each pair "
                     "gets a rest day between runs and they wear out on different dates")
    return {"shoes": out, "notes": notes}
