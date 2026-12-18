from flask import Flask, render_template, redirect, request, jsonify, url_for, flash, session, Response, stream_with_context, g
import json
import os
import secrets
from urllib.parse import urlparse
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
import config
import compute_lock
import database as db
import strava
import garmin
import outlook
import sessions as sess
import suggestions as sug
import readiness as rd
import events_sync
import life
import training_style
import strength
import marathon
import review
import weather
import gym_sync
import away
import strength_plan
import intensity
import run_sync
import gyms
import hevy
import shoes
import names
import fitness
import run_detail

import traceback
from datetime import date as _date_cls, timedelta
from werkzeug.exceptions import HTTPException

app = Flask(__name__)
DEFAULT_APP_NAME = "My Runs"
app.secret_key = config.SECRET_KEY
# Static files are cached by the browser for a year; url_for adds ?v=<mtime>, so an
# edited file gets a new URL and is fetched straight away.
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 365 * 24 * 3600


compute_lock.patch_requests()


LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]")


@app.before_request
def _local_only():
    """Other websites open in your browser must not be able to use this app: the Host must be
    this computer (stops DNS rebinding) and a form/fetch that changes anything must come from
    one of the app's own pages (stops cross-site requests). Tools with no Origin (curl, MCP) pass."""
    host = request.host.rsplit(":", 1)[0] if not request.host.endswith("]") else request.host
    if host not in LOCAL_HOSTS:
        return Response("Forbidden host", 403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        src = request.headers.get("Origin") or request.headers.get("Referer")
        if src and urlparse(src).netloc != request.host:
            return Response("Cross-site request blocked", 403)


def _oauth_state():
    """A one-time value the OAuth callback must send back, so a forged callback can't link someone else's account."""
    session["oauth_state"] = secrets.token_urlsafe(24)
    return "&state=" + session["oauth_state"]


def _oauth_state_ok():
    want = session.pop("oauth_state", None)
    return bool(want) and secrets.compare_digest(want, request.args.get("state", ""))


@app.before_request
def _settings_cache_on():
    if request.method in ("GET", "HEAD"):
        g._settings_token = db.begin_settings_cache()
        # One API read computes at a time (see compute_lock.py); sync status stays free.
        if request.path.startswith("/api/") and not request.path.startswith("/api/sync"):
            compute_lock.acquire()
            g._compute_lock = True


@app.teardown_request
def _settings_cache_off(exc=None):
    if g.pop("_compute_lock", False):
        compute_lock.release()
    token = g.pop("_settings_token", None)
    if token is not None:
        db.end_settings_cache(token)


@app.url_defaults
def _static_version(endpoint, values):
    folder = app.static_folder if endpoint == "static" else (
        app.blueprints["sport"].static_folder if endpoint == "sport.static" and "sport" in app.blueprints else None)
    if folder and "filename" in values and "v" not in values:
        try:
            values["v"] = int(os.stat(os.path.join(folder, values["filename"])).st_mtime)
        except OSError:
            pass


# ── API error handling ────────────────────────────────────────────────────────
# The frontend always reads API responses as JSON ({ok, error}). Without this,
# a bad value (e.g. int("abc")) or a missing key produced Flask's HTML 500 page,
# which made `await r.json()` throw and left the UI stuck.

@app.errorhandler(Exception)
def _handle_error(e):
    if not request.path.startswith("/api/"):
        if isinstance(e, HTTPException):
            return e
        raise e
    if isinstance(e, HTTPException):
        return jsonify({"ok": False, "error": e.description}), e.code
    if isinstance(e, (ValueError, TypeError, KeyError)):
        print(f"[api] bad request on {request.method} {request.path}: {e!r}")
        detail = f"Missing field: {e.args[0]}" if isinstance(e, KeyError) and e.args else "Invalid or missing value"
        return jsonify({"ok": False, "error": detail}), 400
    traceback.print_exc()
    return jsonify({"ok": False, "error": str(e) or e.__class__.__name__}), 500


def _valid_hhmm(value):
    try:
        h, m = value.split(":")
        return len(h) == 2 and len(m) == 2 and 0 <= int(h) < 24 and 0 <= int(m) < 60
    except ValueError:
        return False


def _json_body():
    """Request body as a dict; rejects missing/non-object JSON with a 400."""
    data = request.get_json(force=True, silent=True)
    if not isinstance(data, dict):
        raise ValueError("Request body must be a JSON object")
    return data

db.init_db()
strength.init_table()
marathon.init_table()
shoes.init_table()
names.init_table()
import sports
sports.register(app)      # the sport plugin (sports/martial or sports/triathlon): its pages, API and tables
run_detail.init_table()
app.jinja_env.globals['guess_kind'] = db.guess_session_kind


@app.template_filter("nice_date")
def _nice_date(iso):
    """'2027-02-20' → 'Sat 20 Feb 2027 · in 9 weeks' (Events list)."""
    try:
        d = _date_cls.fromisoformat(str(iso)[:10])
    except ValueError:
        return iso
    days = (d - _date_cls.today()).days
    away = ("today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days" if days < 14
            else f"in {round(days / 7)} weeks" if days < 63 else f"in {round(days / 30.4)} months")
    return f"{d:%a} {d.day} {d:%b %Y} · {away}" if days >= 0 else f"{d:%a} {d.day} {d:%b %Y}"


@app.context_processor
def _brand():
    """App name shown in the nav and page titles (Settings → App name)."""
    name = db.get_setting("app_name", "") or DEFAULT_APP_NAME
    first, _, last = name.rpartition(" ")
    if not first and "." in name.strip(".") :          # "George.com" → George + gradient ".com"
        first, last = name[:name.rindex(".")], name[name.rindex("."):]
    path = request.path
    group = ("plan" if path == "/plan" else "train" if path == "/train" or path.startswith("/run/")
             or any(path == h for h, _ in sports.get("NAV", [])) else "progress" if path == "/progress"
             else "body" if path == "/body" else "settings" if path == "/settings" else "today" if path == "/" else "")
    return {"app_name": name, "brand_first": first, "brand_last": last, "nav_group": group,
            # shortcut: UI_STYLE env picks one of the five looks while George compares them; hard-code the winner after
            "ui_style": os.environ.get("UI_STYLE", "nodeops"), **sports.template_context()}


# ── Page routes ────────────────────────────────────────────────────────────────

def _sync_events():
    try:
        events_sync.sync_events()   # throttled: at most every 20 min
    except Exception as e:
        print(f"[events] sync failed: {e}")


@app.route("/")
def dashboard():
    """Today: sessions to log, readiness + today's suggestion, this week."""
    _sync_events()
    return render_template(
        "dashboard.html",
        connected=strava.is_connected(),
        athlete_name=db.get_setting("athlete_name", ""),
    )


# ── Top-level sections (templates/section.html + templates/panels/<tab>.html) ──
# Five places: Today (/), Plan, Train, Progress, Body; the sport plugin's pages (NAV) sit under Train.
PROGRESS_TABS = [("overview", "Overview"), ("predictions", "Predictions"), ("pbs", "PBs"),
                 ("review", "Weekly review"), ("analysis", "Analysis")]
RUN_SCRIPTS = ["app.js", "dashboard.js", "review.js", "pbs.js", "predictions.js", "activities.js", "shoes.js", "analysis.js"]


@app.route("/body")
def body():
    """Weight, injuries, sleep and Garmin health on one page."""
    return render_template("body.html", garmin_connected=garmin.is_connected())


@app.route("/plan")
def plan_page():
    """What's coming: the week / calendar, then races, fights and exams."""
    _sync_events()
    connected = outlook.is_connected()
    return render_template("section.html", title="Plan", tabs=[("calendar", "Week & calendar"), ("events", sports.get("EVENTS_TITLE", "Races") + " & exams")],
                           outlook_connected=connected, upcoming_events=db.get_events(include_past=False),
                           scripts=["training.js"] + (["training-calendar.js"] if connected else []) + ["events.js", "uni.js"]
                           + ["sport:" + s for s in sports.get("EVENTS_SCRIPTS", [])])


@app.route("/train")
def train_page():
    """Log and look back: runs (+ shoes) and strength; the sport plugin's pages are linked beside them."""
    return render_template("section.html", title="Train", tabs=[("runs", "Runs"), ("strength", "Strength")],
                           scripts=["app.js", "dashboard.js", "activities.js", "shoes.js", "training.js", "strength.js"])


@app.route("/progress")
def progress_page():
    """Am I getting better: overview, race predictions, PBs, weekly review, analysis."""
    return render_template("section.html", title="Progress", tabs=PROGRESS_TABS, scripts=RUN_SCRIPTS)


# Three concept UIs to compare (templates/concepts/<name>.html): by time, by record, by intent
CONCEPTS = ("score", "almanac", "console")


@app.route("/v/<name>")
def concept_page(name):
    if name not in CONCEPTS:
        return redirect("/v/score")
    marks = _marks()
    def last(prefix):
        ts = [v for k, v in marks.items() if k.startswith(prefix)]
        return max(ts) if ts else None
    # Hevy without the API still arrives through Strava (Hevy posts each workout there; sync step hevy_strava)
    hevy_api = hevy.is_connected()
    sources = [{"key": k, "name": n, "connected": c, "last": last(p), "via": v} for k, n, c, p, v in [
        ("strava", "Strava", strava.is_connected(), "strava_", ""), ("garmin", "Garmin", garmin.is_connected(), "garmin_", ""),
        ("outlook", "Outlook", outlook.is_connected(), "outlook_", ""),
        ("hevy" if hevy_api else "strava", "Hevy", hevy_api or strava.is_connected(), "hevy", "" if hevy_api else "via Strava")]]
    return render_template(f"concepts/{name}.html", concept=name, garmin_connected=garmin.is_connected(), sources=sources)


# Old addresses → their new home (links in the scripts and bookmarks keep working)
@app.route("/calendar")
def calendar():
    return redirect("/plan")


@app.route("/events")
def events_page():
    return redirect("/plan?tab=events")


@app.route("/strength")
def strength_page():
    return redirect("/train?tab=strength")


@app.route("/running")
def running():
    tab = request.args.get("tab", "runs")
    return redirect("/train" if tab == "runs" else f"/progress?tab={tab}")


@app.route("/api/review")
def api_review():
    n = max(1, min(52, int(request.args.get("weeks", 12))))
    return jsonify({"ok": True, "weeks": review.weeks(n)})


@app.route("/settings")
def settings():
    connected = strava.is_connected()
    athlete_name = db.get_setting("athlete_name", "")
    goal = db.get_setting("goal_type", "general")
    credentials_set = bool(config.STRAVA_CLIENT_ID and config.STRAVA_CLIENT_SECRET)
    garmin_connected = garmin.is_connected()

    # Build outlook accounts list with their calendar prefs attached
    outlook_accounts = []
    for acc in db.get_outlook_accounts():
        acc["calendars"] = db.get_outlook_calendars(acc["id"])
        outlook_accounts.append(acc)

    return render_template(
        "settings.html",
        connected=connected,
        athlete_name=athlete_name,
        goal=goal,
        styles=training_style.STYLES,
        weather_location=weather.location()["name"],
        kit_items=weather.KIT, kit_owned=weather.kit(), gym_to_outlook=gym_sync.enabled(), plan_to_outlook=run_sync.enabled(), run_finish_by=run_sync.finish_by(),
        hevy_connected=hevy.is_connected(), hevy_push=hevy.push_enabled(),
        university=db.get_setting("university", ""), universities={k: v["name"] for k, v in __import__("uni").CALENDARS.items()},
        study_repo=db.get_setting("study_repo", ""), github_token_set=bool(db.get_setting("github_token", "")),
        revision_blocks=db.get_setting("revision_blocks", "1") == "1",
        long_run_km=_current_long_run(), meal_reminders=db.get_setting("meal_reminders", "1") == "1", lift_days=__import__("strength_plan").lift_days(),
        hevy_csv_last=db.get_setting("hevy_csv_last", ""), profile=strength.profile(),
        style=training_style.current_key(),
        sport_settings_template=sports.get("SETTINGS_TEMPLATE"), sport_settings_scripts=sports.get("SETTINGS_SCRIPTS", []),
        **(sports.hook("settings_context") or {}),
        credentials_set=credentials_set,
        garmin_connected=garmin_connected,
        outlook_accounts=outlook_accounts,
    )


# ── Strava OAuth routes ────────────────────────────────────────────────────────

@app.route("/auth/strava")
def auth_strava():
    if not (config.STRAVA_CLIENT_ID and config.STRAVA_CLIENT_SECRET):
        flash("Put your Strava Client ID and Secret in .env first (see README), then restart the app.", "error")
        return redirect(url_for("settings"))
    return redirect(strava.get_auth_url() + _oauth_state())


@app.route("/auth/strava/callback")
def auth_strava_callback():
    error = request.args.get("error")
    if error:
        flash(f"Strava authorisation failed: {error}", "error")
        return redirect(url_for("settings"))

    code = request.args.get("code")
    if not _oauth_state_ok():
        flash("Strava sign-in didn't start from this app. Try Connect again.", "error")
        return redirect(url_for("settings"))
    if not code:
        flash("No code received from Strava.", "error")
        return redirect(url_for("settings"))

    try:
        db.set_setting("strava_scope", request.args.get("scope", ""))
        athlete = strava.exchange_code(code)
        name = f"{athlete.get('firstname', '')} {athlete.get('lastname', '')}".strip()
        flash(f"Connected to Strava as {name}! Click 'Sync Activities' to import your runs.", "success")
    except Exception as e:
        flash(f"Failed to connect to Strava: {e}", "error")

    return redirect(url_for("settings"))


@app.route("/auth/disconnect", methods=["POST"])
def auth_disconnect():
    strava.disconnect()
    flash("Disconnected from Strava.", "info")
    return redirect(url_for("settings"))


# ── Outlook OAuth routes ───────────────────────────────────────────────────────

@app.route("/auth/outlook")
def auth_outlook():
    return redirect(outlook.get_auth_url() + _oauth_state())


@app.route("/auth/outlook/callback")
def auth_outlook_callback():
    error = request.args.get("error")
    if error:
        flash(f"Outlook authorisation failed: {request.args.get('error_description', error)}", "error")
        return redirect(url_for("settings"))

    code = request.args.get("code")
    if not _oauth_state_ok():
        flash("Outlook sign-in didn't start from this app. Try Connect again.", "error")
        return redirect(url_for("settings"))
    if not code:
        flash("No code received from Microsoft.", "error")
        return redirect(url_for("settings"))

    try:
        user = outlook.exchange_code(code)
        name = user.get("displayName", "")
        flash(f"Connected to Outlook as {name}!", "success")
    except Exception as e:
        flash(f"Failed to connect to Outlook: {e}", "error")

    return redirect(url_for("settings"))


@app.route("/auth/outlook/disconnect/<int:account_id>", methods=["POST"])
def auth_outlook_disconnect(account_id):
    acc = db.get_outlook_account(account_id)
    name = acc["display_name"] or acc["email"] if acc else "account"
    outlook.disconnect(account_id)
    flash(f"Disconnected {name} from Outlook.", "info")
    return redirect(url_for("settings"))


# ── Garmin auth routes ─────────────────────────────────────────────────────────

@app.route("/auth/garmin", methods=["POST"])
def auth_garmin():
    email = request.form.get("garmin_email", "").strip()
    password = request.form.get("garmin_password", "").strip()
    if not email or not password:
        flash("Email and password are required.", "error")
        return redirect(url_for("settings"))
    try:
        garmin.save_credentials(email, password)
        flash("Connected to Garmin Connect! Click 'Sync' to import your data.", "success")
    except Exception as e:
        flash(f"Failed to connect to Garmin: {e}", "error")
    return redirect(url_for("settings"))


@app.route("/auth/garmin/disconnect", methods=["POST"])
def auth_garmin_disconnect():
    garmin.disconnect()
    flash("Disconnected from Garmin Connect.", "info")
    return redirect(url_for("settings"))


# ── API routes ─────────────────────────────────────────────────────────────────

def _reconcile_calendar(remove_missed=False, days_back=90):
    """Put completed runs in the calendar at their exact times; optionally remove
    planned runs from past days that didn't happen (never raises). The quick (F5) sync
    only looks at the last 14 days of runs; the full sync 90."""
    try:
        return outlook.reconcile_runs(remove_missed=remove_missed, days_back=days_back)
    except Exception as e:
        print(f"[calendar] reconcile failed: {e}")
        return {}


@app.route("/api/sync", methods=["POST"])
def api_sync():
    outlook.clear_events_cache()   # sync reads Outlook fresh
    try:
        added = strava.sync_activities()
        # Only remove missed runs if Strava is the only run source (else Garmin may hold the run)
        return jsonify({"ok": True, "added": added,
                        "calendar": _reconcile_calendar(remove_missed=not garmin.is_connected())})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/activities")
def api_activities():
    limit = max(1, min(200, int(request.args.get("limit", 20))))
    offset = max(0, int(request.args.get("offset", 0)))
    activity_type = request.args.get("type")
    if request.args.get("shoe_id"):
        # Every run in one pair of shoes (click a shoe on the Shoes card)
        sid = int(request.args["shoe_id"])
        conn = db.get_db()
        allrows = [dict(r) for r in conn.execute("SELECT * FROM activities WHERE type = 'Run' ORDER BY date DESC")]
        conn.close()
        mine = [r for r in shoes.annotate(allrows) if r["shoe_id"] == sid]
        intensity.annotate(mine[offset:offset + limit])
        return jsonify({"activities": mine[offset:offset + limit], "total": len(mine)})
    if request.args.get("shoe_issues"):
        # Only runs with no shoe or a Strava/Garmin mismatch (Shoes card filter)
        conn = db.get_db()
        allrows = [dict(r) for r in conn.execute("SELECT * FROM activities WHERE type = 'Run' ORDER BY date DESC")]
        conn.close()
        bad = [r for r in shoes.annotate(allrows) if r["shoe_issue"]]
        intensity.annotate(bad[offset:offset + limit])
        return jsonify({"activities": bad[offset:offset + limit], "total": len(bad)})
    rows = db.get_activities(limit=limit, offset=offset, activity_type=activity_type)
    for r in rows:
        if r.get("type") == "Run":                 # the app's load (same scale as classes and gym)
            r["load"], r["load_source"] = rd.run_load(r)
    shoes.annotate(rows)
    intensity.annotate(rows)                    # quality / speed / easy / junk
    total = db.get_activity_count(activity_type=activity_type)
    return jsonify({"activities": rows, "total": total})


# ── Shoes ─────────────────────────────────────────────────────────────────────
@app.route("/run/<int:activity_id>")
def run_page(activity_id):
    act = db.get_activity(activity_id)
    if not act:
        return redirect(url_for("running"))
    intensity.annotate([act])
    return render_template("run.html", act=act)


@app.route("/api/runs/<int:activity_id>/detail")
def api_run_detail(activity_id):
    try:
        return jsonify({"ok": True, **run_detail.detail(activity_id, refresh=bool(request.args.get("refresh")))})
    except run_detail.RateLimited as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/api/predictions")
def api_predictions():
    """One distance: today's estimate with its sources, the weekly history and your PB."""
    import predict
    if (request.args.get("distance") or "Marathon") not in run_detail.PB_METRES:
        raise ValueError("Unknown distance")
    # Only distances that have a prediction at all
    est = predict.estimates({n: run_detail.PB_METRES[n] for n in run_detail.PB_DISTANCES})
    names = [n for n in run_detail.PB_DISTANCES if n in est]
    if not names:
        return jsonify({"ok": False, "error": "No distance has a prediction yet: connect Garmin, or add a race or parkrun."})
    name = request.args.get("distance") or "Marathon"
    if name not in names:            # e.g. a remembered distance that no longer has one
        name = "Marathon" if "Marathon" in names else names[0]
    metres = run_detail.PB_METRES[name]
    now = est.get(name)
    board = {b["name"]: b for b in run_detail.pbs()["pbs"]}
    pb = (board.get(name) or {}).get("best")
    # an upcoming race at this distance → its goal time, like the marathon tracker
    import plan
    event = goal = None
    for ev in sorted(db.get_events(include_past=False), key=lambda e: e["event_date"]):
        if ev["event_type"] == "race" and ev["event_date"] >= _date_cls.today().isoformat() \
                and abs(plan.race_distance(ev) - metres / 1000) / (metres / 1000) < 0.03:
            weeks = (_date_cls.fromisoformat(ev["event_date"][:10]) - _date_cls.today()).days // 7
            event = {"name": ev["name"], "date": ev["event_date"][:10], "weeks_to_go": weeks}
            gs = plan.goal_seconds(ev)
            goal = gs and {"seconds": gs}
            break
    notes = []
    if now:
        vals = [s["seconds"] for s in now["sources"]]
        if len(vals) > 1 and max(vals) - min(vals) > now["seconds"] * 0.05:
            notes.append(f"The sources disagree by {predict._hms(max(vals) - min(vals))} — the estimate is Garmin's; "
                         "the others are there to compare against.")
        if not any(s.get("key") == "races" for s in now["sources"]):
            notes.append("No race or time trial in the last 12 weeks. A parkrun or race at full effort is the best check "
                         "on Garmin's number: add it under Marathon, or call the run \"parkrun\" or \"race\" on Strava.")
    return jsonify({"ok": True, "distances": names, "distance": name, "metres": metres, "now": now,
                    "event": event, "goal": goal, "notes": notes,
                    "history": predict.history(name, metres, weeks=int(request.args.get("weeks", 26))),
                    "pb": pb and {"seconds": pb["elapsed_sec"], "date": pb["date"], "run": pb["run_name"], "run_id": pb["run_id"]}})


@app.route("/api/pbs")
def api_pbs():
    return jsonify({"ok": True, **run_detail.pbs()})


@app.route("/api/pbs/scan", methods=["POST"])
def api_pbs_scan():
    r = run_detail.backfill(full=True)
    return jsonify({"ok": True, **r, **run_detail.pbs()})


@app.route("/api/fitness")
def api_fitness():
    return jsonify({"ok": True, "fitness": fitness.latest(max_age_days=30), "vo2_history": fitness.vo2_history()})


@app.route("/api/shoes")
def api_shoes():
    return jsonify({"ok": True, "shoes": shoes.list_shoes(), "strava_can_write": shoes.strava_can_write(),
                    "issues": shoes.shoe_issue_counts(), "style": db.get_setting("shoe_style", "glow"),
                    "strava": strava.is_connected(), "garmin": garmin.is_connected(), "advice": _shoe_advice()})


def _shoe_advice():
    try:
        return shoes.advice()
    except Exception as e:
        print(f"[shoes] advice: {e}")
        return {"shoes": [], "notes": []}


@app.route("/api/shoes/style", methods=["POST"])
def api_shoe_style():
    style = _json_body().get("style")
    if style not in ("cutout", "white", "glow", "banner"):
        raise ValueError("Unknown style")
    db.set_setting("shoe_style", style)
    return jsonify({"ok": True, "style": style})


@app.route("/api/shoes/sync", methods=["POST"])
def api_shoes_sync():
    full = bool((request.get_json(silent=True) or {}).get("full"))
    return jsonify({"ok": True, **shoes.sync(full=full), "shoes": shoes.list_shoes(),
                    "issues": shoes.shoe_issue_counts()})


@app.route("/api/shoes/<int:shoe_id>", methods=["PATCH"])
def api_shoe_update(shoe_id):
    shoes.update_shoe(shoe_id, _json_body())
    return jsonify({"ok": True, "shoes": shoes.list_shoes()})


@app.route("/api/shoes/<int:shoe_id>/photo", methods=["POST", "DELETE"])
def api_shoe_photo(shoe_id):
    if request.method == "DELETE":
        shoes.remove_photo(shoe_id)
    elif request.files.get("photo"):
        shoes.photo_from_upload(shoe_id, request.files["photo"])
    else:
        shoes.photo_from_url(shoe_id, _json_body().get("url"))
    return jsonify({"ok": True, "shoes": shoes.list_shoes()})


@app.route("/shoe-photo/<path:name>")
def shoe_photo(name):
    from flask import send_from_directory
    return send_from_directory(shoes.PHOTO_DIR, name, max_age=86400)


@app.route("/api/activities/<int:activity_id>/shoe", methods=["POST"])
def api_activity_shoe(activity_id):
    shoe_id = _json_body().get("shoe_id")
    other = shoe_id == "other"
    res = shoes.set_run_shoe(activity_id, None if other or not shoe_id else int(shoe_id), other=other)
    ok = any(v == "ok" for v in res.values())
    return jsonify({"ok": ok, "results": res,
                    "error": None if ok else "; ".join(f"{k}: {v}" for k, v in res.items())})


@app.route("/api/activities/add", methods=["POST"])
def api_add_activity():
    data = _json_body()
    required = ("name", "date", "distance_km", "duration_sec")
    for field in required:
        if not data.get(field):
            return jsonify({"ok": False, "error": f"Missing field: {field}"}), 400

    try:
        distance_km = float(data["distance_km"])
        duration_sec = int(float(data["duration_sec"]))
        elevation_m = float(data.get("elevation_m") or 0)
        run_date = _date_cls.fromisoformat(str(data["date"])[:10]).isoformat()
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Distance, duration and elevation must be numbers, and date YYYY-MM-DD"}), 400
    if distance_km <= 0 or duration_sec <= 0:
        return jsonify({"ok": False, "error": "Distance and duration must be greater than zero"}), 400
    start_time = data.get("start_time") or None
    if start_time and not _valid_hhmm(str(start_time)[:5]):
        return jsonify({"ok": False, "error": "Start time must be HH:MM"}), 400

    db.upsert_activity({
        "strava_id": None,
        "name": str(data["name"]).strip() or "Run",
        "date": run_date,
        "distance_km": round(distance_km, 2),
        "duration_sec": duration_sec,
        "avg_pace_sec_km": int(duration_sec / distance_km),
        "elevation_m": elevation_m,
        "type": data.get("type", "Run"),
        "source": "manual",
        "start_time": str(start_time)[:5] if start_time else None,
    })
    return jsonify({"ok": True, "calendar": _reconcile_calendar()})


@app.route("/api/activities/<int:activity_id>", methods=["PATCH"])
def api_edit_activity(activity_id):
    """Edit a run; the linked Outlook event (if any) is updated to match."""
    if not db.get_activity(activity_id):
        return jsonify({"ok": False, "error": "Run not found"}), 404
    data = _json_body()
    fields = {}
    try:
        if "name" in data: fields["name"] = str(data["name"]).strip() or "Run"
        if "date" in data: fields["date"] = _date_cls.fromisoformat(str(data["date"])[:10]).isoformat()
        if "start_time" in data:
            fields["start_time"] = (data["start_time"] or None) and str(data["start_time"])[:5]
            if fields["start_time"] and not _valid_hhmm(fields["start_time"]):
                raise ValueError("start_time")
        if "distance_km" in data: fields["distance_km"] = round(float(data["distance_km"]), 2)
        if "duration_sec" in data: fields["duration_sec"] = int(float(data["duration_sec"]))
        if "elevation_m" in data: fields["elevation_m"] = float(data["elevation_m"] or 0)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid value"}), 400
    if fields.get("distance_km", 1) <= 0 or fields.get("duration_sec", 1) <= 0:
        return jsonify({"ok": False, "error": "Distance and duration must be greater than zero"}), 400
    db.update_activity(activity_id, fields)

    act = db.get_activity(activity_id)
    calendar = "not_linked"
    if outlook.is_connected():
        try:
            if act.get("outlook_event_id"):
                calendar = "updated" if outlook.sync_activity_to_event(act) else "event_missing"
            elif act.get("type") == "Run":
                calendar = outlook.reconcile_activity(act) or "not_linked"
        except Exception as e:
            return jsonify({"ok": True, "calendar": "error", "error": str(e)})
    return jsonify({"ok": True, "calendar": calendar})


@app.route("/api/stats")
def api_stats():
    days = int(request.args.get("days", 90))
    # Choose weekly vs monthly granularity
    if days > 180:
        weekly = db.get_monthly_stats(max(1, days // 30))
        chart_type = "monthly"
    else:
        n_weeks = max(4, days // 7)
        weekly = db.get_weekly_stats(n_weeks)
        chart_type = "weekly"
    return jsonify({
        "summary": db.get_summary_stats(),
        "period": db.get_stats_for_period(days),
        "weekly": weekly,
        "chart_type": chart_type,
        "monthly": db.get_monthly_stats(6),
        "pace_trend": db.get_pace_trend(min(days, 90)),
        "prs": db.get_personal_records(),
        "fiveK_trend": run_detail.five_k_trend() or db.get_5k_times(),
    })


@app.route("/api/training/summary")
def api_training_summary():
    from datetime import date, timedelta
    days = int(request.args.get("days", 30))
    runs = db.get_recent_runs(days=days)
    sessions_data = db.get_martial_arts_sessions(days=days)
    upcoming_events = db.get_events(include_past=False)

    total_km = round(sum(r["distance_km"] for r in runs), 1)
    run_count = len(runs)
    avg_weekly = round(total_km / (days / 7.0), 1) if total_km > 0 else 0

    parts = []

    if run_count > 0:
        s = "s" if run_count != 1 else ""
        parts.append(
            f"Over the past {days} days you've run {run_count} time{s}, "
            f"covering {total_km} km ({avg_weekly} km/week average)."
        )
        # Week-on-week trend
        today = date.today()
        this_week_km = sum(
            r["distance_km"] for r in runs
            if r["date"] >= (today - timedelta(days=7)).isoformat()
        )
        last_week_start = (today - timedelta(days=14)).isoformat()
        last_week_end = (today - timedelta(days=7)).isoformat()
        last_week_km = sum(
            r["distance_km"] for r in runs
            if last_week_start <= r["date"] < last_week_end
        )
        if last_week_km > 0:
            if this_week_km > last_week_km * 1.15:
                parts.append("Mileage is trending up — good momentum.")
            elif this_week_km < last_week_km * 0.6:
                parts.append("Mileage has dipped this week — consider an easy run to rebuild consistency.")
    else:
        parts.append(f"No runs recorded in the past {days} days.")

    past_today = date.today().isoformat()
    past_sessions = [s for s in sessions_data if s.get("session_date") <= past_today]
    if past_sessions:
        cal_names = list({s["calendar_name"] for s in past_sessions})
        ss = "s" if len(past_sessions) != 1 else ""
        parts.append(
            f"You've had {len(past_sessions)} martial arts session{ss} "
            f"({', '.join(cal_names)})."
        )

    if upcoming_events:
        ev = upcoming_events[0]  # Highest urgency
        today = date.today()
        days_away = (date.fromisoformat(ev["event_date"]) - today).days
        if days_away <= 7:
            advice = "Focus on rest and final sharpening — you're almost there."
        elif days_away <= 21:
            advice = "Peak phase — keep quality sessions in but protect recovery."
        elif days_away <= 56:
            advice = "Build specific fitness progressively over the coming weeks."
        else:
            advice = "Good base-building phase — prioritise consistency over intensity."
        parts.append(
            f"Top priority: '{ev['name']}' ({ev['event_type']}) in {days_away} day{'s' if days_away != 1 else ''}. {advice}"
        )

    text = " ".join(parts) if parts else "Start logging runs and sessions to see your training summary here."
    return jsonify({"summary": text})


@app.route("/api/garmin/sync/activities", methods=["POST"])
def api_garmin_sync_activities():
    try:
        added = garmin.sync_activities()
        return jsonify({"ok": True, "added": added,
                        "calendar": _reconcile_calendar(remove_missed=not strava.is_connected())})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/garmin/sync/wellness", methods=["POST"])
def api_garmin_sync_wellness():
    try:
        data = request.get_json(force=True, silent=True) or {}
        days = int(data.get("days", 30))
        added = garmin.sync_wellness(days=days)
        return jsonify({"ok": True, "added": added})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/garmin/wellness")
def api_garmin_wellness():
    days = int(request.args.get("days", 30))
    return jsonify({"wellness": db.get_wellness(days)})


@app.route("/api/suggestions")
def api_suggestions():
    for_date = request.args.get("date")
    result = sug.get_suggestions_with_context(for_date)
    day = _date_cls.fromisoformat(for_date) if for_date else _date_cls.today()
    if day == _date_cls.today():
        # already ran today → the card shows what you did, not a run still to do
        done = [a for a in db.get_activities_in_range(day.isoformat(), (day + timedelta(days=1)).isoformat())
                if "run" in (a.get("type") or "").lower()]
        if done:
            result["done_today"] = [{"id": a["id"], "name": a["name"], "distance_km": round(a["distance_km"], 2),
                                     "duration_sec": a["duration_sec"], "avg_pace_sec_km": a["avg_pace_sec_km"],
                                     "club_run": a.get("club_run"), "start_time": a.get("start_time")} for a in done]
            return jsonify(result)
    if day >= _date_cls.today() and result.get("suggestions"):
        top = result["suggestions"][0]
        cal_t = run_sync.calendar_time(day) if top.get("from_plan") else None
        if cal_t:
            top["start_time"] = cal_t
        try:
            result["clothing"] = weather.clothing(day, top)
        except Exception as e:
            print(f"[weather] {e}")
        try:
            result["shoe"] = shoes.suggest_for(day, result["suggestions"][0], result.get("clothing"))
        except Exception as e:
            print(f"[shoes] {e}")
    return jsonify(result)


@app.route("/api/settings/kit", methods=["POST"])
def api_set_kit():
    keys = _json_body().get("kit")
    if not isinstance(keys, list):
        return jsonify({"ok": False, "error": "kit must be a list"}), 400
    return jsonify({"ok": True, "kit": weather.set_kit([str(k) for k in keys])})


@app.route("/api/settings/gym-outlook", methods=["POST"])
def api_set_gym_outlook():
    gym_sync.set_enabled(bool(_json_body().get("enabled")))
    return jsonify({"ok": True, "enabled": gym_sync.enabled()})


@app.route("/api/settings/app-name", methods=["POST"])
def api_set_app_name():
    name = " ".join(str(_json_body().get("name") or "").split())[:40]
    if name and name != DEFAULT_APP_NAME:
        db.set_setting("app_name", name)
    else:
        db.delete_setting("app_name")
    return jsonify({"ok": True, "name": name or DEFAULT_APP_NAME})


@app.route("/api/settings/profile", methods=["POST"])
def api_set_profile():
    """Sex and date of birth: strength levels are rated for your weight, sex and age."""
    b = _json_body()
    sex = b.get("sex")
    if sex not in ("male", "female"):
        raise ValueError("Sex must be male or female")
    born = (b.get("birth_date") or "").strip()
    if born:
        d = _date_cls.fromisoformat(born)
        if not _date_cls(1900, 1, 1) < d < _date_cls.today():
            raise ValueError("That date of birth doesn't look right")
        db.set_setting("birth_date", born)
    else:
        db.delete_setting("birth_date")
    db.set_setting("sex", sex)
    return jsonify({"ok": True, **strength.profile()})


@app.route("/api/settings/location", methods=["POST"])
def api_set_location():
    name = str(_json_body().get("name") or "").strip()
    if not name:
        return jsonify({"ok": False, "error": "Enter a town or city"}), 400
    try:
        loc = weather.set_location(name)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception:
        return jsonify({"ok": False, "error": "Couldn't reach the weather service — check your connection"}), 502
    return jsonify({"ok": True, "location": loc})


@app.route("/api/week")
def api_week():
    """A week (Mon–Sun): runs, Muay Thai sessions (with attendance/rating),
    planned runs and Garmin wellness per day. ?start=YYYY-MM-DD picks the week."""
    from datetime import date, timedelta
    today = date.today()
    try:
        anchor = date.fromisoformat(request.args["start"]) if request.args.get("start") else today
    except ValueError:
        anchor = today
    monday = anchor - timedelta(days=anchor.weekday())
    end = monday + timedelta(days=7)
    days = [{"date": (monday + timedelta(days=i)).isoformat(), "runs": [], "mt": [], "planned": [],
             "wellness": None} for i in range(7)]
    by_date = {d["date"]: d for d in days}

    for r in db.get_activities_in_range(monday.isoformat(), end.isoformat()):
        if r.get("type") == "Run":
            r["load"], r["load_source"] = rd.run_load(r)
            by_date[r["date"]]["runs"].append(r)
    intensity.annotate([r for d in days for r in d["runs"]])
    for d in days:                         # the run's shape (warm-up, reps, recoveries) when its detail is cached
        for r in d["runs"]:
            try:
                c = run_detail._cached(r["id"])
                r["segments"] = run_detail.segments(c.get("stream"), by_time=run_detail.is_treadmill(r, c), duration_sec=r.get("duration_sec")) if c else []
            except Exception:
                r["segments"] = []

    for w in db.get_wellness_range(monday.isoformat(), end.isoformat()):
        by_date[w["date"]]["wellness"] = w

    # Sessions already in the tracker (past), with attendance assumptions
    sessions = {}
    try:
        lookback = max(8, (today - monday).days + 8)
        for s in sess.get_sessions_with_assumptions(days=lookback):
            if s["session_date"] in by_date and not s.get("away"):     # away from home: not shown
                sessions[s["event_id"]] = s
    except Exception:
        pass

    # Outlook: scheduled sessions not yet in the tracker, and planned runs
    if outlook.is_connected():
        tracked = {c["calendar_name"] for c in db.get_tracked_session_calendars()}
        linked = db.get_linked_outlook_event_ids()
        try:
            for ev in outlook.get_events_in_range(monday.isoformat(), end.isoformat()):
                start = (ev.get("start") or {}).get("dateTime") or ""
                if ev.get("isAllDay") or start[:10] not in by_date:
                    continue
                endt = (ev.get("end") or {}).get("dateTime") or start
                mins = None
                try:
                    from datetime import datetime as _dt
                    mins = int((_dt.fromisoformat(endt[:19]) - _dt.fromisoformat(start[:19])).total_seconds() // 60)
                except Exception:
                    pass
                cal = ev.get("_calendar") or ""
                past_day = start[:10] < today.isoformat()
                if (cal in tracked or outlook.is_locked_calendar(cal)) and away.hides(start[:10], cal):
                    continue                  # away from home: club classes and club runs aren't happening
                if outlook.is_club_run(ev):
                    # missed club runs aren't shown: past days, or today once it ended 2 h+ ago with no run
                    gone = past_day or (start[:10] == today.isoformat() and endt[11:16]
                                        and endt[11:16] < (_dt_now() - timedelta(hours=2)).strftime("%H:%M"))
                    if ev["id"] not in linked and not gone:
                        by_date[start[:10]]["planned"].append({
                            "event_id": ev["id"], "title": ev.get("subject"), "time": start[11:16],
                            "duration_min": mins, "calendar": cal, "club": True})
                elif cal in tracked or outlook.is_locked_calendar(cal):
                    dup = any(x["session_date"] == start[:10] and x.get("session_time") == start[11:16]
                              and x.get("calendar_name") == cal for x in sessions.values())
                    if ev["id"] not in sessions and not dup:
                        sessions[ev["id"]] = {
                            "event_id": ev["id"], "account_id": ev.get("_account_id"), "calendar_name": cal,
                            "title": ev.get("subject"), "session_date": start[:10], "session_time": start[11:16],
                            "duration_min": mins, "attended": None, "rating": None,
                            "assumed_attended": None, "assumed_rating": None, "re_score": None, "recovery_label": None,
                        }
                elif (outlook.is_run_event(ev) and ev["id"] not in linked and not past_day
                      and not (ev.get("subject") or "").startswith("✅")):
                    by_date[start[:10]]["planned"].append({
                        "event_id": ev["id"], "title": ev.get("subject"), "time": start[11:16],
                        "duration_min": mins, "calendar": cal})
        except Exception:
            pass

    # A planned run with a run that day within 2 h is done, even before sync links them
    def _mins(t):
        return int(t[:2]) * 60 + int(t[3:5]) if t and len(t) >= 5 else None
    for d in days:
        if not d["planned"] or not d["runs"]:
            continue
        keep = []
        used = set()
        for p in d["planned"]:
            pm = _mins(p.get("time"))
            match = next((r for r in d["runs"] if r["id"] not in used and pm is not None
                          and _mins(r.get("start_time")) is not None and abs(_mins(r["start_time"]) - pm) <= 120), None)
            if match:
                used.add(match["id"])
            else:
                keep.append(p)
        d["planned"] = keep

    for s in sessions.values():
        d = by_date.get(s["session_date"])
        if d is None:
            continue
        past = s["session_date"] <= today.isoformat()
        attended = s["attended"] if s.get("attended") is not None else s.get("assumed_attended")
        kind = db.session_kind_for(s.get("calendar_name")) or "muaythai"
        d["mt"].append({
            "kind": kind, "kind_label": db.SESSION_KINDS[kind]["label"], "icon": db.SESSION_KINDS[kind]["icon"],
            "event_id": s["event_id"], "account_id": s.get("account_id"), "calendar_name": s.get("calendar_name"),
            "title": s.get("title"), "time": s.get("session_time"), "duration_min": s.get("duration_min"),
            "attended": s.get("attended"), "rating": s.get("rating"),
            "assumed_attended": s.get("assumed_attended"), "assumed_rating": s.get("assumed_rating"),
            "re_score": s.get("re_score"), "recovery_label": s.get("recovery_label"),
            "past": past, "counted": bool(past and attended),
        })
    for d in days:
        d["mt"].sort(key=lambda m: m.get("time") or "")
        d["runs"].sort(key=lambda r: r.get("start_time") or "")

    plan_summary = None
    try:
        import plan as _plan
        wp = _plan.week_plan(monday)
        if wp:
            by_plan = {x["date"]: x for x in wp.pop("days")}
            prev_shoe = None      # first future day: your last actual run; then the plan's own picks
            for d in days:
                x = by_plan.get(d["date"], {})
                d["plan"] = x.get("workout")
                d["plan_rest"] = x.get("rest", False)
                d["plan_strength"] = x.get("strength")
                d["plan_sport"] = x.get("sport") or []   # the sport plugin's sessions (e.g. swims, rides)
                if d["plan"] and d["date"] >= _date_cls.today().isoformat():
                    cal_t = next((x["time"] for x in d["planned"] if not x.get("club") and x.get("time")), None)
                    if cal_t and not d["plan"].get("club"):
                        d["plan"] = {**d["plan"], "start_time": cal_t}     # you run it when your calendar says
                    try:
                        d["plan_clothing"] = weather.clothing(_date_cls.fromisoformat(d["date"]), d["plan"])
                    except Exception as e:
                        print(f"[weather] {e}")
                    try:
                        d["plan_shoe"] = shoes.suggest_for(_date_cls.fromisoformat(d["date"]), d["plan"],
                                                           d.get("plan_clothing"), prev_shoe)
                        prev_shoe = (d["plan_shoe"] or {}).get("shoe_id") or 0
                    except Exception as e:
                        print(f"[shoes] {e}")
                elif d["date"] >= _date_cls.today().isoformat():
                    prev_shoe = 0     # no run that day: every pair has had a rest
            plan_summary = wp
    except Exception as e:
        print(f"[plan] {e}")

    for u in life.uni_events(monday, end):
        if u["date"] in by_date:
            by_date[u["date"]].setdefault("uni", []).append(u)
    for d in days:
        d.setdefault("uni", [])

    target = int(db.get_setting("runs_per_week", "5") or 5)
    totals = None
    if monday <= today:
        try:
            import review
            totals = review.week_totals(monday)
        except Exception as e:
            print(f"[week] totals: {e}")
    return jsonify({
        "plan": plan_summary, "totals": totals, "gyms": [g["name"] for g in gyms.get_gyms()],
        "days": days, "today": today.isoformat(), "start": monday.isoformat(),
        "is_current": monday <= today < end,
        "run_target": target, "runs_done": sum(len(d["runs"]) for d in days),
        "km": round(sum(r["distance_km"] for d in days for r in d["runs"]), 1),
        "mt_count": sum(1 for d in days for m in d["mt"] if m["counted"]),
        "session_counts": {k: sum(1 for d in days for m in d["mt"] if m["counted"] and m["kind"] == k)
                           for k in db.SESSION_KINDS},
        "kinds": db.SESSION_KINDS,
        "class_calendars": {c["calendar_name"]: db.session_kind_for(c["calendar_name"]) or "muaythai"
                            for c in db.get_tracked_session_calendars()},
    })


@app.route("/api/sessions/pending")
def api_sessions_pending():
    """Past sessions (last 10 days) you haven't confirmed, or went to but haven't rated."""
    from datetime import date, timedelta
    today = date.today().isoformat()
    since = (date.today() - timedelta(days=10)).isoformat()
    cal_stats = db.get_session_manual_stats()
    out = []
    try:
        for s in sess.get_sessions_with_assumptions(days=11):
            if not (since <= s["session_date"] <= today):
                continue
            if s["session_date"] == today and (s.get("session_time") or "00:00") > __import__("datetime").datetime.now().strftime("%H:%M"):
                continue   # later today
            unconfirmed = s.get("attended") is None
            unrated = s.get("attended") == 1 and s.get("rating") is None
            if unconfirmed or unrated:
                kind = db.session_kind_for(s.get("calendar_name")) or "muaythai"
                stats = cal_stats.get(s.get("calendar_name"), {})
                out.append({
                    "event_id": s["event_id"], "account_id": s.get("account_id"), "calendar_name": s.get("calendar_name"),
                    "title": s.get("title"), "date": s["session_date"], "time": s.get("session_time"),
                    "duration_min": s.get("duration_min"), "attended": s.get("attended"),
                    "assumed_attended": s.get("assumed_attended"), "assumed_rating": s.get("assumed_rating"),
                    "kind": kind, "icon": db.SESSION_KINDS[kind]["icon"],
                    "attendance_rate": stats.get("attendance_rate"),
                    "manually_set": stats.get("manually_set", 0),
                })
    except Exception:
        pass
    # Sessions in Outlook that haven't reached the tracker yet
    if outlook.is_connected():
        try:
            from datetime import datetime as _dt
            known = {(x["date"], x.get("time"), x.get("calendar_name")) for x in out}
            tracked_rows = db.get_martial_arts_sessions(days=11)
            tracked_ids = {s["event_id"] for s in tracked_rows}
            known |= {(s["session_date"], s.get("session_time"), s.get("calendar_name")) for s in tracked_rows}
            now = _dt.now().strftime("%Y-%m-%dT%H:%M")
            for ev in outlook.get_events_in_range(since, (date.today() + timedelta(days=1)).isoformat()):
                start = (ev.get("start") or {}).get("dateTime") or ""
                cal = ev.get("_calendar") or ""
                kind = db.session_kind_for(cal)
                if (not kind or ev.get("isAllDay") or start[:16] > now or ev["id"] in tracked_ids
                        or outlook.is_run_title(ev.get("subject"))
                        or (start[:10], start[11:16], cal) in known):
                    continue
                endt = (ev.get("end") or {}).get("dateTime") or start
                mins = int((_dt.fromisoformat(endt[:19]) - _dt.fromisoformat(start[:19])).total_seconds() // 60)
                stats = cal_stats.get(cal, {})
                out.append({"event_id": ev["id"], "account_id": ev.get("_account_id"), "calendar_name": cal,
                            "title": ev.get("subject"), "date": start[:10], "time": start[11:16], "duration_min": mins,
                            "attended": None, "assumed_attended": None, "assumed_rating": None,
                            "kind": kind, "icon": db.SESSION_KINDS[kind]["icon"],
                            "attendance_rate": stats.get("attendance_rate"),
                            "manually_set": stats.get("manually_set", 0)})
        except Exception as e:
            print(f"[pending] {e}")
    out.sort(key=lambda x: (x["date"], x.get("time") or ""), reverse=True)
    return jsonify({"pending": out})


# ── Life: injuries, weight, balance ───────────────────────────────────────────

@app.route("/api/injuries")
def api_injuries():
    return jsonify({**life.injury_status(), "body_parts": life.BODY_PARTS})


@app.route("/api/injuries", methods=["POST"])
def api_injuries_add():
    data = _json_body()
    part = (data.get("body_part") or "").strip()
    if not part:
        return jsonify({"ok": False, "error": "Pick a body part"}), 400
    pain = max(0, min(10, int(data.get("pain", 3))))
    iid = db.add_injury(part, (data.get("side") or "").strip() or None, pain, (data.get("notes") or "").strip())
    return jsonify({"ok": True, "id": iid})


@app.route("/api/injuries/<int:injury_id>/check", methods=["POST"])
def api_injuries_check(injury_id):
    pain = max(0, min(10, int(_json_body().get("pain", 0))))
    db.check_injury(injury_id, pain)
    return jsonify({"ok": True})


@app.route("/api/injuries/<int:injury_id>/resolve", methods=["POST"])
def api_injuries_resolve(injury_id):
    db.resolve_injury(injury_id)
    return jsonify({"ok": True})


@app.route("/api/injuries/<int:injury_id>", methods=["DELETE"])
def api_injuries_delete(injury_id):
    db.delete_injury(injury_id)
    return jsonify({"ok": True})


@app.route("/api/weight")
def api_weight():
    return jsonify(life.weight_status())


@app.route("/api/events/<int:event_id>/target-weight", methods=["POST"])
def api_event_target_weight(event_id):
    data = _json_body()
    kg = data.get("target_weight_kg")
    weigh_in = data.get("weigh_in") if data.get("weigh_in") in ("day_before", "day_of") else None
    t = (data.get("weigh_in_time") or "").strip()[:5] or None
    db.set_event_target_weight(event_id, float(kg) if kg not in (None, "") else None, weigh_in, t)
    return jsonify({"ok": True})


@app.route("/api/sleep")
def api_sleep():
    return jsonify(life.sleep_report(max(7, min(30, int(request.args.get("nights", 14))))))


@app.route("/api/events/<int:event_id>/goal", methods=["POST"])
def api_event_goal(event_id):
    raw = (_json_body().get("goal_time") or "").strip()
    if raw:
        parts = raw.split(":")
        if not (2 <= len(parts) <= 3 and all(x.isdigit() for x in parts)):
            return jsonify({"ok": False, "error": "Use h:mm or h:mm:ss, e.g. 3:36"}), 400
        h, m, sec = (int(parts[0]), int(parts[1]), int(parts[2]) if len(parts) == 3 else 0)
        raw = f"{h}:{m:02d}:{sec:02d}"
    db.set_event_goal_time(event_id, raw or None)
    return jsonify({"ok": True, "goal_time": raw or None})


@app.route("/api/balance")
def api_balance():
    weeks = max(1, min(26, int(request.args.get("weeks", 8))))
    return jsonify({"weeks": life.balance(weeks), "sleep": life.sleep_consistency()})


@app.route("/api/loads")
def api_loads():
    """Relative effort per day (runs, and classes + gym), for timelines."""
    days = max(7, min(365, int(request.args.get("days", 84))))
    return jsonify({"ok": True, "days": rd.daily_loads(days)})


@app.route("/api/readiness")
def api_readiness():
    result = rd.get_readiness()
    result["hr"] = rd.hr_profile()
    return jsonify(result)


@app.route("/api/settings/goal", methods=["POST"])
def api_set_goal():
    data = _json_body()
    goal = data.get("goal_type", "general")
    if goal not in ("general", "5k", "10k", "half", "full"):
        return jsonify({"ok": False, "error": "Invalid goal"}), 400
    db.set_setting("goal_type", goal)
    return jsonify({"ok": True})


@app.route("/api/marathon")
def api_marathon():
    return jsonify({"ok": True, **marathon.status()})


@app.route("/api/marathon/results", methods=["POST"])
def api_marathon_add_result():
    """Add a race / parkrun / time trial: {date, name, distance_km, time: "h:mm:ss" or "mm:ss"}."""
    data = _json_body()
    parts = [float(p) for p in str(data["time"]).strip().split(":")]
    if not 2 <= len(parts) <= 3:
        return jsonify({"ok": False, "error": "Time must be mm:ss or h:mm:ss"}), 400
    secs = parts[0] * 3600 + parts[1] * 60 + parts[2] if len(parts) == 3 else parts[0] * 60 + parts[1]
    day = _date_cls.fromisoformat(str(data.get("date") or _date_cls.today().isoformat())[:10])
    if day > _date_cls.today():
        return jsonify({"ok": False, "error": "That date is in the future"}), 400
    try:
        marathon.add_result(day.isoformat(), str(data.get("name") or "").strip()[:80], float(data["distance_km"]), secs)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    return jsonify({"ok": True})


@app.route("/api/marathon/strava", methods=["POST"])
def api_marathon_strava():
    """Strava's marathon prediction, typed in: {time: "h:mm:ss"} or {time: ""} to clear."""
    t = str(_json_body().get("time") or "").strip()
    if not t:
        marathon.set_strava_prediction(None)
        return jsonify({"ok": True})
    parts = [float(x) for x in t.split(":")]
    if len(parts) != 3:
        return jsonify({"ok": False, "error": "Use h:mm:ss, e.g. 4:15:06"}), 400
    try:
        marathon.set_strava_prediction(parts[0] * 3600 + parts[1] * 60 + parts[2])
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    return jsonify({"ok": True})


@app.route("/api/marathon/results/<int:rid>", methods=["DELETE"])
def api_marathon_delete_result(rid):
    marathon.delete_result(rid)
    return jsonify({"ok": True})


# ── Strength ──────────────────────────────────────────────────────────────────

@app.route("/api/strength")
def api_strength():
    days = max(30, min(730, int(request.args.get("days", 120))))
    sets = strength.get_sets(days=365)
    names = {k: v[0] for k, v in strength.LIFTS.items()}
    by_day = {}
    for st in sets:
        by_day.setdefault(st["date"], []).append({**st, "name": names.get(st["lift_key"], st["lift_key"])})
    return jsonify({"ok": True, **strength.ratings(days), "muscles": strength.MUSCLES,
                    "levels": strength.LEVELS, "log": [{"date": d, "sets": v} for d, v in list(by_day.items())[:40]],
                    "catalog": strength.lift_catalog(), "lifter_name": db.get_setting("lifter_name", ""),
                    "targets": strength.targets(days),
                    "hevy": {"connected": hevy.is_connected(), "last_sync": db.get_setting("hevy_last_sync", ""),
                             "csv_last": db.get_setting("hevy_csv_last", ""),
                             "unknown": json.loads(db.get_setting("hevy_unknown", "[]") or "[]")}})


@app.route("/api/hevy/key", methods=["POST", "DELETE"])
def api_hevy_key():
    if request.method == "DELETE":
        hevy.disconnect()
        return jsonify({"ok": True})
    try:
        hevy.connect(_json_body().get("key"))
    except RuntimeError as e:
        return jsonify({"ok": False, "error": str(e)})
    return jsonify({"ok": True, **hevy.sync(full=True)})


@app.route("/api/settings/meal-reminders", methods=["POST"])
def api_set_meal_reminders():
    db.set_setting("meal_reminders", "1" if _json_body().get("enabled") else "0")
    return jsonify({"ok": True})


def _dt_now():
    from datetime import datetime as _dt
    return _dt.now()


@app.route("/api/uni")
def api_uni():
    """Events → Exams & revision: university, this period, the next diet, exams and revision progress."""
    import study
    import uni
    return jsonify({"ok": True, "university": uni.university(), "universities": {k: v["name"] for k, v in uni.CALENDARS.items()},
                    "period": uni.period(_date_cls.today()), "next_diet": uni.next_diet(), "periods": uni.periods(),
                    "exams": study.overview(), "repo": study.repo(),
                    "notes_read_at": json.loads(db.get_setting("study_repo_cache", "{}") or "{}").get("read_at")})


@app.route("/api/uni/exams", methods=["POST"])
def api_uni_add_exam():
    import uni
    b = _json_body()
    uni.add_exam(b["date"], b.get("time"), b.get("course", ""), b.get("code", ""), b.get("place", ""))
    return jsonify({"ok": True})


@app.route("/api/uni/exams/<eid>", methods=["DELETE"])
def api_uni_remove_exam(eid):
    import uni
    uni.remove_exam(eid)
    return jsonify({"ok": True})


@app.route("/api/uni/topic", methods=["POST"])
def api_uni_topic():
    import study
    b = _json_body()
    study.tick(b["course"], b["topic"], bool(b.get("done", True)))
    return jsonify({"ok": True})


@app.route("/api/uni/settings", methods=["POST"])
def api_uni_settings():
    """University, notes repo, GitHub token (kept like your other logins), revision blocks on/off."""
    import study
    import uni
    b = _json_body()
    if "university" in b:
        if b["university"] and b["university"] not in uni.CALENDARS:
            raise ValueError("Unknown university")
        db.set_setting("university", b["university"] or "")
    if "repo" in b:
        db.set_setting("study_repo", (b["repo"] or "").strip())
    if b.get("token"):
        db.set_setting("github_token", b["token"].strip())
    if b.get("clear_token"):
        db.delete_setting("github_token")
    if "revision_blocks" in b:
        db.set_setting("revision_blocks", "1" if b["revision_blocks"] else "0")
    out = {"ok": True}
    if study.repo() and ("repo" in b or b.get("token") or b.get("refresh")):
        try:
            c = study.refresh(force=True)
            out["courses"] = {k: len(v) for k, v in (c or {}).get("courses", {}).items()}
        except Exception as e:
            out = {"ok": False, "error": str(e)}
    return jsonify(out)


@app.route("/api/runs/<int:aid>/name", methods=["POST"])
def api_rename_run(aid):
    """Rename a run on Strava and Garmin (and here); the app won't auto-rename it after this."""
    r = names.rename(aid, _json_body().get("name"))
    if not r["renamed"]:
        return jsonify({"ok": False, "error": "; ".join(r["errors"]) or "Not on Strava or Garmin"})
    return jsonify({"ok": True, **r})


@app.route("/api/briefing")
def api_briefing():
    import briefing
    return jsonify({"ok": True, **briefing.build()})


@app.route("/api/places", methods=["GET", "POST"])
def api_places():
    """Your places (for bike leave-by times). POST {places: [{name, address, words}]} geocodes new addresses."""
    import places
    if request.method == "POST":
        places.set_places(_json_body().get("places") or [])
    return jsonify({"ok": True, "places": [{k: p[k] for k in ("name", "address", "words")} for p in places.get()]})


@app.route("/api/settings/lift-days", methods=["POST"])
def api_set_lift_days():
    """{"main": [weekday], "backup": [weekday]} you lift on; the plan and Outlook gym events follow."""
    b = _json_body()
    clean = lambda v: sorted({int(d) for d in (v or []) if 0 <= int(d) <= 6})
    db.set_setting("lift_days", json.dumps({"main": clean(b.get("main")), "backup": clean(b.get("backup"))}))
    try:
        if outlook.is_connected() and gym_sync.enabled():
            outlook.clear_events_cache()
            gym_sync.sync()
    except Exception as e:
        print(f"[lift days] {e}")
    return jsonify({"ok": True})


@app.route("/api/settings/gyms", methods=["GET", "POST"])
def api_gyms():
    if request.method == "POST":
        gyms.set_gyms(_json_body().get("gyms") or [])
    return jsonify({"ok": True, "gyms": gyms.get_gyms(), "equipment": gyms.EQUIPMENT})


@app.route("/api/pacing")
def api_pacing():
    import pacing
    return jsonify(pacing.for_target(request.args.get("target", "goal")))


@app.route("/api/analysis")
def api_analysis():
    import analysis
    return jsonify({"ok": True, "zones": analysis.zones(int(request.args.get("weeks", 12))),
                    "form": analysis.form(int(request.args.get("form_weeks", 26))), "mix": analysis.mix(), "junk": analysis.junk()})


@app.route("/api/plan/choice", methods=["POST", "DELETE"])
def api_plan_choice():
    """Pick a different run for a day (by suggestion type), or DELETE to go back to the plan.
    Your Outlook run event for that day follows."""
    import plan
    b = _json_body() if request.method == "POST" else {}
    day = b.get("date") or request.args.get("date")
    d = _date_cls.fromisoformat(day)
    if d < _date_cls.today():
        raise ValueError("Can't change a past day")
    if request.method == "DELETE":
        plan.set_run_choice(day, None)
    else:
        pick = next((x for x in sug.get_suggestions_with_context(day)["suggestions"] if x["type"] == b.get("type")), None)
        if not pick:
            raise ValueError("That run isn't one of the options for this day")
        plan.set_run_choice(day, pick)
    cal = {}
    if outlook.is_connected():
        outlook.clear_events_cache()
        try:
            cal = run_sync.sync(only_day=day)
        except Exception as e:
            cal = {"errors": [str(e)]}
    return jsonify({"ok": True, "calendar": cal})


@app.route("/api/recovery", methods=["GET", "POST"])
def api_recovery():
    """GET: the "consider swapping" prompt (or null). POST {day, option}: easy / move / light / dismiss."""
    import recovery
    if request.method == "POST":
        b = _json_body()
        resync = recovery.accept(b["day"], b["option"])
        if outlook.is_connected() and resync:
            outlook.clear_events_cache()
            try:
                for d in resync:
                    if d == "gym":
                        gym_sync.sync()
                    else:
                        run_sync.sync(only_day=d)
            except Exception as e:
                print(f"[recovery] {e}")
        return jsonify({"ok": True})
    return jsonify({"ok": True, "prompt": recovery.prompt()})


@app.route("/api/settings/plan-outlook", methods=["POST"])
def api_settings_plan_outlook():
    run_sync.set_enabled(bool(_json_body().get("enabled")))
    return jsonify({"ok": True, "enabled": run_sync.enabled()})


@app.route("/api/away", methods=["GET", "POST"])
def api_away():
    """Away periods ({start, end, place}); POST adds one and declines those classes in Outlook."""
    if request.method == "POST":
        b = _json_body()
        away.add(b["start"], b["end"], b.get("place") or "London", gym=b.get("gym") or None)
        if outlook.is_connected():
            try:
                away.decline_events()
            except Exception as e:
                print(f"[away] {e}")
    import trains as _trains
    return jsonify({"ok": True, "periods": away.periods(), "read_mail": db.get_setting("outlook_mail", "0") == "1",
                    "home_station": _trains.home(),
                    "class_calendars": sorted(c["calendar_name"] for c in db.get_tracked_session_calendars())})


@app.route("/api/away/<pid>/calendars", methods=["POST"])
def api_away_calendars(pid):
    away.set_calendars(pid, _json_body().get("calendars") or [])
    return jsonify({"ok": True, "periods": away.periods()})


@app.route("/api/away/<pid>", methods=["DELETE"])
def api_away_delete(pid):
    away.remove(pid)
    return jsonify({"ok": True, "periods": away.periods()})


@app.route("/api/trains/sync", methods=["POST"])
def api_trains_sync():
    """Read your Trainline emails now: trains into Outlook, away dates, then decline those classes."""
    import trains as _trains
    b = _json_body()
    if b.get("home_station") is not None:
        db.set_setting("home_station", (b["home_station"] or "").strip()[:40] or "Edinburgh")
    outlook.clear_events_cache()
    r = _trains.sync()
    try:
        r["declined"] = away.decline_events()
    except Exception as e:
        r["errors"].append(str(e)[:80])
    return jsonify({"ok": True, **r})


@app.route("/api/settings/read-mail", methods=["POST"])
def api_settings_read_mail():
    """Turn reading Trainline emails on/off. On needs Mail.Read: reconnect Outlook to approve it."""
    db.set_setting("outlook_mail", "1" if _json_body().get("enabled") else "0")
    return jsonify({"ok": True, "reconnect_url": "/auth/outlook" if db.get_setting("outlook_mail") == "1" else None})


@app.route("/api/settings/run-finish-by", methods=["POST"])
def api_settings_run_finish_by():
    import re
    raw = _json_body().get("finish_by") or {}
    clean = {int(k): v for k, v in raw.items() if str(k).isdigit() and 0 <= int(k) <= 6 and re.fullmatch(r"\d{2}:\d{2}", v or "")}
    run_sync.set_finish_by(clean)
    cal = {}
    if outlook.is_connected():
        outlook.clear_events_cache()
        try:
            cal = run_sync.sync()
        except Exception as e:
            cal = {"errors": [str(e)]}
    return jsonify({"ok": True, "finish_by": run_sync.finish_by(), "calendar": cal})


@app.route("/api/strength/options")
def api_strength_options():
    """Strength sessions you could do on a day with none planned (A, B, a short one)."""
    import plan
    day = request.args.get("date") or _date_cls.today().isoformat()
    d = _date_cls.fromisoformat(day)
    wp = plan.week_plan(d) or {}
    by = {x["date"]: x for x in wp.get("days", [])}
    nxt = (d + timedelta(days=1)).isoformat()
    return jsonify({"ok": True, **strength_plan.options(day, by.get(day), by.get(nxt))})


@app.route("/api/strength/choice", methods=["POST", "DELETE"])
def api_strength_choice():
    """Add a strength session to a day ({date, kind: A|B, light}), or DELETE ?date= to undo.
    The plan moves that session there and Outlook follows on the next gym sync."""
    b = _json_body() if request.method == "POST" else {}
    day = b.get("date") or request.args.get("date")
    if _date_cls.fromisoformat(day) < _date_cls.today():
        raise ValueError("Can't change a past day")
    if request.method == "DELETE":
        strength_plan.set_choice(day, None)
    else:
        if b.get("kind") not in ("A", "B"):
            raise ValueError("kind must be A or B")
        strength_plan.set_choice(day, b["kind"], bool(b.get("light")))
    cal = {}
    if outlook.is_connected() and gym_sync.enabled():
        outlook.clear_events_cache()
        try:
            cal = gym_sync.sync()
        except Exception as e:
            cal = {"errors": [str(e)]}
    return jsonify({"ok": True, "calendar": cal})


@app.route("/api/strength/gym", methods=["POST"])
def api_strength_gym():
    b = _json_body()
    day, kind = b["date"], b["kind"]
    _date_cls.fromisoformat(day)
    if kind not in ("A", "B"):
        raise ValueError("kind must be A or B")
    gyms.set_choice(day, kind, b.get("gym") or "")
    outlook.clear_events_cache()
    return jsonify({"ok": True})


@app.route("/api/hevy/push-plan", methods=["POST"])
def api_hevy_push_plan():
    hevy.set_push_enabled(bool(_json_body().get("on")))
    return jsonify({"ok": True, "on": hevy.push_enabled()})


@app.route("/api/strength/import", methods=["POST"])
def api_strength_import():
    """Paste text from Notes. preview=true parses without saving."""
    data = _json_body()
    text = str(data.get("text") or "")
    if not text.strip():
        return jsonify({"ok": False, "error": "Paste some workout notes first"}), 400
    day = _date_cls.fromisoformat(str(data["date"])[:10]) if data.get("date") else None
    person = str(data.get("person") or "").strip() or None
    if person:
        db.set_setting("lifter_name", person)
    rows, skipped = strength.parse_text(text, default_date=day, person=person)
    names = {k: v[0] for k, v in strength.LIFTS.items()}
    preview = [{**r, "name": names[r["lift"]]} for r in rows]
    if data.get("preview"):
        return jsonify({"ok": True, "rows": preview, "skipped": skipped})
    added = strength.add_sets(rows, source="notes")
    return jsonify({"ok": True, "added": added, "duplicates": len(rows) - added, "skipped": skipped})


@app.route("/api/strength/import-csv", methods=["POST"])
def api_strength_import_csv():
    """Upload a Hevy or Strong CSV export."""
    f = request.files.get("file")
    if not f:
        return jsonify({"ok": False, "error": "Choose a CSV file"}), 400
    text = f.read().decode("utf-8-sig", errors="replace")
    try:
        rows, unknown, fmt = strength.parse_csv(text)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    if fmt == "hevy":
        import hevy_strava
        hevy_strava.drop_days(sorted({r["date"] for r in rows}))    # the CSV is the full record for its days
    added = strength.add_sets(rows, source=fmt)
    out = {}
    if fmt == "hevy":
        db.set_setting("hevy_csv_last", _date_cls.today().isoformat())
        strength.save_workouts(strength.workouts_from_csv(text))
        if outlook.is_connected():
            try:
                out["outlook"] = gym_sync.sync_done()
            except Exception as e:
                out["outlook"] = {"errors": [str(e)]}
    return jsonify({"ok": True, "format": fmt, "added": added, "duplicates": len(rows) - added, "unknown": unknown, **out})


@app.route("/api/strength/sets", methods=["POST"])
def api_strength_add_set():
    data = _json_body()
    key = str(data["lift"])
    if key not in strength.LIFTS:
        return jsonify({"ok": False, "error": "Unknown lift"}), 400
    row = {"date": _date_cls.fromisoformat(str(data.get("date") or _date_cls.today().isoformat())[:10]).isoformat(),
           "lift": key, "weight_kg": max(0.0, float(data.get("weight_kg") or 0)), "reps": int(data["reps"]),
           "sets": max(1, int(data.get("sets") or 1))}
    if not 0 < row["reps"] <= 50:
        return jsonify({"ok": False, "error": "Reps must be 1–50"}), 400
    row["raw"] = f"manual:{row['date']}:{key}:{row['weight_kg']}:{row['reps']}:{row['sets']}"
    added = strength.add_sets([row])
    return jsonify({"ok": True, "added": added})


@app.route("/api/strength/sets/<int:set_id>", methods=["DELETE"])
def api_strength_delete_set(set_id):
    strength.delete_set(set_id)
    return jsonify({"ok": True})


def _current_long_run():
    """This week's long run from your set start (for the Settings field), or None when automatic."""
    import plan
    a = plan.long_run_start()
    if not a:
        return None
    monday = _date_cls.today() - timedelta(days=_date_cls.today().weekday())
    ev = plan.target_event()
    return plan._anchored_long(monday, plan.race_distance(ev) if ev else 42.2, None, a["km"])


@app.route("/api/settings/long-run", methods=["POST"])
def api_set_long_run():
    """The long run you want this week; the plan builds from it (plan._anchored_long). Empty = automatic."""
    import plan
    km = _json_body().get("km")
    if km in (None, "", 0):
        db.delete_setting("long_run_start")
        return jsonify({"ok": True, "km": None})
    km = float(km)
    if not 3 <= km <= 45:
        raise ValueError("Long run should be 3–45 km")
    monday = _date_cls.today() - timedelta(days=_date_cls.today().weekday())
    db.set_setting("long_run_start", json.dumps({"km": km, "monday": monday.isoformat()}))
    try:
        if outlook.is_connected():
            outlook.clear_events_cache()
            run_sync.sync()
    except Exception as e:
        print(f"[long run] {e}")
    return jsonify({"ok": True, "km": km})


@app.route("/api/settings/style", methods=["POST"])
def api_set_style():
    key = str(_json_body().get("style", ""))
    if key not in training_style.STYLES:
        return jsonify({"ok": False, "error": "Invalid training style"}), 400
    training_style.set_style(key)
    return jsonify({"ok": True, "style": training_style.current()})


# ── Events (fight/race goals) API ─────────────────────────────────────────────

@app.route("/api/events/sync", methods=["POST"])
def api_events_sync():
    try:
        return jsonify({"ok": True, **events_sync.sync_events(force=True)})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/events", methods=["GET"])
def api_events_list():
    include_past = request.args.get("include_past", "false").lower() == "true"
    return jsonify({"events": db.get_events(include_past=include_past)})


@app.route("/api/events", methods=["POST"])
def api_events_create():
    data = _json_body()
    for field in ("name", "event_date", "event_type", "priority"):
        if not data.get(field) and data.get(field) != 0:
            return jsonify({"ok": False, "error": f"Missing field: {field}"}), 400
    priority = max(1, min(10, int(data["priority"])))
    event_id = db.upsert_event(
        name=data["name"],
        event_date=data["event_date"],
        event_type=data["event_type"],
        priority=priority,
        notes=data.get("notes", ""),
    )
    try:
        events_sync.sync_events(force=True)   # adds it to Outlook unless it's already there
    except Exception as e:
        print(f"[events] sync failed: {e}")
    return jsonify({"ok": True, "id": event_id})


@app.route("/api/events/<int:event_id>", methods=["PATCH"])
def api_events_update(event_id):
    data = _json_body()
    # Fetch existing to merge
    existing = next((e for e in db.get_events(include_past=True) if e["id"] == event_id), None)
    if not existing:
        return jsonify({"ok": False, "error": "Not found"}), 404
    db.upsert_event(
        name=data.get("name", existing["name"]),
        event_date=data.get("event_date", existing["event_date"]),
        event_type=data.get("event_type", existing["event_type"]),
        priority=max(1, min(10, int(data.get("priority", existing["priority"])))),
        notes=data.get("notes", existing["notes"] or ""),
        event_id=event_id,
    )
    events_sync.on_app_event_changed(event_id)
    return jsonify({"ok": True})


@app.route("/api/events/<int:event_id>", methods=["DELETE"])
def api_events_delete(event_id):
    events_sync.on_app_event_deleted(db.get_event(event_id))
    db.delete_event(event_id)
    return jsonify({"ok": True})


# ── Outlook account/calendar management API ────────────────────────────────────

@app.route("/api/calendar/accounts/<int:account_id>/set-primary", methods=["POST"])
def api_outlook_set_primary(account_id):
    db.set_outlook_primary(account_id)
    return jsonify({"ok": True})


@app.route("/api/calendar/accounts/<int:account_id>/sync-calendars", methods=["POST"])
def api_outlook_sync_calendars(account_id):
    try:
        calendars = outlook.sync_calendar_list(account_id)
        return jsonify({"ok": True, "count": len(calendars)})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/calendar/accounts/<int:account_id>/calendars/<path:calendar_id>", methods=["PATCH"])
def api_outlook_toggle_calendar(account_id, calendar_id):
    data = _json_body()
    if "enabled" in data:
        db.set_outlook_calendar_enabled(account_id, calendar_id, bool(data["enabled"]))
    if "track_sessions" in data:
        db.set_outlook_calendar_track_sessions(account_id, calendar_id, bool(data["track_sessions"]))
    if "session_kind" in data:
        kind = data["session_kind"] if data["session_kind"] in db.SESSION_KINDS else None
        db.set_calendar_session_kind(account_id, calendar_id, kind)
    return jsonify({"ok": True})


# ── Martial arts sessions API ──────────────────────────────────────────────────

@app.route("/api/sessions/sync", methods=["POST"])
def api_sessions_sync():
    try:
        data = request.get_json(force=True, silent=True) or {}
        days = int(data.get("days", 90))
        sess.sync_sessions(days=days)
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/sessions")
def api_sessions():
    days = int(request.args.get("days", 90))
    try:
        # Auto-sync before returning so the list is fresh
        sess.sync_sessions(days=days)
    except Exception:
        pass
    data = sess.get_sessions_with_assumptions(days=days)
    stats = db.get_session_manual_stats()
    return jsonify({"sessions": data, "stats": stats})


@app.route("/api/sessions/<path:event_id>/attendance", methods=["POST"])
def api_session_attendance(event_id):
    data = _json_body()
    attended = data.get("attended")  # True, False, or None to clear
    if attended is not None:
        attended = 1 if attended else 0
    db.set_session_attendance(event_id, attended)
    return jsonify({"ok": True})


@app.route("/api/sessions/<path:event_id>/rating", methods=["POST"])
def api_session_rating(event_id):
    data = _json_body()
    rating = data.get("rating")
    if rating is not None:
        rating = max(1.0, min(10.0, float(rating)))
    db.set_session_rating(event_id, rating)
    return jsonify({"ok": True})


# ── Calendar API routes ────────────────────────────────────────────────────────

@app.route("/api/calendar/events")
def api_calendar_events():
    try:
        days = int(request.args.get("days", 14))
        events = outlook.get_events(days_ahead=days)
        return jsonify({"ok": True, "events": events})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/calendar/push", methods=["POST"])
def api_calendar_push():
    data = _json_body()
    required = ("title", "date", "time", "duration_min")
    for field in required:
        if not data.get(field) and data.get(field) != 0:
            return jsonify({"ok": False, "error": f"Missing field: {field}"}), 400
    try:
        event = outlook.create_event(
            title=data["title"],
            date_str=data["date"],
            time_str=data["time"],
            duration_min=int(data["duration_min"]),
            description=data.get("description", ""),
        )
        if data.get("activity_id"):
            act = db.get_activity(int(data["activity_id"]))
            if act:
                db.link_activity_event(act["id"], event["id"], event["_account_id"], None)
                outlook.sync_activity_to_event(db.get_activity(act["id"]))
        return jsonify({"ok": True, "event_id": event.get("id")})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/calendar/events/<event_id>", methods=["PATCH"])
def api_calendar_update_event(event_id):
    data = _json_body()
    account_id = data.get("account_id")
    title = (data.get("title") or "").strip()
    if not account_id or not title:
        return jsonify({"ok": False, "error": "Missing account_id or title"}), 400
    try:
        cal_name = outlook.get_event_calendar_name(event_id, int(account_id))
        if outlook.is_locked_calendar(cal_name):
            return jsonify({"ok": False, "error": f"Events in '{cal_name}' can't be changed"}), 403
        duration = data.get("duration_min")
        duration = max(5, min(int(float(duration)), 6 * 60)) if duration else None
        outlook.update_event(event_id, int(account_id), title, data.get("description", ""),
                             start_str=data.get("start") if duration else None, duration_min=duration)
        return jsonify({"ok": True, "duration_min": duration})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


@app.route("/api/calendar/events/<event_id>", methods=["DELETE"])
def api_calendar_delete_event(event_id):
    try:
        outlook.delete_event(event_id)
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


# ── Step-by-step sync (drives the progress bar; lets you sync one app) ─────────

# F5 runs the quick sync (new activities, last few days of health, calendar ticks); the Sync button,
# its one-app menu and the start-up sync run everything.
QUICK_STEPS = {"strava_activities", "treadmill", "hevy_strava", "strength_garmin", "garmin_activities", "garmin_health",
               "outlook_runs", "outlook_gym", "outlook_plan", "names", "hevy_workouts"}   # meal reminders: full sync


def _sync_steps(apps, quick=False):
    steps = []
    if "strava" in apps and strava.is_connected():
        steps.append({"id": "strava_activities", "label": "Strava " + sports.get("SYNC_LABEL", "runs")})
        steps.append({"id": "treadmill", "label": "Treadmill runs (rename, copy to Garmin)"})
        steps.append({"id": "hevy_strava", "label": "Hevy workouts from Strava"})
        if garmin.is_connected():
            steps.append({"id": "strength_garmin", "label": "Lifting sessions to Garmin"})
    if "garmin" in apps and garmin.is_connected():
        steps += [{"id": "garmin_activities", "label": "Garmin " + sports.get("SYNC_LABEL", "runs")},
                  {"id": "garmin_health", "label": "Garmin sleep, heart rate & weight"}]
    if "outlook" in apps and outlook.is_connected():
        steps += [{"id": "outlook_schedule", "label": "Outlook weekly schedule"},
                  {"id": "outlook_events", "label": "Fights & races"},
                  {"id": "outlook_sessions", "label": "Muay Thai / gym sessions"}]
    if ({"strava", "garmin"} & set(apps)) and (strava.is_connected() or garmin.is_connected()):
        steps.append({"id": "shoes", "label": "Shoes"})
    if outlook.is_connected() and ({"strava", "garmin", "outlook"} & set(apps)):
        steps.append({"id": "outlook_runs", "label": "Runs into your calendar"})
        if gym_sync.enabled():
            steps.append({"id": "outlook_gym", "label": "Gym sessions into your calendar"})
        if run_sync.enabled():
            steps.append({"id": "outlook_plan", "label": "Planned runs into your calendar"})
        import reminders as _rem
        if _rem.enabled():
            steps.append({"id": "outlook_reminders", "label": "Meal reminders into your calendar"})
        import study as _study
        if _study.enabled() and __import__("uni").university():
            steps.append({"id": "outlook_revision", "label": "Revision blocks into your calendar"})
        import trains as _trains
        if _trains.enabled():
            steps.append({"id": "trains", "label": "Trains from your Trainline emails"})
        if away.periods() or _trains.enabled():
            steps.append({"id": "outlook_away", "label": "Classes while you're away (decline)"})
    if "strava" in apps and strava.is_connected():
        steps.append({"id": "names", "label": "Run names (club runs, Garmin follows Strava)"})
        steps.append({"id": "pbs", "label": "Personal bests"})
    if "hevy" in apps and hevy.is_connected():
        steps.append({"id": "hevy_workouts", "label": "Hevy workouts"})
        if hevy.push_enabled():
            steps.append({"id": "hevy_routines", "label": "Strength plan to Hevy"})
    if quick:
        steps = [dict(st, label="Garmin sleep & heart rate (last 3 days)") if st["id"] == "garmin_health" else st
                 for st in steps if st["id"] in QUICK_STEPS]
    return steps


@app.route("/api/sync/steps")
def api_sync_steps():
    apps = [a for a in (request.args.get("apps") or "strava,garmin,outlook,hevy").split(",") if a]
    return jsonify({"steps": _sync_steps(apps, quick=request.args.get("quick") == "1"),
                    "connected": {"strava": strava.is_connected(), "garmin": garmin.is_connected(),
                                  "outlook": outlook.is_connected(), "hevy": hevy.is_connected()}})


# When each sync step last finished cleanly (`sync_marks` {step: epoch}); the quick (F5) sync only
# fetches what's new since then, minus a margin for late uploads.
MARK_MARGIN_H = 36


def _marks():
    try:
        return json.loads(db.get_setting("sync_marks", "{}") or "{}")
    except ValueError:
        return {}


def _since(step, margin_h=MARK_MARGIN_H, cap_days=30):
    """Epoch to fetch from for `step` on a quick sync: its last clean run minus the margin, at most
    `cap_days` back (None = never synced: the caller does its normal amount)."""
    import time as _t
    m = _marks().get(step)
    if not m:
        return None
    return max(m - margin_h * 3600, _t.time() - cap_days * 86400)


def _since_days(step, lo=2, hi=30):
    """Whole days to re-read for `step` on a quick sync (since its last clean run + 1)."""
    import time as _t
    m = _marks().get(step)
    if not m:
        return None
    return int(min(max((_t.time() - m) / 86400 + 1, lo), hi))


@app.route("/api/sync/step/<step>", methods=["POST"])
def api_sync_step(step):
    import time as _t
    data = request.get_json(silent=True) or {}
    started = _t.time()
    resp = _run_sync_step(step, data)
    try:
        body = resp.get_json() if hasattr(resp, "get_json") else None
        if body and body.get("ok"):
            marks = _marks()
            marks[step + (":quick" if data.get("quick") else "")] = started
            marks[step] = started
            db.set_setting("sync_marks", json.dumps(marks))
    except Exception as e:
        print(f"[sync] mark: {e}")
    return resp


def _run_sync_step(step, data):
    outlook.clear_events_cache()   # each sync step reads Outlook fresh
    quick = bool(data.get("quick"))
    try:
        if step == "strava_activities":
            return jsonify({"ok": True, "added": strava.sync_activities(after=_since(step) if quick else None)})
        if step == "garmin_activities":
            since = _since(step) if quick else None
            return jsonify({"ok": True, "added": garmin.sync_activities(
                since=_date_cls.fromtimestamp(since) if since else None)})
        if step == "garmin_health":
            out = {}
            n = _since_days(step) or 3
            parts = ((("wellness", lambda: garmin.sync_wellness(days=n)), ("weight", lambda: garmin.sync_weight(days=max(n, 3))))
                     if data.get("quick") else
                     (("wellness", lambda: garmin.sync_wellness(days=30)), ("hr_zones", garmin.fetch_hr_zones),
                      ("weight", garmin.sync_weight), ("race_predictions", garmin.sync_race_predictions),
                      ("fitness", fitness.sync)))
            for name, fn in parts:
                try:
                    r = fn()
                    out[name] = r if isinstance(r, (int, float, str, type(None))) else True
                except Exception as e:
                    out[name] = {"error": str(e)}
            return jsonify({"ok": True, **out})
        if step == "outlook_schedule":
            import schedule as _schedule
            return jsonify({"ok": True, "repeating_events": len(_schedule.refresh())})
        if step == "outlook_events":
            return jsonify({"ok": True, **events_sync.sync_events(force=True)})
        if step == "outlook_sessions":
            sess.sync_sessions()
            return jsonify({"ok": True})
        if step == "treadmill":
            import treadmill
            r = treadmill.sync()
            if r["errors"] and not (r["renamed"] or r["to_garmin"]):
                return jsonify({"ok": False, "error": "; ".join(r["errors"][:3])})
            return jsonify({"ok": True, **r})
        if step == "strength_garmin":
            import strength_garmin
            r = strength_garmin.sync()
            if r.get("errors") and not r.get("copied"):
                return jsonify({"ok": False, "error": "; ".join(r["errors"][:3])})
            return jsonify({"ok": True, **r})
        if step == "pbs":
            return jsonify({"ok": True, **run_detail.backfill(full=False)})
        if step == "names":
            r = names.sync()
            done = r["club_named"] + r["garmin_renamed"] + r.get("auto_named", 0)
            if r["errors"] and not done:
                return jsonify({"ok": False, "error": "; ".join(r["errors"][:3])})
            return jsonify({"ok": True, **r})
        if step == "shoes":
            return jsonify({"ok": True, "shoes": shoes.sync()})
        if step == "outlook_gym":
            done = gym_sync.sync_done()
            r = gym_sync.sync()
            r["done_workouts"] = done
            r.setdefault("errors", []).extend(done.get("errors", []))
            if r.get("errors"):
                return jsonify({"ok": False, "error": "; ".join(r["errors"][:3])})
            return jsonify({"ok": True, **r})
        if step == "hevy_workouts":
            return jsonify({"ok": True, **hevy.sync()})
        if step == "hevy_routines":
            return jsonify({"ok": True, **hevy.push_plan()})
        if step == "hevy_strava":
            import hevy_strava
            r = hevy_strava.sync(after=_since(step) if quick else None)
            if r.get("workouts") and outlook.is_connected():
                try:
                    gym_sync.sync_done()          # the workout into Outlook straight away
                except Exception as e:
                    print(f"[hevy strava] outlook: {e}")
            if r.get("errors") and not r.get("workouts"):
                return jsonify({"ok": False, "error": "; ".join(r["errors"][:3])})
            return jsonify({"ok": True, **r})
        if step == "outlook_revision":
            import study as _study
            if _study.repo():
                try:
                    _study.refresh()
                except Exception as e:
                    print(f"[study] notes: {e}")
            r = _study.sync()
            if r.get("errors") and not (r.get("created") or r.get("updated")):
                return jsonify({"ok": False, "error": "; ".join(r["errors"][:3])})
            return jsonify({"ok": True, **r})
        if step == "outlook_reminders":
            import reminders as _rem
            r = _rem.sync()
            if r.get("errors") and not (r.get("created") or r.get("moved")):
                return jsonify({"ok": False, "error": "; ".join(r["errors"][:3])})
            return jsonify({"ok": True, **r})
        if step == "trains":
            import trains as _trains
            r = _trains.sync()
            if r["errors"] and not r["added"]:
                return jsonify({"ok": False, "error": "; ".join(r["errors"][:3])})
            return jsonify({"ok": True, **r})
        if step == "outlook_away":
            return jsonify({"ok": True, **away.decline_events()})
        if step == "outlook_plan":
            r = run_sync.sync()
            if r.get("errors") and not (r.get("updated") or r.get("added")):
                return jsonify({"ok": False, "error": "; ".join(r["errors"][:3])})
            return jsonify({"ok": True, **r})
        if step == "outlook_runs":
            # Missed runs are only removed when every connected run app synced without errors this time
            return jsonify({"ok": True, **_reconcile_calendar(remove_missed=bool(data.get("remove_missed")),
                                                              days_back=(max(_since_days(step) or 14, 3) if quick else 90))})
        return jsonify({"ok": False, "error": "Unknown step"}), 404
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 200


# ── Sync once when the app starts (i.e. when the PC boots, via the start-up launcher) ──
BOOT_SYNC = {"running": False, "done": False, "step": None, "added": 0, "errors": []}


def _boot_sync():
    """Run every sync step in the background, same as the Sync button."""
    import time
    time.sleep(3)   # let the server finish starting
    BOOT_SYNC["running"] = True
    try:
        client = app.test_client()
        with app.app_context():
            steps = _sync_steps(["strava", "garmin", "outlook", "hevy"])
        remove_missed = any(s["id"].endswith("_activities") for s in steps)
        for s in steps:
            BOOT_SYNC["step"] = s["label"]
            try:
                r = client.post(f"/api/sync/step/{s['id']}", json={"remove_missed": remove_missed}).get_json() or {}
            except Exception as e:
                r = {"ok": False, "error": str(e)}
            if not r.get("ok"):
                BOOT_SYNC["errors"].append(f"{s['label']}: {r.get('error') or 'failed'}")
                if s["id"].endswith("_activities"):
                    remove_missed = False
            elif r.get("added"):
                BOOT_SYNC["added"] += r["added"]
        print(f"[boot sync] done: +{BOOT_SYNC['added']} activities, {len(BOOT_SYNC['errors'])} problem(s)")
    except Exception as e:
        BOOT_SYNC["errors"].append(str(e))
        print(f"[boot sync] failed: {e}")
    finally:
        BOOT_SYNC.update(running=False, done=True, step=None)


@app.route("/api/sync/boot")
def api_sync_boot():
    """Status of the start-up sync, so an open page can show it and refresh when it's done."""
    return jsonify({"ok": True, **BOOT_SYNC})


@app.route("/api/sync/all", methods=["POST"])
def api_sync_all():
    outlook.clear_events_cache()   # sync reads Outlook fresh
    result = {}
    if strava.is_connected():
        try:
            result["strava"] = {"added": strava.sync_activities()}
        except Exception as e:
            result["strava"] = {"error": str(e)}
    if garmin.is_connected():
        try:
            result["garmin"] = {"added": garmin.sync_activities()}
        except Exception as e:
            result["garmin"] = {"error": str(e)}
        try:
            garmin.sync_wellness()
        except Exception:
            pass
        try:
            garmin.fetch_hr_zones()
        except Exception as e:
            print(f"[garmin] HR zones: {e}")
        try:
            result["weight"] = {"synced": garmin.sync_weight()}
        except Exception as e:
            result["weight"] = {"error": str(e)}
    # Remove missed runs only when every connected run source synced successfully
    sources = [result[k] for k in ("strava", "garmin") if k in result]
    all_synced = bool(sources) and all("error" not in r for r in sources)
    result["calendar"] = _reconcile_calendar(remove_missed=all_synced)
    if outlook.is_connected():
        try:
            import schedule as _schedule
            result["schedule"] = {"repeating_events": len(_schedule.refresh())}
        except Exception as e:
            result["schedule"] = {"error": str(e)}
        try:
            result["events"] = events_sync.sync_events(force=True)
        except Exception as e:
            result["events"] = {"error": str(e)}
        try:
            sess.sync_sessions()
            result["sessions"] = {"ok": True}
        except Exception as e:
            result["sessions"] = {"error": str(e)}
    return jsonify({"ok": True, **result})


@app.route("/api/calendar/week")
def api_calendar_week():
    from datetime import datetime, timedelta, date
    start_str = request.args.get("start")
    if not start_str:
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        start_str = monday.isoformat()
    start_dt = datetime.fromisoformat(start_str)
    end_dt = start_dt + timedelta(days=7)
    end_str = end_dt.strftime("%Y-%m-%d")

    events = []
    if outlook.is_connected():
        try:
            events = outlook.get_events_in_range(start_str, end_str)
        except Exception:
            pass

    activities = db.get_activities_in_range(start_str, end_str)

    # Martial arts sessions this week (attendance / rating), keyed by Outlook event id
    session_calendars = sorted({c["calendar_name"] for c in db.get_tracked_session_calendars()})
    sessions = {}
    try:
        lookback = max(7, (date.today() - start_dt.date()).days + 7)
        for s in sess.get_sessions_with_assumptions(days=lookback):
            if start_str <= s["session_date"] < end_str:
                sessions[s["event_id"]] = {k: s.get(k) for k in (
                    "attended", "rating", "assumed_attended", "assumed_rating", "re_score", "recovery_label")}
    except Exception:
        pass
    kinds = {}
    for ev in events:
        k = db.session_kind_for(ev.get("_calendar"))
        if k:
            kinds[ev.get("_calendar")] = k
    return jsonify({"events": events, "activities": activities, "start": start_str,
                    "sessions": sessions, "session_calendars": session_calendars,
                    "session_kinds": kinds, "kinds": db.SESSION_KINDS})


@app.route("/api/calendar/session/<path:event_id>", methods=["POST"])
def api_calendar_session(event_id):
    """Mark attendance and/or rate a Muay Thai/kickboxing session from the calendar.
    Creates the session record if it hasn't been synced yet (e.g. today's session)."""
    data = _json_body()
    required = ("account_id", "calendar_name", "date")
    if any(not data.get(k) for k in required):
        return jsonify({"ok": False, "error": "Missing session details"}), 400
    from datetime import date as _date
    if data["date"] > _date.today().isoformat():
        return jsonify({"ok": False, "error": "You can log this session once it has started"}), 400
    cal = next((c for c in db.get_outlook_calendars(int(data["account_id"]))
                if c["calendar_name"] == data["calendar_name"]), None)
    db.upsert_martial_arts_session(
        event_id=event_id, account_id=int(data["account_id"]),
        calendar_id=cal["calendar_id"] if cal else "", calendar_name=data["calendar_name"],
        session_date=data["date"], session_time=data.get("time"),
        duration_min=data.get("duration_min"), title=data.get("title") or data["calendar_name"],
    )
    if "attended" in data:
        a = data["attended"]
        db.set_session_attendance(event_id, None if a is None else (1 if a else 0))
    if "rating" in data:
        r = data["rating"]
        db.set_session_rating(event_id, None if r is None else max(1.0, min(10.0, float(r))))
    saved = next((s for s in sess.get_sessions_with_assumptions(days=120) if s["event_id"] == event_id), None)
    return jsonify({"ok": True, "session": saved and {k: saved.get(k) for k in (
        "attended", "rating", "assumed_attended", "assumed_rating", "re_score", "recovery_label")}})


if __name__ == "__main__":
    # Debugger/auto-reload only when asked for: FLASK_DEBUG=1 python app.py
    debug = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
    # Sync once at start-up (with the auto-reloader, only in the child process that serves requests)
    if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        import threading
        threading.Thread(target=_boot_sync, daemon=True).start()
    app.run(debug=debug, port=5000)
