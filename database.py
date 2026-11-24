import sqlite3
import contextvars
import config

# Per-request cache of user_settings reads. app.py switches it on for GET requests;
# a page's calculations read the same few settings hundreds of times, and a
# connection per read piles up under concurrent requests. Writes keep it current.
_settings_cache = contextvars.ContextVar("settings_cache", default=None)
_MISSING = object()


def begin_settings_cache():
    return _settings_cache.set({})


def end_settings_cache(token):
    try:
        _settings_cache.reset(token)
    except ValueError:      # ended in another context (streamed response)
        _settings_cache.set(None)


def get_db():
    conn = sqlite3.connect(config.DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS activities (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            strava_id       INTEGER UNIQUE,
            garmin_id       INTEGER,
            name            TEXT NOT NULL,
            date            TEXT NOT NULL,
            distance_km     REAL NOT NULL,
            duration_sec    INTEGER NOT NULL,
            avg_pace_sec_km INTEGER,
            elevation_m     REAL DEFAULT 0,
            type            TEXT DEFAULT 'Run',
            source          TEXT DEFAULT 'manual'
        );

        CREATE TABLE IF NOT EXISTS user_settings (
            key   TEXT PRIMARY KEY,
            value TEXT
        );

        CREATE TABLE IF NOT EXISTS garmin_daily (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            date              TEXT UNIQUE NOT NULL,
            steps             INTEGER,
            avg_stress        INTEGER,
            resting_hr        INTEGER,
            sleep_sec         INTEGER,
            deep_sleep_sec    INTEGER,
            rem_sleep_sec     INTEGER,
            light_sleep_sec   INTEGER,
            body_battery_high INTEGER,
            hrv_weekly_avg    REAL
        );
    """)
    # Outlook multi-account tables
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS outlook_accounts (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            microsoft_id TEXT UNIQUE NOT NULL,
            email        TEXT,
            display_name TEXT,
            access_token TEXT,
            refresh_token TEXT,
            expires_at   INTEGER,
            is_primary   INTEGER DEFAULT 0,
            enabled      INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS outlook_calendar_prefs (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id      INTEGER NOT NULL,
            calendar_id     TEXT NOT NULL,
            calendar_name   TEXT,
            enabled         INTEGER DEFAULT 1,
            track_sessions  INTEGER DEFAULT 0,
            UNIQUE(account_id, calendar_id)
        );

        CREATE TABLE IF NOT EXISTS martial_arts_sessions (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id      TEXT UNIQUE NOT NULL,
            account_id    INTEGER NOT NULL,
            calendar_id   TEXT NOT NULL,
            calendar_name TEXT NOT NULL,
            session_date  TEXT NOT NULL,
            session_time  TEXT,
            duration_min  INTEGER,
            title         TEXT,
            attended      INTEGER,
            rating        REAL,
            notes         TEXT
        );
    """)
    # Events table (fight/race goals)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL,
            event_date  TEXT NOT NULL,
            event_type  TEXT NOT NULL DEFAULT 'race',
            priority    INTEGER DEFAULT 5,
            notes       TEXT
        );
    """)
    # track_sessions column migration for existing outlook_calendar_prefs
    try:
        conn.execute("ALTER TABLE outlook_calendar_prefs ADD COLUMN track_sessions INTEGER DEFAULT 0")
        conn.commit()
    except Exception:
        pass
    # Columns linking a completed run to its Outlook calendar event
    for col_sql in (
        "ALTER TABLE activities ADD COLUMN start_time TEXT",
        "ALTER TABLE activities ADD COLUMN outlook_event_id TEXT",
        "ALTER TABLE activities ADD COLUMN outlook_account_id INTEGER",
        "ALTER TABLE activities ADD COLUMN outlook_synced TEXT",
        "ALTER TABLE activities ADD COLUMN avg_hr INTEGER",
        "ALTER TABLE activities ADD COLUMN max_hr INTEGER",
        "ALTER TABLE activities ADD COLUMN relative_effort INTEGER",
        "ALTER TABLE activities ADD COLUMN hr_zone_secs TEXT",
        "ALTER TABLE activities ADD COLUMN garmin_load INTEGER",
        # Running form from Garmin's summary (running dynamics)
        "ALTER TABLE activities ADD COLUMN avg_cadence REAL",
        "ALTER TABLE activities ADD COLUMN stride_cm REAL",
        "ALTER TABLE activities ADD COLUMN gct_ms REAL",
        "ALTER TABLE activities ADD COLUMN vo_cm REAL",
        "ALTER TABLE activities ADD COLUMN vert_ratio REAL",
        "ALTER TABLE activities ADD COLUMN avg_power REAL",
        "ALTER TABLE events ADD COLUMN outlook_event_id TEXT",
        "ALTER TABLE events ADD COLUMN outlook_account_id INTEGER",
        "ALTER TABLE events ADD COLUMN source TEXT DEFAULT 'app'",
        "ALTER TABLE outlook_calendar_prefs ADD COLUMN session_kind TEXT",
        "ALTER TABLE garmin_daily ADD COLUMN sleep_start TEXT",
        "ALTER TABLE garmin_daily ADD COLUMN sleep_end TEXT",
        "ALTER TABLE garmin_daily ADD COLUMN awake_sleep_sec INTEGER",
        "ALTER TABLE garmin_daily ADD COLUMN sleep_score INTEGER",
        "ALTER TABLE garmin_daily ADD COLUMN avg_respiration REAL",
        "ALTER TABLE garmin_daily ADD COLUMN avg_spo2 REAL",
        "ALTER TABLE garmin_daily ADD COLUMN avg_sleep_stress REAL",
        "ALTER TABLE garmin_daily ADD COLUMN restless_moments INTEGER",
        "ALTER TABLE garmin_daily ADD COLUMN hrv_last_night REAL",
        "ALTER TABLE events ADD COLUMN target_weight_kg REAL",
        "ALTER TABLE events ADD COLUMN weigh_in TEXT",
        "ALTER TABLE events ADD COLUMN goal_time TEXT",
        "ALTER TABLE events ADD COLUMN weigh_in_time TEXT",
    ):
        try:
            conn.execute(col_sql)
            conn.commit()
        except Exception:
            pass
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS injuries (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            body_part   TEXT NOT NULL,
            side        TEXT,
            started     TEXT NOT NULL,
            notes       TEXT,
            resolved    TEXT
        );
        CREATE TABLE IF NOT EXISTS injury_checks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            injury_id   INTEGER NOT NULL,
            date        TEXT NOT NULL,
            pain        INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS weights (
            date        TEXT PRIMARY KEY,
            weight_kg   REAL NOT NULL,
            body_fat    REAL
        );
    """)
    # Add garmin_id column and index to existing DBs that pre-date this migration
    try:
        conn.execute("ALTER TABLE activities ADD COLUMN garmin_id INTEGER")
        conn.commit()
    except Exception:
        pass
    try:
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_activities_garmin_id "
            "ON activities(garmin_id) WHERE garmin_id IS NOT NULL"
        )
        conn.commit()
    except Exception:
        pass
    conn.close()


# ── Outlook account helpers ────────────────────────────────────────────────────

def get_outlook_accounts():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM outlook_accounts ORDER BY is_primary DESC, id ASC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_outlook_account(account_id):
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM outlook_accounts WHERE id = ?", (account_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def upsert_outlook_account(microsoft_id, email, display_name, access_token, refresh_token, expires_at):
    """Insert or update an Outlook account. Returns the account id."""
    conn = get_db()
    existing = conn.execute(
        "SELECT id, is_primary FROM outlook_accounts WHERE microsoft_id = ?", (microsoft_id,)
    ).fetchone()

    if existing:
        conn.execute(
            """UPDATE outlook_accounts
               SET email=?, display_name=?, access_token=?, refresh_token=?, expires_at=?
               WHERE id=?""",
            (email, display_name, access_token, refresh_token, expires_at, existing["id"])
        )
        conn.commit()
        account_id = existing["id"]
    else:
        # First account added becomes primary automatically
        any_exists = conn.execute("SELECT COUNT(*) as n FROM outlook_accounts").fetchone()["n"]
        is_primary = 0 if any_exists else 1
        cur = conn.execute(
            """INSERT INTO outlook_accounts
               (microsoft_id, email, display_name, access_token, refresh_token, expires_at, is_primary)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (microsoft_id, email, display_name, access_token, refresh_token, expires_at, is_primary)
        )
        conn.commit()
        account_id = cur.lastrowid

    conn.close()
    return account_id


def update_outlook_tokens(account_id, access_token, refresh_token, expires_at):
    conn = get_db()
    conn.execute(
        "UPDATE outlook_accounts SET access_token=?, refresh_token=?, expires_at=? WHERE id=?",
        (access_token, refresh_token, expires_at, account_id)
    )
    conn.commit()
    conn.close()


def set_outlook_primary(account_id):
    conn = get_db()
    conn.execute("UPDATE outlook_accounts SET is_primary = 0")
    conn.execute("UPDATE outlook_accounts SET is_primary = 1 WHERE id = ?", (account_id,))
    conn.commit()
    conn.close()


def delete_outlook_account(account_id):
    conn = get_db()
    conn.execute("DELETE FROM outlook_calendar_prefs WHERE account_id = ?", (account_id,))
    conn.execute("DELETE FROM outlook_accounts WHERE id = ?", (account_id,))
    conn.commit()
    conn.close()


def get_outlook_calendars(account_id, enabled_only=False):
    conn = get_db()
    if enabled_only:
        rows = conn.execute(
            "SELECT * FROM outlook_calendar_prefs WHERE account_id = ? AND enabled = 1 ORDER BY calendar_name",
            (account_id,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM outlook_calendar_prefs WHERE account_id = ? ORDER BY calendar_name",
            (account_id,)
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def upsert_outlook_calendar(account_id, calendar_id, calendar_name, enabled=1):
    conn = get_db()
    existing = conn.execute(
        "SELECT id FROM outlook_calendar_prefs WHERE account_id=? AND calendar_id=?",
        (account_id, calendar_id)
    ).fetchone()
    if existing:
        conn.execute(
            "UPDATE outlook_calendar_prefs SET calendar_name=? WHERE id=?",
            (calendar_name, existing["id"])
        )
    else:
        conn.execute(
            "INSERT INTO outlook_calendar_prefs (account_id, calendar_id, calendar_name, enabled) VALUES (?,?,?,?)",
            (account_id, calendar_id, calendar_name, enabled)
        )
    conn.commit()
    conn.close()


def set_outlook_calendar_enabled(account_id, calendar_id, enabled):
    conn = get_db()
    conn.execute(
        "UPDATE outlook_calendar_prefs SET enabled=? WHERE account_id=? AND calendar_id=?",
        (1 if enabled else 0, account_id, calendar_id)
    )
    conn.commit()
    conn.close()


def set_outlook_calendar_track_sessions(account_id, calendar_id, track):
    conn = get_db()
    conn.execute(
        "UPDATE outlook_calendar_prefs SET track_sessions=? WHERE account_id=? AND calendar_id=?",
        (1 if track else 0, account_id, calendar_id)
    )
    conn.commit()
    conn.close()


def get_tracked_session_calendars():
    """Return all calendar prefs with track_sessions=1."""
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM outlook_calendar_prefs WHERE track_sessions = 1"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Martial arts session helpers ───────────────────────────────────────────────

def upsert_martial_arts_session(event_id, account_id, calendar_id, calendar_name,
                                 session_date, session_time, duration_min, title):
    """Insert a session record if it doesn't exist. Never overwrites attended/rating."""
    conn = get_db()
    existing = conn.execute(
        "SELECT id FROM martial_arts_sessions WHERE event_id = ?", (event_id,)
    ).fetchone()
    if not existing:
        conn.execute(
            """INSERT INTO martial_arts_sessions
               (event_id, account_id, calendar_id, calendar_name,
                session_date, session_time, duration_min, title)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (event_id, account_id, calendar_id, calendar_name,
             session_date, session_time, duration_min, title)
        )
        conn.commit()
    conn.close()


def set_session_attendance(event_id, attended):
    """Set attendance explicitly (1=yes, 0=no, None=unset)."""
    conn = get_db()
    conn.execute(
        "UPDATE martial_arts_sessions SET attended=? WHERE event_id=?",
        (attended, event_id)
    )
    conn.commit()
    conn.close()


def set_session_rating(event_id, rating):
    """Set rating (float 1-10 or None to clear)."""
    conn = get_db()
    conn.execute(
        "UPDATE martial_arts_sessions SET rating=? WHERE event_id=?",
        (rating, event_id)
    )
    conn.commit()
    conn.close()


def get_martial_arts_sessions(days=90):
    conn = get_db()
    rows = conn.execute(
        """SELECT * FROM martial_arts_sessions
           WHERE session_date >= date('now', ?)
           ORDER BY session_date DESC, session_time DESC""",
        (f"-{days} days",)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


SESSIONS_TRACKING_START = "2026-09-01"   # classes before this aren't estimated or averaged


def sessions_tracking_start():
    """First day class attendance is estimated / averaged (Settings key sessions_tracking_start)."""
    return get_setting("sessions_tracking_start", SESSIONS_TRACKING_START) or SESSIONS_TRACKING_START


def get_session_manual_stats():
    """Return per-calendar attendance rate and avg rating from manually-set records only,
    counting classes from sessions_tracking_start() on."""
    since = sessions_tracking_start()
    conn = get_db()
    rows = conn.execute(
        """SELECT calendar_name,
                  COUNT(*) as total,
                  SUM(CASE WHEN attended IS NOT NULL THEN 1 ELSE 0 END) as manually_set,
                  SUM(CASE WHEN attended = 1 THEN 1 ELSE 0 END) as attended_count,
                  AVG(CASE WHEN rating IS NOT NULL THEN rating END) as avg_rating
           FROM martial_arts_sessions
           WHERE attended IS NOT NULL AND session_date >= ?
           GROUP BY calendar_name""", (since,)
    ).fetchall()
    conn.close()
    stats = {}
    for r in rows:
        r = dict(r)
        total = r["manually_set"] or 0
        attended = r["attended_count"] or 0
        stats[r["calendar_name"]] = {
            "manually_set": total,
            "attended_count": attended,
            "attendance_rate": attended / total if total > 0 else None,
            "avg_rating": r["avg_rating"],
        }
    return stats


# ── Settings helpers ──────────────────────────────────────────────────────────

def get_setting(key, default=None):
    cache = _settings_cache.get()
    if cache is not None and key in cache:
        value = cache[key]
        return default if value is _MISSING else value
    conn = get_db()
    row = conn.execute("SELECT value FROM user_settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    if cache is not None:
        cache[key] = row["value"] if row else _MISSING
    return row["value"] if row else default


def set_setting(key, value):
    conn = get_db()
    conn.execute(
        "INSERT INTO user_settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value)
    )
    conn.commit()
    conn.close()
    cache = _settings_cache.get()
    if cache is not None:
        cache.pop(key, None)   # re-read, so the stored (SQLite-coerced) value is returned


def delete_setting(key):
    conn = get_db()
    conn.execute("DELETE FROM user_settings WHERE key = ?", (key,))
    conn.commit()
    conn.close()
    cache = _settings_cache.get()
    if cache is not None:
        cache[key] = _MISSING


# ── Activity helpers ──────────────────────────────────────────────────────────

def upsert_activity(act):
    """Insert or update an activity. Returns True if newly inserted.
    Existing Strava activities are updated so edits made in Strava flow through."""
    act = {"start_time": None, "avg_hr": None, "max_hr": None, "relative_effort": None, **act}
    conn = get_db()
    if act.get("strava_id"):
        existing = conn.execute(
            "SELECT id, garmin_id FROM activities WHERE strava_id = ?", (act["strava_id"],)
        ).fetchone()
        if existing and existing["garmin_id"]:
            # Garmin is the trusted source for the numbers; take the name and Relative Effort from Strava
            conn.execute("UPDATE activities SET name = ?, relative_effort = COALESCE(?, relative_effort) WHERE id = ?",
                         (act["name"], act["relative_effort"], existing["id"]))
            conn.commit()
            conn.close()
            return False
        if not existing and act.get("date") and act.get("distance_km"):
            garmin_twin = conn.execute(
                "SELECT id FROM activities WHERE garmin_id IS NOT NULL AND strava_id IS NULL "
                "AND date = ? AND ABS(distance_km - ?) < 0.15",
                (act["date"], act["distance_km"]),
            ).fetchone()
            if garmin_twin:
                conn.execute("UPDATE activities SET strava_id = ?, name = ?, relative_effort = COALESCE(?, relative_effort) WHERE id = ?",
                             (act["strava_id"], act["name"], act["relative_effort"], garmin_twin["id"]))
                conn.commit()
                conn.close()
                return False
        if existing:
            conn.execute(
                """UPDATE activities SET name = :name, date = :date,
                       start_time = COALESCE(:start_time, start_time),
                       distance_km = :distance_km, duration_sec = :duration_sec,
                       avg_pace_sec_km = :avg_pace_sec_km, elevation_m = :elevation_m,
                       avg_hr = COALESCE(:avg_hr, avg_hr), max_hr = COALESCE(:max_hr, max_hr),
                       relative_effort = COALESCE(:relative_effort, relative_effort)
                   WHERE strava_id = :strava_id""",
                act,
            )
            conn.commit()
            conn.close()
            return False

    conn.execute(
        """INSERT OR IGNORE INTO activities
           (strava_id, name, date, start_time, distance_km, duration_sec, avg_pace_sec_km, elevation_m, type, source, avg_hr, max_hr, relative_effort)
           VALUES (:strava_id, :name, :date, :start_time, :distance_km, :duration_sec, :avg_pace_sec_km, :elevation_m, :type, :source, :avg_hr, :max_hr, :relative_effort)""",
        act
    )
    conn.commit()
    conn.close()
    return True


def get_activities(limit=50, offset=0, activity_type=None):
    conn = get_db()
    if activity_type:
        rows = conn.execute(
            "SELECT * FROM activities WHERE type = ? ORDER BY date DESC LIMIT ? OFFSET ?",
            (activity_type, limit, offset)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM activities ORDER BY date DESC LIMIT ? OFFSET ?",
            (limit, offset)
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_activity_count(activity_type=None):
    conn = get_db()
    if activity_type:
        row = conn.execute("SELECT COUNT(*) as n FROM activities WHERE type = ?", (activity_type,)).fetchone()
    else:
        row = conn.execute("SELECT COUNT(*) as n FROM activities").fetchone()
    conn.close()
    return row["n"]


def get_recent_runs(days=28):
    """Return Run activities from last N days."""
    conn = get_db()
    rows = conn.execute(
        """SELECT * FROM activities
           WHERE type = 'Run' AND date >= date('now', ?)
           ORDER BY date DESC""",
        (f"-{days} days",)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_weekly_stats(weeks=12):
    """Return per-week total km and run count for last N weeks, always including empty weeks up to today."""
    from datetime import date, timedelta
    conn = get_db()
    rows = conn.execute(
        """SELECT
               strftime('%Y-W%W', date) AS week,
               ROUND(SUM(distance_km), 2) AS total_km,
               COUNT(*) AS run_count
           FROM activities
           WHERE type = 'Run' AND date >= date('now', ?)
           GROUP BY week
           ORDER BY week ASC""",
        (f"-{weeks * 7} days",)
    ).fetchall()
    conn.close()

    actual = {r["week"]: dict(r) for r in rows}
    today = date.today()
    result = []
    for i in range(weeks - 1, -1, -1):
        d = today - timedelta(weeks=i)
        label = d.strftime('%Y-W%W')
        result.append(actual.get(label, {"week": label, "total_km": 0, "run_count": 0}))
    return result


def get_activities_in_range(start_date, end_date):
    """Return all activities between start_date (inclusive) and end_date (exclusive)."""
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM activities WHERE date >= ? AND date < ? ORDER BY date ASC, id ASC",
        (start_date, end_date)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_monthly_stats(months=6):
    """Return per-month total km for the last N months."""
    conn = get_db()
    rows = conn.execute(
        """SELECT
               strftime('%Y-%m', date) AS month,
               ROUND(SUM(distance_km), 2) AS total_km,
               COUNT(*) AS run_count
           FROM activities
           WHERE type = 'Run' AND date >= date('now', ?)
           GROUP BY month
           ORDER BY month ASC""",
        (f"-{months * 30} days",)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_pace_trend(days=60):
    """Return daily average pace for rolling trend."""
    conn = get_db()
    rows = conn.execute(
        """SELECT date, AVG(avg_pace_sec_km) AS avg_pace
           FROM activities
           WHERE type = 'Run' AND avg_pace_sec_km > 0 AND date >= date('now', ?)
           GROUP BY date
           ORDER BY date ASC""",
        (f"-{days} days",)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_personal_records():
    """Return personal bests."""
    conn = get_db()
    pr = {}

    # Fastest pace over runs >= 5km
    row = conn.execute(
        """SELECT name, date, distance_km, avg_pace_sec_km
           FROM activities WHERE type = 'Run' AND distance_km >= 5
           ORDER BY avg_pace_sec_km ASC LIMIT 1"""
    ).fetchone()
    pr["fastest_5k_plus"] = dict(row) if row else None

    # Longest run
    row = conn.execute(
        "SELECT name, date, distance_km FROM activities WHERE type = 'Run' ORDER BY distance_km DESC LIMIT 1"
    ).fetchone()
    pr["longest_run"] = dict(row) if row else None

    # Most elevation
    row = conn.execute(
        "SELECT name, date, elevation_m FROM activities WHERE type = 'Run' ORDER BY elevation_m DESC LIMIT 1"
    ).fetchone()
    pr["most_elevation"] = dict(row) if row else None

    conn.close()
    return pr


def get_5k_times():
    """Return estimated 5K finish times from runs >= 5km, ordered by date."""
    conn = get_db()
    rows = conn.execute(
        """SELECT date, name, distance_km, duration_sec, avg_pace_sec_km,
                  CAST(ROUND(avg_pace_sec_km * 5.0) AS INTEGER) AS time_5k_sec
           FROM activities
           WHERE type = 'Run' AND distance_km >= 5 AND avg_pace_sec_km > 0
           ORDER BY date ASC"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def upsert_garmin_activity(act):
    """Insert or update a Garmin activity. Garmin is the trusted source: if the
    same run already exists (e.g. from Strava) its numbers are replaced with
    Garmin's, keeping the Strava link and name. Returns True if newly inserted."""
    act = {"start_time": None, "avg_hr": None, "max_hr": None, "hr_zone_secs": None, "garmin_load": None, **act}
    garmin_fields = """garmin_id = :garmin_id, date = :date,
                       hr_zone_secs = COALESCE(:hr_zone_secs, hr_zone_secs),
                       garmin_load = COALESCE(:garmin_load, garmin_load),
                       start_time = COALESCE(:start_time, start_time),
                       distance_km = :distance_km, duration_sec = :duration_sec,
                       avg_pace_sec_km = :avg_pace_sec_km, elevation_m = :elevation_m,
                       avg_hr = :avg_hr, max_hr = :max_hr, source = 'garmin'"""
    conn = get_db()
    row = None
    if act.get("garmin_id"):
        row = conn.execute("SELECT id FROM activities WHERE garmin_id = ?", (act["garmin_id"],)).fetchone()
    if not row and act.get("date") and act.get("distance_km"):
        row = conn.execute(
            "SELECT id FROM activities WHERE garmin_id IS NULL AND date = ? AND ABS(distance_km - ?) < 0.15",
            (act["date"], act["distance_km"]),
        ).fetchone()
    if row:
        conn.execute(f"UPDATE activities SET {garmin_fields} WHERE id = :row_id", {**act, "row_id": row["id"]})
        conn.commit()
        conn.close()
        return False
    conn.execute(
        """INSERT OR IGNORE INTO activities
           (garmin_id, name, date, start_time, distance_km, duration_sec, avg_pace_sec_km, elevation_m, type, source, avg_hr, max_hr, hr_zone_secs, garmin_load)
           VALUES (:garmin_id, :name, :date, :start_time, :distance_km, :duration_sec, :avg_pace_sec_km, :elevation_m, :type, :source, :avg_hr, :max_hr, :hr_zone_secs, :garmin_load)""",
        act,
    )
    conn.commit()
    conn.close()
    return True


def upsert_wellness(row):
    """Insert or replace a daily wellness row. Returns True if newly inserted."""
    conn = get_db()
    existing = conn.execute(
        "SELECT id FROM garmin_daily WHERE date = ?", (row["date"],)
    ).fetchone()
    cols = ["date", "steps", "avg_stress", "resting_hr", "sleep_sec",
            "deep_sleep_sec", "rem_sleep_sec", "light_sleep_sec",
            "body_battery_high", "hrv_weekly_avg", "sleep_start", "sleep_end",
            "awake_sleep_sec", "sleep_score", "avg_respiration", "avg_spo2", "avg_sleep_stress",
            "restless_moments", "hrv_last_night"]
    vals = {c: row.get(c) for c in cols}
    if existing:
        sets = ", ".join(f"{c} = :{c}" for c in cols if c != "date")
        conn.execute(f"UPDATE garmin_daily SET {sets} WHERE date = :date", vals)
        conn.commit()
        conn.close()
        return False
    placeholders = ", ".join(f":{c}" for c in cols)
    conn.execute(
        f"INSERT INTO garmin_daily ({', '.join(cols)}) VALUES ({placeholders})", vals
    )
    conn.commit()
    conn.close()
    return True


def get_wellness(days=30):
    conn = get_db()
    rows = conn.execute(
        """SELECT * FROM garmin_daily
           WHERE date >= date('now', ?)
           ORDER BY date ASC""",
        (f"-{days} days",),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_latest_wellness():
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM garmin_daily ORDER BY date DESC LIMIT 1"
    ).fetchone()
    conn.close()
    return dict(row) if row else {}


# ── Events helpers ────────────────────────────────────────────────────────────

def _urgency(event_date_str, priority):
    """Compute urgency score = priority_weight × proximity_weight (0–100)."""
    from datetime import date
    import math
    today = date.today()
    try:
        ev_date = date.fromisoformat(event_date_str)
    except Exception:
        return 0.0
    days_until = (ev_date - today).days
    if days_until <= 0:
        return 0.0
    proximity = 100.0 / (days_until ** 0.4)
    return round(min((priority / 10.0) * proximity, 100.0), 1)


def upsert_event(name, event_date, event_type, priority, notes='', event_id=None):
    """Insert or update a race/fight event. Returns the event id."""
    conn = get_db()
    if event_id:
        conn.execute(
            "UPDATE events SET name=?, event_date=?, event_type=?, priority=?, notes=? WHERE id=?",
            (name, event_date, event_type, int(priority), notes or '', event_id)
        )
        conn.commit()
        conn.close()
        return event_id
    cur = conn.execute(
        "INSERT INTO events (name, event_date, event_type, priority, notes) VALUES (?,?,?,?,?)",
        (name, event_date, event_type, int(priority), notes or '')
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def get_events(include_past=False):
    """Return events with urgency_score attached, ordered by urgency desc."""
    from datetime import date
    conn = get_db()
    if include_past:
        rows = conn.execute("SELECT * FROM events ORDER BY event_date ASC").fetchall()
    else:
        today = date.today().isoformat()
        rows = conn.execute(
            "SELECT * FROM events WHERE event_date >= ? ORDER BY event_date ASC", (today,)
        ).fetchall()
    conn.close()
    result = []
    for r in rows:
        ev = dict(r)
        ev['urgency_score'] = _urgency(ev['event_date'], ev['priority'])
        result.append(ev)
    result.sort(key=lambda e: e['urgency_score'], reverse=True)
    return result


def delete_event(event_id):
    conn = get_db()
    conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
    conn.commit()
    conn.close()


def get_stats_for_period(days=30):
    """Return running stats for the last N days."""
    conn = get_db()
    result = {}

    row = conn.execute(
        "SELECT ROUND(SUM(distance_km),1) as km, COUNT(*) as n FROM activities WHERE type='Run' AND date >= date('now', ?)",
        (f"-{days} days",)
    ).fetchone()
    result["period_km"] = row["km"] or 0
    result["run_count"] = row["n"] or 0
    result["avg_weekly_km"] = round((result["period_km"]) / (days / 7.0), 1) if result["period_km"] else 0

    row = conn.execute(
        "SELECT ROUND(AVG(avg_pace_sec_km),0) as pace FROM activities WHERE type='Run' AND avg_pace_sec_km > 0 AND date >= date('now', ?)",
        (f"-{days} days",)
    ).fetchone()
    result["avg_pace_sec_km"] = int(row["pace"]) if row["pace"] else 0

    row = conn.execute("SELECT ROUND(SUM(distance_km),1) as km FROM activities WHERE type='Run'").fetchone()
    result["total_km"] = row["km"] or 0

    conn.close()
    return result


def get_summary_stats():
    """Stats for the summary cards."""
    conn = get_db()
    result = {}

    row = conn.execute(
        "SELECT ROUND(SUM(distance_km),1) as km FROM activities WHERE type='Run' AND date >= date('now','-7 days')"
    ).fetchone()
    result["week_km"] = row["km"] or 0

    row = conn.execute(
        "SELECT ROUND(SUM(distance_km),1) as km FROM activities WHERE type='Run' AND strftime('%Y-%m',date) = strftime('%Y-%m','now')"
    ).fetchone()
    result["month_km"] = row["km"] or 0

    row = conn.execute(
        "SELECT ROUND(AVG(avg_pace_sec_km),0) as pace FROM activities WHERE type='Run' AND avg_pace_sec_km > 0 AND date >= date('now','-30 days')"
    ).fetchone()
    result["avg_pace_30d"] = int(row["pace"]) if row["pace"] else 0

    row = conn.execute(
        "SELECT COUNT(*) as n FROM activities WHERE type='Run' AND date >= date('now','-30 days')"
    ).fetchone()
    result["runs_30d"] = row["n"]

    row = conn.execute(
        "SELECT ROUND(SUM(distance_km),1) as km FROM activities WHERE type='Run'"
    ).fetchone()
    result["total_km"] = row["km"] or 0

    conn.close()
    return result


# ── Activity ↔ Outlook event links ─────────────────────────────────────────────

def get_activity(activity_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM activities WHERE id = ?", (activity_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_activity(activity_id, fields):
    """Update editable fields of an activity; recomputes pace."""
    allowed = ("name", "date", "start_time", "distance_km", "duration_sec", "elevation_m")
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    act = get_activity(activity_id) or {}
    dist = float(fields.get("distance_km", act.get("distance_km") or 0))
    dur = int(fields.get("duration_sec", act.get("duration_sec") or 0))
    fields["avg_pace_sec_km"] = int(dur / dist) if dist > 0 else 0
    sets = ", ".join(f"{k} = ?" for k in fields)
    conn = get_db()
    conn.execute(f"UPDATE activities SET {sets} WHERE id = ?", (*fields.values(), activity_id))
    conn.commit()
    conn.close()


def get_runs_since(start_date):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM activities WHERE type = 'Run' AND date >= ? ORDER BY date ASC, start_time ASC, id ASC",
        (start_date,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_linked_outlook_event_ids():
    conn = get_db()
    rows = conn.execute(
        "SELECT outlook_event_id FROM activities WHERE outlook_event_id IS NOT NULL"
    ).fetchall()
    conn.close()
    return {r[0] for r in rows}


def set_activity_club_run(activity_id, title):
    """Remember which club run (Outlook title, e.g. "Muay Thai Run 5k") a run was."""
    conn = get_db()
    try:
        conn.execute("UPDATE activities SET club_run = ? WHERE id = ?", (title, activity_id))
        conn.commit()
    except Exception:
        pass
    conn.close()


def link_activity_event(activity_id, event_id, account_id, synced):
    conn = get_db()
    conn.execute(
        "UPDATE activities SET outlook_event_id = ?, outlook_account_id = ?, outlook_synced = ? WHERE id = ?",
        (event_id, account_id, synced, activity_id),
    )
    conn.commit()
    conn.close()


def unlink_activity_event(activity_id):
    link_activity_event(activity_id, None, None, None)


def get_wellness_range(start_date, end_date):
    """Garmin daily wellness rows for dates in [start_date, end_date)."""
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM garmin_daily WHERE date >= ? AND date < ? ORDER BY date ASC",
        (start_date, end_date),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def set_event_goal_time(event_id, goal):
    conn = get_db()
    conn.execute("UPDATE events SET goal_time = ? WHERE id = ?", (goal, event_id))
    conn.commit()
    conn.close()


def set_event_outlook(event_id, outlook_event_id, account_id, source=None):
    conn = get_db()
    if source:
        conn.execute("UPDATE events SET outlook_event_id=?, outlook_account_id=?, source=? WHERE id=?",
                     (outlook_event_id, account_id, source, event_id))
    else:
        conn.execute("UPDATE events SET outlook_event_id=?, outlook_account_id=? WHERE id=?",
                     (outlook_event_id, account_id, event_id))
    conn.commit()
    conn.close()


def get_event(event_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def set_calendar_session_kind(account_id, calendar_id, kind):
    """kind: 'muaythai' | 'kickboxing' | 'gym' | None. Also keeps track_sessions in step."""
    _kind_cache["at"] = 0
    conn = get_db()
    conn.execute(
        "UPDATE outlook_calendar_prefs SET session_kind = ?, track_sessions = ? WHERE account_id = ? AND calendar_id = ?",
        (kind, 1 if kind else 0, account_id, calendar_id),
    )
    conn.commit()
    conn.close()


# ── Session calendar types ──────────────────────────────────────────────────────

SESSION_KINDS = {
    "muaythai":   {"label": "Muay Thai",  "icon": "🥊"},
    "kickboxing": {"label": "Kickboxing", "icon": "🥋"},
    "gym":        {"label": "Gym",        "icon": "🏋️"},
}


def guess_session_kind(calendar_name):
    import re
    n = (calendar_name or "").lower()
    if re.search(r"kick|eukbc|\bkb\b", n):
        return "kickboxing"
    if re.search(r"gym|strength|lift|weights", n):
        return "gym"
    return "muaythai"


_kind_cache = {"at": 0, "map": {}}


def session_kind_map():
    """{calendar_name: kind} for every tracked session calendar (cached ~5 s)."""
    import time
    if time.time() - _kind_cache["at"] < 5:
        return _kind_cache["map"]
    conn = get_db()
    rows = conn.execute(
        "SELECT calendar_name, session_kind FROM outlook_calendar_prefs WHERE track_sessions = 1"
    ).fetchall()
    conn.close()
    m = {r["calendar_name"]: (r["session_kind"] or guess_session_kind(r["calendar_name"])) for r in rows}
    _kind_cache.update(at=time.time(), map=m)
    return m


def session_kind_for(calendar_name):
    """Kind for a calendar: its Settings choice, else Muay Thai if the name says so, else None."""
    import re
    kind = session_kind_map().get(calendar_name)
    if kind:
        return kind
    if re.search(r"muay\s*thai|\beumt\b", calendar_name or "", re.I):
        return "muaythai"
    return None


# ── Injuries ────────────────────────────────────────────────────────────────────

def add_injury(body_part, side, pain, notes="", started=None):
    from datetime import date
    started = started or date.today().isoformat()
    conn = get_db()
    cur = conn.execute("INSERT INTO injuries (body_part, side, started, notes) VALUES (?,?,?,?)",
                       (body_part, side, started, notes))
    iid = cur.lastrowid
    conn.execute("INSERT INTO injury_checks (injury_id, date, pain) VALUES (?,?,?)", (iid, started, int(pain)))
    conn.commit()
    conn.close()
    return iid


def check_injury(injury_id, pain, on_date=None):
    from datetime import date
    d = on_date or date.today().isoformat()
    conn = get_db()
    conn.execute("DELETE FROM injury_checks WHERE injury_id = ? AND date = ?", (injury_id, d))
    conn.execute("INSERT INTO injury_checks (injury_id, date, pain) VALUES (?,?,?)", (injury_id, d, int(pain)))
    conn.commit()
    conn.close()


def resolve_injury(injury_id, on_date=None):
    from datetime import date
    conn = get_db()
    conn.execute("UPDATE injuries SET resolved = ? WHERE id = ?", (on_date or date.today().isoformat(), injury_id))
    conn.commit()
    conn.close()


def delete_injury(injury_id):
    conn = get_db()
    conn.execute("DELETE FROM injury_checks WHERE injury_id = ?", (injury_id,))
    conn.execute("DELETE FROM injuries WHERE id = ?", (injury_id,))
    conn.commit()
    conn.close()


def get_injuries(include_resolved_days=0):
    """Active injuries (plus ones resolved in the last N days) with their check history."""
    from datetime import date, timedelta
    cutoff = (date.today() - timedelta(days=include_resolved_days)).isoformat()
    conn = get_db()
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM injuries WHERE resolved IS NULL OR resolved >= ? ORDER BY started DESC", (cutoff,)).fetchall()]
    for r in rows:
        r["checks"] = [dict(c) for c in conn.execute(
            "SELECT date, pain FROM injury_checks WHERE injury_id = ? ORDER BY date ASC", (r["id"],)).fetchall()]
    conn.close()
    return rows


# ── Weight ──────────────────────────────────────────────────────────────────────

def upsert_weight(d, weight_kg, body_fat=None):
    conn = get_db()
    conn.execute("INSERT INTO weights (date, weight_kg, body_fat) VALUES (?,?,?) "
                 "ON CONFLICT(date) DO UPDATE SET weight_kg=excluded.weight_kg, body_fat=COALESCE(excluded.body_fat, body_fat)",
                 (d, weight_kg, body_fat))
    conn.commit()
    conn.close()


def get_weights(days=120):
    conn = get_db()
    rows = conn.execute("SELECT * FROM weights WHERE date >= date('now', ?) ORDER BY date ASC",
                        (f"-{days} days",)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def set_event_target_weight(event_id, kg, weigh_in=None, weigh_in_time=None):
    """weigh_in: 'day_before' | 'day_of'; weigh_in_time: 'HH:MM' or None."""
    conn = get_db()
    conn.execute("UPDATE events SET target_weight_kg = ?, weigh_in = ?, weigh_in_time = ? WHERE id = ?",
                 (kg, weigh_in, weigh_in_time, event_id))
    conn.commit()
    conn.close()
