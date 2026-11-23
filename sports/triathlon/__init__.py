"""
Triathlon plugin (the `triathlon` branch): swimming and cycling alongside the
running plan, built around triathlon races. See sports/__init__.py for how
plugins plug in; everything here can be changed without touching shared code.

  tri.py        swims & rides (own table), training load, race distances, predictions
  tri_plan.py   the week's planned swims and rides, and the running cut-back
  templates/    the Triathlon page panel
  static/       tri.js: Triathlon page + swims/rides on the Today week card
"""

from flask import Blueprint, jsonify, render_template

from . import tri, tri_plan

NAV = [("/triathlon", "Triathlon")]
EVENT_TYPES = [("triathlon", "Triathlon", "🏊")]
RACE_TYPES = ("triathlon",)
RUNS_PER_WEEK = 3
LOAD_LABEL = "swim, bike & gym"
TIME_LABEL = "swim & bike"
TODAY_SCRIPTS = ["tri.js"]
EVENTS_SCRIPTS = ["tri_events.js"]
EVENT_FORM_TEMPLATE = "tri_event_fields.html"
EVENTS_TITLE = "Races"
SYNC_LABEL = "runs, swims & rides"

blueprint = Blueprint("sport", __name__, template_folder="templates",
                      static_folder="static", static_url_path="/sport-static")


@blueprint.route("/triathlon")
def triathlon_page():
    """Weekly swim / bike / run time, recent swims and rides, race predictions."""
    return render_template("section.html", title="Triathlon", tabs=[("triathlon", "&#127946; Swim, bike &amp; run")],
                           scripts=["sport:tri.js"])


@blueprint.route("/api/tri")
def api_tri():
    return jsonify({"ok": True, **tri.overview()})


# ── Hooks (see sports/__init__.py) ────────────────────────────────────────────

def init():
    tri.init_table()


def store_strava(a):
    return tri.store_strava(a)


def after_garmin_sync():
    return tri.sync_garmin()


def classify_event(subject):
    import re
    if re.search(r"\b(triathlon|tri|ironman|70\.3|duathlon|aquathlon)\b", subject or "", re.I):
        return "triathlon"
    return None


def daily_loads(since):
    return tri.daily_loads(since)


def plan_week(monday, event, phase, blocked):
    return tri_plan.week_sessions(monday, event, phase, blocked)


def scale_run(vols, longs, event):
    if event.get("event_type") != "triathlon":
        return None
    return tri_plan.scale_run(vols, longs, event)


def race_distance(ev):
    return tri.run_leg_km(ev) if ev.get("event_type") == "triathlon" else None


def predict_event(ev):
    if ev.get("event_type") != "triathlon":
        return None
    p = tri.predict(ev)
    return {"label": p["label"], "total_sec": p["total_sec"]}


def race_day_text(ev):
    if ev.get("event_type") != "triathlon":
        return None
    d = tri.DISTANCES[tri.distance_key(ev)]
    return (f"Race day: {d['swim']:g} km swim, {d['bike']:g} km bike, {d['run']:g} km run. "
            "Swim and bike controlled, fuel on the bike, then run what's left.")
