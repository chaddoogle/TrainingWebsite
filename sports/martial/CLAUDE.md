# Martial arts plugin (`main` branch)

Muay Thai / kickboxing classes alongside running, and fights as events. The rules for shared code vs. this folder are in the root `CLAUDE.md` ("Two branches, one shared core").

## Files
- `__init__.py`: plugin constants (`NAV`, `EVENT_TYPES` = Fight, `EVENTS_TITLE`, `RUNS_PER_WEEK` 5, `LOAD_LABEL`, `SETTINGS_TEMPLATE`, `SETTINGS_SCRIPTS`), the `sport` Blueprint (`/martial-arts`, `/api/sessions/attendance`, `/api/settings/semesters`, `/api/settings/class-load`) and hooks:
  - `class_factor(kind)`: Settings slider `class_load_pct`, 20–150 %, for `muaythai` / `kickboxing`. Shared `readiness.class_factor` delegates here.
  - `classify_event(subject)`: Outlook titles that are fights (`FIGHT_RE`).
  - `club_run_kind(title)`: club runs whose title says hill / sprint / interval (`CLUB_HARD_RE`) are speed work (`intensity: speed`, `quality: False`) — the "speed" in the 14-day mix, but not quality sessions: no quality slot, no easy day after.
  - `settings_context()`: the slider's value for the Settings card.
- `strength.py`: Strength A / B in the style of Nico Carrillo (his UNBREAKABLE programme isn't public, so A follows what he says it's built on: explosive and rotational work, heavy compound lifts, neck, a short sprint finisher). B is running injury prevention: single-leg knee control, calves/Achilles, glute med, hamstrings, adductors, shins, feet/balance, trunk. `STRENGTH_SLOTS` / `STRENGTH_LIBRARY` / `STRENGTH_SESSIONS` are read by shared `strength_plan.py`, which still handles your logged lifts, the 4-week rotation, injuries, gym equipment and targets.
- `attendance.py`: classes a week per semester (editable `semesters` setting), since `database.sessions_tracking_start()`, or the last 4/12 weeks. Built on shared `sessions.get_sessions_with_assumptions`.
- `templates/panels/martial.html`: the Martial arts page (attendance card + sessions tracker). `templates/martial_settings.html` is the "classes vs runs" Settings card.
- `private/` (git-ignored, only on George's computer): personal add-ons, each a package with a `blueprint` (registered inside the plugin's, so its endpoints are `sport.<name>.*`) and optional `NAV` entries, loaded by `_load_private()` at the end of `__init__.py`. Without the folder nothing changes. Don't commit anything from it or describe what's in it in tracked files.
- `static/martial.js`: the attendance card and the Settings slider. The sessions tracker itself (`loadSessions`) is still in shared `static/js/training.js`, which calls `loadAttendance()` when it exists.

## Still in shared code (to move here later, through hooks)
The sessions tracker (`sessions.py`, `training.js`, the calendar kind picker in `templates/settings.html`), fight-week planning (`plan.py` fight taper/conditioning, `life.py` weight cut), club runs (`outlook.py`, `schedule.py`, `names.py`) and the Muay Thai pills on Today (`static/js/dashboard.js`). When moving one, add a hook with a do-nothing default so the triathlon branch is unaffected.
