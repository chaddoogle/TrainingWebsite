// Triathlon plugin: the Triathlon page (/triathlon) and the swims & rides on the Today
// week card (dashboard.js calls grSportPills / grSportDetail when a plugin defines them).
// Lives in sports/triathlon, so it can be changed without touching shared code.

const TRI_ICONS = {swim: '🏊', bike: '🚴', run: '🏃'};
const TRI_COLOURS = {swim: '#2aa7ff', bike: '#f59e0b', run: '#22c55e'};

// ── Today: week strip pills and the selected day's sessions ───────────────────

function grSportPills(d, past) {
  if (past || !(d.plan_sport || []).length) return '';
  return d.plan_sport.map(t => `<span class="pill pill-program" title="${grEsc(t.type)}">${t.icon} ${t.minutes} min</span>`).join('');
}

function grSportDetail(d, isPast) {
  if (isPast || !(d.plan_sport || []).length) return '';
  return `<div class="day-section"><div class="eyebrow">Swim &amp; bike</div>` + d.plan_sport.map(t => `
    <div class="sug-mini" style="margin-bottom:0.5rem;">
      <div style="font-weight:700;">${t.icon} ${grEsc(t.type)} <span class="muted" style="font-weight:400;">· ${t.minutes} min${t.hard ? ' · hard' : ''}</span></div>
      <p class="plan-desc" style="margin:0.3rem 0 0;">${grEsc(t.description)}</p>
      ${t.why ? `<p class="why-line"><strong>Why:</strong> ${grEsc(t.why)}</p>` : ''}
    </div>`).join('') + `</div>`;
}

// ── Triathlon page ────────────────────────────────────────────────────────────

async function loadTri() {
  if (!document.getElementById('triWeeks')) return;
  let d;
  try { d = await (await fetch('/api/tri')).json(); } catch (e) { d = {ok: false, error: 'Could not load'}; }
  if (!d.ok) {
    ['triRacesBody', 'triWeeks', 'triRecent'].forEach(id => document.getElementById(id).innerHTML = `<p class="muted">${grEsc(d.error)}</p>`);
    return;
  }
  renderTriRaces(d);
  renderTriWeeks(d);
  renderTriRecent(d);
}

function renderTriRaces(d) {
  const el = document.getElementById('triRacesBody');
  if (!d.races.length) {
    el.innerHTML = `<p class="muted">No triathlon booked. Add one under Events (type: Triathlon) and the plan builds towards it.</p>`;
    return;
  }
  el.innerHTML = d.races.map(r => `
    <div style="padding:0.75rem; background:var(--surface-2); border-radius:8px; margin-bottom:0.5rem;">
      <div style="display:flex; justify-content:space-between; flex-wrap:wrap; gap:0.5rem;">
        <div><strong>${grEsc(r.name)}</strong> <span class="muted">· ${grEsc(r.label)} · ${grDate(r.date.slice(0, 10))} · ${r.weeks_to_go} week${r.weeks_to_go === 1 ? '' : 's'} to go</span></div>
        <div style="font-size:1.3rem; font-weight:700;">${grDuration(r.total_sec)}${r.goal_time ? ` <span class="muted" style="font-size:0.85rem; font-weight:400;">goal ${grEsc(r.goal_time)}</span>` : ''}</div>
      </div>
      <div style="display:flex; gap:1rem; flex-wrap:wrap; margin-top:0.4rem; font-size:0.88rem;">
        ${r.legs.map(l => `<span title="Based on ${grEsc(l.basis)}">${TRI_ICONS[l.sport]} ${l.km} km · ${grDuration(l.sec)}</span>`).join('')}
        <span class="muted">+ ${r.transitions_min} min transitions</span>
      </div>
      <p class="muted" style="font-size:0.8rem; margin:0.3rem 0 0;">Based on ${r.legs.map(l => grEsc(l.basis)).join(' · ')}</p>
    </div>`).join('');
}

function renderTriWeeks(d) {
  document.getElementById('triPaces').textContent =
    [d.swim_pace && `Swim ${d.swim_pace}/100 m`, d.bike_kmh && `Bike ${d.bike_kmh} km/h`].filter(Boolean).join(' · ');
  const max = Math.max(60, ...d.weeks.map(w => w.swim_min + w.bike_min + w.run_min));
  const legend = ['swim', 'bike', 'run'].map(s => `<span><span style="display:inline-block; width:0.7rem; height:0.7rem; border-radius:2px; background:${TRI_COLOURS[s]};"></span> ${s}</span>`).join(' ');
  document.getElementById('triWeeks').innerHTML = `<div class="muted" style="display:flex; gap:0.8rem; font-size:0.8rem; margin-bottom:0.5rem;">${legend}</div>` +
    d.weeks.map(w => {
      const total = w.swim_min + w.bike_min + w.run_min;
      const seg = s => w[s + '_min'] ? `<div title="${s}: ${grHours(w[s + '_min'])} · ${w[s + '_km']} km" style="width:${w[s + '_min'] / max * 100}%; background:${TRI_COLOURS[s]};"></div>` : '';
      return `<div style="display:flex; align-items:center; gap:0.6rem; margin-bottom:0.3rem; font-size:0.85rem;">
        <span class="muted" style="width:4.2rem; flex-shrink:0;">${grDate(w.week_start, {day: 'numeric', month: 'short'})}</span>
        <div style="flex:1; display:flex; height:0.9rem; border-radius:4px; overflow:hidden; background:var(--surface-2);">${seg('swim')}${seg('bike')}${seg('run')}</div>
        <span style="width:4.5rem; text-align:right; flex-shrink:0;">${total ? grHours(total) : '—'}</span></div>`;
    }).join('');
}

function renderTriRecent(d) {
  const el = document.getElementById('triRecent');
  if (!d.recent.length) {
    el.innerHTML = `<p class="muted">No swims or rides yet. They come in from Strava (and Garmin) when you sync.</p>`;
    return;
  }
  el.innerHTML = d.recent.map(a => {
    const speed = a.sport === 'swim'
      ? (a.distance_km ? `${grPace(a.duration_sec / (a.distance_km * 10))}/100 m` : '')
      : (a.duration_sec ? `${(a.distance_km / (a.duration_sec / 3600)).toFixed(1)} km/h` : '');
    return `<div style="display:flex; gap:0.75rem; align-items:center; padding:0.5rem 0.6rem; background:var(--surface-2); border-radius:8px; margin-bottom:0.35rem; flex-wrap:wrap;">
      <span style="font-size:1.3rem;">${a.icon}</span>
      <div style="flex:1; min-width:10rem;"><div style="font-weight:600;">${grEsc(a.name)}</div>
        <div class="muted" style="font-size:0.8rem;">${grDate(a.date)}${a.start_time ? ' · ' + grEsc(a.start_time) : ''}</div></div>
      <div style="font-size:0.85rem; text-align:right;">${a.sport === 'swim' ? Math.round(a.distance_km * 1000) + ' m' : a.distance_km.toFixed(1) + ' km'}
        · ${grDuration(a.duration_sec)}${speed ? ' · ' + speed : ''}${a.avg_hr ? ` · ♥ ${a.avg_hr}` : ''}${a.avg_watts ? ` · ${Math.round(a.avg_watts)} W` : ''}
        <span class="muted"> · load ${a.load}</span></div>
    </div>`;
  }).join('');
}

if (document.getElementById('triWeeks')) {
  window.grRefresh = loadTri;   // Sync button on the Triathlon page (Today keeps dashboard.js's)
  loadTri();
}
