// Run detail page (/run/<id>): stats, route map (Leaflet), pace / HR / elevation chart,
// splits, laps, best efforts and the weather — from /api/runs/<id>/detail.

const RUN_ID = +document.getElementById('runTitle').dataset.runId;
let runChart = null, runMap = null;

function rPace(sec) { return sec ? `${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, '0')}` : '—'; }

async function loadRun(refresh = false) {
  let d;
  try {
    d = await (await fetch(`/api/runs/${RUN_ID}/detail${refresh ? '?refresh=1' : ''}`)).json();
  } catch (e) { d = {ok: false, error: e.message}; }
  if (!d.ok) {
    document.getElementById('runError').innerHTML = `<p class="why-line is-bad">${grEsc(d.error || "Couldn't load this run")}</p>`;
    return;
  }
  const a = d.activity;
  document.getElementById('runTitle').textContent = a.name;
  document.getElementById('runSub').textContent = [grDate(a.date, {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'}),
    a.start_time, d.device].filter(Boolean).join(' · ');
  document.getElementById('runSource').textContent = d.source ? `from ${d.source.replace('-summary', '')}` : '';

  const stats = [
    ['Distance', `${a.distance_km}<small> km</small>`], ['Time', grDuration(a.duration_sec)],
    ['Pace', `${rPace(a.avg_pace_sec_km)}<small> /km</small>`],
    a.avg_hr ? ['Avg HR', `${a.avg_hr}<small> bpm</small>`] : null, a.max_hr ? ['Max HR', `${a.max_hr}<small> bpm</small>`] : null,
    a.elevation_m ? ['Elevation', `${Math.round(a.elevation_m)}<small> m</small>`] : null,
    a.relative_effort != null ? ['Rel. Effort', a.relative_effort] : null, d.calories ? ['Calories', Math.round(d.calories)] : null,
  ].filter(Boolean);
  document.getElementById('runStats').innerHTML = stats.map(([l, v]) =>
    `<div class="metric"><span class="metric-label">${l}</span><span class="metric-value">${v}</span></div>`).join('')
    + (d.description ? `<p class="run-desc">${grEsc(d.description)}</p>` : '');

  // Shoe picker (same as on the Runs list)
  if (typeof loadShoes === 'function') {
    if (!GR_SHOES) { try { const s = await (await fetch('/api/shoes')).json(); GR_SHOES = s.shoes; GR_SHOES_INFO = s; } catch (e) {} }
    document.getElementById('runShoe').innerHTML = (a.strava_id || a.garmin_id) && GR_SHOES ? grShoePicker(a) : '';
  }

  // Weather
  const w = d.weather;
  document.getElementById('runWeather').innerHTML = w ? `<div class="run-weather">
      <span class="run-w-temp">${w.temp != null ? Math.round(w.temp) + '°C' : '—'}</span>
      <span>${[w.sky, w.feels != null ? `feels ${Math.round(w.feels)}°C` : '', w.wind_kmh != null ? `wind ${Math.round(w.wind_kmh)} km/h` : '',
               w.rain_mm ? `${w.rain_mm} mm rain` : 'dry', w.humidity != null ? `${Math.round(w.humidity)}% humidity` : ''].filter(Boolean).map(grEsc).join(' · ')}</span>
    </div>` : `<p class="muted">${d.weather_error ? "Couldn't get the weather for this run." : 'No location or start time, so no weather.'}</p>`;

  // Best efforts
  const be = d.best_efforts || [];
  document.getElementById('runEfforts').innerHTML = be.length ? `<table class="run-table"><tbody>${be.map(e => `<tr>
      <td>${grEsc(e.name)}</td><td>${grDuration(e.sec)}</td>
      <td>${e.pr_rank === 1 ? '<span class="pb-badge">PB</span>' : e.pr_rank ? `<span class="muted">${e.pr_rank === 2 ? '2nd' : '3rd'} best</span>` : ''}</td></tr>`).join('')}</tbody></table>`
    : `<p class="muted">${d.source === 'strava' || d.source === 'strava-summary' ? 'No best efforts on this run.' : 'Best efforts come from Strava.'}</p>`;

  // Splits & laps
  const table = (rows, first) => rows.length ? `<table class="run-table"><thead><tr><th>${first}</th><th>Pace</th><th>Time</th><th>HR</th><th></th></tr></thead><tbody>${
    rows.map(r => `<tr><td>${grEsc(String(r.name || r.km))}${r.distance && Math.abs(r.distance - 1000) > 50 && !r.name ? ` <span class="muted">(${(r.distance / 1000).toFixed(2)})</span>` : ''}</td>
      <td>${rPace(r.pace)}</td><td>${grDuration(r.sec)}</td><td>${r.hr || ''}</td>
      <td><div class="split-bar" style="width:${r.pace ? Math.max(8, Math.min(100, (1 - (r.pace - fastest) / spread) * 100)) : 0}%"></div></td></tr>`).join('')}</tbody></table>` : '<p class="muted">None recorded.</p>';
  const pool = [...(d.splits || []), ...(d.laps || []), ...(d.segments || [])].map(r => r.pace).filter(Boolean);
  const fastest = Math.min(...pool), spread = Math.max(30, Math.max(...pool) - fastest) * 1.2;
  // Auto splits (run_detail.segments): where the pace changed — reps, recoveries, warm-up, cool-down
  const segTable = rows => `<table class="run-table seg-table"><thead><tr><th></th><th>From</th><th>Dist</th><th>Time</th><th>Pace</th><th>HR</th><th></th></tr></thead><tbody>${
    rows.map(r => `<tr class="seg-${r.kind}"><td>${grEsc(r.label)}</td><td class="muted">${r.start_km.toFixed(2)} km</td>
      <td>${r.distance >= 1000 ? (r.distance / 1000).toFixed(2) + ' km' : r.distance + ' m'}</td><td>${grDuration(r.sec)}</td>
      <td>${rPace(r.pace)}</td><td>${r.hr || ''}</td>
      <td><div class="split-bar" style="width:${r.pace ? Math.max(8, Math.min(100, (1 - (r.pace - fastest) / spread) * 100)) : 0}%"></div></td></tr>`).join('')}</tbody></table>`;
  // Auto = intervals (warm-up / reps / recoveries) or loops of a route; a plain run is just per km
  const loopNote = d.auto_splits === 'loops' ? (() => { const L = d.segments.filter(s => s.label.startsWith('Loop'));
    return `<p class="muted" style="font-size:0.8rem; margin:0 0 0.4rem;">${L.length} loops of ~${(L.reduce((t, s) => t + s.distance, 0) / L.length / 1000).toFixed(2)} km${d.stream ? '' : ' · times at your average pace (no pace data)'}</p>`; })() : '';
  RUN_SPLITS = {auto: (d.segments || []).length > 1 && d.auto_splits !== 'km' ? loopNote + segTable(d.segments) : null,
                km: table(d.splits || [], 'km')};
  document.querySelector('.seg-toggle').style.display = RUN_SPLITS.auto ? '' : 'none';
  document.querySelector('.seg-toggle [data-split="auto"]').textContent = d.auto_splits === 'loops' ? 'Loops' : 'Auto';
  showSplits(RUN_SPLITS.auto ? 'auto' : 'km');
  document.getElementById('runLaps').innerHTML = table(d.laps || [], 'Lap');

  // Chart: pace (inverted), HR and elevation against distance
  const st = d.stream || [];
  document.getElementById('chartsCard').style.display = st.length ? '' : 'none';
  if (st.length && typeof Chart !== 'undefined') {
    if (runChart) runChart.destroy();
    const css = getComputedStyle(document.documentElement);
    const grid = css.getPropertyValue('--border').trim() || '#333', txt = css.getPropertyValue('--text-muted').trim() || '#999';
    const paces = st.map(p => p[1]).filter(Boolean).sort((x, y) => x - y);
    const pMin = paces[Math.floor(paces.length * 0.02)] || 180, pMax = paces[Math.floor(paces.length * 0.98)] || 600;
    runChart = new Chart(document.getElementById('runChart'), {
      type: 'line',
      data: {datasets: [
        {label: 'Pace', data: st.map(p => ({x: p[0], y: p[1]})), yAxisID: 'pace', borderColor: '#3b82f6', borderWidth: 1.5, pointRadius: 0, tension: 0.3, spanGaps: true},
        {label: 'Heart rate', data: st.map(p => ({x: p[0], y: p[2]})), yAxisID: 'hr', borderColor: '#ef4444', borderWidth: 1.5, pointRadius: 0, tension: 0.3, spanGaps: true},
        {label: 'Elevation', data: st.map(p => ({x: p[0], y: p[3]})), yAxisID: 'elev', borderColor: 'transparent', backgroundColor: 'rgba(148,163,184,0.18)', fill: 'origin', pointRadius: 0, spanGaps: true},
      ]},
      options: {
        responsive: true, maintainAspectRatio: false, animation: false, interaction: {mode: 'index', intersect: false},
        plugins: {legend: {labels: {color: txt, boxWidth: 12}},
                  tooltip: {callbacks: {title: i => `${(+i[0].parsed.x).toFixed(2)} km`,
                    label: c => c.dataset.label === 'Pace' ? `Pace ${rPace(c.parsed.y)} /km` : c.dataset.label === 'Heart rate' ? `HR ${c.parsed.y} bpm` : `Elevation ${c.parsed.y} m`}}},
        scales: {
          x: {type: 'linear', ticks: {color: txt, callback: v => `${v} km`}, grid: {color: grid}},
          pace: {position: 'left', reverse: true, min: Math.max(120, pMin - 15), max: pMax + 15, ticks: {color: '#3b82f6', callback: v => rPace(v)}, grid: {color: grid}},
          hr: {position: 'right', ticks: {color: '#ef4444'}, grid: {display: false}},
          elev: {display: false},
        },
      },
    });
  }

  // Map
  const route = d.route || [];
  const mapEl = document.getElementById('runMap');
  if (!route.length) { mapEl.innerHTML = '<p class="muted">No GPS route (treadmill or manual run).</p>'; }
  else if (typeof L === 'undefined') { mapEl.innerHTML = "<p class=\"muted\">The map library didn't load (are you offline?).</p>"; }
  else {
    if (runMap) runMap.remove();
    mapEl.innerHTML = '';
    runMap = L.map(mapEl, {scrollWheelZoom: false});
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19, attribution: '&copy; OpenStreetMap contributors'}).addTo(runMap);
    const line = L.polyline(route, {color: '#f97316', weight: 4}).addTo(runMap);
    L.circleMarker(route[0], {radius: 6, color: '#22c55e', fillOpacity: 1}).addTo(runMap);
    L.circleMarker(route[route.length - 1], {radius: 6, color: '#ef4444', fillOpacity: 1}).addTo(runMap);
    runMap.fitBounds(line.getBounds(), {padding: [20, 20]});
  }
}

document.addEventListener('DOMContentLoaded', () => loadRun());


// Rename on Strava and Garmin (names.rename); the app won't auto-rename the run after this
function renameRun(show = true) {
  const row = document.getElementById('renameRow');
  row.style.display = show ? 'flex' : 'none';
  if (show) { const i = document.getElementById('renameInput'); i.value = document.getElementById('runTitle').textContent.trim(); i.focus(); i.select(); }
}
async function saveRunName() {
  const name = document.getElementById('renameInput').value.trim();
  const msg = document.getElementById('renameMsg');
  if (!name) return;
  msg.textContent = 'Renaming…';
  const r = await (await fetch(`/api/runs/${RUN_ID}/name`, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name})})).json();
  if (!r.ok) { msg.textContent = r.error || 'Could not rename'; return; }
  document.getElementById('runTitle').textContent = name;
  document.title = `${name} — ${document.title.split(' — ').slice(-1)[0]}`;
  msg.textContent = '';
  renameRun(false);
  if (r.errors && r.errors.length) alert('Renamed on ' + r.renamed.join(' and ') + ', but: ' + r.errors.join('; '));
}

let RUN_SPLITS = {};
function showSplits(which) {
  document.getElementById('runSplits').innerHTML = RUN_SPLITS[which] || RUN_SPLITS.km || '';
  document.querySelectorAll('.seg-toggle button').forEach(b => b.classList.toggle('active', b.dataset.split === which));
}
