"""
Nights out, spotted from your Outlook events: an evening event (18:00 or later, or all-day) whose
title or location has a night-out word (pub, drinks, party, social, ball, ceilidh, pres…).

  - plan.week_plan: the day after one gets no quality run or long run (it joins `avoid_hard`)
  - readiness: "night out last night" is a red flag (caps the score like short sleep)
  - briefing / week-ahead check: shown and flagged before a quality run or long run
Add your own words in the `night_out_words` setting (comma-separated).
"""

import re
from datetime import date, timedelta

import database as db

WORDS = ["pub", "pubs", "drinks", "bar", "bars", "party", "night out", "social", "socials", "club night",
         "ball", "ceilidh", "pres", "pre drinks", "pre-drinks", "birthday drinks", "bday", "formal", "clubbing",
         "gig", "rave", "pub crawl", "christmas party", "xmas party"]


def _pattern():
    extra = [w.strip().lower() for w in (db.get_setting("night_out_words", "") or "").split(",") if w.strip()]
    words = sorted(set(WORDS + extra), key=len, reverse=True)
    return re.compile(r"\b(" + "|".join(re.escape(w) for w in words) + r")\b", re.I)


def is_night_out(ev):
    st = ((ev.get("start") or {}).get("dateTime") or "")
    if not st:
        return False
    if not ev.get("isAllDay") and st[11:16] < "18:00":
        return False
    loc = (ev.get("location") or {}).get("displayName") or ""
    return bool(_pattern().search(f"{ev.get('subject') or ''} {loc}"))


def nights_out(start, end):
    """{date: title} of nights out between start and end (dates, end exclusive)."""
    try:
        import outlook
        if not outlook.is_connected():
            return {}
        evs = outlook.get_events_in_range(start.isoformat(), end.isoformat())
    except Exception as e:
        print(f"[nightlife] {e}")
        return {}
    out = {}
    for ev in evs:
        if is_night_out(ev):
            out.setdefault(((ev.get("start") or {}).get("dateTime") or "")[:10], ev.get("subject") or "night out")
    return out


def last_night(day=None):
    """The night out the evening before `day` (default today), or None."""
    day = day or date.today()
    return nights_out(day - timedelta(days=1), day).get((day - timedelta(days=1)).isoformat())


def tonight(day=None):
    day = day or date.today()
    return nights_out(day, day + timedelta(days=1)).get(day.isoformat())
