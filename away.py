"""
Time away from home (e.g. in London): your club classes and club runs aren't happening for you.

Away periods (`away_periods` setting) come from you (Settings → Away) or from your trains
(trains.py: outbound to a place, then the return). While you're away:
  - classes in your session calendars and club runs are left out of the week view, the plan
    (it plans its own runs instead of club runs), class load and suggestions;
  - the `outlook_away` sync step declines those Outlook events (no reply sent), once each
    (`away_declined`); where you're the organiser (your own club calendars, e.g. EUMT / EUKBC)
    that occurrence is deleted instead — the repeating series stays, and it goes to Deleted Items.
    Events you can neither decline nor own are only hidden in the app.
  - class calendars for where you are still count: the ones listed on the period (`calendars`,
    e.g. ["LFF"] for London Fight Factory) or with the place in the name (e.g. "London MT").
"""

import json
import uuid
from datetime import date, timedelta

import database as db
import sports

KEY, DECLINED_KEY = "away_periods", "away_declined"


def periods():
    """[{id, start, end, place, source}] sorted by start (ISO dates, end inclusive)."""
    try:
        v = json.loads(db.get_setting(KEY, "[]") or "[]")
    except ValueError:
        return []
    return sorted((p for p in v if p.get("start") and p.get("end")), key=lambda p: p["start"])


def _save(ps):
    db.set_setting(KEY, json.dumps(ps))


def add(start, end, place="Away", source="manual", ref=None, gym=None):
    """Add an away period (or update the one from the same source reference). `gym`: the gym (from
    Settings → Gyms) your strength sessions use while you're away; without one there's no gym (gyms.for_session)."""
    date.fromisoformat(start), date.fromisoformat(end)
    if end < start:
        raise ValueError("The end date is before the start date")
    old = next((p for p in periods() if ref and p.get("ref") == ref), None)
    ps = [p for p in periods() if not (ref and p.get("ref") == ref)]
    p = {**(old or {}), "id": (old or {}).get("id") or uuid.uuid4().hex[:8], "start": start, "end": end,
         "place": (place or "Away").strip()[:40] or "Away", "source": source}     # keeps its gym / calendars
    if ref:
        p["ref"] = ref
    if gym:
        p["gym"] = gym
    ps.append(p)
    _save(ps)
    return p


def remove(pid):
    """Remove a period; one from your trains stays removed (its booking isn't re-imported)."""
    gone = [p for p in periods() if p["id"] == pid and p.get("ref")]
    if gone:
        try:
            refs = json.loads(db.get_setting("away_removed_refs", "[]") or "[]")
        except ValueError:
            refs = []
        db.set_setting("away_removed_refs", json.dumps(sorted(set(refs) | {p["ref"] for p in gone})[-200:]))
    _save([p for p in periods() if p["id"] != pid])


def removed_refs():
    try:
        return set(json.loads(db.get_setting("away_removed_refs", "[]") or "[]"))
    except ValueError:
        return set()


def where(day):
    """The away period covering `day` (date or ISO string), or None."""
    d = day if isinstance(day, str) else day.isoformat()
    return next((p for p in periods() if p["start"] <= d <= p["end"]), None)


def is_away(day):
    return where(day) is not None


def hides(day, calendar):
    """True if a class / club run in `calendar` on `day` should be left out: you're away and the
    calendar isn't one for the place you're in — listed on the away period (`calendars`, e.g.
    ["LFF"]) or with the place in its name (e.g. "London MT")."""
    p = where(day)
    if not p or (calendar and calendar == sports.get("TITLE_SESSIONS")):   # your own plans, not the club's timetable
        return False
    cal = (calendar or "").lower()
    return cal not in {c.lower() for c in p.get("calendars") or []} and (p.get("place") or "").lower() not in cal


def set_calendars(pid, calendars):
    """The class calendars that still count during away period `pid` (e.g. your gym there)."""
    ps = periods()
    for p in ps:
        if p["id"] == pid:
            p["calendars"] = [c for c in calendars if c]
    _save(ps)


def set_gym(pid, gym):
    """The gym you have during away period `pid`, or "No gym"."""
    ps = periods()
    for p in ps:
        if p["id"] == pid:
            p["gym"] = gym
    _save(ps)


def decline_events():
    """Decline (no reply) your class and club-run events that fall on away days, from today on.
    Returns counts."""
    import outlook
    out = {"declined": 0, "skipped": 0, "errors": []}
    ps = [p for p in periods() if p["end"] >= date.today().isoformat()]
    if not ps or not outlook.is_connected():
        return out
    try:
        done = set(json.loads(db.get_setting(DECLINED_KEY, "[]") or "[]"))
    except ValueError:
        done = set()
    tracked = {c["calendar_name"] for c in db.get_tracked_session_calendars()}
    start = max(date.today().isoformat(), ps[0]["start"])
    end = (date.fromisoformat(max(p["end"] for p in ps)) + timedelta(days=1)).isoformat()
    for ev in outlook.get_events_in_range(start, end):
        st = ((ev.get("start") or {}).get("dateTime") or "")[:10]
        cal = ev.get("_calendar") or ""
        if ev["id"] in done or not st or not hides(st, cal) or ev.get("isAllDay"):
            continue
        if not (cal in tracked or outlook.is_locked_calendar(cal)):
            continue
        try:
            outlook.decline_event(ev["id"], ev.get("_account_id"))
            out["declined"] += 1
        except Exception as e:
            body = getattr(getattr(e, "response", None), "text", "") or str(e)
            if "organizer" in body.lower():          # your own calendar: remove just this occurrence
                try:
                    outlook.delete_event(ev["id"], ev.get("_account_id"))
                    out["removed"] = out.get("removed", 0) + 1
                except Exception as e2:
                    out["skipped"] += 1
                    if len(out["errors"]) < 3:
                        out["errors"].append(f"{ev.get('subject')}: {str(e2)[:80]}")
            else:
                out["skipped"] += 1          # e.g. a shared calendar you're not invited to: hidden in the app only
                if len(out["errors"]) < 3:
                    out["errors"].append(f"{ev.get('subject')}: {str(e)[:80]}")
        done.add(ev["id"])
    db.set_setting(DECLINED_KEY, json.dumps(sorted(done)[-500:]))
    return out
