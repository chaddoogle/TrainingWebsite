"""One GET /api/* request runs Python code at a time; network calls release the turn.

The browser fires 6–9 API calls at once when a page opens. They're CPU-bound Python
plus hundreds of small SQLite queries, and Python's sqlite3 drops the GIL on every
row step — with several busy threads each step then waits behind them (a GIL convoy),
so a page that takes 0.3 s computed one request at a time took 1.3–2 s in parallel.

app.py takes the lock for GET /api/* requests. Every HTTP call made with `requests`
(Strava, Garmin API calls, Outlook, Open-Meteo) gives it up while waiting on the
network, so slow fetches still overlap. Code that waits on another lock or a thread
pool while holding the turn should do so inside `released()` to avoid deadlocks.
POST requests (sync steps, edits) never take it.
"""
import functools
import threading
from contextlib import contextmanager

_lock = threading.Lock()
_tls = threading.local()


def acquire():
    _lock.acquire()
    _tls.held = True


def release():
    if getattr(_tls, "held", False):
        _tls.held = False
        _lock.release()


@contextmanager
def released():
    """Give up the turn (if this thread holds it) for the duration of the block."""
    held = getattr(_tls, "held", False)
    if held:
        _tls.held = False
        _lock.release()
    try:
        yield
    finally:
        if held:
            _lock.acquire()
            _tls.held = True


def patch_requests():
    """Make every requests HTTP call release the turn while it waits."""
    import requests
    orig = requests.Session.request
    if getattr(orig, "_compute_lock", False):
        return

    @functools.wraps(orig)
    def request(self, *args, **kwargs):
        with released():
            return orig(self, *args, **kwargs)

    request._compute_lock = True
    requests.Session.request = request
