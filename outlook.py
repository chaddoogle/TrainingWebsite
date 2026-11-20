import time
import requests
import config
import database as db
from urllib.parse import urlencode
from datetime import datetime, timedelta, timezone

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
AUTH_BASE = "https://login.microsoftonline.com/common/oauth2/v2.0"
SCOPES = "Calendars.ReadWrite offline_access User.Read"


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
            "Prefer": 'outlook.timezone="UTC"',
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
        "start": {"dateTime": start_dt.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": "UTC"},
        "end": {"dateTime": end_dt.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": "UTC"},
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
