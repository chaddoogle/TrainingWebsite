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
