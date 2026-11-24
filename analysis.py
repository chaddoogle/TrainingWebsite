"""
Running → Analysis: time in heart-rate zones, running-form trends and the 14-day intensity mix.

zones(weeks)  weekly minutes in Z1–Z5 from Garmin's per-run zone times (`activities.hr_zone_secs`);
              runs without them are put in the zone of their average HR (flagged as estimated).
              Easy share = Z1+Z2 of all run time, against the usual ~80 % easy guideline.
form(weeks)   weekly averages of Garmin's running dynamics (cadence, stride, ground contact,
              vertical oscillation / ratio, power) over easy runs only, at your usual easy pace,
              so a fast week doesn't look like a form change.
mix()         intensity.mix() plus the run that counted for each type.
"""

from datetime import date, timedelta
from statistics import mean

import database as db
import intensity
import readiness as rd

EASY_TARGET = 80
FORM = [("avg_cadence", "Cadence", "spm"), ("stride_cm", "Stride length", "cm"), ("gct_ms", "Ground contact", "ms"),
        ("vert_ratio", "Vertical ratio", "%"), ("vo_cm", "Vertical oscillation", "cm"), ("avg_power", "Power", "W")]


def _monday(d):
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return d - timedelta(days=d.weekday())


def _runs(days):
    return [r for r in db.get_recent_runs(days=days) if r.get("duration_sec")]


def _zone_of(hr, prof):
    for z in prof["zones"]:
        if hr <= z["high"]:
            return z["zone"]
    return 5


def zones(weeks=12):
    prof = rd.hr_profile()
    first = _monday(date.today()) - timedelta(weeks=weeks - 1)
    by = {first + timedelta(weeks=i): {"secs": [0] * 5, "estimated": 0, "runs": 0} for i in range(weeks)}
    for r in _runs(weeks * 7 + 7):
        wk = _monday(r["date"])
        if wk not in by:
            continue
        b = by[wk]
        b["runs"] += 1
        z = intensity._zones(r)
        if z:
            b["secs"] = [a + x for a, x in zip(b["secs"], z)]
        elif r.get("avg_hr") and prof:
            b["secs"][_zone_of(r["avg_hr"], prof) - 1] += r["duration_sec"]
            b["estimated"] += 1
    out = []
    for wk, b in sorted(by.items()):
        tot = sum(b["secs"])
        out.append({"week_start": wk.isoformat(), "mins": [round(s / 60) for s in b["secs"]], "runs": b["runs"],
                    "estimated": b["estimated"], "easy_pct": round(100 * (b["secs"][0] + b["secs"][1]) / tot) if tot else None})
    this_week = _monday(date.today()).isoformat()
    cur = next((w for w in reversed(out) if w["easy_pct"] is not None and w["week_start"] < this_week), None) \
        or next((w for w in reversed(out) if w["easy_pct"] is not None), None)   # last full week, else this one
    verdict = None
    if cur:
        top = max(range(2, 5), key=lambda i: cur["mins"][i])
        if cur["easy_pct"] >= EASY_TARGET - 5:
            verdict = f"{cur['easy_pct']} % easy (zones 1–2) in the week of {cur['week_start']} — about right."
        else:
            verdict = (f"{cur['easy_pct']} % easy (zones 1–2) in the week of {cur['week_start']}, most of the rest in zone {top + 1}: "
                       f"slow the easy runs down until they sit in zone 2 (aim ~{EASY_TARGET} % easy).")
    return {"weeks": out, "zones": (prof or {}).get("zones"), "zone_source": (prof or {}).get("source"),
            "easy_target": EASY_TARGET, "verdict": verdict}


def form(weeks=26):
    import suggestions as sug
    runs = [r for r in _runs(weeks * 7 + 7) if r.get("avg_cadence")]
    easy = [r for r in runs if not intensity.classify(r) and r.get("avg_pace_sec_km")]
    if easy:
        paces = sorted(r["avg_pace_sec_km"] for r in easy)
        med = paces[len(paces) // 2]
        easy = [r for r in easy if abs(r["avg_pace_sec_km"] - med) <= 30]      # your usual easy pace only
    by = {}
    for r in easy:
        by.setdefault(_monday(r["date"]), []).append(r)
    out = []
    for wk in sorted(by):
        rs = by[wk]
        row = {"week_start": wk.isoformat(), "runs": len(rs), "pace": round(mean(r["avg_pace_sec_km"] for r in rs))}
        for k, _, _ in FORM:
            vals = [r[k] for r in rs if r.get(k)]
            row[k] = round(mean(vals), 1) if vals else None
        out.append(row)
    summary, notes = [], []
    if out:
        last = out[-1]
        base = next((w for w in reversed(out) if date.fromisoformat(w["week_start"]) <= _monday(date.today()) - timedelta(weeks=8)), out[0])
        for k, label, unit in FORM:
            if last.get(k) is None:
                continue
            was = base.get(k)
            summary.append({"key": k, "label": label, "unit": unit, "now": last[k], "was": was,
                            "change_pct": round(100 * (last[k] - was) / was, 1) if was else None})
        cad, gct, vr = last.get("avg_cadence"), last.get("gct_ms"), last.get("vert_ratio")
        if cad and cad < 165:
            notes.append(f"Cadence {cad:g} spm at easy pace is on the low side: about +5 % (~{round(cad * 1.05)}) "
                         "usually shortens overstriding and lowers knee and shin load. Short, quick steps; strides help.")
        if gct and gct > 260:
            notes.append(f"Ground contact {gct:g} ms is long-ish (most club runners 220–260 ms at easy pace): "
                         "calf strength (B sessions) and strides tend to bring it down.")
        if vr and vr > 9:
            notes.append(f"Vertical ratio {vr:g} %: some bounce is being wasted; run 'tall and quiet'.")
        if not notes:
            notes.append("Form numbers look steady and in the normal range.")
    return {"weeks": out, "summary": summary, "notes": notes, "metrics": [{"key": k, "label": l, "unit": u} for k, l, u in FORM]}


def junk(days=14):
    """Junk runs (neither easy nor quality) in the last `days` days."""
    since = (date.today() - timedelta(days=days)).isoformat()
    rows = intensity.annotate([r for r in _runs(days + 1) if r["date"] >= since])
    return {"runs": [{"id": r["id"], "name": r["name"], "date": r["date"], "why": r["run_kind_why"]} for r in rows if r.get("run_kind") == "junk"],
            "total": len(rows),
            "counts": {k: sum(1 for r in rows if r.get("run_kind") == k) for k in ("quality", "speed", "easy", "junk")}}


def mix():
    m = intensity.mix()
    names = {}
    for r in _runs(30):
        t = intensity.classify(r)
        if t and (t not in names or r["date"] > names[t]["date"]):
            names[t] = {"date": r["date"], "name": r["name"], "id": r["id"]}
    for x in m:
        x["run"] = names.get(x["type"])
    return m
