"""
Keep race / fight events in step with Outlook.

  Outlook → app   Fights and races already in any enabled Outlook calendar are
                  picked up automatically (by title: "fight", "bout",
                  "interclub", "marathon", "half marathon", "… race", …).
                  If you delete one in Outlook it disappears from the app.
  App → Outlook   Events added in the app (and the London Marathon) are added
                  to Outlook as all-day events once. Renaming / moving / deleting
                  in the app updates Outlook. If you then delete that Outlook
                  event, the app takes that as "it's off" and deletes the event
                  too — it is never added back.

Deleting an imported event in the app hides it from the app; the Outlook
event is left alone.
"""

import json
import re
import time
from datetime import date, timedelta

import database as db
import outlook

LOOKAHEAD_DAYS = 400
THROTTLE_SEC = 20 * 60

RACE_RE = re.compile(r"\b(marathon|half[- ]marathon|ultra|race|relay|triathlon)\b", re.I)
def _icons():
    import sports
    return {"race": "🏁", **{v: icon for v, _, icon in sports.get("EVENT_TYPES", [])}}


def classify(subject):
    subject = subject or ""
    if subject.startswith("✅"):
        return None
    import sports
    kind = sports.hook("classify_event", subject)     # e.g. "fight" (martial) or "triathlon"
    if kind:
        return kind
    if RACE_RE.search(subject) and "parkrun" not in subject.lower():
        return "race"
    return None


def _clean(subject):
    return re.sub(r"^[\s🏁🥊🏊📌]+", "", subject or "").strip()


def _same_name(a, b):
    a, b = _clean(a).lower(), _clean(b).lower()
    return bool(a and b) and (a in b or b in a)


def _ignored():
    try:
        return set(json.loads(db.get_setting("events_ignored", "[]") or "[]"))
    except Exception:
        return set()


def ignore(outlook_event_id):
    ids = _ignored() | {outlook_event_id}
    db.set_setting("events_ignored", json.dumps(sorted(ids)))


def outlook_title(ev):
    return f"{_icons().get(ev['event_type'], '📌')} {ev['name']}"


def sync_events(force=False):
    """Two-way sync. Returns a summary dict. Throttled unless force=True."""
    summary = {"imported": 0, "updated": 0, "pushed": 0, "removed": 0}
    if not outlook.is_connected():
        return summary
    last = float(db.get_setting("events_synced_at", "0") or 0)
    if not force and time.time() - last < THROTTLE_SEC:
        summary["skipped"] = True
        return summary

    today = date.today()
    oevents = outlook.get_events_in_range(today.isoformat(), (today + timedelta(days=LOOKAHEAD_DAYS)).isoformat())
    all_ids = {e["id"] for e in oevents}
    ignored = _ignored()
    app_events = db.get_events(include_past=False)
    by_oid = {e["outlook_event_id"]: e for e in app_events if e.get("outlook_event_id")}

    # Outlook → app
    found = set()
    for ev in oevents:
        kind = classify(ev.get("subject"))
        start = ((ev.get("start") or {}).get("dateTime") or "")[:10]
        if not kind or not start or ev["id"] in ignored:
            continue
        found.add(ev["id"])
        name = _clean(ev.get("subject"))
        linked = by_oid.get(ev["id"])
        if linked:
            if linked.get("source") == "outlook" and (linked["name"] != name or linked["event_date"] != start):
                db.upsert_event(name, start, linked["event_type"], linked["priority"], linked.get("notes"), event_id=linked["id"])
                summary["updated"] += 1
            continue
        match = next((e for e in app_events if not e.get("outlook_event_id")
                      and e["event_date"] == start and _same_name(e["name"], name)), None)
        if match:
            db.set_event_outlook(match["id"], ev["id"], ev.get("_account_id"))
            match["outlook_event_id"] = ev["id"]
            continue
        priority = 8 if kind == "fight" or re.search(r"marathon", name, re.I) else 6
        new_id = db.upsert_event(name, start, kind, priority, "From Outlook")
        db.set_event_outlook(new_id, ev["id"], ev.get("_account_id"), source="outlook")
        summary["imported"] += 1

    # Events whose Outlook event you deleted → remove from the app (imported or not).
    # Safety: if Outlook came back empty (outage / account change), delete nothing this time.
    linked = [e for e in app_events if e.get("outlook_event_id")]
    if oevents or not linked:
        horizon = (today + timedelta(days=LOOKAHEAD_DAYS)).isoformat()
        for e in linked:
            if e["outlook_event_id"] not in all_ids and e["event_date"] <= horizon:
                db.delete_event(e["id"])
                summary["removed"] += 1

    # App → Outlook: add app events that have never been in Outlook
    for e in db.get_events(include_past=False):
        if e.get("source") == "outlook" or e.get("outlook_event_id"):
            continue
        try:
            created = outlook.create_all_day_event(outlook_title(e), e["event_date"], e.get("notes") or "")
            db.set_event_outlook(e["id"], created["id"], created["_account_id"], source="app")
            summary["pushed"] += 1
        except Exception as ex:
            print(f"[events] could not add {e['name']} to Outlook: {ex}")

    db.set_setting("events_synced_at", str(time.time()))
    return summary


def on_app_event_changed(event_id):
    """Push a rename / date change made in the app to its Outlook event."""
    e = db.get_event(event_id)
    if not e or not e.get("outlook_event_id") or e.get("source") == "outlook" or not outlook.is_connected():
        return
    try:
        outlook.update_all_day_event(e["outlook_event_id"], e["outlook_account_id"], outlook_title(e), e["event_date"])
    except Exception as ex:
        print(f"[events] could not update Outlook event: {ex}")


def on_app_event_deleted(e):
    """App-created events are removed from Outlook too; imported ones are hidden."""
    if not e or not e.get("outlook_event_id"):
        return
    if e.get("source") == "outlook":
        ignore(e["outlook_event_id"])
        return
    if outlook.is_connected():
        try:
            outlook.delete_event(e["outlook_event_id"], e["outlook_account_id"])
        except Exception as ex:
            print(f"[events] could not delete Outlook event: {ex}")
