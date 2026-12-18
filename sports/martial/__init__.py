"""
Martial arts plugin (the `main` branch): Muay Thai / kickboxing classes
alongside the running plan, and fights as events. See sports/__init__.py for
how plugins plug in.

  attendance.py  classes a week per semester / since tracking started
  strength.py    Nico Carrillo-style Strength A / B (slots and exercises for strength_plan)
  templates/     Home's "Classes a week", Settings' Classes tab and "classes vs runs" card
  static/        martial.js: classes on Home and in Settings; martial-settings.js: the Settings slider
  private/       add-ons that live only on this computer (git-ignored), loaded if present

Still in shared code for now (moved here in later passes): the sessions
records (sessions.py), fight-week planning (plan.py, life.py),
club runs (outlook.py, schedule.py, names.py) and Muay Thai pills on Today.
"""

import re

from flask import Blueprint, jsonify, redirect, request

import database as db

from . import attendance
from .strength import STRENGTH_LIBRARY, STRENGTH_SLOTS, STRENGTH_SESSIONS  # Carrillo-style A/B

NAV = []                    # no page of its own; private add-ons may add theirs
BRAND = "brand"
EVENT_TYPES = [("fight", "Fight", "🥊")]
EVENTS_TITLE = "Fights & races"
RUNS_PER_WEEK = 5
LOAD_LABEL = "classes & gym"
SETTINGS_TEMPLATE = "martial_settings.html"
SETTINGS_TAB = ("Classes", "martial_classes.html")
SETTINGS_SCRIPTS = ["martial-settings.js", "martial.js"]
HOME_TEMPLATE = "martial_home.html"
SCORE_SCRIPTS = ["martial.js"]   # private add-ons add theirs
PRIVATE = []                # loaded private add-ons (_load_private)

KINDS = {"muaythai", "kickboxing"}
FIGHT_RE = re.compile(r"\b(fight|fights|fight night|bout|interclub|inter-club|smoker)\b", re.I)

blueprint = Blueprint("sport", __name__, template_folder="templates",
                      static_folder="static", static_url_path="/sport-static")


@blueprint.route("/martial-arts")
def martial_arts():
    """The old page: classes a week are on Home, every class in Settings → Classes."""
    return redirect("/#classes")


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

def init():
    for mod in PRIVATE:
        if hasattr(mod, "init"):
            mod.init()


def outlook_scopes():
    """Extra Outlook permissions private add-ons need."""
    return "".join(mod.outlook_scopes() for mod in PRIVATE if hasattr(mod, "outlook_scopes"))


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


# Training that isn't in a class calendar ("Muay Thai with Nim"), named so shared code takes it as a Muay Thai calendar
TITLE_SESSIONS = "Other Muay Thai"
TITLE_RE = re.compile(r"\bmuay\s*thai\b", re.I)
NOT_TRAINING_RE = re.compile(FIGHT_RE.pattern + r"|\b(championships?|tournament|weigh[- ]?in|cancell?ed)\b", re.I)


def is_title_session(subject):
    """An event with Muay Thai in its title is a training session, unless it's a fight (or cancelled)."""
    return bool(TITLE_RE.search(subject or "")) and not NOT_TRAINING_RE.search(subject)


def classify_event(subject):
    return "fight" if FIGHT_RE.search(subject or "") else None


def settings_context():
    return {"class_load_pct": round(class_factor("muaythai") * 100)}


def fuelling_targets(day, t):
    """Fight weight on the food targets (fuelling.py): a gentle deficit while there's weight to lose
    before fight week, then life.fight_week_plan day by day (water, fibre, salt, carbs) and the
    refuel after weigh-in."""
    import life
    from datetime import date as _d, timedelta as _td
    try:
        f = life.weight_status().get("fight")
    except Exception:
        return None
    if not f or not f.get("weigh_in_date"):
        return None
    weigh = _d.fromisoformat(f["weigh_in_date"])
    off = (day - weigh).days
    now = f.get("current") or t.get("weight")
    t = dict(t)
    if off < -6:
        per_week = f.get("needed_per_week") or 0
        if per_week > 0 and (f.get("to_lose") or 0) > 0:
            cut = min(round(per_week * 7700 / 7), 500)          # ~7,700 kcal per kg, at most 500 a day
            t["kcal"] -= cut
            t["cut"] = f"−{cut} kcal/day to reach {f.get('walk_around')} kg by fight week"
        return t
    same_day = f.get("weigh_in") == "day_of"
    if off > 1 or (off == 1 and same_day):
        return None
    p = life.fight_week_plan(f, now)
    if off <= 0:
        row = next((x for x in p["days"] if x["offset"] == off), None)
        if row:
            t["cut"] = f"Fight week · {row['label']}"
            t["notes"] = row["items"]
            text = " ".join(row["items"]).lower()
            if row["label"] in ("Low residue", "Taper water") or off in (-3, -2, -1):
                t["fibre_max_g"] = 10
                t["sodium_max_mg"] = 1500
            if "50–100 g" in text:
                t["carbs_g"], t["carbs_gkg"] = 100, round(100 / now, 1)
            if off == 0 and same_day:          # fight the same day: refuel straight after weigh-in
                t["notes"] = row["items"] + p["rehydrate"]
            m = __import__("re").search(r"about ([\d.]+) l", text)
            if m:
                t["water_l"] = float(m.group(1))
    else:   # the day after weigh-in (fight day for a day-before weigh-in): refuel
        t["cut"] = "Refuel after weigh-in"
        t["notes"] = p["rehydrate"]
        t["carbs_gkg"] = 6.5
        t["carbs_g"] = round(6.5 * now)
    return t


# ── Private add-ons ───────────────────────────────────────────────────────────
# Packages in private/ (git-ignored: they stay on this computer and never go to GitHub). Each one
# has a `blueprint` (registered inside this plugin's) and may have `NAV` entries, `SCORE_SCRIPTS`,
# `init()` and `outlook_scopes()`. No folder, no change.
def _load_private():
    import importlib
    import os
    import pkgutil
    base = os.path.join(os.path.dirname(__file__), "private")
    if not os.path.isdir(base):
        return
    for m in pkgutil.iter_modules([base]):
        try:
            mod = importlib.import_module(f"{__name__}.private.{m.name}")
        except Exception as e:
            print(f"[martial] private add-on {m.name}: {e}")
            continue
        if getattr(mod, "blueprint", None) is not None:
            blueprint.register_blueprint(mod.blueprint)
        NAV.extend(getattr(mod, "NAV", []))
        SCORE_SCRIPTS.extend(getattr(mod, "SCORE_SCRIPTS", []))
        PRIVATE.append(mod)


_load_private()
