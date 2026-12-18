# The Athlete Blueprint

![The Athlete Blueprint](docs/banner.png)

A personal running tracker that runs on your own computer. It plans your training around your races, suggests each day's workout, and tracks readiness, PBs, race predictions, shoes, strength and body stats. It works with **Strava**, and optionally **Garmin Connect** and **Outlook** calendars.

## Two versions

| Branch | Alongside running |
|---|---|
| `main` | Muay Thai / kickboxing classes and fights (`sports/martial/`) |
| `triathlon` | Swimming and cycling, built around triathlon races (`sports/triathlon/`) |
| `powerlifting` | Squat, bench and deadlift: e1RM, total, DOTS and meet attempts (`sports/powerlifting/`) |

Everything outside `sports/` is shared. Change your own `sports/<plugin>/` folder however you like. Changes to the shared code can be pulled between the two branches with `tools/pull-shared.sh` (see [Sharing changes](#sharing-changes)).

It's a single-user app that runs locally at http://localhost:5000. Your data stays in a SQLite file (`running.db`) on your machine.

## Setup

You need Python 3.10 or newer.

```bash
git clone -b triathlon https://github.com/chaddoogle/TrainingWebsite.git    # or -b main / -b powerlifting
cd TrainingWebsite
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # Windows: copy .env.example .env
```

### 1. Strava (required)

1. Go to https://www.strava.com/settings/api and create an app. The name and website can be anything.
2. Set **Authorization Callback Domain** to `localhost`.
3. Put the **Client ID** and **Client Secret** in `.env`:
   ```
   STRAVA_CLIENT_ID=12345
   STRAVA_CLIENT_SECRET=abc...
   ```

### 2. Outlook calendars (optional)

This lets the app put planned runs and gym sessions in your calendar, and read classes and events from it.

1. Go to https://portal.azure.com, open **App registrations**, and click **New registration**.
2. Choose **Accounts in any organizational directory and personal Microsoft accounts**.
3. Set the redirect URI to **Web** → `http://localhost:5000/auth/outlook/callback`.
4. Under **Certificates & secrets**, create a client secret.
5. Put the Application (client) ID and the secret value in `.env` as `OUTLOOK_CLIENT_ID` and `OUTLOOK_CLIENT_SECRET`.

### 3. Garmin (optional)

No developer app is needed for Garmin. You log in with your Garmin Connect account from the app's Settings page. Garmin adds sleep, HRV, training readiness, VO2 max and race predictions.

### 4. Hevy (optional)

If you log lifts in Hevy, export them (Profile → Settings → Export & Import Data → Export workouts) and drop the CSV onto the app's **Settings → Hevy** card. Drop the whole export again whenever you like; sets already imported are skipped.

With **Hevy Pro** you can sync automatically instead: copy your API key from Hevy's **Settings → Developer** into the same card (under "Have Hevy Pro?"). Workouts then come in on each sync, and the plan's strength sessions are sent to Hevy as routines with target weights.

## Run it

```bash
python app.py                    # then open http://localhost:5000
FLASK_DEBUG=1 python app.py      # with the debugger and auto-reload
```

Then open **Settings** and:
- Connect Strava (and Garmin or Outlook if you set them up).
- Set the app's name, where you run (for the weather), the running kit you own, and your training style.
- Add your races and fights under **Events**, and your regular week under the schedule.

The first sync pulls your Strava history. That can take a minute.

## Start it automatically (Windows)

- App folder on Windows: run `windows\install-startup.bat`. Undo it with `windows\uninstall-startup.bat`.
- App folder inside WSL: run `bash windows/install-startup-wsl.sh`. Undo it with `bash windows/install-startup-wsl.sh --remove`.

Both start the app hidden when you log in, and log to `george-runs.log`.

## Use it from Claude (MCP)

`mcp_server.py` lets Claude read your plan, readiness, runs, weekly review, race estimate, fuelling, uni and
shoes. It's read-only (it never changes anything in Strava, Garmin, Outlook or Hevy) and local: Claude starts
it on your computer over stdio, nothing listens on the network. It reads the same `running.db`, so the
website doesn't have to be running.

- **Claude Code:** the repo's `.mcp.json` registers it as `training-app`; approve it the first time Claude Code
  asks (or run `/mcp`).
- **Claude desktop app (Windows, app in WSL):** add this to `%APPDATA%\Claude\claude_desktop_config.json`
  (use your distro name from `wsl -l` and your path), then restart the app:
  ```json
  {"mcpServers": {"training-app": {"command": "wsl.exe",
    "args": ["-d", "Ubuntu-24.04", "--cd", "/home/<you>/strava/george", "--", "bash", "tools/mcp.sh"]}}}
  ```
- **macOS / Linux desktop app:** `"command": "bash", "args": ["/full/path/to/repo/tools/mcp.sh"]`.

## Sharing changes

The two branches share everything except their own `sports/<plugin>/` folder. To pull the other branch's shared changes (running, strength, sync, fixes…) without its sport code:

```bash
git remote add upstream https://github.com/chaddoogle/TrainingWebsite.git   # once (the other person's repo)
git fetch upstream
bash tools/pull-shared.sh upstream/main        # on triathlon: George's shared changes
bash tools/pull-shared.sh upstream/triathlon   # on main: the triathlon branch's shared changes
```

The script merges the other branch but keeps your plugin folder exactly as it is and leaves theirs out. If a shared file was changed on both sides, it stops and lists the conflicts for you to fix.

To keep this working:
- **Sport-specific code goes in your plugin folder.** The shared code only talks to it through hooks (`sports.hook(...)`, listed in `sports/__init__.py`).
- **Commit shared and sport changes separately** where you can.

Your `.env`, `running.db` and shoe photos are git-ignored, so updates never touch them.

## Notes

- Never commit `.env`, `.secret_key` or `running.db`. They hold your API keys, login tokens and personal data, and `.gitignore` already leaves them out.
- `CLAUDE.md` describes how the code is organised, for anyone (or any AI assistant) changing it.
