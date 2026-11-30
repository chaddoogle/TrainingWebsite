"""
Morning briefing (top of Today, `/api/briefing`): one card for the day.

  - timeline: today's timed Outlook events (classes, lectures, planned run, gym, trains, meal
    reminders) plus the plan's run if it isn't in the calendar yet, sorted, each with a bike
    leave-by time and a clash warning (places.leave_by) when you've set up Places
  - wear: the run's outfit and shoes (weather.clothing, shoes.suggest_for)
  - eat: the day's carbs / protein target (fuelling.targets) and "eat by" before a quality / long run
  - sleep: this week's sleep debt (life.sleep_report)
  - night out: tonight or last night (nightlife)
Hidden after 22:00 (the dashboard decides) and when there's nothing in it.
"""

from datetime import date, datetime, timedelta


def _m(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def build(day=None):
    day = day or date.today()
    ds = day.isoformat()
    out = {"date": ds, "items": [], "lines": []}

    # The plan's day
    entry = {}
    try:
        import plan
        entry = next((x for x in (plan.week_plan(day) or {}).get("days", []) if x["date"] == ds), {}) or {}
    except Exception as e:
        print(f"[briefing] plan: {e}")
    w = entry.get("workout") or {}

    # Timeline from Outlook
    items = []
    try:
        import outlook
        import places
        if outlook.is_connected():
            for ev in outlook.get_events_in_range(ds, (day + timedelta(days=1)).isoformat()):
                st = (ev.get("start") or {}).get("dateTime") or ""
                en = (ev.get("end") or {}).get("dateTime") or ""
                if ev.get("isAllDay") or st[:10] != ds or len(st) < 16:
                    continue
                cats = ev.get("categories") or []
                kind = ("meal" if "George Runs Fuel" in cats else "train" if "George Runs Travel" in cats
                        else "gym" if "George Runs Gym" in cats else "run" if outlook.is_run_event(ev) else "event")
                loc = (ev.get("location") or {}).get("displayName") or ""
                it = {"start": st[11:16], "end": en[11:16] if en[:10] == ds else "23:59",
                      "title": ev.get("subject") or "", "kind": kind, "calendar": ev.get("_calendar") or "",
                      "location": loc}
                if kind == "run":
                    it["at_home"] = True
                elif kind == "gym":
                    it["place"] = places.match(f"{ev.get('subject')} {loc}")
                elif kind not in ("meal", "train"):
                    it["place"] = places.match(f"{ev.get('subject')} {loc}", it["calendar"])
                items.append(it)
    except Exception as e:
        print(f"[briefing] outlook: {e}")
    # The plan's run, if the calendar doesn't have it yet
    if w and not entry.get("done") and not any(i["kind"] == "run" for i in items):
        try:
            import weather
            t = w.get("start_time") or weather.usual_start(day)
            mins = w.get("duration_min") or 45
            items.append({"start": t, "end": f"{(_m(t) + mins) // 60 % 24:02d}:{(_m(t) + mins) % 60:02d}",
                          "title": f"{w.get('type')} · {w.get('distance_km')} km", "kind": "run", "at_home": True})
        except Exception:
            pass
    items.sort(key=lambda i: i["start"])
    try:
        import places
        if places.get():
            places.leave_by([i for i in items if i["kind"] not in ("meal",)])
    except Exception as e:
        print(f"[briefing] leave-by: {e}")
    for i in items:
        p = i.pop("place", None)
        i["where"] = p["name"] if p else None
    out["items"] = items

    # Wear
    if w and not entry.get("done"):
        try:
            import shoes
            import weather
            c = weather.clothing(day, w) or {}
            s = shoes.suggest_for(day, w, c or None, None)
            bits = [c.get("summary"), (s or {}).get("nick") or (s or {}).get("name")]
            if any(bits):
                out["lines"].append({"icon": "👕", "text": " · ".join(b for b in bits if b)
                                     + (f" — {c['extras'][0]}" if c.get("extras") else "")})
        except Exception as e:
            print(f"[briefing] wear: {e}")
    # Eat
    try:
        import fuelling
        t = fuelling.targets(day)
        if t:
            eat = next((i for i in items if i["kind"] == "meal"), None)
            out["lines"].append({"icon": "🍝", "text": f"{t['carbs_g']} g carbs ({t['carbs_gkg']} g/kg, {t['label']}) · {t['protein_g']} g protein"
                                 + (f" · {eat['title'].split('—')[0].strip()} at {eat['start']}" if eat else "")
                                 + (f" · {t['cut']}" if t.get("cut") else "")})
    except Exception as e:
        print(f"[briefing] eat: {e}")
    # Sleep debt
    try:
        import life
        sr = life.sleep_report()
        if sr.get("has_data") and sr.get("debt_h"):
            out["lines"].append({"icon": "😴", "text": f"Sleep debt {sr['debt_h']} h this week (avg {sr['avg7']['sleep_h']:.1f} h a night)"})
    except Exception as e:
        print(f"[briefing] sleep: {e}")
    # Nights out
    try:
        import nightlife
        tn, ln = nightlife.tonight(day), nightlife.last_night(day)
        if ln:
            out["lines"].append({"icon": "🍻", "text": f"Night out last night ({ln}) — keep today easy, drink water"})
        if tn:
            out["lines"].append({"icon": "🍻", "text": f"{tn} tonight — tomorrow's planned easy"})
    except Exception:
        pass
    out["clashes"] = [i["clash"] for i in items if i.get("clash")]
    out["empty"] = not items and not out["lines"]
    return out
