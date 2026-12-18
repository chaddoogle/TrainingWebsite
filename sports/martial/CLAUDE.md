# Martial arts plugin (`main` branch)

Muay Thai / kickboxing classes alongside running, and fights as events. The rules for shared code vs. this folder are in the root `CLAUDE.md` ("Two branches, one shared core").

## Files
- `__init__.py`: plugin constants (`NAV`, empty: no page of its own; `EVENT_TYPES` = Fight, `EVENTS_TITLE`, `RUNS_PER_WEEK` 5, `LOAD_LABEL`, `HOME_TEMPLATE`, `SETTINGS_TAB`, `SETTINGS_TEMPLATE`, `SETTINGS_SCRIPTS`), the `sport` Blueprint (`/martial-arts` redirects to Home's classes, `/api/sessions/attendance`, `/api/settings/semesters`, `/api/settings/class-load`) and hooks:
  - `class_factor(kind)`: Settings slider `class_load_pct`, 20–150 %, for `muaythai` / `kickboxing`. Shared `readiness.class_factor` delegates here.
  - `classify_event(subject)`: Outlook titles that are fights (`FIGHT_RE`).
  - `club_run_kind(title)`: club runs whose title says hill / sprint / interval (`CLUB_HARD_RE`) are speed work (`intensity: speed`, `quality: False`) — the "speed" in the 14-day mix, but not quality sessions: no quality slot, no easy day after.
  - `settings_context()`: the slider's value for the Settings card.
- `strength.py`: Strength A / B in the style of Nico Carrillo (his UNBREAKABLE programme isn't public, so A follows what he says it's built on: explosive and rotational work, heavy compound lifts, neck, a short sprint finisher). B is running injury prevention: single-leg knee control, calves/Achilles, glute med, hamstrings, adductors, shins, feet/balance, trunk. `STRENGTH_SLOTS` / `STRENGTH_LIBRARY` / `STRENGTH_SESSIONS` are read by shared `strength_plan.py`, which still handles your logged lifts, the 4-week rotation, injuries, gym equipment and targets.
- `attendance.py`: classes a week per semester (editable `semesters` setting), since `database.sessions_tracking_start()`, or the last 4/12 weeks. Built on shared `sessions.get_sessions_with_assumptions`.
- `is_title_session(subject)` / `TITLE_SESSIONS`: an Outlook event with "Muay Thai" in its title in any calendar that isn't a class calendar ("Muay Thai with Nim") is a training session, unless it's a fight, championship, weigh-in or cancelled. `outlook._fetch_sources` gives it the calendar name "Other Muay Thai", so it's logged, rated and counted like a class everywhere; `away.hides` never hides (or declines) it.
- `static/martial.js` with `templates/martial_home.html` (Home: classes a week) and `templates/martial_classes.html` (Settings → Classes: every class with went / didn't go and effort, semester dates). `templates/martial_settings.html` is the "classes vs runs" Settings card.
- `private/` (git-ignored, only on George's computer): personal add-ons, each a package with a `blueprint` (registered inside the plugin's, so its endpoints are `sport.<name>.*`) and optional `NAV` entries, loaded by `_load_private()` at the end of `__init__.py`. Without the folder nothing changes. Don't commit anything from it or describe what's in it in tracked files.
- `static/martial-settings.js`: the "classes vs runs" slider in Settings.
- `static/brand/` (`BRAND`): the logo (an A with a barbell through it) in the header, the favicon (16 / 32 / 48 px) and the phone icon.

## Still in shared code (to move here later, through hooks)
Session records (`sessions.py`, the calendar kind picker in `templates/settings.html`), fight-week planning (`plan.py` fight taper/conditioning, `life.py` weight cut), club runs (`outlook.py`, `schedule.py`, `names.py`) and the Muay Thai pills on Today (`static/js/dashboard.js`). When moving one, add a hook with a do-nothing default so the triathlon branch is unaffected.
