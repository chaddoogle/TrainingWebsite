import re
import copy
import time
import threading
import requests
from concurrent.futures import ThreadPoolExecutor
import config
import compute_lock
import database as db
from urllib.parse import urlencode
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from flask import has_request_context, request

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
AUTH_BASE = "https://login.microsoftonline.com/common/oauth2/v2.0"
SCOPES = "Calendars.ReadWrite offline_access User.Read"


def _scopes():
    """SCOPES, plus Mail.Read when "Read my Trainline emails" is on (Settings → Away & trains)
    and any the sport plugin needs."""
    import sports
    return (SCOPES + (" Mail.Read" if db.get_setting("outlook_mail", "0") == "1" else "")
            + sports.hook("outlook_scopes", default=""))
# Times are read and written in local UK time so the calendar matches Outlook
# (previously UTC, which put events an hour out during British Summer Time).
LOCAL_TZ = "GMT Standard Time"  # Windows name for UK time (handles GMT/BST)


# ── OAuth ──────────────────────────────────────────────────────────────────────

def get_auth_url():
    params = urlencode({
        "client_id": config.OUTLOOK_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": config.OUTLOOK_REDIRECT_URI,
        "scope": _scopes(),
        "response_mode": "query",
    })
    return f"{AUTH_BASE}/authorize?{params}"


def exchange_code(code):
    """Exchange OAuth code for tokens, upsert account, sync calendar list. Returns account dict."""
    resp = requests.post(f"{AUTH_BASE}/token", data={
        "client_id": config.OUTLOOK_CLIENT_ID,
        "client_secret": config.OUTLOOK_CLIENT_SECRET,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": config.OUTLOOK_REDIRECT_URI,
        "scope": _scopes(),
    }, timeout=10)
    resp.raise_for_status()
    tokens = resp.json()

    access_token = tokens["access_token"]
    refresh_token = tokens.get("refresh_token", "")
    expires_at = int(time.time()) + int(tokens.get("expires_in", 3600))

    user = requests.get(
        f"{GRAPH_BASE}/me",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=10,
    ).json()

    microsoft_id = user.get("id", "")
    email = user.get("mail") or user.get("userPrincipalName", "")
    display_name = user.get("displayName", "")

    account_id = db.upsert_outlook_account(
        microsoft_id, email, display_name, access_token, refresh_token, expires_at
    )

    # Fetch and save calendar list immediately
    try:
        sync_calendar_list(account_id)
    except Exception:
        pass

    return db.get_outlook_account(account_id)


# ── Token management ───────────────────────────────────────────────────────────

def _get_token(account_id):
    """Return a valid access token for the given account, refreshing if needed."""
    acc = db.get_outlook_account(account_id)
    if not acc:
        return None

    if acc["expires_at"] and int(acc["expires_at"]) > time.time() + 60:
        return acc["access_token"]

    # Refresh
    if not acc.get("refresh_token"):
        return None

    resp = requests.post(f"{AUTH_BASE}/token", data={
        "client_id": config.OUTLOOK_CLIENT_ID,
        "client_secret": config.OUTLOOK_CLIENT_SECRET,
        "refresh_token": acc["refresh_token"],
        "grant_type": "refresh_token",
        "scope": _scopes(),
    }, timeout=10)
    resp.raise_for_status()
    tokens = resp.json()

    new_expires = int(time.time()) + int(tokens.get("expires_in", 3600))
    db.update_outlook_tokens(
        account_id,
        tokens["access_token"],
        tokens.get("refresh_token", acc["refresh_token"]),
        new_expires,
    )
    return tokens["access_token"]


def _primary_account():
    accounts = db.get_outlook_accounts()
    for acc in accounts:
        if acc["is_primary"]:
            return acc
    return accounts[0] if accounts else None


# ── State ──────────────────────────────────────────────────────────────────────

def is_connected():
    return len(db.get_outlook_accounts()) > 0


def disconnect(account_id):
    db.delete_outlook_account(account_id)


# ── Calendar list ──────────────────────────────────────────────────────────────

def sync_calendar_list(account_id):
    """Fetch all calendars from Graph API and save to DB. New calendars default enabled."""
    token = _get_token(account_id)
    if not token:
        raise RuntimeError("Not connected")

    resp = requests.get(
        f"{GRAPH_BASE}/me/calendars",
        headers={"Authorization": f"Bearer {token}"},
        params={"$select": "id,name,isDefaultCalendar", "$top": 50},
        timeout=10,
    )
    resp.raise_for_status()

    for cal in resp.json().get("value", []):
        db.upsert_outlook_calendar(account_id, cal["id"], cal["name"], enabled=1)

    return resp.json().get("value", [])


# ── Read events ────────────────────────────────────────────────────────────────

def get_events(days_ahead=14):
    """Return upcoming calendar events for the next N days."""
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    end = now + timedelta(days=days_ahead)
    return get_events_in_range(
        now.strftime("%Y-%m-%d"),
        end.strftime("%Y-%m-%d"),
    )


# ── Event cache ───────────────────────────────────────────────────────────────
# One page asks for dozens of overlapping ranges (weeks, single days…) and Graph takes
# ~0.4 s for each, so any range inside WINDOW is cut from one fetch of the whole window.
# Results are kept per range and set of enabled calendars; concurrent requests for a
# range share one fetch. Good for EVENTS_TTL seconds; a page being opened also takes one
# up to PAGE_TTL old and has it fetched again behind it, so pages don't wait for Outlook.
# Any write to Graph from this app, and the start of each sync step, clears it.

EVENTS_TTL = 60
PAGE_TTL = 300
WINDOW = (-21, 49)          # days from today
_events_cache = {}          # key -> (stored_at, events)
_events_locks = {}          # key -> Lock, so one thread fetches while others wait
_refreshing = set()         # keys being fetched again behind a page
_UK = ZoneInfo("Europe/London")
_cache_lock = threading.Lock()
# Graph allows ~4 concurrent requests per mailbox and answers 429 past that; the
# calendars are read in parallel and several pages load at once, so cap reads here.
_graph_reads = threading.BoundedSemaphore(3)
_cache_gen = 0              # bumped on clear, so a fetch begun before a write isn't stored
_tls = threading.local()


def _http():
    """A per-thread requests.Session, so Graph calls reuse their HTTPS connection."""
    sess = getattr(_tls, "session", None)
    if sess is None:
        sess = _tls.session = requests.Session()
    return sess


def clear_events_cache():
    global _cache_gen
    with _cache_lock:
        _cache_gen += 1
        _events_cache.clear()


def _write(fn, *args, **kwargs):
    """Run a Graph write (POST/PATCH/DELETE), then drop cached event lists."""
    try:
        return fn(*args, **kwargs)
    finally:
        clear_events_cache()


def get_events_in_range(start_date_str, end_date_str):
    """Return events between two YYYY-MM-DD dates across all enabled accounts/calendars."""
    today = date.today()
    first, last = ((today + timedelta(days=n)).isoformat() for n in WINDOW)
    inside = first <= start_date_str and end_date_str <= last
    max_age = PAGE_TTL if has_request_context() and request.method == "GET" else EVENTS_TTL
    # Mostly network and lock waits: let other API requests compute meanwhile.
    with compute_lock.released():
        if inside:
            return _cut(_events_in_range(first, last, max_age), start_date_str, end_date_str)
        return _events_in_range(start_date_str, end_date_str, max_age)


def _cut(events, start_date_str, end_date_str):
    """The events Graph's calendarView would give for this range: the ones that overlap it.
    Graph takes the range as UTC midnights; event times are UK time."""
    a, b = (datetime.fromisoformat(d).replace(tzinfo=timezone.utc).astimezone(_UK).strftime("%Y-%m-%dT%H:%M:%S")
            for d in (start_date_str, end_date_str))
    out = []
    for ev in events:
        s, e = ev["start"]["dateTime"][:19], ev["end"]["dateTime"][:19]
        if s < b and (e > a or s >= a):
            out.append(ev)
    return out


def _refresh(key, sources, start_date_str, end_date_str):
    """Fetch a range again behind a page that was given the old one."""
    try:
        _load(key, sources, start_date_str, end_date_str)
    except Exception as e:
        print(f"Outlook: refresh failed: {e}", flush=True)
    finally:
        with _cache_lock:
            _refreshing.discard(key)


def _load(key, sources, start_date_str, end_date_str):
    with _cache_lock:
        gen = _cache_gen
    events, complete = _fetch_sources(sources, start_date_str, end_date_str)
    with _cache_lock:
        if gen == _cache_gen and complete:   # a calendar failed: try again next time
            _events_cache[key] = (time.time(), events)
    return events


def _events_in_range(start_date_str, end_date_str, max_age):
    accounts = db.get_outlook_accounts()
    if not accounts:
        return []
    sources = []   # (account, calendar or None)
    for acc in accounts:
        if not acc["enabled"]:
            continue
        calendars = db.get_outlook_calendars(acc["id"], enabled_only=True)
        sources.extend([(acc, cal) for cal in calendars] if calendars else [(acc, None)])
    key = (start_date_str, end_date_str,
           tuple((acc["id"], cal["calendar_id"] if cal else None) for acc, cal in sources))

    with _cache_lock:
        lock = _events_locks.setdefault(key, threading.Lock())
    with lock:
        with _cache_lock:
            hit = _events_cache.get(key)
            age = time.time() - hit[0] if hit else None
            behind = hit and EVENTS_TTL <= age < max_age and key not in _refreshing
            if behind:
                _refreshing.add(key)
        if behind:
            threading.Thread(target=_refresh, args=(key, sources, start_date_str, end_date_str), daemon=True).start()
        return copy.deepcopy(hit[1] if hit and age < max_age else _load(key, sources, start_date_str, end_date_str))


def _is_title_session(ev):
    """Training outside the class calendars that the sport plugin knows by its title ("Muay Thai with Nim").
    Never a run, an all-day event or one of the app's own events (e.g. "Eat now" reminders)."""
    import sports
    return (not ev.get("isAllDay") and not is_locked_calendar(ev["_calendar"]) and not is_run_event(ev)
            and not (ev.get("subject") or "").startswith("✅") and not NOT_RUN_CATEGORIES & set(ev.get("categories") or [])
            and sports.hook("is_title_session", ev.get("subject"), default=False))


def _fetch_sources(sources, start_date_str, end_date_str):
    import sports
    tokens = {}
    for acc, _ in sources:
        if acc["id"] not in tokens:
            tokens[acc["id"]] = _get_token(acc["id"])
    start, end = start_date_str + "T00:00:00Z", end_date_str + "T00:00:00Z"

    failed = []

    def one(src):
        acc, cal = src
        token = tokens.get(acc["id"])
        if not token:
            failed.append(acc["id"])
            return []
        if cal is None:   # account with no calendar list: errors propagate, as before
            events = _fetch_events(token, None, start, end)
        else:
            try:
                events = _fetch_events(token, cal["calendar_id"], start, end)
            except Exception as e:
                print(f"Outlook: couldn't read calendar {cal['calendar_name']!r}: {e}", flush=True)
                failed.append(cal["calendar_id"])
                return []
        for ev in events:
            ev["_account"] = acc["display_name"] or acc["email"]
            ev["_account_id"] = acc["id"]
            ev["_calendar"] = cal["calendar_name"] if cal else ""
            if _is_title_session(ev):
                ev["_calendar"] = sports.get("TITLE_SESSIONS")
        return events

    all_events = []
    if len(sources) == 1:
        all_events = one(sources[0])
    elif sources:
        with ThreadPoolExecutor(max_workers=min(8, len(sources))) as pool:
            for events in pool.map(one, sources):
                all_events.extend(events)
    all_events.sort(key=lambda e: (
        e.get("start", {}).get("dateTime") or e.get("start", {}).get("date") or ""
    ))
    return all_events, not failed


def get_past_events(calendar_id, account_id, days_back=90):
    """Fetch events from the past N days for a specific calendar."""
    token = _get_token(account_id)
    if not token:
        raise RuntimeError("Not connected")

    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days_back)

    return _fetch_events(
        token, calendar_id,
        start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        end.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


def _fetch_events(token, calendar_id, start_str, end_str):
    if calendar_id:
        url = f"{GRAPH_BASE}/me/calendars/{calendar_id}/calendarView"
    else:
        url = f"{GRAPH_BASE}/me/calendarView"

    headers = {
        "Authorization": f"Bearer {token}",
        "Prefer": f'outlook.timezone="{LOCAL_TZ}"',
    }
    params = {
        "startDateTime": start_str,
        "endDateTime": end_str,
        "$select": "id,subject,start,end,bodyPreview,categories,isAllDay,location",
        "$orderby": "start/dateTime",
        "$top": 100,
    }
    events = []
    for _ in range(20):   # follow paging, up to 2,000 events
        resp = _graph_get(url, headers, params)
        resp.raise_for_status()
        data = resp.json()
        events.extend(data.get("value", []))
        url, params = data.get("@odata.nextLink"), None
        if not url:
            break
    return events


def _graph_get(url, headers, params):
    """GET with at most 3 in flight, retrying when Graph throttles (429) or is busy (503/504)."""
    for attempt in range(4):
        with _graph_reads:
            resp = _http().get(url, headers=headers, params=params, timeout=15)
        if resp.status_code not in (429, 503, 504) or attempt == 3:
            return resp
        try:
            wait = float(resp.headers.get("Retry-After") or 0)
        except ValueError:
            wait = 0
        time.sleep(min(max(wait, 0.5 * 2 ** attempt), 5))
    return resp


def search_messages(query, select="subject,body,from,receivedDateTime", top=50):
    """Mail matching a Graph $search (needs Mail.Read: setting `outlook_mail`), bodies as plain text.
    Primary account only. Returns [] when not allowed."""
    acc = _primary_account()
    token = acc and _get_token(acc["id"])
    if not token:
        return []
    headers = {"Authorization": f"Bearer {token}", "Prefer": 'outlook.body-content-type="text"'}
    resp = _graph_get(f"{GRAPH_BASE}/me/messages", headers, {"$search": f'"{query}"', "$top": top, "$select": select})
    if resp.status_code in (401, 403):
        raise RuntimeError("Outlook hasn't allowed reading mail yet: reconnect Outlook in Settings")
    resp.raise_for_status()
    return resp.json().get("value") or []


# ── Write events ───────────────────────────────────────────────────────────────

def create_event(title, date_str, time_str, duration_min, description="", category="George Runs"):
    """Create an event on the primary account's default calendar."""
    primary = _primary_account()
    if not primary:
        raise RuntimeError("No Outlook accounts connected")

    token = _get_token(primary["id"])
    if not token:
        raise RuntimeError("Could not get token for primary account")

    start_dt = datetime.strptime(f"{date_str}T{time_str}", "%Y-%m-%dT%H:%M")
    end_dt = start_dt + timedelta(minutes=max(duration_min, 1))

    body = {
        "subject": title,
        "body": {"contentType": "text", "content": description},
        "start": {"dateTime": start_dt.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": LOCAL_TZ},
        "end": {"dateTime": end_dt.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": LOCAL_TZ},
        "categories": [category],
    }

    resp = _write(requests.post,
        f"{GRAPH_BASE}/me/events",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json=body,
        timeout=10,
    )
    resp.raise_for_status()
    event = resp.json()
    event["_account_id"] = primary["id"]
    return event


def create_all_day_event(title, date_str, description="", category="George Runs Event"):
    """All-day event on the primary account's default calendar (shown as free)."""
    primary = _primary_account()
    if not primary:
        raise RuntimeError("No Outlook accounts connected")
    token = _get_token(primary["id"])
    d = datetime.strptime(date_str, "%Y-%m-%d")
    resp = _write(requests.post,
        f"{GRAPH_BASE}/me/events",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={
            "subject": title,
            "body": {"contentType": "text", "content": description},
            "isAllDay": True,
            "showAs": "free",
            "start": {"dateTime": d.strftime("%Y-%m-%dT00:00:00"), "timeZone": LOCAL_TZ},
            "end": {"dateTime": (d + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00"), "timeZone": LOCAL_TZ},
            "categories": [category],
        },
        timeout=10,
    )
    resp.raise_for_status()
    event = resp.json()
    event["_account_id"] = primary["id"]
    return event


def update_all_day_event(event_id, account_id, title, date_str):
    token = _get_token(account_id)
    d = datetime.strptime(date_str, "%Y-%m-%d")
    resp = _write(requests.patch,
        f"{GRAPH_BASE}/me/events/{event_id}",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"subject": title,
              "start": {"dateTime": d.strftime("%Y-%m-%dT00:00:00"), "timeZone": LOCAL_TZ},
              "end": {"dateTime": (d + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00"), "timeZone": LOCAL_TZ}},
        timeout=10,
    )
    resp.raise_for_status()


LOCKED_CALENDAR_PATTERN = re.compile(r"muay\s*thai|\beumt\b", re.IGNORECASE)


def is_locked_calendar(calendar_name):
    """Events in session calendars (Muay Thai, kickboxing, gym) are never changed
    by the app — you log attendance / ratings instead."""
    return bool(LOCKED_CALENDAR_PATTERN.search(calendar_name or "")) or bool(db.session_kind_for(calendar_name))


def get_event_calendar_name(event_id, account_id):
    token = _get_token(account_id)
    if not token:
        raise RuntimeError("Could not get token for account")
    resp = requests.get(
        f"{GRAPH_BASE}/me/events/{event_id}/calendar",
        headers={"Authorization": f"Bearer {token}"},
        params={"$select": "name"},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json().get("name", "")


def update_event(event_id, account_id, title, description="", start_str=None, duration_min=None, category="George Runs"):
    """Replace an event's title and description. With start_str (local
    'YYYY-MM-DDTHH:MM') and duration_min, the slot is resized to fit the run."""
    token = _get_token(account_id)
    if not token:
        raise RuntimeError("Could not get token for account")
    body = {
        "subject": title,
        "body": {"contentType": "text", "content": description},
        "categories": [category],
    }
    if start_str and duration_min:
        start_dt = datetime.strptime(start_str[:16], "%Y-%m-%dT%H:%M")
        end_dt = start_dt + timedelta(minutes=max(int(duration_min), 5))
        body["start"] = {"dateTime": start_dt.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": LOCAL_TZ}
        body["end"] = {"dateTime": end_dt.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": LOCAL_TZ}
    resp = _write(requests.patch,
        f"{GRAPH_BASE}/me/events/{event_id}",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json=body,
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def delete_event(event_id, account_id=None):
    """Delete an event. Uses primary account if account_id not given."""
    if account_id is None:
        primary = _primary_account()
        if not primary:
            raise RuntimeError("No Outlook accounts connected")
        account_id = primary["id"]

    token = _get_token(account_id)
    if not token:
        raise RuntimeError("Could not get token for account")

    resp = _write(requests.delete,
        f"{GRAPH_BASE}/me/events/{event_id}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    resp.raise_for_status()



def decline_event(event_id, account_id=None):
    """Decline an event without sending a reply (e.g. a class while you're away)."""
    account_id = account_id or (_primary_account() or {}).get("id")
    token = _get_token(account_id)
    if not token:
        raise RuntimeError("Could not get token for account")
    resp = _write(requests.post, f"{GRAPH_BASE}/me/events/{event_id}/decline",
                  headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                  json={"sendResponse": False}, timeout=10)
    resp.raise_for_status()


# ── Completed runs ↔ calendar ─────────────────────────────────────────────────
# When a run is done, the planned run event that day is replaced with the actual
# run. Linked events are kept up to date when the run is edited.

RUN_PATTERN = re.compile(
    r"\b(run|runs|running|jog|jogging|parkrun|tempo|intervals?|fartlek|strides|"
    r"hill repeats?|long run|easy run|recovery run|sprints?|sprinting)\b",
    re.IGNORECASE,
)


NOT_RUN_CATEGORIES = {"George Runs Gym", "George Runs Fuel", "George Runs Travel", "George Runs Event", "George Runs Study"}   # the app's other events


def is_run_event(ev):
    if NOT_RUN_CATEGORIES & set(ev.get("categories") or []):
        return False         # e.g. "🍝 Eat now — Long Run at 9:00" is a meal reminder, not a run
    return bool(RUN_PATTERN.search(ev.get("subject") or "")) or "George Runs" in (ev.get("categories") or [])


def is_run_title(subject):
    # "✅ …" events are completed runs the app wrote (e.g. "✅ 5k with Muay Thai – 5.1 km")
    return (subject or "").startswith("✅") or bool(RUN_PATTERN.search(subject or ""))


def is_club_run(ev):
    """A run in a session calendar (e.g. "Muay Thai Run 5k"): counts as a run. When you
    do it, the event is replaced with the actual run like any planned run (if that
    calendar is read-only, the run is added to your main calendar instead)."""
    return is_locked_calendar(ev.get("_calendar")) and is_run_title(ev.get("subject"))


def _fmt_duration(sec):
    sec = int(sec or 0)
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _sync_key(act):
    return "|".join(str(act.get(k) or "") for k in
                    ("name", "date", "start_time", "distance_km", "duration_sec", "elevation_m"))


def activity_event_content(act):
    dist = act.get("distance_km") or 0
    title = f"✅ {act.get('name') or 'Run'} – {dist} km · {_fmt_duration(act.get('duration_sec'))}"
    lines = [
        f"Distance: {dist} km",
        f"Time: {_fmt_duration(act.get('duration_sec'))}",
    ]
    if act.get("avg_pace_sec_km"):
        p = int(act["avg_pace_sec_km"])
        lines.append(f"Pace: {p // 60}:{p % 60:02d}/km")
    if act.get("elevation_m"):
        lines.append(f"Elevation: {act['elevation_m']} m")
    if act.get("source"):
        lines.append(f"Source: {act['source'].title()}")
    return title, "\n".join(lines)


def write_actual_run(act, event_id, account_id, fallback_start=None):
    """Overwrite an Outlook event with a completed run's details and time."""
    token = _get_token(account_id)
    if not token:
        raise RuntimeError("Could not get token for account")
    if act.get("start_time"):
        start_dt = datetime.strptime(f"{act['date']}T{act['start_time'][:5]}", "%Y-%m-%dT%H:%M")
    elif fallback_start:
        start_dt = datetime.strptime(fallback_start[:19], "%Y-%m-%dT%H:%M:%S")
    else:
        start_dt = None
    title, body = activity_event_content(act)
    payload = {
        "subject": title,
        "body": {"contentType": "text", "content": body},
        "categories": ["George Runs"],
    }
    if start_dt:
        end_dt = start_dt + timedelta(seconds=max(int(act.get("duration_sec") or 0), 60))
        payload["start"] = {"dateTime": start_dt.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": LOCAL_TZ}
        payload["end"] = {"dateTime": end_dt.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": LOCAL_TZ}
    resp = _write(requests.patch,
        f"{GRAPH_BASE}/me/events/{event_id}",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json=payload,
        timeout=10,
    )
    resp.raise_for_status()


def sync_activity_to_event(act):
    """Push an edited run to its linked Outlook event. Returns True if updated.
    If the event was deleted in Outlook, the link is dropped."""
    if not act.get("outlook_event_id"):
        return False
    if act.get("outlook_synced") == "locked":     # old-style club-run link: reconcile_activity upgrades it
        return False
    try:
        write_actual_run(act, act["outlook_event_id"], act["outlook_account_id"])
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            db.unlink_activity_event(act["id"])
            return False
        raise
    db.link_activity_event(act["id"], act["outlook_event_id"], act["outlook_account_id"], _sync_key(act))
    return True


def _events_on(date_str):
    """Timed events starting on a given day, across enabled calendars."""
    d = datetime.strptime(date_str, "%Y-%m-%d")
    events = get_events_in_range((d - timedelta(days=1)).strftime("%Y-%m-%d"),
                                 (d + timedelta(days=2)).strftime("%Y-%m-%d"))
    return [ev for ev in events
            if not ev.get("isAllDay") and ((ev.get("start") or {}).get("dateTime") or "")[:10] == date_str]


def _minutes(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def _planned_runs_on(date_str, exclude_ids):
    """Planned runs that day: your own run events, plus club runs in session calendars."""
    return [ev for ev in _events_on(date_str)
            if ev["id"] not in exclude_ids and not (ev.get("subject") or "").startswith("✅")
            and (is_club_run(ev) or (not is_locked_calendar(ev.get("_calendar")) and is_run_event(ev)))]


def _completed_event_near(act, exclude_ids):
    """An unlinked ✅ run event within 15 min of the run's start (e.g. after a
    database reset) — reused instead of creating a duplicate."""
    for ev in _events_on(act["date"]):
        if ev["id"] in exclude_ids or not (ev.get("subject") or "").startswith("✅"):
            continue
        if abs(_minutes(ev["start"]["dateTime"][11:16]) - _minutes(act["start_time"])) <= 15:
            return ev
    return None


MATCH_WINDOW_MIN = 120


def _replace_club_run(act, event_id, account_id, fallback_start, linked):
    """Write the actual run into a club-run event. If that calendar is read-only
    (e.g. a subscribed club calendar), add the run to your main calendar instead."""
    try:
        write_actual_run(act, event_id, account_id, fallback_start=fallback_start)
        db.link_activity_event(act["id"], event_id, account_id, _sync_key(act))
        linked.add(event_id)
        return
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else None
        # 4xx = Outlook won't let you change it (read-only / shared calendar, or a club invite
        # you're not the organiser of): fall back to adding the run to your own calendar
        if code is None or not 400 <= code < 500 or code == 429:
            raise
        print(f"[outlook] club run event can't be edited ({code}); adding the run to your main calendar")
    title, body = activity_event_content(act)
    created = create_event(title, act["date"], (act.get("start_time") or "07:00")[:5],
                           max(1, round((act.get("duration_sec") or 60) / 60)), body)
    db.link_activity_event(act["id"], created["id"], created["_account_id"], None)
    linked.add(created["id"])
    sync_activity_to_event(db.get_activity(act["id"]))


def reconcile_activity(act, linked=None, create_missing=True):
    """Bring one run's calendar event up to date. Returns "updated", "replaced",
    "added" or None.
      - linked run changed      → event updated
      - planned run that day    → planned event replaced with the actual run
      - no planned run          → new event at the exact time Garmin/Strava recorded"""
    if linked is None:
        linked = db.get_linked_outlook_event_ids()
    if act.get("outlook_event_id") and act.get("outlook_synced") == "locked" and act.get("start_time"):
        # Undo old links to a club run at a different time of day (e.g. an evening run
        # linked to the 07:30 Muay Thai run before the 2-hour rule existed)
        ev = next((e for e in _events_on(act["date"]) if e["id"] == act["outlook_event_id"]), None)
        if ev and abs(_minutes(ev["start"]["dateTime"][11:16]) - _minutes(act["start_time"])) > MATCH_WINDOW_MIN:
            db.unlink_activity_event(act["id"])
            linked.discard(act["outlook_event_id"])
            act = {**act, "outlook_event_id": None, "outlook_synced": None}
    if act.get("outlook_event_id") and act.get("outlook_synced") == "locked" and create_missing:
        # Club run linked the old way (event left untouched): note which club run it was, then replace it
        if not act.get("club_run"):
            ev = next((e for e in _events_on(act["date"]) if e["id"] == act["outlook_event_id"]), None)
            if ev:
                db.set_activity_club_run(act["id"], ev.get("subject") or "")
        _replace_club_run(act, act["outlook_event_id"], act["outlook_account_id"], None, linked)
        return "replaced"
    if act.get("outlook_event_id"):
        if act.get("outlook_synced") != _sync_key(act) and sync_activity_to_event(act):
            return "updated"
        return None

    planned = _planned_runs_on(act["date"], linked)
    if act.get("start_time"):
        # Club runs (fixed time, e.g. "Muay Thai Run 5k") only count if you ran within 2 hours
        # of them; your own planned runs match a run at any time that day (closest first)
        target = _minutes(act["start_time"])
        planned = [ev for ev in planned
                   if not is_club_run(ev) or abs(_minutes(ev["start"]["dateTime"][11:16]) - target) <= MATCH_WINDOW_MIN]
        planned.sort(key=lambda ev: abs(_minutes(ev["start"]["dateTime"][11:16]) - target))
    if planned:
        ev = planned[0]
        if is_club_run(ev):
            # Club run (e.g. "Muay Thai Run 5k"): remember which, then replace it like any planned run
            db.set_activity_club_run(act["id"], ev.get("subject") or "")
            _replace_club_run(act, ev["id"], ev["_account_id"], ev["start"]["dateTime"], linked)
            return "replaced"
        write_actual_run(act, ev["id"], ev["_account_id"], fallback_start=ev["start"]["dateTime"])
        db.link_activity_event(act["id"], ev["id"], ev["_account_id"], _sync_key(act))
        linked.add(ev["id"])
        return "replaced"

    if not create_missing or not act.get("start_time"):
        return None
    existing = _completed_event_near(act, linked)
    if existing:
        event_id, account_id = existing["id"], existing["_account_id"]
    else:
        title, body = activity_event_content(act)
        created = create_event(title, act["date"], act["start_time"][:5],
                               max(1, round((act.get("duration_sec") or 60) / 60)), body)
        event_id, account_id = created["id"], created["_account_id"]
    db.link_activity_event(act["id"], event_id, account_id, None)
    linked.add(event_id)
    sync_activity_to_event(db.get_activity(act["id"]))   # exact start/end to the second
    return "added"


MISSED_RUN_LOOKBACK_DAYS = 90


def remove_missed_runs(days_back=MISSED_RUN_LOOKBACK_DAYS):
    """Delete planned run events from past days that never happened (no run was
    matched to them). Skips today, Muay Thai calendars and completed (✅) runs.
    Deleted events go to Outlook's Deleted Items, so they can be restored."""
    today = datetime.now().date()
    linked = db.get_linked_outlook_event_ids()
    removed = []
    events = get_events_in_range((today - timedelta(days=days_back)).isoformat(), today.isoformat())
    for ev in events:
        start = (ev.get("start") or {}).get("dateTime") or ""
        if (ev.get("isAllDay") or not start or start[:10] >= today.isoformat()
                or ev["id"] in linked or is_locked_calendar(ev.get("_calendar"))
                or not is_run_event(ev) or (ev.get("subject") or "").startswith("✅")):
            continue
        try:
            delete_event(ev["id"], ev["_account_id"])
            removed.append({"date": start[:10], "subject": ev.get("subject")})
        except Exception as e:
            print(f"[outlook] could not remove missed run {ev.get('subject')}: {e}")
    return removed


def reconcile_runs(days_back=90, remove_missed=False, create_days=14):
    """Sync completed runs to the calendar and optionally remove missed runs.
    Runs from the last `days_back` days are matched to (and replace) planned runs;
    new events are only created for runs from the last `create_days` days so old
    history doesn't flood Outlook. Returns counts of what changed."""
    result = {"updated": 0, "replaced": 0, "added": 0, "linked": 0, "removed": 0}
    if not is_connected():
        return result
    since = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")
    create_since = (datetime.now() - timedelta(days=create_days)).strftime("%Y-%m-%d")
    linked = db.get_linked_outlook_event_ids()
    for act in db.get_runs_since(since):
        try:
            outcome = reconcile_activity(act, linked, create_missing=act["date"] >= create_since)
            if outcome:
                result[outcome] += 1
        except Exception as e:
            print(f"[outlook] could not sync run {act.get('id')}: {e}")
    if remove_missed:
        result["removed"] = len(remove_missed_runs(MISSED_RUN_LOOKBACK_DAYS))
    return result



# ── Recurring series (weekly schedule) ────────────────────────────────────────

def get_recurring_series():
    """Series masters (repeating events) in every enabled calendar, with their
    recurrence pattern — lets the app project sessions months ahead without
    fetching every occurrence."""
    out = []
    for acc in db.get_outlook_accounts():
        if not acc["enabled"]:
            continue
        token = _get_token(acc["id"])
        if not token:
            continue
        for cal in db.get_outlook_calendars(acc["id"], enabled_only=True):
            url = f"{GRAPH_BASE}/me/calendars/{cal['calendar_id']}/events"
            params = {"$filter": "type eq 'seriesMaster'",
                      "$select": "id,subject,start,end,recurrence,isAllDay", "$top": 100}
            headers = {"Authorization": f"Bearer {token}", "Prefer": f'outlook.timezone="{LOCAL_TZ}"'}
            try:
                for _ in range(10):
                    resp = _graph_get(url, headers, params)
                    resp.raise_for_status()
                    data = resp.json()
                    for ev in data.get("value", []):
                        if ev.get("isAllDay") or not ev.get("recurrence"):
                            continue
                        out.append({
                            "subject": ev.get("subject"), "calendar": cal["calendar_name"], "account_id": acc["id"],
                            "start": ev["start"]["dateTime"][:19], "end": ev["end"]["dateTime"][:19],
                            "pattern": ev["recurrence"].get("pattern", {}), "range": ev["recurrence"].get("range", {}),
                        })
                    url, params = data.get("@odata.nextLink"), None
                    if not url:
                        break
            except Exception as e:
                print(f"[outlook] could not read repeating events in {cal['calendar_name']}: {e}")
    return out
