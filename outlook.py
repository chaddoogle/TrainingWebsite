import re
import time
import requests
import config
import database as db
from urllib.parse import urlencode
from datetime import datetime, timedelta, timezone

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
AUTH_BASE = "https://login.microsoftonline.com/common/oauth2/v2.0"
SCOPES = "Calendars.ReadWrite offline_access User.Read"
# Times are read and written in local UK time so the calendar matches Outlook
# (previously UTC, which put events an hour out during British Summer Time).
LOCAL_TZ = "GMT Standard Time"  # Windows name for UK time (handles GMT/BST)


# ── OAuth ──────────────────────────────────────────────────────────────────────

def get_auth_url():
    params = urlencode({
        "client_id": config.OUTLOOK_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": config.OUTLOOK_REDIRECT_URI,
        "scope": SCOPES,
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
        "scope": SCOPES,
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
        "scope": SCOPES,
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


def get_events_in_range(start_date_str, end_date_str):
    """Return events between two YYYY-MM-DD dates across all enabled accounts/calendars."""
    accounts = db.get_outlook_accounts()
    if not accounts:
        return []

    all_events = []
    for acc in accounts:
        if not acc["enabled"]:
            continue
        token = _get_token(acc["id"])
        if not token:
            continue
        calendars = db.get_outlook_calendars(acc["id"], enabled_only=True)
        if not calendars:
            events = _fetch_events(token, None, start_date_str + "T00:00:00Z", end_date_str + "T00:00:00Z")
            for ev in events:
                ev["_account"] = acc["display_name"] or acc["email"]
                ev["_account_id"] = acc["id"]
                ev["_calendar"] = ""
            all_events.extend(events)
        else:
            for cal in calendars:
                try:
                    events = _fetch_events(token, cal["calendar_id"],
                                           start_date_str + "T00:00:00Z",
                                           end_date_str + "T00:00:00Z")
                    for ev in events:
                        ev["_account"] = acc["display_name"] or acc["email"]
                        ev["_account_id"] = acc["id"]
                        ev["_calendar"] = cal["calendar_name"]
                    all_events.extend(events)
                except Exception:
                    pass

    all_events.sort(key=lambda e: (
        e.get("start", {}).get("dateTime") or e.get("start", {}).get("date") or ""
    ))
    return all_events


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

    resp = requests.get(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Prefer": f'outlook.timezone="{LOCAL_TZ}"',
        },
        params={
            "startDateTime": start_str,
            "endDateTime": end_str,
            "$select": "id,subject,start,end,bodyPreview,categories,isAllDay",
            "$orderby": "start/dateTime",
            "$top": 100,
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json().get("value", [])


# ── Write events ───────────────────────────────────────────────────────────────

def create_event(title, date_str, time_str, duration_min, description=""):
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
        "categories": ["George Runs"],
    }

    resp = requests.post(
        f"{GRAPH_BASE}/me/events",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json=body,
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


LOCKED_CALENDAR_PATTERN = re.compile(r"muay\s*thai|\beumt\b", re.IGNORECASE)


def is_locked_calendar(calendar_name):
    """Events in Muay Thai calendars must never be changed by the app."""
    return bool(LOCKED_CALENDAR_PATTERN.search(calendar_name or ""))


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


def update_event(event_id, account_id, title, description=""):
    """Replace an event's title and description, keeping its time slot."""
    token = _get_token(account_id)
    if not token:
        raise RuntimeError("Could not get token for account")
    resp = requests.patch(
        f"{GRAPH_BASE}/me/events/{event_id}",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json={
            "subject": title,
            "body": {"contentType": "text", "content": description},
            "categories": ["George Runs"],
        },
        timeout=10,
    )
    resp.raise_for_status()
    event = resp.json()
    event["_account_id"] = primary["id"]
    return event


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

    resp = requests.delete(
        f"{GRAPH_BASE}/me/events/{event_id}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    resp.raise_for_status()



# ── Completed runs ↔ calendar ─────────────────────────────────────────────────
# When a run is done, the planned run event that day is replaced with the actual
# run. Linked events are kept up to date when the run is edited.

RUN_PATTERN = re.compile(
    r"\b(run|runs|running|jog|jogging|parkrun|tempo|intervals?|fartlek|strides|"
    r"hill repeats?|long run|easy run|recovery run)\b",
    re.IGNORECASE,
)


def is_run_event(ev):
    return bool(RUN_PATTERN.search(ev.get("subject") or "")) or "George Runs" in (ev.get("categories") or [])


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
    resp = requests.patch(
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
    try:
        write_actual_run(act, act["outlook_event_id"], act["outlook_account_id"])
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            db.unlink_activity_event(act["id"])
            return False
        raise
    db.link_activity_event(act["id"], act["outlook_event_id"], act["outlook_account_id"], _sync_key(act))
    return True


def _planned_runs_on(date_str, exclude_ids):
    d = datetime.strptime(date_str, "%Y-%m-%d")
    events = get_events_in_range((d - timedelta(days=1)).strftime("%Y-%m-%d"),
                                 (d + timedelta(days=2)).strftime("%Y-%m-%d"))
    out = []
    for ev in events:
        start = (ev.get("start") or {}).get("dateTime") or ""
        if (ev.get("isAllDay") or start[:10] != date_str or ev["id"] in exclude_ids
                or is_locked_calendar(ev.get("_calendar")) or not is_run_event(ev)):
            continue
        out.append(ev)
    return out


def reconcile_activity(act, linked=None):
    """Bring one run's calendar event up to date. Returns True if an event was written."""
    if linked is None:
        linked = db.get_linked_outlook_event_ids()
    if act.get("outlook_event_id"):
        return act.get("outlook_synced") != _sync_key(act) and sync_activity_to_event(act)
    planned = _planned_runs_on(act["date"], linked)
    if not planned:
        return False
    if act.get("start_time"):
        # pick the planned run closest to when the run actually started
        target = int(act["start_time"][:2]) * 60 + int(act["start_time"][3:5])
        planned.sort(key=lambda ev: abs(
            int(ev["start"]["dateTime"][11:13]) * 60 + int(ev["start"]["dateTime"][14:16]) - target))
    ev = planned[0]
    write_actual_run(act, ev["id"], ev["_account_id"], fallback_start=ev["start"]["dateTime"])
    db.link_activity_event(act["id"], ev["id"], ev["_account_id"], _sync_key(act))
    linked.add(ev["id"])
    return True


def reconcile_runs(days_back=14):
    """Replace planned run events with completed runs, and refresh linked events
    whose run has changed. Returns the number of calendar events written."""
    if not is_connected():
        return 0
    since = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")
    linked = db.get_linked_outlook_event_ids()
    written = 0
    for act in db.get_runs_since(since):
        try:
            if reconcile_activity(act, linked):
                written += 1
        except Exception as e:
            print(f"[outlook] could not sync run {act.get('id')}: {e}")
    return written
