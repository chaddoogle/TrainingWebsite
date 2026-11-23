# Triathlon plugin (`triathlon` branch)

Swimming and cycling alongside the running plan, built around triathlon races. This folder belongs to this branch: change it freely. The rules for shared code (everything outside `sports/triathlon/`) are in the root `CLAUDE.md` ("Two branches, one shared core"). In short: shared code only reaches this plugin through hooks, so add a hook rather than triathlon-specific code in shared files.

## Files
- `__init__.py`: plugin constants and the hooks the shared code calls (full list in `sports/__init__.py`):
  - Constants: `NAV` (Triathlon page), `EVENT_TYPES` (Triathlon 🏊), `RACE_TYPES` (triathlons are target races for the running plan), `RUNS_PER_WEEK` 3, `LOAD_LABEL` / `TIME_LABEL` / `SYNC_LABEL` / `EVENTS_TITLE` (wording), `TODAY_SCRIPTS`, `EVENTS_SCRIPTS`, `EVENT_FORM_TEMPLATE`.
  - The `sport` Blueprint: `/triathlon` page and `/api/tri`.
  - Hooks: `init` (creates the table), `store_strava` (Strava swims/rides), `after_garmin_sync` (Garmin swims/rides), `classify_event` (Outlook titles like "triathlon", "ironman", "70.3"), `daily_loads` (swim/bike load into readiness and the weekly review), `plan_week` (the week's swims and rides), `scale_run` (less running in a triathlon build), `race_distance` (the run leg), `predict_event` (whole-race finish time), `race_day_text`.
- `tri.py`:
  - Data: the `tri_activities` table (swims and rides, kept apart from runs so running stats and PBs never see them); Strava/Garmin import, with Garmin copies of Strava sessions de-duplicated by sport, date and distance.
  - Load: `load()` uses Strava Relative Effort when present, else heart rate, scaled by `LOAD_FACTOR` (swim 0.9, bike 0.7 of a run).
  - Races: `DISTANCES` (sprint / olympic / 70.3 / full: swim, bike, run km and transition minutes); `distance_key(ev)` reads the event name and notes.
  - Predictions: `predict(ev)` builds swim pace from recent swims, bike speed from rides of 15 km or more, and run time from the shared running prediction × `RUN_FADE`.
  - Page data: `overview()` for the Triathlon page.
- `tri_plan.py`: `TEMPLATE`, the weekly swim/bike sessions per distance (weekday, sport, kind, build-week minutes); `PHASE_FACTOR` (base → race week); brick runs after long rides in build/peak; `MAINTENANCE` (one swim and one ride when the target is a running race); `RUN_SHARE` / `LONG_RUN_CAP` (how much the running build is cut back).
- `templates/panels/triathlon.html`: the Triathlon page. `templates/tri_event_fields.html` is the distance picker on the Add Event form.
- `static/tri.js`: the Triathlon page, plus `grSportPills` / `grSportDetail`, which shared `dashboard.js` calls to show swims and rides on the Today week card. `static/tri_events.js` adds `grSportEventNotes`, which saves the chosen distance into the event notes.

## How it fits the shared plan
`plan.week_plan` (shared) builds the running week. It calls `plan_week`, passing the planned swims and rides in with their `hard` flag, so hard runs pair with hard swim/bike sessions ("hard days hard") and the long run avoids them. Each day's sessions come back as `plan_sport` on `/api/week`. Race and taper days are passed in as `blocked`.

## Dormant shared code
Shared files still contain martial-arts features from the `main` branch: the sessions tracker, fights, club runs, and "Muay Thai" in the Settings calendar picker. They do nothing here, because there are no fights or class calendars. Leave them alone rather than deleting them, or the next `pull-shared.sh` from `main` will conflict.
