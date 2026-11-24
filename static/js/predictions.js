// Running → Predictions: pick a distance; see today's estimate, its sources and how it's
// changed week by week (with your PB). The marathon shows the full marathon tracker instead.

let PRED_DIST = null, predChart = null;
const PRED_COLORS = {garmin: '--warning', races: '--success', lt: '--mt-hard'};

function predTime(sec) { return sec ? grDuration(sec) : '—'; }
function predPace(sec, metres) {
  if (!sec || !metres) return '';
  const p = sec / (metres / 1000);
  return `${Math.floor(p / 60)}:${String(Math.round(p % 60)).padStart(2, '0')} /km`;
}

async function loadPredictions(name) {
  const bar = document.getElementById('predDistances');
  if (!bar) return;
  if (name) PRED_DIST = name;
  try { PRED_DIST = PRED_DIST || localStorage.getItem('grPredDist') || 'Marathon'; } catch (e) { PRED_DIST = PRED_DIST || 'Marathon'; }
  let d;
  try { d = await (await fetch(`/api/predictions?distance=${encodeURIComponent(PRED_DIST)}`)).json(); }
  catch (e) { d = {ok: false}; }
  if (!d.ok) { PRED_DIST = 'Marathon'; bar.innerHTML = d.error ? `<p class="muted">${grEsc(d.error)}</p>` : ''; return; }
  try { localStorage.setItem('grPredDist', d.distance); } catch (e) {}
  bar.innerHTML = d.distances.map(n => `<button class="btn btn-sm ${n === d.distance ? 'btn-primary' : 'btn-secondary'}" onclick="loadPredictions('${n}')">${grEsc(n.replace('Half-Marathon', 'Half'))}</button>`).join('');

  const isMarathon = d.distance === 'Marathon';
  document.getElementById('predCard').style.display = isMarathon ? 'none' : '';
  const mt = document.getElementById('marathonCard');
  if (mt) mt.style.display = isMarathon ? '' : 'none';
  const pc = document.getElementById('pacingCard');
  if (pc) { pc.style.display = isMarathon ? '' : 'none'; if (isMarathon) loadPacing(); }
  if (isMarathon) { if (typeof loadMarathon === 'function') loadMarathon(); return; }

  const css = getComputedStyle(document.documentElement), v = n => css.getPropertyValue(n).trim();
  const ref = d.goal ? d.goal.seconds : d.pb && d.pb.seconds;      // what the gaps are measured against
  const gap = s => {
    if (!ref || !s) return '';
    const g = (s - ref) / 60, a = Math.abs(g);
    if (Math.round(a * 60) === 0) return `<span class="muted">level</span>`;
    const txt = a < 1 ? `${g > 0 ? '+' : '−'}${Math.round(a * 60)} s` : `${g > 0 ? '+' : '−'}${a.toFixed(1)} min`;
    return `<span style="color:${v(g > 0 ? '--warning' : '--success')};font-weight:600">${txt}</span>`;
  };
  const vs = d.goal ? 'vs goal' : 'vs PB';
  document.getElementById('predTitle').innerHTML = `&#127919; ${grEsc(d.distance)} prediction`;
  document.getElementById('predSub').textContent = d.event
    ? `${d.event.name} · ${d.event.weeks_to_go} week${d.event.weeks_to_go === 1 ? '' : 's'} to go${d.goal ? ` · goal ${predTime(d.goal.seconds)} (${predPace(d.goal.seconds, d.metres)})` : ''}`
    : d.pb ? `PB ${predTime(d.pb.seconds)}` : '';

  const srcs = d.now ? d.now.sources : [];
  const vals = srcs.map(s => s.seconds);
  const best = d.now ? `<div class="mt-best">
      <div class="eyebrow">Best estimate</div>
      <div class="mt-time" style="color:${v('--accent')}">${predTime(d.now.seconds)}</div>
      <div class="plan-line">${predPace(d.now.seconds, d.metres)}${ref ? ` · ${gap(d.now.seconds)} ${vs}` : ''}</div>
      ${vals.length > 1 ? `<div class="why-line" style="margin:0.25rem 0 0;">Range ${predTime(Math.min(...vals))} – ${predTime(Math.max(...vals))}</div>` : ''}
      <div class="why-line" style="margin:0.25rem 0 0;">${d.pb
        ? `PB ${predTime(d.pb.seconds)} (${predPace(d.pb.seconds, d.metres)}) · <a href="/run/${d.pb.run_id}">${grEsc(d.pb.run)}</a>, ${grDate(d.pb.date, {day: 'numeric', month: 'short', year: 'numeric'})}`
        : 'No best effort at this distance yet'}</div>
    </div>` : `<div class="mt-best"><div class="eyebrow">Best estimate</div><div class="muted">Not enough data yet.</div></div>`;
  const rows = srcs.map(s => `<div class="mt-src">
      <span class="mt-dot" style="background:${v(PRED_COLORS[s.key] || '--text-muted')}"></span>
      <div class="mt-src-main"><div><strong>${grEsc(s.label)}</strong> <span class="muted">· ${s.weight}% of estimate</span></div>
        <div class="why-line" style="margin:0;">${grEsc(s.from || '')}</div></div>
      <div class="mt-src-time"><strong>${predTime(s.seconds)}</strong><div class="why-line" style="margin:0;">${ref ? gap(s.seconds) : predPace(s.seconds, d.metres)}</div></div>
    </div>`).join('');
  document.getElementById('predGrid').innerHTML = `${best}<div class="mt-sources">${rows || '<p class="muted">No recent races, Garmin prediction or threshold pace to go on.</p>'}</div>`;
  document.getElementById('predNotes').innerHTML = (d.notes || []).map(n => `<p class="why-line">${grEsc(n)}</p>`).join('');

  if (typeof Chart === 'undefined') return;
  if (predChart) predChart.destroy();
  const ds = [{label: 'Best estimate', data: d.history.map(h => h.seconds), borderColor: v('--accent'), backgroundColor: v('--accent'),
               borderWidth: 3, tension: 0.3, spanGaps: true, pointRadius: 3}];
  for (const [k, l] of [['races', 'Races'], ['lt', 'Threshold pace']])
    if (d.history.some(h => h[k])) ds.push({label: l, data: d.history.map(h => h[k] ?? null), borderColor: v(PRED_COLORS[k]),
      backgroundColor: v(PRED_COLORS[k]), spanGaps: true, tension: 0.3, borderWidth: 1.5, pointRadius: 2, borderDash: [4, 3]});
  if (d.pb) ds.push({label: `PB ${predTime(d.pb.seconds)}`, data: d.history.map(() => d.pb.seconds), borderColor: '#f59e0b',
                     borderWidth: 1.5, pointRadius: 0, borderDash: [5, 4]});
  if (d.goal) ds.push({label: `Goal ${predTime(d.goal.seconds)}`, data: d.history.map(() => d.goal.seconds), borderColor: v('--success'),
                       borderWidth: 1.5, pointRadius: 0, borderDash: [2, 3]});
  predChart = new Chart(document.getElementById('predChart'), {
    type: 'line', data: {labels: d.history.map(h => grDate(h.date, {day: 'numeric', month: 'short'})), datasets: ds},
    options: {responsive: true, maintainAspectRatio: false, animation: false,
      plugins: {legend: {labels: {boxWidth: 12, color: v('--text-muted')}},
                tooltip: {callbacks: {label: c => `${c.dataset.label}: ${predTime(c.parsed.y)} (${predPace(c.parsed.y, d.metres)})`}}},
      scales: {x: {grid: {display: false}, ticks: {maxTicksLimit: 12}},
               y: {reverse: true, ticks: {callback: x => predTime(x)}, title: {display: true, text: 'Predicted time (faster ↑)', color: v('--text-muted')}}}},
  });
}

document.addEventListener('DOMContentLoaded', () => loadPredictions());

// Race pacing plan for the target race (pacing.py): goal or predicted time
let paceTarget = 'goal';
async function loadPacing(which) {
  if (which) paceTarget = which;
  const d = await (await fetch(`/api/pacing?target=${paceTarget}`)).json();
  const body = document.getElementById('paceBody');
  if (!d.ok) { body.innerHTML = `<p class="muted">${grEsc(d.error || 'No pacing plan yet.')}</p>`; document.getElementById('paceToggle').innerHTML = ''; return; }
  document.getElementById('paceToggle').innerHTML = [['goal', d.goal && `Goal ${d.goal}`], ['predicted', d.predicted && `Predicted ${d.predicted}`]]
    .filter(x => x[1]).map(([k, l]) => `<button class="btn btn-ghost btn-sm${d.which === k ? ' is-active' : ''}" onclick="loadPacing('${k}')">${grEsc(l)}</button>`).join('');
  const blocks = [];
  for (let i = 0; i < d.rows.length; i += 5) blocks.push(d.rows.slice(i, i + 5));
  body.innerHTML = `<p style="margin:0.2rem 0 0.6rem;"><strong>${grEsc(d.event)}</strong> · ${grEsc(d.total)} ·
      <strong>${grEsc(d.avg_pace)} /km</strong> average <span class="muted">(watch shows ~${grEsc(d.watch_pace)} — GPS reads ~0.5 % long)</span></p>
    <div class="pace-checks">${d.checkpoints.map(c => `<div class="metric"><span class="metric-label">${grEsc(c.label)}</span><span class="metric-value">${grEsc(c.time)}</span></div>`).join('')}</div>
    <p class="why-line">First 2 km ~5 s/km slower (crowded start), the rest a touch quicker to make it up. Gels: ${d.gels.map(g => `${grEsc(g.time)} (km ${g.km})`).join(' · ')}.
      ${d.weather ? `Race-day forecast: ${Math.round(d.weather.feels)}°C feels-like, ${d.weather.rain_chance}% rain.` : grEsc(d.weather_note || '')}</p>
    <details class="run-options"><summary>Every km</summary>
      <table class="st-table pace-table"><thead><tr><th>km</th><th>Pace</th><th>Watch</th><th>Time</th></tr></thead><tbody>
      ${d.rows.map(r => `<tr${Number.isInteger(r.km) && r.km % 5 === 0 ? ' class="pace-5k"' : ''}><td>${r.km}</td><td>${grEsc(r.pace)}</td><td class="muted">${grEsc(r.watch_pace)}</td><td>${grEsc(r.split)}</td></tr>`).join('')}
      </tbody></table></details>`;
}
