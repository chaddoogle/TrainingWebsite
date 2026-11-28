"""
Trains from your Trainline emails → Outlook events and away dates.

Needs Mail.Read (Settings → Away & trains → "Read my Trainline emails", then reconnect Outlook).
Sync step `trains` (full sync / start-up only):
  - reads booking confirmations from auto-confirm@info.thetrainline.com (last DAYS days), each
    "Outbound …" / "Return …" section is one journey: first departure → last arrival;
  - refund mails ("We're refunding part of your booking" lists the refunded journeys; "Your refund
    has been processed" with nothing still valid = the whole booking) drop those journeys;
  - each journey from today on gets one event in your primary Outlook calendar
    ("🚆 Edinburgh → Aberdeen", category "George Runs Travel"), tracked in `train_events`:
    ones you delete aren't re-added, ones you move stay put;
  - trips: leaving home (`home_station`, default Edinburgh) starts one, the next journey that
    arrives home ends it; an overnight trip becomes an away period (away.add, source "train",
    ref = the outbound transaction) so classes and club runs are skipped. A same-day out-and-back
    only gets the train events; a trip with no way home booked yet waits until there is one.
"""

import json
import re
from datetime import date, datetime, timedelta

import database as db

SENDER = "auto-confirm@info.thetrainline.com"
DAYS = 60
EVENTS_KEY = "train_events"
CATEGORY = "George Runs Travel"
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                       "september", "october", "november", "december"], 1)}


def home():
    return (db.get_setting("home_station", "") or "Edinburgh").strip()


def enabled():
    return db.get_setting("outlook_mail", "0") == "1"


def place(station):
    """'Edinburgh (Waverley)' → 'Edinburgh', 'London Kings Cross' → 'London'."""
    s = (station or "").split(" (")[0].strip()
    if s.lower().startswith("london"):
        return "London"
    return re.sub(r"\s+(Queen Street|Central|Waverley|Haymarket|Park|Parkway|Airport|Low Level|Station)$", "", s)


def _is_home(station):
    return home().lower() in (station or "").lower()


def _date(text, year_hint):
    """'Friday 27 November, 2026' / 'Sat, 28 Nov 2026' / 'Saturday 28th November' → date."""
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s*(\d{4})?", text)
    if not m:
        return None
    mon = next((v for k, v in MONTHS.items() if k.startswith(m.group(2).lower()[:3])), None)
    if not mon:
        return None
    try:
        return date(int(m.group(3) or year_hint), mon, int(m.group(1)))
    except ValueError:
        return None


def _tid(text):
    m = re.search(r"Transaction ID:\s*(\d+)", text)
    return m.group(1) if m else None


def parse(text, year_hint=None):
    """Journeys in one booking confirmation: [{direction, date, dep, from, arr, to, arr_date, operator}]."""
    year_hint = year_hint or date.today().year
    text = re.sub(r"\n\s*\n+", "\n", text.replace("\r", ""))
    text = text.split("Plan your perfect trip")[0].split("Manage your booking")[0]
    parts = re.split(r"^(Outbound|Return) (.+)$", text, flags=re.M)
    out = []
    for i in range(1, len(parts) - 2, 3):
        direction, when, body = parts[i], parts[i + 1], parts[i + 2]
        d = _date(when, year_hint)
        stops = re.findall(r"^(\d{2}:\d{2}) (.+?)\s*$", body, flags=re.M)
        if not d or len(stops) < 2:
            continue
        lines = [l.strip() for l in body.splitlines() if l.strip() and l.strip() != "["]
        dep_i = next((k for k, l in enumerate(lines) if l.startswith(stops[0][0])), 0)
        operator = lines[dep_i + 1] if dep_i + 1 < len(lines) and not re.match(r"\d{2}:\d{2}", lines[dep_i + 1]) else ""
        seats = "; ".join(l for l in lines if l.startswith("Carriage "))
        dep, arr = stops[0], stops[-1]
        arr_date = d + timedelta(days=1) if arr[0] < dep[0] else d
        out.append({"direction": direction.lower(), "date": d.isoformat(), "dep": dep[0], "from": dep[1],
                    "arr": arr[0], "to": arr[1], "arr_date": arr_date.isoformat(), "operator": operator, "seats": seats})
    return out


def _refunded(text, year_hint):
    """(transaction id, [(date, from station)] refunded, whole booking?) from a refund mail."""
    text = re.sub(r"\n\s*\n+", "\n", text.replace("\r", ""))
    tid = _tid(text)
    if "refunding part of your booking" in text:
        gone = text.split("still valid for travel")[0]
        legs = []
        for m in re.finditer(r"^([^\n\[]+)\n([^\n\[]+)\n(?:Outbound|Return) ([^\n]+)$", gone, flags=re.M):
            d = _date(m.group(3), year_hint)
            if d:
                legs.append((d.isoformat(), m.group(1).strip()))
        return tid, legs, False
    return tid, [], "refund has been processed" in text or "booking has been cancelled" in text.lower()


def journeys():
    """Every journey from your Trainline mails in the last DAYS days (refunds removed), by time."""
    import outlook
    msgs = outlook.search_messages(f"from:{SENDER}", top=100)
    since = (datetime.utcnow() - timedelta(days=DAYS)).isoformat()
    msgs = [m for m in msgs if (m.get("receivedDateTime") or "") >= since]
    books, refunds, whole = {}, set(), set()
    for m in sorted(msgs, key=lambda m: m.get("receivedDateTime") or ""):
        subj = (m.get("subject") or "").lower()
        text = (m.get("body") or {}).get("content") or ""
        year = int((m.get("receivedDateTime") or str(date.today().year))[:4])
        if subj.startswith("your booking confirmation for"):
            tid = _tid(text) or m.get("id")
            js = parse(text, year)
            for j in js:     # a booking mail in December for a January train
                if j["date"] < (m.get("receivedDateTime") or "")[:10]:
                    j["date"] = j["date"].replace(str(year), str(year + 1), 1)
                    j["arr_date"] = j["arr_date"].replace(str(year), str(year + 1), 1)
            books[tid] = js
        elif "refund" in subj or "cancel" in subj:
            tid, legs, all_ = _refunded(text, year)
            if all_ and tid:
                whole.add(tid)
            refunds |= {(tid, d, place(s)) for d, s in legs}
    out = []
    for tid, js in books.items():
        if tid in whole and not any(t == tid for t, *_ in refunds):
            continue
        for j in js:
            if (tid, j["date"], place(j["from"])) in refunds:
                continue
            out.append({**j, "tid": tid, "key": f"{tid}:{j['direction']}:{j['date']}"})
    return sorted(out, key=lambda j: (j["date"], j["dep"]))


def trips(js):
    """[(outbound journey, journey home)] from journeys in time order."""
    out, start = [], None
    for j in js:
        if _is_home(j["from"]) and not _is_home(j["to"]):
            if start and (date.fromisoformat(j["date"]) - date.fromisoformat(start["date"])).days <= 3:
                # leaving home again soon after: you got back some other way by then (a return bought
                # on the day, a lift…). Longer gaps: the way back is unknown, so no away dates.
                out.append((start, {**j, "arr_date": j["date"], "to": home()}))
            start = j
        elif start and _is_home(j["to"]):
            out.append((start, j))
            start = None
    return out


def _events():
    try:
        return json.loads(db.get_setting(EVENTS_KEY, "{}") or "{}")
    except ValueError:
        return {}


def sync():
    import away
    import outlook
    out = {"journeys": 0, "added": 0, "away": 0, "errors": []}
    if not enabled() or not outlook.is_connected():
        return out
    js = journeys()
    out["journeys"] = len(js)
    today = date.today().isoformat()
    ev = _events()
    for j in js:
        if j["date"] < today or j["key"] in ev:
            continue
        mins = int((datetime.fromisoformat(f"{j['arr_date']}T{j['arr']}") -
                    datetime.fromisoformat(f"{j['date']}T{j['dep']}")).total_seconds() // 60)
        desc = "\n".join(x for x in (f"{j['dep']} {j['from']} → {j['arr']} {j['to']}", j["operator"], j["seats"],
                                      f"Trainline transaction {j['tid']}") if x)
        try:
            e = outlook.create_event(f"🚆 {place(j['from'])} → {place(j['to'])}", j["date"], j["dep"], mins, desc,
                                     category=CATEGORY)
            ev[j["key"]] = e.get("id")
            out["added"] += 1
        except Exception as e:
            out["errors"].append(f"{j['from']} → {j['to']} {j['date']}: {str(e)[:80]}")
    db.set_setting(EVENTS_KEY, json.dumps(ev))
    for a, b in trips(js):
        if b["arr_date"] <= a["date"] or b["arr_date"] < today or f"train:{a['tid']}" in away.removed_refs():
            continue                  # day trip, already over, or one you removed in Settings
        away.add(a["date"], b["arr_date"], place=place(a["to"]), source="train", ref=f"train:{a['tid']}")
        out["away"] += 1
    return out
