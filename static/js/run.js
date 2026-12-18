// Run detail page (/run/<id>): stats, route map (Leaflet), pace / HR / elevation charts (pointing at one shows the place on the map),
// splits, laps, best efforts and the weather — from /api/runs/<id>/detail.

const RUN_ID = +document.getElementById('runTitle').dataset.runId;
let runMap = null, runAct = null;

function rPace(sec) { return sec ? `${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, '0')}` : 'None'; }

async function loadRun(refresh = false) {
  let d;
  try {
    d = await (await fetch(`/api/runs/${RUN_ID}/detail${refresh ? '?refresh=1' : ''}`)).json();
  } catch (e) { d = {ok: false, error: e.message}; }
  if (!d.ok) {
    document.getElementById('runError').innerHTML = `<p class="why-line is-bad">${grEsc(d.error || "Couldn't load this run")}</p>`;
    return;
  }
  const a = runAct = d.activity;
  document.getElementById('runError').innerHTML = '';
  document.getElementById('runTitle').textContent = a.name;
  document.getElementById('runSub').textContent = [grDate(a.date, {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'}),
    a.start_time, d.device].filter(Boolean).join(', ') + '.';
  document.getElementById('runSource').textContent = /garmin/i.test(d.source || '') ? 'Garmin' : 'Strava';

  document.getElementById('runStats').innerHTML = [['Distance', `${a.distance_km} km`, ''], ['Time', grDuration(a.duration_sec), ''], ['Pace', `${rPace(a.avg_pace_sec_km)} /km`, ''],
    ...(a.avg_hr ? [['Heart rate', `${a.avg_hr} bpm`, a.max_hr ? `Highest ${a.max_hr}` : '']] : []), ...(a.elevation_m ? [['Climb', `${Math.round(a.elevation_m)} m`, '']] : []),
    ...(a.relative_effort != null ? [['Effort', a.relative_effort, '']] : []), ...(d.calories ? [['Calories', suInt(d.calories), '']] : [])].map(suTile).join('')
    + (d.description ? `<p class="pn-note" style="grid-column:1/-1">${grEsc(cText(d.description))}</p>` : '');

  // Shoe picker (same as on the Runs list)
  if (typeof loadShoes === 'function') {
    if (!GR_SHOES) { try { const s = await (await fetch('/api/shoes')).json(); GR_SHOES = s.shoes; GR_SHOES_INFO = s; } catch (e) {} }
    document.getElementById('runShoe').innerHTML = (a.strava_id || a.garmin_id) && GR_SHOES ? grShoePicker(a) : '';
  }

  // Weather
  const w = d.weather;
  document.getElementById('runWeather').innerHTML = w ? `<div>
      <span class="run-w-temp">${w.temp != null ? Math.round(w.temp) + '°C' : ''}</span>
      <span>${[w.sky, w.feels != null ? `feels ${Math.round(w.feels)}°C` : '', w.wind_kmh != null ? `wind ${Math.round(w.wind_kmh)} km/h` : '',
               w.rain_mm ? `${w.rain_mm} mm rain` : 'dry', w.humidity != null ? `${Math.round(w.humidity)}% humidity` : ''].filter(Boolean).map(grEsc).join(', ')}</span>
    </div>` : `<p class="muted">${d.weather_error ? "Couldn't get the weather for this run." : 'No location or start time, so no weather.'}</p>`;

  // Best efforts
  const be = d.best_efforts || [];
  document.getElementById('runEfforts').innerHTML = be.length ? `<table class="run-table"><tbody>${be.map(e => `<tr>
      <td>${grEsc(e.name)}</td><td>${grDuration(e.sec)}</td>
      <td>${e.pr_rank === 1 ? '<span class="pb-badge">Personal best</span>' : e.pr_rank ? `<span class="muted">${e.pr_rank === 2 ? '2nd' : '3rd'} best</span>` : ''}</td></tr>`).join('')}</tbody></table>`
    : `<p class="muted">${d.source === 'strava' || d.source === 'strava-summary' ? 'No best efforts on this run.' : 'Best efforts come from Strava.'}</p>`;

  // Splits & laps
  const table = (rows, first) => rows.length ? `<table class="run-table"><thead><tr><th>${first}</th><th>Pace</th><th>Time</th><th>Heart rate</th><th></th></tr></thead><tbody>${
    rows.map(r => `<tr><td>${grEsc(String(r.name || r.km))}${r.distance && Math.abs(r.distance - 1000) > 50 && !r.name ? ` <span class="muted">(${(r.distance / 1000).toFixed(2)})</span>` : ''}</td>
      <td>${rPace(r.pace)}</td><td>${grDuration(r.sec)}</td><td>${r.hr || ''}</td>
      <td><div class="split-bar" style="width:${r.pace ? Math.max(8, Math.min(100, (1 - (r.pace - fastest) / spread) * 100)) : 0}%"></div></td></tr>`).join('')}</tbody></table>` : '<p class="muted">None recorded.</p>';
  const pool = [...(d.splits || []), ...(d.laps || []), ...(d.segments || [])].map(r => r.pace).filter(Boolean);
  const fastest = Math.min(...pool), spread = Math.max(30, Math.max(...pool) - fastest) * 1.2;
  // Auto splits (run_detail.segments): where the pace changed — reps, recoveries, warm-up, cool-down
  const segTable = rows => `<table class="run-table seg-table"><thead><tr><th></th><th>From</th><th>Distance</th><th>Time</th><th>Pace</th><th>Heart rate</th><th></th></tr></thead><tbody>${
    rows.map(r => `<tr class="seg-${r.kind}"><td>${grEsc(r.label)}</td><td class="muted">${r.start_km.toFixed(2)} km</td>
      <td>${r.distance >= 1000 ? (r.distance / 1000).toFixed(2) + ' km' : r.distance + ' m'}</td><td>${grDuration(r.sec)}</td>
      <td>${rPace(r.pace)}</td><td>${r.hr || ''}</td>
      <td><div class="split-bar" style="width:${r.pace ? Math.max(8, Math.min(100, (1 - (r.pace - fastest) / spread) * 100)) : 0}%"></div></td></tr>`).join('')}</tbody></table>`;
  // Auto = intervals (warm-up / reps / recoveries) or loops of a route; a plain run is just per km
  const loopNote = d.auto_splits === 'loops' ? (() => { const L = d.segments.filter(s => s.label.startsWith('Loop'));
    return `<p class="pn-note">${L.length} loops of about ${(L.reduce((t, s) => t + s.distance, 0) / L.length / 1000).toFixed(2)} km${d.stream ? '' : ', timed at your average pace'}</p>`; })() : '';
  RUN_SPLITS = {auto: (d.segments || []).length > 1 && d.auto_splits !== 'km' ? loopNote + segTable(d.segments) : null,
                km: table(d.splits || [], 'km')};
  document.querySelector('.seg-toggle').style.display = RUN_SPLITS.auto ? '' : 'none';
  document.querySelector('.seg-toggle [data-split="auto"]').textContent = d.auto_splits === 'loops' ? 'By loop' : 'By pace';
  showSplits(RUN_SPLITS.auto ? 'auto' : 'km');
  document.getElementById('runLaps').innerHTML = table(d.laps || [], 'Lap');

  // Pace (faster is higher), heart rate and elevation against distance; pace is evened out over 7 points (GPS jumps about) and stops are cut off
  const st = d.stream || [], route = d.route || [];
  if (st.length) {
    const paces = st.map(p => p[1]).filter(Boolean).sort((x, y) => x - y), slow = (paces[Math.floor(paces.length * 0.98)] || 600) + 15;
    const line = (name, k, cls, fmt, more) => ({name, kind: 'line', series: [{cls, values: st.map((p, i) => k === 1 ? p[1] && suMean(st.slice(Math.max(0, i - 3), i + 4).filter(q => q[1]).map(q => Math.min(q[1], slow))) || null : p[k] ?? null)}], fmt, when: km => `${km.toFixed(2)} km`, tick: km => `${km.toFixed(1)} km`, ...more});
    suGroup('runCharts', [line('Pace, faster is higher', 1, 'run', s => `${suPace(s)} /km`, {flip: true, units: 'time', tight: 30, axis: suPace}), line('Heart rate', 2, 'hr', v => `${Math.round(v)} bpm`), line('Elevation', 3, '', v => `${Math.round(v)} m`, {tight: 10})]
      .filter(c => c.series[0].values.some(v => v != null)), st.map(p => p[0]), 'this run', i => rAt(i == null ? null : st[i][0]));
  } else document.getElementById('runCharts').innerHTML = '';

  // Map
  const mapEl = document.getElementById('runMap');
  if (!route.length) { mapEl.innerHTML = '<p class="muted">No route: a treadmill run, or one added by hand.</p>'; }
  else if (typeof L === 'undefined') { mapEl.innerHTML = "<p class=\"muted\">The map library didn't load (are you offline?).</p>"; }
  else {
    if (runMap) runMap.remove();
    mapEl.innerHTML = '';
    runMap = L.map(mapEl, {scrollWheelZoom: false});
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19, attribution: '&copy; OpenStreetMap contributors', className: 'run-tiles'}).addTo(runMap);
    const css = getComputedStyle(document.documentElement), ink = css.getPropertyValue('--ink').trim(), run = css.getPropertyValue('--run').trim();
    const line = L.polyline(route, {color: run, weight: 4}).addTo(runMap);
    L.circleMarker(route[0], {radius: 6, color: ink, fillColor: run, fillOpacity: 1}).bindTooltip('Start').addTo(runMap);
    L.circleMarker(route[route.length - 1], {radius: 6, color: ink, fillColor: ink, fillOpacity: 1}).bindTooltip('Finish').addTo(runMap);
    runMap.fitBounds(line.getBounds(), {padding: [20, 20]});
    const far = [0]; route.slice(1).forEach((p, i) => far.push(far[i] + runMap.distance(route[i], p)));
    runMap.gr = {route, far, total: st.length ? st[st.length - 1][0] : a.distance_km, dot: L.circleMarker(route[0], {radius: 7, color: css.getPropertyValue('--bg').trim(), weight: 2, fillColor: ink, fillOpacity: 1})};
  }
}

// The place on the map for a distance along the run
function rAt(km) {
  const g = runMap && runMap.gr; if (!g) return;
  if (km == null) { g.dot.remove(); return; }
  const want = km / g.total * g.far[g.far.length - 1], i = g.far.findIndex(m => m >= want);
  g.dot.setLatLng(g.route[i < 0 ? g.route.length - 1 : i]).addTo(runMap);
}

loadRun();

// Put a run's date, time or distance right, here and in its calendar event; Strava and Garmin keep theirs
function editRun(show = true) {
  const f = document.getElementById('editRow'), a = runAct; if (!a) return;
  f.hidden = !show; if (!show) return;
  Object.assign(f.date, {value: a.date}); f.start_time.value = a.start_time || ''; f.distance_km.value = a.distance_km; f.time.value = grDuration(a.duration_sec); f.elevation_m.value = a.elevation_m || '';
  f.date.focus();
}
function saveRunEdit(ev) {
  ev.preventDefault();
  const f = ev.target, send = {date: f.date.value, start_time: f.start_time.value, distance_km: f.distance_km.value, elevation_m: f.elevation_m.value};
  if (f.time.value !== grDuration(runAct.duration_sec)) send.duration_sec = f.time.value.split(':').reduce((t, x) => t * 60 + +x, 0);
  suSave(ev.submitter, document.getElementById('editMsg'), () => cSend('/api/activities/' + RUN_ID, send, 'PATCH'), async () => { editRun(false); await loadRun(); });
}


// Rename on Strava and Garmin (names.rename); the app won't auto-rename the run after this
function renameRun(show = true) {
  const row = document.getElementById('renameRow');
  row.hidden = !show;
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
  document.title = `${name}, ${document.title.split(', ').pop()}`;
  msg.textContent = '';
  renameRun(false);
  if (r.errors && r.errors.length) alert('Renamed on ' + r.renamed.join(' and ') + ', but: ' + r.errors.join('; '));
}

let RUN_SPLITS = {};
function showSplits(which) {
  document.getElementById('runSplits').innerHTML = RUN_SPLITS[which] || RUN_SPLITS.km || '';
  document.querySelectorAll('.seg-toggle button').forEach(b => b.setAttribute('aria-pressed', b.dataset.split === which));
}
