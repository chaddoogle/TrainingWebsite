"""
Powerlifting plugin (the `powerlifting` branch): squat, bench and deadlift
alongside the running plan, with meets as events. See sports/__init__.py for
how plugins plug in.

  lifts.py      best e1RM per lift, total, DOTS and meet attempts from the shared lift log
  strength.py   Strength A / B built around the competition lifts (slots for strength_plan)
  templates/    the Powerlifting page panel
"""

import re

from flask import Blueprint, redirect, render_template, request

import database as db

from . import lifts
from .strength import STRENGTH_LIBRARY, STRENGTH_SLOTS, STRENGTH_SESSIONS  # SBD-focused A/B

NAV = [("/powerlifting", "Powerlifting")]
EVENT_TYPES = [("meet", "Meet", "🏋️")]
EVENTS_TITLE = "Meets & races"
RUNS_PER_WEEK = 3
LOAD_LABEL = "lifting"

MEET_RE = re.compile(r"\b(meet|powerlifting|push[- ]pull|bench only|deadlift only)\b", re.I)

blueprint = Blueprint("sport", __name__, template_folder="templates",
                      static_folder="static", static_url_path="/sport-static")


@blueprint.route("/powerlifting")
def powerlifting():
    """Squat / bench / deadlift e1RM, total, DOTS and attempts for the next meet."""
    return render_template("section.html", title="Powerlifting", tabs=[("powerlifting", "Powerlifting")],
                           scripts=[], pl=lifts.overview())


@blueprint.route("/powerlifting/sex", methods=["POST"])
def set_sex():
    sex = request.form.get("sex")
    if sex in ("male", "female"):
        db.set_setting("pl_sex", sex)
    return redirect("/powerlifting")


# ── Hooks (see sports/__init__.py) ────────────────────────────────────────────

def classify_event(subject):
    return "meet" if MEET_RE.search(subject or "") else None
