"""
Revision from your lecture / course notes on GitHub.

Settings → University: the notes repo ("owner/name", or its URL) and a read-only GitHub token for a
private repo (fine-grained, that repo only, Contents: read), stored like your other logins.

  courses(): the repo's top-level folders are your courses (one level deeper if everything sits in
    a single folder). Each course's topics come from the headings in its Markdown / LaTeX / notebook
    files (# / ## / \\section / \\subsection), else the file names (PDFs etc.). Cached by commit
    (`study_repo_cache`), so only a new push re-reads the files.
  match_exam(course): the course folder for an exam, by course code (PHYS09055) or shared words
    with the exam's course name; you can override per course (`study_course_map`).
  Topic checklist (Events → Revision): tick topics you've revised (`study_revised` {course: {topic: date}}).
  sync(): sync step `outlook_revision` (toggle `revision_blocks`): from RAMP_DAYS before each exam,
    revision blocks in your free time (09:00–21:00, around lectures, classes, the plan's run and gym,
    trains and meals), more each day as the exam gets closer and for courses with more material.
    Each block is a session plan: the next unrevised topics (with links to the notes files), split into
    read / problems / recall. Category "George Runs Study" ("Study" on the Calendar); tracked in
    `study_events` like gym_sync: ones you move stay put, deleted ones aren't re-added.
"""

import base64
import json
import re
from datetime import date, datetime, timedelta

import requests

import database as db

API = "https://api.github.com"
NOTE_EXT = (".md", ".markdown", ".tex", ".ipynb", ".txt", ".pdf", ".org", ".rst")
TEXT_EXT = (".md", ".markdown", ".tex", ".ipynb", ".txt", ".org", ".rst")
MAX_FILES = 400
RAMP_DAYS = 21                 # revision starts this long before an exam
MIN_PER_DAY = (30, 150)        # per exam: minutes a day at the start of the ramp → the day before
DAY_CAP = 300                  # at most this much revision a day (all courses)
BLOCK = (60, 90)               # block length range (min)
WINDOW = ("09:00", "21:00")
CATEGORY = "George Runs Study"
KEY = "study_events"


def repo():
    r = (db.get_setting("study_repo", "") or "").strip()
    m = re.search(r"github\.com[/:]([^/\s]+)/([^/\s#?]+?)(?:\.git)?(?:/|$)", r) or re.match(r"^([\w.-]+)/([\w.-]+)$", r)
    return f"{m.group(1)}/{m.group(2)}" if m else None


def enabled():
    return db.get_setting("revision_blocks", "1") == "1"


def _headers():
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
         "User-Agent": "personal-training-planner"}
    tok = db.get_setting("github_token", "")
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def _get(path, **params):
    r = requests.get(f"{API}{path}", headers=_headers(), params=params, timeout=20)
    if r.status_code in (401, 403, 404):
        raise RuntimeError("GitHub can't see that repo: check the name and that the token can read it "
                           f"(HTTP {r.status_code})")
    r.raise_for_status()
    return r.json()


def _topics_from_text(name, text):
    if name.endswith(".ipynb"):
        try:
            nb = json.loads(text)
            text = "\n".join("".join(c.get("source", [])) for c in nb.get("cells", []) if c.get("cell_type") == "markdown")
        except ValueError:
            return []
    tops = []
    for line in text.splitlines():
        m = re.match(r"^\s{0,3}(#{1,2})\s+(.+?)\s*#*\s*$", line)
        t = re.match(r"\\(?:section|subsection|chapter)\*?\{(.+?)\}", line.strip())
        h = (m.group(2) if m else t.group(1) if t else None)
        if h:
            h = re.sub(r"[*_`$\\]", "", h).strip()
            if 2 < len(h) < 90 and h.lower() not in ("contents", "table of contents", "references", "notes"):
                tops.append(h)
    return tops


def _pretty(fname):
    base = re.sub(r"\.[^.]+$", "", fname.split("/")[-1])
    return re.sub(r"[_-]+", " ", base).strip().capitalize()


def refresh(force=False):
    """Read the repo (only when there's a new commit): {"sha", "courses": {course: [{topic, file}]}}."""
    rp = repo()
    if not rp:
        return None
    meta = _get(f"/repos/{rp}")
    branch = meta.get("default_branch", "main")
    head = _get(f"/repos/{rp}/commits/{branch}")["sha"]
    try:
        cache = json.loads(db.get_setting("study_repo_cache", "{}") or "{}")
    except ValueError:
        cache = {}
    if cache.get("sha") == head and cache.get("repo") == rp and not force:
        return cache
    tree = _get(f"/repos/{rp}/git/trees/{head}", recursive=1).get("tree", [])
    files = [t for t in tree if t["type"] == "blob" and t["path"].lower().endswith(NOTE_EXT)
             and not any(p.startswith(".") for p in t["path"].split("/"))][:MAX_FILES]
    tops = {f["path"].split("/")[0] for f in files if "/" in f["path"]}
    # everything in one folder of subfolders (a wrapper): courses one level down. A single folder
    # with notes directly in it is a course itself (e.g. only one course so far).
    depth = 1 if len(tops) == 1 and not any(f["path"].count("/") == 1 for f in files) else 0
    old = {f["file"]: f for c in cache.get("courses", {}).values() for f in c} if cache.get("repo") == rp else {}
    old_sha = cache.get("file_sha", {}) if cache.get("repo") == rp else {}
    courses, file_sha = {}, {}
    for f in sorted(files, key=lambda f: f["path"]):
        parts = f["path"].split("/")
        if len(parts) <= depth + 1:
            continue                                     # loose files at the top: not a course
        course = parts[depth]
        topics = None
        if f["path"].lower().endswith(TEXT_EXT) and f.get("size", 0) < 400_000:
            if old_sha.get(f["path"]) == f["sha"]:
                topics = [t["topic"] for c in cache["courses"].values() for t in c if t["file"] == f["path"]]
            else:
                try:
                    blob = _get(f"/repos/{rp}/git/blobs/{f['sha']}")
                    text = base64.b64decode(blob.get("content", "")).decode("utf-8", "ignore")
                    topics = _topics_from_text(f["path"].lower(), text)
                except Exception as e:
                    print(f"[study] {f['path']}: {e}")
        file_sha[f["path"]] = f["sha"]
        for t in (topics or [_pretty(f["path"])]):
            courses.setdefault(course, []).append({"topic": t, "file": f["path"]})
    cache = {"repo": rp, "sha": head, "branch": branch, "courses": courses, "file_sha": file_sha,
             "read_at": datetime.now().isoformat(timespec="minutes")}
    db.set_setting("study_repo_cache", json.dumps(cache))
    return cache


def courses():
    try:
        c = json.loads(db.get_setting("study_repo_cache", "{}") or "{}")
    except ValueError:
        c = {}
    return c.get("courses", {})


def _words(s):
    return {w for w in re.findall(r"[a-z]{4,}", (s or "").lower()) if w not in ("analysis", "introduction", "methods", "and", "with")} \
        | set(re.findall(r"[a-z]{4}\d{5}", (s or "").lower()))


def match_exam(ex, names=None):
    """The course folder for an exam."""
    names = names if names is not None else list(courses())
    try:
        manual = json.loads(db.get_setting("study_course_map", "{}") or "{}")
    except ValueError:
        manual = {}
    key = ex.get("code") or ex.get("course")
    if manual.get(key) in names:
        return manual[key]
    code = (ex.get("code") or "").lower()
    if code:
        hit = next((n for n in names if code in n.lower().replace(" ", "")), None)
        if hit:
            return hit
    want = _words(ex.get("course"))
    best = max(names, key=lambda n: len(want & _words(n.replace("_", " ").replace("-", " "))), default=None)
    return best if best and want & _words(best.replace("_", " ").replace("-", " ")) else None


def revised():
    try:
        return json.loads(db.get_setting("study_revised", "{}") or "{}")
    except ValueError:
        return {}


def tick(course, topic, done=True):
    r = revised()
    c = r.setdefault(course, {})
    if done:
        c[topic] = date.today().isoformat()
    else:
        c.pop(topic, None)
    db.set_setting("study_revised", json.dumps(r))


def overview():
    """Events → Revision: each upcoming exam with its course folder, topics and progress."""
    import uni
    cs = courses()
    rv = revised()
    out = []
    for ex in uni.exams():
        c = match_exam(ex, list(cs))
        topics = cs.get(c, []) if c else []
        seen, uniq = set(), []
        for t in topics:
            if t["topic"] not in seen:
                seen.add(t["topic"])
                uniq.append(t)
        done = rv.get(c, {}) if c else {}
        out.append({**ex, "folder": c, "topics": [{**t, "done": done.get(t["topic"])} for t in uniq],
                    "done_n": sum(1 for t in uniq if t["topic"] in done), "days_left": (date.fromisoformat(ex["date"]) - date.today()).days})
    return out


def _link(path):
    try:
        c = json.loads(db.get_setting("study_repo_cache", "{}") or "{}")
        return f"https://github.com/{c['repo']}/blob/{c.get('branch', 'main')}/{path}"
    except Exception:
        return path


# ── Revision blocks in Outlook ────────────────────────────────────────────────

def _m(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def _hhmm(m):
    return f"{int(m) // 60 % 24:02d}:{int(m) % 60:02d}"


def daily_minutes(day, exams_):
    """{exam key: minutes} of revision wanted on `day`, ramping up towards each exam."""
    out = {}
    for ex in exams_:
        left = (date.fromisoformat(ex["date"]) - day).days
        if not 1 <= left <= RAMP_DAYS:
            continue
        lo, hi = MIN_PER_DAY
        mins = lo + (hi - lo) * (RAMP_DAYS - left) / (RAMP_DAYS - 1)
        n = len(ex.get("topics") or [])
        mins *= min(max(n / 15, 0.6), 1.5) if n else 1.0       # more material → more time
        out[ex["date"] + "|" + (ex.get("code") or ex["course"])] = round(mins / 15) * 15
    total = sum(out.values())
    if total > DAY_CAP:
        out = {k: round(v * DAY_CAP / total / 15) * 15 for k, v in out.items()}
    return out


def _busy(day, events, plan_day):
    ds = day.isoformat()
    busy = []
    for ev in events:
        st, en = (ev.get("start") or {}).get("dateTime") or "", (ev.get("end") or {}).get("dateTime") or ""
        if ev.get("isAllDay") or st[:10] != ds or CATEGORY in (ev.get("categories") or []):
            continue
        busy.append((_m(st[11:16]) - 15, (_m(en[11:16]) if en[:10] == ds else 1440) + 15))
    w = (plan_day or {}).get("workout") or {}
    if w and not (plan_day or {}).get("done"):
        try:
            import run_sync
            import weather
            t = run_sync.calendar_time(day) or weather.usual_start(day)
            busy.append((_m(t) - 30, _m(t) + (w.get("duration_min") or 45) + 45))     # change + shower
        except Exception:
            pass
    g = ((plan_day or {}).get("strength") or {}).get("gym_time") or {}
    if g.get("time"):
        busy.append((_m(g["time"]) - 30, _m(g.get("end") or g["time"]) + 30))
    return sorted(busy)


def _slots(day, busy, need):
    """Blocks of BLOCK length in free time until `need` minutes are placed: [(start, length)]."""
    lo, hi = _m(WINDOW[0]), _m(WINDOW[1])
    if day == date.today():
        lo = max(lo, (datetime.now().hour * 60 + datetime.now().minute + 30) // 15 * 15)
    out, t = [], lo
    while need >= 30 and t < hi:
        clash = next(((a, b) for a, b in busy if a < t + BLOCK[0] and b > t), None)
        if clash:
            t = max(t + 15, (clash[1] + 14) // 15 * 15)
            continue
        free_to = min([a for a, b in busy if a >= t] + [hi])
        length = min(BLOCK[1], need, free_to - t)
        if length >= 30 and (length >= BLOCK[0] or need < BLOCK[0]):
            out.append((t, length))
            busy = sorted(busy + [(t, t + length + 15)])
            need -= length
            t += length + 15
        else:
            t = free_to
    return out


def session_plan(ex, n_topics, used):
    """The next unrevised topics for one block (not already given to an earlier block)."""
    todo = [t for t in ex.get("topics", []) if not t.get("done") and t["topic"] not in used]
    if not todo:      # all ticked: go back over the ones revised longest ago
        todo = sorted((t for t in ex.get("topics", []) if t["topic"] not in used), key=lambda t: t.get("done") or "")
    return todo[:n_topics]


def plan_blocks(days=7):
    """[{date, time, minutes, exam, title, body, key}] revision blocks from today for `days` days."""
    import outlook
    import plan
    exs = [e for e in overview() if e["days_left"] >= 1]
    if not exs:
        return []
    today = date.today()
    events = outlook.get_events_in_range(today.isoformat(), (today + timedelta(days=days)).isoformat()) \
        if outlook.is_connected() else []
    out, used = [], {}
    for i in range(days):
        day = today + timedelta(days=i)
        want = daily_minutes(day, exs)
        if not want:
            continue
        pd = next((x for x in (plan.week_plan(day) or {}).get("days", []) if x["date"] == day.isoformat()), {})
        busy = _busy(day, events, pd)
        n = 0
        for key, mins in sorted(want.items(), key=lambda kv: kv[0]):      # nearest exam first
            ex = next(e for e in exs if e["date"] + "|" + (e.get("code") or e["course"]) == key)
            for start, length in _slots(day, busy, mins):
                busy = sorted(busy + [(start - 15, start + length + 15)])
                u = used.setdefault(key, set())
                tops = session_plan(ex, max(1, length // 35), u)
                u.update(t["topic"] for t in tops)
                read, probs = round(length * 0.4), round(length * 0.4)
                body = (f"{ex['course']} exam on {date.fromisoformat(ex['date']).strftime('%a %d %b')}"
                        f"{' at ' + ex['time'] if ex.get('time') else ''} ({ex['days_left'] - i} days).\n\n"
                        + (("Cover:\n" + "\n".join(f"• {t['topic']} — {_link(t['file'])}" for t in tops) + "\n\n") if tops else
                           "Add your notes repo in Settings → University for a topic plan.\n\n")
                        + f"{read} min: read through the notes and rewrite the key results from memory\n"
                          f"{probs} min: problems / past-paper questions on it\n"
                          f"{length - read - probs} min: close the notes and recall; tick topics off on Events → Revision\n\n"
                          "Added by the app: move or delete it freely.")
                title = f"📚 Revise {ex['course']}" + (f": {', '.join(t['topic'] for t in tops[:2])}" if tops else "")
                out.append({"date": day.isoformat(), "time": _hhmm(start), "minutes": length, "exam": key,
                            "title": title[:120], "body": body, "key": f"{day.isoformat()}|{key}|{n}"})
                n += 1
    return out


def sync():
    import outlook
    if not enabled() or not outlook.is_connected():
        return {"skipped": "off or Outlook not connected"}
    blocks = plan_blocks()
    today = date.today()
    events = outlook.get_events_in_range(today.isoformat(), (today + timedelta(days=8)).isoformat())
    mine = {ev["id"]: ev for ev in events if CATEGORY in (ev.get("categories") or [])}
    try:
        mp = json.loads(db.get_setting(KEY, "{}") or "{}")
    except ValueError:
        mp = {}
    out = {"created": 0, "updated": 0, "removed": 0, "errors": []}
    start_of = lambda ev: ((ev.get("start") or {}).get("dateTime") or "")[:16]
    want = {b["key"]: b for b in blocks}
    for key, b in want.items():
        m = mp.get(key)
        try:
            if m and m.get("dismissed"):
                continue
            if m:
                ev = mine.get(m["id"])
                if not ev:
                    m["dismissed"] = True
                    continue
                if start_of(ev) == f"{m['date']}T{m['time']}" and (m["time"] != b["time"] or ev.get("subject") != b["title"]):
                    outlook.update_event(m["id"], m["account_id"], b["title"], b["body"],
                                         start_str=f"{b['date']}T{b['time']}", duration_min=b["minutes"], category=CATEGORY)
                    m.update(time=b["time"])
                    out["updated"] += 1
                continue
            ev = outlook.create_event(b["title"], b["date"], b["time"], b["minutes"], b["body"], category=CATEGORY)
            mp[key] = {"id": ev["id"], "account_id": ev["_account_id"], "date": b["date"], "time": b["time"]}
            out["created"] += 1
        except Exception as e:
            out["errors"].append(str(e)[:80])
    for key, m in list(mp.items()):
        if key in want or m.get("dismissed"):
            if m["date"] < (today - timedelta(days=7)).isoformat():
                del mp[key]
            continue
        ev = mine.get(m["id"])
        if ev and start_of(ev) == f"{m['date']}T{m['time']}" and m["date"] >= today.isoformat():
            try:
                outlook.delete_event(m["id"], m["account_id"])
                out["removed"] += 1
                del mp[key]
            except Exception as e:
                out["errors"].append(str(e)[:80])
        elif m["date"] < today.isoformat():
            del mp[key]
    db.set_setting(KEY, json.dumps(mp))
    return out
