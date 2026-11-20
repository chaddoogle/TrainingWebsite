import os

# ─────────────────────────────────────────────────────────────────────────────
# Strava API Credentials
# ─────────────────────────────────────────────────────────────────────────────
# 1. Go to https://www.strava.com/settings/api
# 2. Create an application (any name/website is fine for personal use)
# 3. Set "Authorization Callback Domain" to: localhost
# 4. Copy your Client ID and Client Secret below
# ─────────────────────────────────────────────────────────────────────────────
STRAVA_CLIENT_ID = int(os.environ.get("STRAVA_CLIENT_ID", "0"))
STRAVA_CLIENT_SECRET = os.environ.get("STRAVA_CLIENT_SECRET", "")
STRAVA_REDIRECT_URI = "http://localhost:5000/auth/strava/callback"

# Flask secret key — change this to a random string in production
SECRET_KEY = os.environ.get("SECRET_KEY", "change-me-to-something-random")

# Anthropic API key — set this to use the AI chat feature
# Get your key at https://console.anthropic.com/
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

# ─────────────────────────────────────────────────────────────────────────────
# Microsoft Outlook / Graph API Credentials
# ─────────────────────────────────────────────────────────────────────────────
# 1. Go to portal.azure.com → Azure Active Directory → App registrations
# 2. Register a new app, set redirect URI to: http://localhost:5000/auth/outlook/callback
# 3. Under Certificates & secrets, create a new client secret (copy the Value, not the ID)
# 4. Required permissions: Calendars.ReadWrite, offline_access, User.Read
# ─────────────────────────────────────────────────────────────────────────────
OUTLOOK_CLIENT_ID = os.environ.get("OUTLOOK_CLIENT_ID", "")
OUTLOOK_CLIENT_SECRET = os.environ.get("OUTLOOK_CLIENT_SECRET", "")
OUTLOOK_REDIRECT_URI = "http://localhost:5000/auth/outlook/callback"

# SQLite database path
DATABASE = os.path.join(os.path.dirname(__file__), "running.db")
