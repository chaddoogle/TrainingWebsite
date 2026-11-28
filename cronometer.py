"""
Cronometer: daily food totals (calories, carbs, protein, fat, fibre, sodium, water) into
`nutrition_daily`, read automatically.

Cronometer has no public API, so this logs in like its web app does (the approach of the
open-source gocronometer tool):
  GET  /login/                 → anticsrf token from the form
  POST /login                  → anticsrf, username, password (JSON {error} on failure); cookie `sesnonce`
  POST /cronometer/app         → GWT-RPC `authenticate` → your user id ("OK[<id>,…")
  POST /cronometer/app         → GWT-RPC `generateAuthorizationToken` → a one-off export token
  GET  /export?nonce=…&generate=dailySummary&start=…&end=…   → CSV, one row per day
GWT calls carry a version hash (the "serialization policy" of the `app` service) that changes when
Cronometer updates its web app; it's read from the app's own public script on each login
(`_gwt_ids`), with the last known values as a fallback. If Cronometer changes how login works,
the sync step fails with a clear error and nothing else is affected.

Your login is saved in `user_settings` (like Garmin's), typed in Settings → Cronometer.
Cronometer allows ~10 exports a day for personal use: the quick sync reads the last 3 days at most
every 3 h (`MIN_GAP`), the full sync the last 30.
"""

import csv
import io
import re
import threading
import time
from datetime import date, timedelta

import requests

import database as db

BASE = "https://cronometer.com"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
FALLBACK_PERMUTATION = "D270F54496363A985327B2C5FF0A9D97"
FALLBACK_POLICY = "2927AAB476566147D7065EEF4CDB6691"
SESSION_TTL = 3600
MIN_GAP = 3 * 3600
_s = {"session": None, "at": 0.0, "user": None, "nonce": None, "ids": None}
_lock = threading.Lock()

COLUMNS = {   # nutrition_daily column → CSV header prefix
    "kcal": "Energy (kcal)", "carbs_g": "Carbs (g)", "net_carbs_g": "Net Carbs (g)", "protein_g": "Protein (g)",
    "fat_g": "Fat (g)", "fibre_g": "Fiber (g)", "sodium_mg": "Sodium (mg)", "water_g": "Water (g)",
    "sugars_g": "Sugars (g)", "alcohol_g": "Alcohol (g)",
}


def init_table():
    conn = db.get_db()
    conn.execute(f"""CREATE TABLE IF NOT EXISTS nutrition_daily (
        date TEXT PRIMARY KEY, {', '.join(f'{c} REAL' for c in COLUMNS)}, completed INTEGER DEFAULT 0,
        updated_at TEXT)""")
    conn.commit()
    conn.close()


def is_connected():
    return bool(db.get_setting("cronometer_email") and db.get_setting("cronometer_password"))


def disconnect():
    for k in ("cronometer_email", "cronometer_password", "cronometer_last_sync"):
        db.delete_setting(k)
    _s.update(session=None, at=0.0, user=None, nonce=None)


def _gwt_ids(sess):
    """(permutation, policy hash of the `app` service) from Cronometer's current web app."""
    if _s["ids"] and time.time() - _s["ids"][2] < 6 * 3600:
        return _s["ids"][:2]
    perm, policy = FALLBACK_PERMUTATION, FALLBACK_POLICY
    try:
        js = sess.get(f"{BASE}/cronometer/cronometer.nocache.js", timeout=20).text
        perms = re.findall(r"'([0-9A-F]{32})'", js)
        if perms:
            perm = perms[0]
            app_js = sess.get(f"{BASE}/cronometer/{perm}.cache.js", timeout=30).text
            m = re.search(r"'app','([0-9A-F]{32})'", app_js)
            if m:
                policy = m.group(1)
    except requests.RequestException as e:
        print(f"[cronometer] web app version: {e}")
    _s["ids"] = (perm, policy, time.time())
    return perm, policy


def _gwt(sess, body):
    perm, _ = _gwt_ids(sess)
    r = sess.post(f"{BASE}/cronometer/app", data=body.encode(), timeout=20, headers={
        "content-type": "text/x-gwt-rpc; charset=UTF-8", "x-gwt-module-base": f"{BASE}/cronometer/",
        "x-gwt-permutation": perm})
    if r.status_code != 200 or not r.text.startswith("//OK"):
        raise RuntimeError("Cronometer changed its web app (the login step it uses failed) — "
                           f"HTTP {r.status_code}: {r.text[:80]}")
    return r.text


def _login(email, password):
    sess = requests.Session()
    sess.headers.update(UA)
    page = sess.get(f"{BASE}/login/", timeout=20)
    m = re.search(r'name="anticsrf"[^>]*value="([^"]+)"', page.text) or re.search(r'value="([^"]+)"[^>]*name="anticsrf"', page.text)
    if not m:
        raise RuntimeError("Cronometer's login page changed (no anticsrf token)")
    r = sess.post(f"{BASE}/login", data={"anticsrf": m.group(1), "username": email, "password": password},
                  headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=20)
    try:
        j = r.json()
    except ValueError:
        raise RuntimeError(f"Cronometer login failed (HTTP {r.status_code}) — it may want a captcha or 2FA; "
                           "log in once on cronometer.com, then try again")
    if j.get("error"):
        raise RuntimeError(f"Cronometer login: {j['error']}")
    nonce = sess.cookies.get("sesnonce")
    _, policy = _gwt_ids(sess)
    auth = _gwt(sess, f"7|0|5|{BASE}/cronometer/|{policy}|com.cronometer.shared.rpc.CronometerService|authenticate|"
                      "java.lang.Integer/3438268394|1|2|3|4|1|5|5|-300|")
    um = re.search(r"OK\[(\d+),", auth)
    if not um:
        raise RuntimeError("Cronometer login: no user id in its reply")
    return sess, um.group(1), sess.cookies.get("sesnonce") or nonce


def _session():
    email, password = db.get_setting("cronometer_email"), db.get_setting("cronometer_password")
    if not email or not password:
        raise RuntimeError("Cronometer isn't connected")
    with _lock:
        if _s["session"] and time.time() - _s["at"] < SESSION_TTL:
            return _s["session"], _s["user"], _s["nonce"]
        sess, user, nonce = _login(email, password)
        _s.update(session=sess, at=time.time(), user=user, nonce=nonce)
        return sess, user, nonce


def save_credentials(email, password):
    """Test the login, then keep it."""
    _s.update(session=None, at=0.0)
    _login(email, password)
    db.set_setting("cronometer_email", email)
    db.set_setting("cronometer_password", password)


def export(kind, start, end):
    """CSV text of one Cronometer export (dailySummary / servings / exercises / biometrics)."""
    sess, user, nonce = _session()
    _, policy = _gwt_ids(sess)
    tok = _gwt(sess, f"7|0|8|{BASE}/cronometer/|{policy}|com.cronometer.shared.rpc.CronometerService|"
                     "generateAuthorizationToken|java.lang.String/2004016611|I|com.cronometer.shared.user.AuthScope/2065601159|"
                     f"{nonce}|1|2|3|4|4|5|6|6|7|8|{user}|3600|7|2|")
    m = re.search(r'"([^"]+)"', tok)
    if not m:
        raise RuntimeError("Cronometer didn't give an export token")
    r = sess.get(f"{BASE}/export", params={"nonce": m.group(1), "generate": kind, "start": str(start), "end": str(end)},
                 headers={"sec-fetch-dest": "document", "sec-fetch-mode": "navigate", "sec-fetch-site": "same-origin"},
                 timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Cronometer export failed (HTTP {r.status_code})")
    return r.text


def _num(v):
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def parse_daily(text):
    rows = []
    for row in csv.DictReader(io.StringIO(text)):
        d = (row.get("Date") or "")[:10]
        if not re.match(r"\d{4}-\d{2}-\d{2}$", d):
            continue
        out = {"date": d}
        for col, head in COLUMNS.items():
            key = next((k for k in row if k and k.startswith(head)), None)
            out[col] = _num(row.get(key)) if key else None
        out["completed"] = 1 if str(row.get("Completed", "")).lower() in ("true", "1", "yes") else 0
        if out["kcal"]:
            rows.append(out)
    return rows


def sync(days=3, force=False):
    """Read the last `days` days of daily totals into nutrition_daily. Returns {days, skipped}."""
    if not is_connected():
        return {"days": 0}
    last = float(db.get_setting("cronometer_last_sync", "0") or 0)
    if not force and days <= 3 and time.time() - last < MIN_GAP:
        return {"days": 0, "skipped": "read under 3 h ago"}
    end = date.today()
    rows = parse_daily(export("dailySummary", end - timedelta(days=days - 1), end))
    conn = db.get_db()
    cols = list(COLUMNS) + ["completed"]
    for r in rows:
        conn.execute(f"INSERT OR REPLACE INTO nutrition_daily (date, {', '.join(cols)}, updated_at) "
                     f"VALUES (?, {', '.join('?' for _ in cols)}, datetime('now'))", [r["date"]] + [r[c] for c in cols])
    conn.commit()
    conn.close()
    db.set_setting("cronometer_last_sync", str(time.time()))
    return {"days": len(rows)}


def daily(start, end):
    """{date: row} of nutrition_daily between start and end (ISO, inclusive)."""
    conn = db.get_db()
    cur = conn.execute("SELECT * FROM nutrition_daily WHERE date BETWEEN ? AND ? ORDER BY date", (start, end))
    names = [c[0] for c in cur.description]
    out = {r[0]: dict(zip(names, r)) for r in cur.fetchall()}
    conn.close()
    return out
