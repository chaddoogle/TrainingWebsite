"""
Martial arts plugin (the `main` branch): Muay Thai / kickboxing classes
alongside the running plan, and fights as events. See sports/__init__.py for
how plugins plug in.

  attendance.py  classes a week per semester / since tracking started
  strength.py    Nico Carrillo-style Strength A / B (slots and exercises for strength_plan)
  templates/     the Martial arts page panel, the "classes vs runs" Settings card
  static/        martial.js: attendance card + the Settings slider

Still in shared code for now (moved here in later passes): the sessions
tracker (sessions.py, training.js), fight-week planning (plan.py, life.py),
club runs (outlook.py, schedule.py, names.py) and Muay Thai pills on Today.
"""

import re

from flask import Blueprint, jsonify, render_template, request

import database as db

from . import attendance
from .strength import STRENGTH_LIBRARY, STRENGTH_SLOTS, STRENGTH_SESSIONS  # Carrillo-style A/B

NAV = [("/martial-arts", "Martial arts")]
EVENT_TYPES = [("fight", "Fight", "🥊")]
EVENTS_TITLE = "Fights & races"
RUNS_PER_WEEK = 5
LOAD_LABEL = "classes & gym"
SETTINGS_TEMPLATE = "martial_settings.html"
SETTINGS_SCRIPTS = ["martial.js"]

KINDS = {"muaythai", "kickboxing"}
FIGHT_RE = re.compile(r"\b(fight|fights|fight night|bout|interclub|inter-club|smoker)\b", re.I)

blueprint = Blueprint("sport", __name__, template_folder="templates",
                      static_folder="static", static_url_path="/sport-static")


@blueprint.route("/martial-arts")
def martial_arts():
    """Weekly attendance and the session tracker for Muay Thai and kickboxing."""
    return render_template("section.html", title="Martial arts", tabs=[("martial", "Martial arts")],
                           scripts=["training.js", "sport:martial.js"])


@blueprint.route("/api/sessions/attendance")
def api_sessions_attendance():
    return jsonify({"ok": True, **attendance.attendance_overview(request.args.get("range"))})


@blueprint.route("/api/settings/semesters", methods=["POST"])
def api_set_semesters():
    attendance.set_semesters((request.get_json(silent=True) or {}).get("semesters") or [])
    return jsonify({"ok": True, "semesters": attendance.semesters()})


@blueprint.route("/api/settings/class-load", methods=["POST"])
def api_set_class_load():
    pct = max(20, min(150, int(float((request.get_json(silent=True) or {}).get("pct")))))
    db.set_setting("class_load_pct", str(pct))
    return jsonify({"ok": True, "pct": pct})


# ── Hooks (see sports/__init__.py) ────────────────────────────────────────────

def class_factor(kind):
    """How much a Muay Thai / kickboxing session counts compared with a run
    (Settings → "Classes vs runs", 20–150 %, default 100 %)."""
    if kind not in KINDS:
        return 1.0
    try:
        pct = float(db.get_setting("class_load_pct", "100") or 100)
    except ValueError:
        pct = 100
    return max(0.2, min(1.5, pct / 100))


CLUB_HARD_RE = re.compile(r"\b(hills?|sprints?|intervals?|fartlek|track|reps)\b", re.I)


def club_run_kind(title):
    """Club runs in your Muay Thai calendars: hill sprints and the like are speed / power work —
    the "speed" in the 14-day mix, but short and sharp: not a quality session (no quality slot,
    no easy day needed after). Plain club runs ("Muay Thai Run 5k") are easy."""
    m = CLUB_HARD_RE.search(title or "")
    if not m:
        return {"quality": False}
    word = m.group(1).lower()
    return {"quality": False, "intensity": "speed",
            "label": "Hill sprints" if word.startswith("hill") else "Sprints" if word.startswith("sprint") else "Club intervals"}


def classify_event(subject):
    return "fight" if FIGHT_RE.search(subject or "") else None


def settings_context():
    return {"class_load_pct": round(class_factor("muaythai") * 100)}
