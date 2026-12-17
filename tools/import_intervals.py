"""
One-off import of your intervals.icu workout library into the app's suggestions.

    python tools/import_intervals.py

Paste your intervals.icu API key when asked (intervals.icu → Settings → Developer Settings).
The key is only used for this one request and is never saved. Run workouts from the library
are stored in the `workout_library` setting (workout_library.py) and show up as extra choices
in the suggestions. Afterwards, delete the key on intervals.icu so nothing stays connected.
Running it again replaces the imported workouts.
"""
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests

import database as db
import workout_library


def main():
    key = getpass.getpass("intervals.icu API key (not saved): ").strip()
    if not key:
        sys.exit("No key given.")
    r = requests.get("https://intervals.icu/api/v1/athlete/0/workouts", auth=("API_KEY", key), timeout=30)
    if r.status_code in (401, 403):
        sys.exit("intervals.icu refused the key.")
    r.raise_for_status()
    raw = r.json()
    db.init_db()
    out, skipped = [], []
    for w in raw:
        c = workout_library.convert(w)
        (out.append(c) if c else skipped.append(w.get("name") or "?"))
    workout_library.save(out)
    for c in out:
        print(f"  {c['name']}: " + " · ".join(
            (f"{s['reps']} × " if s.get("reps") else "") + f"{s['amount']} {s['zone']}"
            + (f" ({s['recovery']})" if s.get("recovery") else "") for s in c["steps"]))
    print(f"\nImported {len(out)} run workouts; skipped {len(skipped)} (not runs or no steps).")
    print("Now delete the API key on intervals.icu (Settings → Developer Settings) to cut the connection.")


if __name__ == "__main__":
    main()
