"""
Sport plugins: what you train for alongside running.

Each branch of the repo carries one plugin folder here:
  - main      → sports/martial    (Muay Thai / kickboxing classes, fights)
  - triathlon → sports/triathlon  (swims, rides, triathlon races)

Everything else (running, strength, body, shoes, sync, Outlook…) is shared
code, identical on both branches, so either branch can pull the other's
shared changes with tools/pull-shared.sh without taking its sport folder.

The shared code never imports a plugin directly. It asks through:
    sports.hook("name", *args, default=...)   call the plugin's function if it has one
    sports.get("NAME", default)               read a plugin constant
so a hook the plugin doesn't define just gives the default.

A plugin is a package with any of these (all optional):
  NAV                 [(href, label)] links in the nav bar
  BRAND               folder in the plugin's static/ with logo.svg, favicon.ico and apple-touch-icon.png (header and tab icon)
  EVENT_TYPES         [(value, label, icon)] event types besides "race"
  RACE_TYPES          event types the running plan treats as a target race
  RUNS_PER_WEEK       default runs a week for the plan
  LOAD_LABEL          what the non-running load is called ("classes & gym")
  TODAY_SCRIPTS       (the old Today page's scripts; no longer loaded, use SCORE_SCRIPTS)
  SCORE_SCRIPTS       JS files loaded on Today: scAddRow() adds a timeline row and a line to today
  HOME_TEMPLATE       template included on Home, under the week's review
  EVENTS_SCRIPTS      JS files loaded on the Events page
  EVENT_FORM_TEMPLATE template with extra fields for the Add Event form
  EVENTS_TITLE / SYNC_LABEL / TIME_LABEL   wording on the Events tab, sync steps, review
  SETTINGS_TEMPLATE   cards included on the Settings page's Training tab
  SETTINGS_TAB        (label, template): its own tab on the Settings page
  SETTINGS_SCRIPTS    JS files loaded on the Settings page
  STRENGTH_LIBRARY    extra exercises for strength_plan (same tuple shape as strength_plan.LIBRARY)
  STRENGTH_SLOTS      {"A": [(slot, [exercise names], anchored)], "B": [...]} replacing strength_plan.SLOTS
  STRENGTH_SESSIONS   {"A": {"title", "description", "minutes"}, "B": {...}} session wording
  blueprint           a Flask Blueprint named "sport" (pages, API, templates/, static/)
  init()              create tables etc. at start-up
  settings_context()  extra variables for the Settings template
  store_strava(a)     a Strava activity that isn't a run
  after_garmin_sync() extra Garmin work after the runs sync; returns number added
  class_factor(kind)  how much a class of this kind counts vs a run (1.0 = same)
  classify_event(subject)  event type for an Outlook event title, or None
  TITLE_SESSIONS / is_title_session(subject)  events outside the class calendars that are training because of
                           their title; they get TITLE_SESSIONS as their calendar name
  club_run_kind(title)     {"quality": bool, "label", "intensity"} for a club run in a class calendar, or None.
                           "quality" = a quality session (uses a quality slot, a hard day); an
                           intensity alone (e.g. "speed") just counts in the 14-day mix
  fuelling_targets(day, targets)  replace a day's food targets (fuelling.targets: carbs/protein/kcal, plus optional
                      fibre_max_g, sodium_max_mg, water_l, cut, notes), or None to keep them
  outlook_scopes()    extra Microsoft Graph permissions for the Outlook sign-in (" Mail.Send"), or ""
  MCP_TOOLS           extra read-only tools for mcp_server.py: [(name, description, input_schema_properties, fn(**args) -> str)]
  daily_loads(since)  {date: {"load", "minutes", "hard": [kinds]}} extra training load
  plan_week(monday, event, phase, blocked)  extra planned sessions for a week
  scale_run(vols, longs, event)             adjust the running build for an event
  race_distance(ev)   run distance (km) for an event type the plugin owns, or None
  predict_event(ev)   {"label", "total_sec"} predicted finish for its events, or None
  race_day_text(ev)   race-day description for its events, or None
"""

import importlib
import os

_HERE = os.path.dirname(__file__)
_cache = {}


def installed():
    return sorted(n for n in os.listdir(_HERE)
                  if os.path.isfile(os.path.join(_HERE, n, "__init__.py")) and not n.startswith("_"))


def name():
    """The plugin in use: the only one installed, or (if a checkout has several)
    the `sport_plugin` setting, else martial."""
    inst = installed()
    if len(inst) <= 1:
        return inst[0] if inst else None
    import database as db
    want = db.get_setting("sport_plugin", "") or ""
    return want if want in inst else ("martial" if "martial" in inst else inst[0])


def active():
    n = name()
    if not n:
        return None
    if n not in _cache:
        _cache[n] = importlib.import_module(f"sports.{n}")
    return _cache[n]


def get(attr, default=None):
    mod = active()
    return getattr(mod, attr, default) if mod else default


def hook(fn_name, *args, default=None, **kwargs):
    fn = get(fn_name)
    return fn(*args, **kwargs) if callable(fn) else default


def register(app):
    """Called once by app.py: the plugin's blueprint and start-up work."""
    mod = active()
    if not mod:
        return
    if getattr(mod, "blueprint", None) is not None:
        app.register_blueprint(mod.blueprint)
    hook("init")


def template_context():
    """Variables every template gets (nav links, event types, page scripts)."""
    return {
        "sport": name(),
        "sport_nav": get("NAV", []),
        "sport_brand": get("BRAND"),
        "sport_event_types": get("EVENT_TYPES", []),
        "sport_today_scripts": get("TODAY_SCRIPTS", []),
        "sport_score_scripts": get("SCORE_SCRIPTS", []),
        "sport_home_template": get("HOME_TEMPLATE"),
        "sport_event_fields": get("EVENT_FORM_TEMPLATE"),
    }
