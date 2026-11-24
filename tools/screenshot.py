"""
Screenshot pages of the running app with a headless browser, to check layouts.

    LD_LIBRARY_PATH=~/.local/share/app-screenshots/libs/lib:~/miniconda3/lib ~/.local/share/app-screenshots/bin/python tools/screenshot.py [path ...] [--out DIR]
        [--width 1280] [--click "CSS selector"] [--open-details] [--theme dark|light]

Needs Playwright + Chromium in their own venv (not the app's):
    python3 -m venv ~/.local/share/app-screenshots
    ~/.local/share/app-screenshots/bin/pip install playwright
    LD_LIBRARY_PATH=~/miniconda3/lib ~/.local/share/app-screenshots/bin/python -m playwright install chromium
    ~/miniconda3/bin/conda create -p ~/.local/share/app-screenshots/libs -c conda-forge nss nspr alsa-lib
(WSL has no libatomic / NSS / NSPR / ALSA and no sudo: Miniconda's lib and the conda env supply them,
so run with LD_LIBRARY_PATH=~/.local/share/app-screenshots/libs/lib:~/miniconda3/lib.)
Prints any console errors from the page.
"""

import argparse
import os
import sys

from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("paths", nargs="*", default=["/"])
ap.add_argument("--base", default="http://localhost:5000")
ap.add_argument("--out", default="screenshots")
ap.add_argument("--width", type=int, default=1280)
ap.add_argument("--click", action="append", default=[], help="CSS selector to click before the shot (repeatable)")
ap.add_argument("--open-details", action="store_true", help="open every <details> element")
ap.add_argument("--wait", type=int, default=2500, help="ms to wait for the page's loaders")
ap.add_argument("--theme", choices=["dark", "light"], default="dark")
a = ap.parse_args()

os.makedirs(a.out, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": a.width, "height": 900}, color_scheme=a.theme)
    errors = []
    pg.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
    pg.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    for path in a.paths:
        errors.clear()
        pg.goto(a.base + path, wait_until="networkidle")
        pg.wait_for_timeout(a.wait)
        for sel in a.click:
            pg.click(sel)
            pg.wait_for_timeout(800)
        if a.open_details:
            pg.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
            pg.wait_for_timeout(300)
        name = (path.strip("/").replace("/", "_").replace("?", "_") or "today") + ".png"
        out = os.path.join(a.out, name)
        pg.screenshot(path=out, full_page=True)
        print(out, *(["  " + e for e in errors] or ["  no console errors"]), sep="\n")
    b.close()
