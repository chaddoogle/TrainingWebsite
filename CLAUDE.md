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

## Architecture

Flask app for planning and tracking running (plus martial arts sessions) around a race calendar, with Strava, Garmin and Outlook integrations.

**Backend (Python/Flask):**
- `app.py` — all routes. Pages: `/` (dashboard), `/training` (tabs: calendar, activities, workouts), `/settings`. `/activities`, `/suggestions`, `/calendar` and `/health` are legacy redirects. OAuth/login under `/auth/*`, JSON API under `/api/*`.
- `config.py` — reads credentials from env / `.env` (no secrets in the file). If `SECRET_KEY` is unset, one is generated into `.secret_key` (git-ignored).
- `database.py` — raw SQLite via stdlib `sqlite3` (no ORM); each function opens/closes its own connection. `init_db()` creates tables; `seed_*` functions insert one-off defaults guarded by flags in `user_settings`.
- Integrations: `strava.py` (OAuth + paginated sync), `garmin.py` (activities + daily wellness via `garminconnect`), `outlook.py` (Microsoft Graph calendars; pushes planned runs and links them to activities), `events_sync.py` (race/fight events ↔ Outlook, throttled).
- Training logic: `suggestions.py` (workout recommendations from the last 28 days), `plan.py` (plan built around events and the weekly schedule), `schedule.py` (regular weekly schedule), `readiness.py` (readiness score, HR zones), `sessions.py` (martial arts attendance/rating), `life.py` (injuries, weight, sleep, other load).

**API conventions:** every `/api/*` response is JSON `{ok, ...}` / `{ok: false, error}`. Read request bodies with `_json_body()`. A global error handler turns `ValueError`/`TypeError`/`KeyError` in an API route into a 400 and anything else into a JSON 500, so the frontend's `await r.json()` never gets an HTML error page.

**Frontend (vanilla JS + Chart.js from CDN), no inline page scripts:**
- `templates/base.html` loads `static/js/common.js` (shared helpers: `grEsc`, `grPace`, `grDuration`, `grDate`, `grRunCard`, `grSync`).
- Dashboard: `app.js` + `dashboard.js`; `dashboard-wellness.js` only when Garmin is connected.
- Training: `activities.js` + `training.js`; `training-calendar.js` only when Outlook is connected. Code in `training.js` must check `typeof fn === 'function'` before calling anything from `training-calendar.js`.
- Settings: `settings.js`.
- Page scripts are classic (non-module) scripts sharing the global scope; inline `onclick=` handlers call their top-level functions. Escape any API/user text with `grEsc` (or `escHtml` in training) before putting it in `innerHTML`.
- Styling: `static/css/style.css` (dark/light themes via `data-theme`).

**Database:** SQLite file `running.db` at project root (git-ignored). Tables: `activities`, `user_settings` (key-value: tokens, goals, seed flags), `garmin_daily`, `outlook_accounts`, `outlook_calendar_prefs`, `martial_arts_sessions`, `events`, `injuries`, `injury_checks`, `weights`.
