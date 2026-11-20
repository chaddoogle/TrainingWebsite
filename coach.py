"""AI coach: builds a data context from DB and streams responses via Ollama or Claude."""
import json
import requests
import database as db
import config


def _fmt_pace(sec_per_km):
    if not sec_per_km:
        return "—"
    mins = int(sec_per_km) // 60
    secs = int(sec_per_km) % 60
    return f"{mins}:{secs:02d}/km"


def _fmt_sleep(sec):
    if not sec:
        return "—"
    h = int(sec) // 3600
    m = (int(sec) % 3600) // 60
    return f"{h}h {m}m"


def build_system_prompt():
    goal = db.get_setting("goal_type", "general")
    summary = db.get_summary_stats()
    recent_runs = db.get_recent_runs(28)
    weekly = db.get_weekly_stats(8)
    prs = db.get_personal_records()
    wellness = db.get_wellness(14)

    runs_lines = [
        f"  {r['date']}: {r['name']} — {r['distance_km']}km, "
        f"{_fmt_pace(r.get('avg_pace_sec_km'))}, {r.get('elevation_m', 0)}m gain"
        for r in recent_runs[:20]
    ] or ["  No recent runs"]

    weekly_lines = [
        f"  {w['week']}: {w['total_km']}km ({w['run_count']} runs)"
        for w in weekly
    ] or ["  No weekly data"]

    pr = prs or {}
    pr_lines = []
    if pr.get("fastest_5k_plus"):
        p = pr["fastest_5k_plus"]
        pr_lines.append(f"  Fastest pace (5km+): {_fmt_pace(p.get('avg_pace_sec_km'))} on {p.get('date')}")
    if pr.get("longest_run"):
        p = pr["longest_run"]
        pr_lines.append(f"  Longest run: {p.get('distance_km')}km on {p.get('date')}")
    if pr.get("most_elevation"):
        p = pr["most_elevation"]
        pr_lines.append(f"  Most elevation: {p.get('elevation_m')}m on {p.get('date')}")

    wellness_lines = [
        f"  {d['date']}: steps={d.get('steps') or '—'}, "
        f"resting_hr={d.get('resting_hr') or '—'} bpm, "
        f"sleep={_fmt_sleep(d.get('sleep_sec'))} "
        f"(deep {_fmt_sleep(d.get('deep_sleep_sec'))}, REM {_fmt_sleep(d.get('rem_sleep_sec'))}), "
        f"body_battery={d.get('body_battery_high') or '—'}%, "
        f"hrv={round(d['hrv_weekly_avg']) if d.get('hrv_weekly_avg') else '—'}ms, "
        f"stress={d.get('avg_stress') or '—'}"
        for d in wellness
    ] or ["  No wellness data synced yet"]

    return f"""You are a personal running coach and health advisor for George. Today is 2026-03-14.

You have access to George's real training and wellness data below. Use specific numbers and dates when giving advice. Be direct, practical, and encouraging.

TRAINING GOAL: {goal}

SUMMARY:
  This week: {summary.get('week_km', 0)} km
  This month: {summary.get('month_km', 0)} km
  Avg pace (last 30 days): {_fmt_pace(summary.get('avg_pace_30d'))}
  Runs last 30 days: {summary.get('runs_30d', 0)}
  All-time total: {summary.get('total_km', 0)} km

PERSONAL RECORDS:
{chr(10).join(pr_lines) if pr_lines else "  None yet"}

RECENT RUNS (last 28 days):
{chr(10).join(runs_lines)}

WEEKLY VOLUME (last 8 weeks):
{chr(10).join(weekly_lines)}

DAILY WELLNESS — Garmin (last 14 days):
{chr(10).join(wellness_lines)}

Answer questions about running performance and daily health. Cross-reference the two where relevant (e.g. poor sleep before a hard run, high stress affecting recovery). Keep responses focused and actionable."""


# ── Ollama ─────────────────────────────────────────────────────────────────────

OLLAMA_BASE = "http://localhost:11434"


def ollama_models():
    """Return list of locally installed Ollama model names."""
    try:
        resp = requests.get(f"{OLLAMA_BASE}/api/tags", timeout=3)
        resp.raise_for_status()
        return [m["name"] for m in resp.json().get("models", [])]
    except Exception:
        return []


def ollama_running():
    try:
        requests.get(f"{OLLAMA_BASE}/api/tags", timeout=2).raise_for_status()
        return True
    except Exception:
        return False


def _stream_ollama(messages):
    model = db.get_setting("ollama_model", "llama3.2")
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": build_system_prompt()}] + messages,
        "stream": True,
    }
    try:
        resp = requests.post(
            f"{OLLAMA_BASE}/api/chat",
            json=payload,
            stream=True,
            timeout=120,
        )
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line:
                continue
            data = json.loads(line)
            content = data.get("message", {}).get("content", "")
            if content:
                yield content
            if data.get("done"):
                break
    except requests.exceptions.ConnectionError:
        yield "**Ollama is not running.** Start it with `ollama serve` in a terminal, then try again."
    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            yield f"**Model `{model}` not found.** Pull it with `ollama pull {model}`."
        else:
            yield f"**Ollama error:** {e}"
    except Exception as e:
        yield f"**Error:** {e}"


# ── Claude ─────────────────────────────────────────────────────────────────────

def _stream_claude(messages):
    try:
        import anthropic
    except ImportError:
        yield "**anthropic package not installed.** Run `pip install anthropic`."
        return

    api_key = config.ANTHROPIC_API_KEY or db.get_setting("anthropic_api_key", "")
    if not api_key:
        yield "**API key not set.** Go to Settings → AI Coach and enter your Anthropic API key."
        return

    client = anthropic.Anthropic(api_key=api_key)
    try:
        with client.messages.stream(
            model="claude-opus-4-6",
            max_tokens=1024,
            thinking={"type": "adaptive"},
            system=build_system_prompt(),
            messages=messages,
        ) as stream:
            for text in stream.text_stream:
                yield text
    except anthropic.AuthenticationError:
        yield "**Invalid API key.** Check your key in Settings."
    except anthropic.RateLimitError:
        yield "**Rate limit hit.** Please wait a moment and try again."
    except Exception as e:
        yield f"**Error:** {e}"


# ── Public entry point ─────────────────────────────────────────────────────────

def stream_chat(messages):
    provider = db.get_setting("ai_provider", "ollama")
    if provider == "ollama":
        yield from _stream_ollama(messages)
    else:
        yield from _stream_claude(messages)
