// Shared helpers used across pages (loaded from base.html)

function grEsc(str) {
  return String(str ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function grPace(sec) {
  if (!sec) return '—';
  const m = Math.floor(sec / 60), s = Math.round(sec % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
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
function grRunCard(a) {
  const metrics = [
    ['Distance', `${a.distance_km}<small> km</small>`],
    ['Pace', `${grPace(a.avg_pace_sec_km)}<small> /km</small>`],
    ['Time', grDuration(a.duration_sec)],
  ];
  if (a.avg_hr) metrics.push(['Avg HR', `${a.avg_hr}<small> bpm</small>`]);
  if (a.relative_effort != null)
    metrics.push([a.relative_effort_source ? 'Effort (Garmin)' : 'Rel. Effort', `${a.relative_effort}`]);
  const when = [grDate(a.date, {weekday: 'long', day: 'numeric', month: 'short'}), a.start_time,
                a.elevation_m ? `${Math.round(a.elevation_m)} m elev` : null].filter(Boolean).join(' · ');
  return `<div class="run-card">
    <div class="run-card-head">
      <div class="run-avatar">🏃</div>
      <div class="run-card-titles">
        <div class="run-title">${grEsc(a.name)}</div>
        <div class="run-sub">${when}</div>
      </div>
      <span class="badge badge-${grEsc(a.source)}">${grEsc(a.source)}</span>
    </div>
    <div class="run-metrics">
      ${metrics.map(([l, v]) => `<div class="metric"><span class="metric-label">${l}</span><span class="metric-value">${v}</span></div>`).join('')}
    </div>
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

async function grSync(apps) {
  apps = apps || ['strava', 'garmin', 'outlook'];
  document.querySelectorAll('.sync-menu.open').forEach(m => m.classList.remove('open'));
  const btns = document.querySelectorAll('.sync-split button');
  btns.forEach(b => b.disabled = true);
  const ui = grSyncUI(), fill = ui.querySelector('.sync-fill'), label = ui.querySelector('.sync-label');
  ui.classList.add('show'); ui.classList.remove('done', 'failed');
  fill.style.width = '3%'; label.textContent = 'Starting sync…';

  const info = await (await fetch(`/api/sync/steps?apps=${apps.join(',')}`)).json();
  const steps = info.steps;
  if (!steps.length) {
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
        body: JSON.stringify({remove_missed: removeMissed})})).json();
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
  setTimeout(() => window.location.reload(), errors.length ? 5000 : 1200);
}

// Old name kept for existing buttons
function syncAll() { return grSync(); }

// ── Page tabs (Progress, Body) ───────────────────────────────────────────────
// <div class="tab-switcher page-tabs"> buttons with data-tab="x" show #tab-x and
// hide the other panels; ?tab=x opens a tab directly.
document.addEventListener('DOMContentLoaded', function () {
  const bar = document.querySelector('.page-tabs');
  if (!bar) return;
  const btns = [...bar.querySelectorAll('.tab-btn')];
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
