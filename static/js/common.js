// Shared helpers used across pages (loaded from base.html)

function grEsc(str) {
  return String(str ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function grPace(sec) {
  if (!sec) return '—';
  const m = Math.floor(sec / 60), s = Math.round(sec % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

// Minutes → "6 h 20 min" / "45 min"
function grHours(min) {
  min = Math.round(min || 0);
  const h = Math.floor(min / 60), m = min % 60;
  return h ? `${h} h${m ? ` ${m} min` : ''}` : `${m} min`;
}

function grDuration(sec) {
  sec = Math.round(sec || 0);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`;
}

function grDate(str, opts) {
  const [y, mo, d] = str.split('-').map(Number);
  return new Date(y, mo - 1, d).toLocaleDateString('en-GB', opts || {weekday: 'short', day: 'numeric', month: 'short'});
}

// Strava/Garmin-style activity card
// Quality / speed / easy / junk (intensity.run_kind): junk = too fast for easy, too easy for quality
const GR_KIND = {quality: 'Quality', speed: 'Speed', easy: 'Easy', junk: '⚠ Junk'};
const GR_TYPE = {vo2: 'VO2 max', threshold: 'Threshold', tempo: 'Tempo'};
function grKindBadge(a) {
  if (!a.run_kind) return '';
  const label = GR_KIND[a.run_kind] + (a.run_kind === 'quality' && GR_TYPE[a.run_type] ? ` · ${GR_TYPE[a.run_type]}` : '');
  return `<span class="kind-badge kind-${grEsc(a.run_kind)}" title="${grEsc(a.run_kind_why || '')}">${grEsc(label)}</span>`;
}

function grRunCard(a) {
  const metrics = [
    ['Distance', `${a.distance_km}<small> km</small>`],
    ['Pace', `${grPace(a.avg_pace_sec_km)}<small> /km</small>`],
    ['Time', grDuration(a.duration_sec)],
  ];
  if (a.avg_hr) metrics.push(['Avg HR', `${a.avg_hr}<small> bpm</small>`]);
  if (a.load != null) metrics.push(['Rel. effort', `${a.load}`]);
  else if (a.relative_effort != null) metrics.push(['Rel. Effort', `${a.relative_effort}`]);
  const when = [grDate(a.date, {weekday: 'long', day: 'numeric', month: 'short'}), a.start_time,
                a.elevation_m ? `${Math.round(a.elevation_m)} m elev` : null].filter(Boolean).join(' · ');
  return `<div class="run-card${a.shoe_issue && typeof grShoePicker === 'function' ? ` shoe-${a.shoe_issue === 'none' ? 'missing' : 'conflict'}` : ''}" data-activity="${a.id}">
    <div class="run-card-head">
      <div class="run-avatar">🏃</div>
      <div class="run-card-titles">
        <div class="run-title">${a.id ? `<a href="/run/${a.id}" onclick="event.stopPropagation()" title="Splits, map, charts and weather">${grEsc(a.name)}</a>` : grEsc(a.name)}</div>
        <div class="run-sub">${when}</div>
      </div>
      ${grKindBadge(a)}<span class="badge badge-${grEsc(a.source)}">${grEsc(a.source)}</span>
    </div>
    <div class="run-metrics">
      ${metrics.map(([l, v]) => `<div class="metric"><span class="metric-label">${l}</span><span class="metric-value">${v}</span></div>`).join('')}
    </div>
    ${typeof grShoePicker === 'function' && (a.strava_id || a.garmin_id) ? grShoePicker(a) : ''}
  </div>`;
}


// ── Sync with progress bar (all apps or just one) ─────────────────────────────
function grSyncUI() {
  let el = document.getElementById('grSyncProgress');
  if (!el) {
    el = document.createElement('div');
    el.id = 'grSyncProgress';
    el.className = 'sync-progress';
    el.innerHTML = '<div class="sync-bar"><div class="sync-fill"></div></div><div class="sync-label"></div>';
    document.body.appendChild(el);
  }
  return el;
}

function grToggleSyncMenu(e) {
  e.stopPropagation();
  const m = e.currentTarget.parentElement.querySelector('.sync-menu');
  m.classList.toggle('open');
}
document.addEventListener('click', () => document.querySelectorAll('.sync-menu.open').forEach(m => m.classList.remove('open')));

// Typed something since the page loaded: a sync must not reload the page and lose it
let grEdited = false;
document.addEventListener('input', () => { grEdited = true; });

// Reload from a script. Only your own F5 starts the quick sync, so tell the next load to skip it.
function grReload() {
  try { sessionStorage.setItem('grSkipAutoSync', '1'); } catch (e) {}
  window.location.reload();
}

// opts.auto: the quiet quick sync run on F5 — only the steps in app.QUICK_STEPS; no reload unless new
// activities came in. The Sync button (and its one-app menu) runs every step.
async function grSync(apps, opts = {}) {
  apps = apps || ['strava', 'garmin', 'outlook', 'hevy'];
  const auto = !!opts.auto;
  document.querySelectorAll('.sync-menu.open').forEach(m => m.classList.remove('open'));
  const btns = document.querySelectorAll('.sync-split button');
  btns.forEach(b => b.disabled = true);
  const ui = grSyncUI(), fill = ui.querySelector('.sync-fill'), label = ui.querySelector('.sync-label');
  ui.classList.add('show'); ui.classList.remove('done', 'failed');
  fill.style.width = '3%'; label.textContent = auto ? 'Quick sync…' : 'Starting full sync…';

  const info = await (await fetch(`/api/sync/steps?apps=${apps.join(',')}${auto ? '&quick=1' : ''}`)).json();
  const steps = info.steps;
  if (!steps.length) {
    if (auto) { ui.classList.remove('show'); btns.forEach(b => b.disabled = false); return; }
    label.textContent = 'Nothing to sync — connect the app in Settings first.';
    ui.classList.add('failed');
    setTimeout(() => ui.classList.remove('show'), 4000);
    btns.forEach(b => b.disabled = false);
    return;
  }
  // Safe to delete missed runs only if every connected run app is synced (and succeeds) in this run
  const runApps = ['strava', 'garmin'].filter(a => info.connected[a]);
  let removeMissed = runApps.length > 0 && runApps.every(a => apps.includes(a));
  const summary = [], errors = [];
  for (let i = 0; i < steps.length; i++) {
    const s = steps[i];
    label.textContent = `Syncing ${s.label}… (${i + 1}/${steps.length})`;
    fill.style.width = `${Math.max(3, (i / steps.length) * 100)}%`;
    try {
      const r = await (await fetch(`/api/sync/step/${s.id}`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({remove_missed: removeMissed, quick: auto})})).json();
      if (!r.ok) {
        errors.push(`${s.label}: ${r.error || 'failed'}`);
        if (s.id.endsWith('_activities')) removeMissed = false;
      } else if (r.added) summary.push(`+${r.added} ${s.label.split(' ')[0]}`);
    } catch (e) {
      errors.push(`${s.label}: ${e.message || 'failed'}`);
      if (s.id.endsWith('_activities')) removeMissed = false;
    }
  }
  fill.style.width = '100%';
  if (errors.length) {
    ui.classList.add('failed');
    label.textContent = `Finished with problems — ${errors.join(' · ')}`;
  } else {
    ui.classList.add('done');
    label.textContent = `✓ Synced${summary.length ? ' · ' + summary.join(', ') : ''}`;
  }
  btns.forEach(b => b.disabled = false);
  try { localStorage.setItem('grLastSync', String(Date.now())); } catch (e) {}
  if (!auto) {
    if (grSyncChannel) grSyncChannel.postMessage('synced');   // other open tabs reload too (a channel never hears its own message)
    setTimeout(grReload, errors.length ? 5000 : 1200); return;
  }
  if (summary.length && !grEdited) { setTimeout(grReload, 1200); return; }
  if (summary.length) label.textContent += ' — refresh to see them';
  else if (typeof grRefresh === 'function') grRefresh();   // page re-runs its loaders in place
  setTimeout(() => ui.classList.remove('show'), errors.length ? 6000 : 2500);
}

// Auto-sync: only when you refresh the page (F5). The app also syncs once by itself when it
// starts (on boot); if that's still running, show it and refresh the page when it finishes.
// Opening the site or moving between pages/tabs never syncs.
document.addEventListener('DOMContentLoaded', () => {
  if (!document.querySelector('.sync-split')) return;
  let skip = false;
  try { skip = !!sessionStorage.getItem('grSkipAutoSync'); sessionStorage.removeItem('grSkipAutoSync'); } catch (e) {}
  if (skip) return;
  const nav = performance.getEntriesByType && performance.getEntriesByType('navigation')[0];
  if (nav && nav.type === 'reload') { grSync(null, {auto: true}); return; }
  grWatchBootSync();
});

async function grWatchBootSync() {
  let st;
  try { st = await (await fetch('/api/sync/boot')).json(); } catch (e) { return; }
  if (!st.running) return;
  const ui = grSyncUI(), fill = ui.querySelector('.sync-fill'), label = ui.querySelector('.sync-label');
  ui.classList.add('show'); ui.classList.remove('done', 'failed'); fill.style.width = '50%';
  while (st.running) {
    label.textContent = `Syncing after start-up${st.step ? ` — ${st.step}` : ''}…`;
    await new Promise(r => setTimeout(r, 2000));
    try { st = await (await fetch('/api/sync/boot')).json(); } catch (e) { break; }
  }
  fill.style.width = '100%';
  ui.classList.add(st && st.errors && st.errors.length ? 'failed' : 'done');
  label.textContent = st && st.errors && st.errors.length ? `Start-up sync finished with problems — ${st.errors.join(' · ')}`
    : `Start-up sync done${st && st.added ? ` — +${st.added} new` : ''}`;
  if (st && st.added && !grEdited) { setTimeout(grReload, 1200); return; }
  if (typeof grRefresh === 'function') grRefresh();
  setTimeout(() => ui.classList.remove('show'), st && st.errors && st.errors.length ? 6000 : 2500);
}

// Old name kept for existing buttons
function syncAll() { return grSync(); }

// ── Page tabs (Progress, Body) ───────────────────────────────────────────────
// <div class="tab-switcher page-tabs"> buttons with data-tab="x" show #tab-x and
// hide the other panels; ?tab=x opens a tab directly.
document.addEventListener('DOMContentLoaded', function () {
  const bar = document.querySelector('.page-tabs');
  if (!bar) return;
  const btns = [...bar.querySelectorAll('button.tab-btn')];   // <a> tabs are links to other pages
  const names = btns.map(b => b.dataset.tab);
  function show(tab) {
    names.forEach(t => { const p = document.getElementById(`tab-${t}`); if (p) p.style.display = t === tab ? '' : 'none'; });
    btns.forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
    history.replaceState(null, '', `?tab=${tab}`);
    window.dispatchEvent(new Event('resize'));   // let Chart.js size charts that were hidden
  }
  btns.forEach(b => b.addEventListener('click', () => show(b.dataset.tab)));
  const want = new URLSearchParams(location.search).get('tab');
  if (want && names.includes(want)) show(want);
});

// A full sync in another tab: show its results here too
const grSyncChannel = (() => { try { return new BroadcastChannel('gr-sync'); } catch (e) { return null; } })();
if (grSyncChannel) {
  grSyncChannel.onmessage = () => { if (!grEdited) grReload(); };
}
