# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the App

```bash
pip install -r requirements.txt
cp .env.example .env      # fill in Strava / Outlook credentials
python app.py             # http://localhost:5000
FLASK_DEBUG=1 python app.py   # with debugger + auto-reload
```

No test suite or linter is configured.

Windows start-up: `windows\install-startup.bat` adds a Startup shortcut to `windows\start-hidden.vbs`, which runs `windows\start.bat` (uses `venv`/`.venv` Python if present, logs to `george-runs.log`) with no console window; `windows\uninstall-startup.bat` removes it. If the app lives in WSL (it does on George's laptop: `~/strava/george`), use `bash windows/install-startup-wsl.sh` instead: it writes a hidden `George Runs (WSL).vbs` into the Windows Startup folder that runs `wsl.exe -d <distro> --cd <repo> -- bash ./windows/start-wsl.sh` (venv/.venv/python3 with Flask, foreground so WSL stays up, skips if already running); `--remove` undoes it.

## Architecture

Flask app for planning and tracking running (plus martial arts sessions) around a race calendar, with Strava, Garmin and Outlook integrations.

**Backend (Python/Flask):**
- `app.py` — all routes. Pages: `/` (Today: sessions to log, readiness + today's suggestion, this week), `/training` (tabs: calendar, activities = Runs, workouts = Suggestions, martial, strength, events = Races & fights), `/progress` (tabs: overview, marathon, review), `/body` (weight, injuries, sleep and Garmin health on one page), `/settings`. `/activities`, `/suggestions`, `/calendar`, `/health` and `/review` are legacy redirects. OAuth/login under `/auth/*`, JSON API under `/api/*`.
- `config.py` — reads credentials from env / `.env` (no secrets in the file). If `SECRET_KEY` is unset, one is generated into `.secret_key` (git-ignored).
- `database.py` — raw SQLite via stdlib `sqlite3` (no ORM); each function opens/closes its own connection. `init_db()` creates tables; `seed_*` functions insert one-off defaults guarded by flags in `user_settings`.
- Integrations: `strava.py` (OAuth + paginated sync), `garmin.py` (activities + daily wellness via `garminconnect`), `outlook.py` (Microsoft Graph calendars; pushes planned runs and links them to activities), `events_sync.py` (race/fight events ↔ Outlook, throttled).
- Training logic: `suggestions.py` (daily workout suggestions + "why" lines), `plan.py` (weekly plan built around events and the weekly schedule), `schedule.py` (regular weekly schedule), `readiness.py` (readiness score, HR zones, training load), `sessions.py` (martial arts attendance/rating), `life.py` (injuries, weight incl. fight-week cut, sleep, other load).
- Classes vs runs: `readiness.class_factor(kind)` (Settings slider `class_load_pct`, 20–150 %, default 100 %) scales Muay Thai / kickboxing effort scores wherever they're computed (`sessions._compute_recovery`, `schedule.projected_sessions`, `suggestions._expected_session_re`) and the rating `is_hard_session` compares; gym sessions are unaffected.
- `training_style.py` — Conservative / Balanced (default) / Aggressive presets (Settings). They set marathon peak volume, weekly growth, hard runs per week, what counts as a hard class, whether hard runs pair with hard classes ("hard days hard, easy days easy"), and the readiness thresholds. Plan, suggestions and readiness all read `training_style.current()`.
- `strength.py` — lift log (`lifts` table), parsing pasted Apple Notes (free text, Movement/Weight/Reps tables, shared tables with a column per person), Hevy/Strong CSV import, e1RM (Epley) and muscle-group ratings. `STANDARD_LIFTS` (barbell/bodyweight lifts with established standards) drive the ratings; other lifts with standards in `LIFTS` are rated as "rough" and count at `ROUGH_WEIGHT` (0.5) in muscle scores (a group is rough when most of its weight is rough); lifts with no standard are logged only.
- `strength_plan.py` — puts 1–2 strength sessions a week into the plan (A: power & strength on a hard day; B: injury-proofing on an easier day ≥2 days before the long run), tapering for races/fights, swapping exercises for logged injuries.
- `gym_times.py` — a suggested time (plus up to 2 alternatives and a why line) for each planned strength session from today on, stored as `strength.gym_time` by `plan.week_plan`: a free slot around that day's Outlook events, projected classes and the plan's run (calendar time, else `weather.usual_start`), with 20 min travel either side, between wake +45 min and ~2 h before your usual bedtime. Session A prefers 6+ h after the run (else straight after); nothing heavy in the 4 h before a hard run/class.
- `gym_sync.py` — Outlook sync step `outlook_gym`: puts this and next week's planned strength sessions (from today) into the primary calendar at the suggested time, category "George Runs Gym" (never "George Runs", which `is_run_event` treats as a run). Tracked per week+session in `user_settings["gym_events"]`: events you move stay put, deleted ones aren't re-added, untouched ones follow the plan or are removed if it drops them. Settings toggle `gym_to_outlook` (default on). While it plans, `gym_times._ignore_own` is set; otherwise `gym_times` reports an existing gym event's time (`in_calendar`) and leaves gym events out of the busy slots.
- `marathon.py` — marathon estimate blended from races you enter (`race_results` table) or runs named parkrun/race, hard training runs, Garmin's race predictor (cached by the Garmin health sync), Strava's prediction (typed in on the card) and pace vs HR. Up to the half: fade exponent calibrated from Garmin's 5K/half predictions (default 1.09); half → marathon: mileage-dependent ratio (~2.10–2.25, Vickers & Vertosick). `plan.predicted_seconds()` uses the same estimate for marathons. `review.py` — per-week summaries and "what to change" tips (Progress → Weekly review): total load (runs + classes & gym, the same scores as readiness) and time exercising (run durations, attended class lengths, 45 min per Strength-tab lifting day not covered by a gym class); "usual" load = median of the previous 6 weeks that had any exercise (`USUAL_WEEKS`; 6 extra weeks are loaded so every shown week has a baseline). `week_totals(monday)` gives the same totals to `/api/week` (`totals`) for the Today week card.
- `weather.py` — what to wear for each planned run: Open-Meteo hourly forecast (cached 1 h in `user_settings`; location set in Settings, London by default), conditions averaged over the run window (the run's own time, else your usual start time for that weekday), outfits built only from the kit you own (Settings → My running kit; default: t-shirts, rain jacket, shorts, gloves, woolly hat): layers by feels-like temperature (+3 °C for hard sessions), plus rain, wind, dark, UV, ice and long-run extras, and a "worth getting" note for missing kit. Shown on `/api/week` days (`plan_clothing`) and `/api/suggestions` (`clothing`).

**API conventions:** every `/api/*` response is JSON `{ok, ...}` / `{ok: false, error}`. Read request bodies with `_json_body()`. A global error handler turns `ValueError`/`TypeError`/`KeyError` in an API route into a 400 and anything else into a JSON 500, so the frontend's `await r.json()` never gets an HTML error page.

**Frontend (vanilla JS + Chart.js from CDN), no inline page scripts:**
- `templates/base.html` loads `static/js/common.js` (shared helpers: `grEsc`, `grPace`, `grDuration`, `grDate`, `grRunCard`, `grSync`). Pages with a Sync button sync automatically on load when the site is opened or refreshed (or the last sync was >15 min ago); that sync reloads only if new activities arrived (a sessionStorage flag stops the reload re-syncing), otherwise it calls the page's `grRefresh()` if defined (`dashboard.js` re-runs its loaders).
- Today, Progress and Body all load `app.js` + `dashboard.js`; `dashboard.js` wraps each card loader (`GR_LOADERS`) so it only runs when its card is on the page. Progress also loads `review.js`; Body loads `dashboard-wellness.js` only when Garmin is connected. Progress tabs are `.page-tabs` buttons handled by `common.js` (`data-tab="x"` shows `#tab-x`, `?tab=x` opens one).
- Training: `activities.js` + `training.js` + `strength.js` + `events.js` (Races & fights tab; list rendered by Jinja) (incl. the front/back muscle-map figure); `training-calendar.js` only when Outlook is connected. Choosing a session for a calendar run resizes the Outlook event to the run's predicted duration; club runs in locked calendars (e.g. "Muay Thai Run 5k") are drawn at 6:00/km.
- Code in `training.js` must check `typeof fn === 'function'` before calling anything from `training-calendar.js`.
- Settings: `settings.js`.
- Page scripts are classic (non-module) scripts sharing the global scope; inline `onclick=` handlers call their top-level functions. Escape any API/user text with `grEsc` (or `escHtml` in training) before putting it in `innerHTML`.
- Styling: `static/css/style.css` (dark/light themes via `data-theme`).

**Database:** SQLite file `running.db` at project root (git-ignored). Tables: `activities`, `user_settings` (key-value: tokens, goals, seed flags), `garmin_daily`, `outlook_accounts`, `outlook_calendar_prefs`, `martial_arts_sessions`, `events`, `injuries`, `injury_checks`, `weights`, `lifts` (created by `strength.init_table()`), `race_results` (created by `marathon.init_table()`).
