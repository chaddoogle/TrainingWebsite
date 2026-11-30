"""
University: term dates, exams and what part of the year it is.

  - CALENDARS: official 2026/27 dates for a few universities (setting `university`, Settings →
    University; none = off). Edinburgh from semester-dates.ed.ac.uk/202627 and Registry key dates;
    Imperial from its Registry term dates (exam weeks vary by department, so add yours by hand).
  - exams(start, end): your exams = ones found in your Outlook calendar (life.uni_events, e.g.
    Edinburgh's exam timetable events) + ones you add on Events (`uni_exams` setting).
  - period(day): the term period a day is in (teaching, flexible learning week, revision, exam diet,
    vacation…), shown on the week view and Events, used by the revision ramp (study.py).
"""

import json
import uuid
from datetime import date, timedelta

import database as db

CALENDARS = {
    "edinburgh": {"name": "University of Edinburgh", "periods": [
        ("2026-09-14", "2026-09-20", "welcome", "Welcome Week"),
        ("2026-09-21", "2026-10-23", "teaching", "Teaching block 1"),
        ("2026-10-26", "2026-12-04", "teaching", "Teaching block 2"),
        ("2026-12-07", "2026-12-08", "revision", "Revision days"),
        ("2026-12-09", "2026-12-21", "exams", "December exam diet"),
        ("2026-12-22", "2027-01-10", "vacation", "Winter vacation"),
        ("2027-01-11", "2027-02-12", "teaching", "Teaching block 3"),
        ("2027-02-15", "2027-02-19", "flexible", "Flexible Learning Week"),
        ("2027-02-22", "2027-04-02", "teaching", "Teaching block 4"),
        ("2027-04-05", "2027-04-16", "vacation", "Spring vacation"),
        ("2027-04-19", "2027-04-23", "revision", "Revision week"),
        ("2027-04-26", "2027-05-21", "exams", "April/May exam diet"),
        ("2027-05-24", "2027-08-01", "vacation", "Summer vacation"),
        ("2027-08-02", "2027-08-13", "resits", "August resit diet (to be confirmed)"),
    ]},
    "imperial": {"name": "Imperial College London", "periods": [
        ("2026-09-26", "2026-12-11", "teaching", "Autumn term"),
        ("2026-12-12", "2027-01-01", "vacation", "Christmas vacation"),
        ("2027-01-02", "2027-03-19", "teaching", "Spring term"),
        ("2027-03-20", "2027-04-23", "vacation", "Easter vacation"),
        ("2027-04-24", "2027-06-25", "teaching", "Summer term (exams vary by department)"),
        ("2027-06-26", "2027-09-30", "vacation", "Summer vacation"),
    ]},
}
EXAM_KEY = "uni_exams"


def university():
    return db.get_setting("university", "") or ""


def periods():
    c = CALENDARS.get(university())
    return [{"start": a, "end": b, "kind": k, "label": l} for a, b, k, l in (c["periods"] if c else [])]


def period(day):
    d = day if isinstance(day, str) else day.isoformat()
    return next((p for p in periods() if p["start"] <= d <= p["end"]), None)


def next_diet(day=None):
    """The next (or current) exam diet period, or None."""
    d = (day or date.today()).isoformat()
    return next((p for p in periods() if p["kind"] in ("exams", "resits") and p["end"] >= d), None)


def manual_exams():
    try:
        return json.loads(db.get_setting(EXAM_KEY, "[]") or "[]")
    except ValueError:
        return []


def add_exam(day, time=None, course="", code="", place=""):
    date.fromisoformat(day)
    ex = manual_exams()
    ex.append({"id": uuid.uuid4().hex[:8], "date": day, "time": time or None, "course": course.strip()[:80],
               "code": code.strip().upper()[:12], "place": place.strip()[:80]})
    db.set_setting(EXAM_KEY, json.dumps(sorted(ex, key=lambda e: (e["date"], e.get("time") or ""))))


def remove_exam(eid):
    db.set_setting(EXAM_KEY, json.dumps([e for e in manual_exams() if e["id"] != eid]))


def exams(start=None, end=None):
    """[{date, time, course, code, place, source, id?}]: exams from your calendar and the ones you added
    (life.uni_events merges both)."""
    import life
    import re
    start = start or date.today()
    end = end or start + timedelta(days=200)
    out = []
    for u in life.uni_events(start, end):
        if u["kind"] != "exam":
            continue
        m = re.match(r"(.+?) exam(?: \(([A-Z]{3,4}\d{5})\))?$", u["title"])
        out.append({"date": u["date"], "time": u.get("time"), "course": m.group(1) if m else u["title"],
                    "code": (m.group(2) or "") if m else "", "place": u.get("location") or "",
                    "source": u.get("source", "calendar"), "id": u.get("id")})
    return out
