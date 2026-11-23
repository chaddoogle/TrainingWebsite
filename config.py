import os

# ─────────────────────────────────────────────────────────────────────────────
# Strava API Credentials
# ─────────────────────────────────────────────────────────────────────────────
# 1. Go to https://www.strava.com/settings/api
# 2. Create an application (any name/website is fine for personal use)
# 3. Set "Authorization Callback Domain" to: localhost
# 4. Copy your Client ID and Client Secret below
# ─────────────────────────────────────────────────────────────────────────────
def _env(name):
    """A credential from the environment / .env; the .env.example placeholders count as unset."""
    v = os.environ.get(name, "").strip()
    return "" if v.lower().startswith("your_") else v


_id = _env("STRAVA_CLIENT_ID")
STRAVA_CLIENT_ID = int(_id) if _id.isdigit() else 0
STRAVA_CLIENT_SECRET = _env("STRAVA_CLIENT_SECRET")
STRAVA_REDIRECT_URI = "http://localhost:5000/auth/strava/callback"

# Flask secret key — change this to a random string in production
# Signs the session cookie (OAuth state, flash messages). If SECRET_KEY isn't set,
# a random key is generated once and kept in .secret_key (git-ignored).
def _load_secret_key():
    key = os.environ.get("SECRET_KEY", "")
    if key and key != "change-me-to-something-random":
        return key
    path = os.path.join(os.path.dirname(__file__), ".secret_key")
    try:
        with open(path) as f:
            key = f.read().strip()
    except FileNotFoundError:
        key = ""
    if not key:
        import secrets
        key = secrets.token_hex(32)
        with open(path, "w") as f:
            f.write(key)
    return key


SECRET_KEY = _load_secret_key()

# ─────────────────────────────────────────────────────────────────────────────
# Microsoft Outlook / Graph API Credentials
# ─────────────────────────────────────────────────────────────────────────────
# 1. Go to portal.azure.com → Azure Active Directory → App registrations
# 2. Register a new app, set redirect URI to: http://localhost:5000/auth/outlook/callback
# 3. Under Certificates & secrets, create a new client secret (copy the Value, not the ID)
# 4. Required permissions: Calendars.ReadWrite, offline_access, User.Read
# ─────────────────────────────────────────────────────────────────────────────
OUTLOOK_CLIENT_ID = _env("OUTLOOK_CLIENT_ID")
OUTLOOK_CLIENT_SECRET = _env("OUTLOOK_CLIENT_SECRET")
OUTLOOK_REDIRECT_URI = "http://localhost:5000/auth/outlook/callback"

# SQLite database path
DATABASE = os.path.join(os.path.dirname(__file__), "running.db")
