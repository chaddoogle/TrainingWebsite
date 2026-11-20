# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the App

```bash
pip install -r requirements.txt
python app.py  # starts Flask dev server at http://localhost:5000
```

No test suite or linter is configured.

## Architecture

Single-page-style Flask app for tracking running activities with optional Strava integration.

**Backend (Python/Flask):**
- `app.py` — all routes: page routes (`/`, `/activities`, `/suggestions`, `/settings`), Strava OAuth (`/auth/*`), and JSON API (`/api/*`)
- `database.py` — raw SQLite via stdlib `sqlite3` (no ORM). Each function opens/closes its own connection. DB auto-initializes on import via `init_db()`
- `strava.py` — Strava OAuth flow + paginated activity sync. Tokens stored in `user_settings` table, auto-refreshed on expiry
- `suggestions.py` — workout recommendation engine analyzing last 28 days of runs (10% rule, pace zones, goal-specific caps)
- `config.py` — Strava credentials and Flask secret key. User must fill in `STRAVA_CLIENT_ID` and `STRAVA_CLIENT_SECRET`

**Frontend (vanilla JS + Chart.js CDN):**
- `static/js/app.js` — dashboard charts fetching from `/api/stats`
- `static/js/activities.js` — activity log with pagination via `/api/activities`
- Templates extend `templates/base.html`; dark theme styled in `static/css/style.css`

**Data flow:** Strava sync → `strava.py` fetches activities page-by-page → `database.py:upsert_activity()` dedupes by `strava_id` → frontend fetches via JSON API. Manual activities can also be added via `POST /api/activities/add`.

**Database:** SQLite file `running.db` at project root. Two tables: `activities` (runs with pace/distance/elevation) and `user_settings` (key-value store for tokens, goals, athlete info).
