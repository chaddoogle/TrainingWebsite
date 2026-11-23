// Extracted from templates/dashboard.html — page script for /dashboard.
// Only loaded when garmin_connected (see the template).
const accent2  = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim();
const textMuted2 = getComputedStyle(document.documentElement).getPropertyValue('--text-muted').trim();
const success2 = getComputedStyle(document.documentElement).getPropertyValue('--success').trim();
const warning2 = getComputedStyle(document.documentElement).getPropertyValue('--warning').trim();

const hChartDefaults = {
  responsive: true, maintainAspectRatio: false,
  plugins: { legend: { display: false } },
  scales: {
    x: { ticks: { color: textMuted2, maxTicksLimit: 8, maxRotation: 0 }, grid: { color: 'rgba(255,255,255,0.05)' } },
    y: { ticks: { color: textMuted2 }, grid: { color: 'rgba(255,255,255,0.05)' } }
  }
};

const hCharts = {};
function destroyHChart(id) { if (hCharts[id]) { hCharts[id].destroy(); delete hCharts[id]; } }
function fmtSecH(s) { if (!s) return '—'; const h = Math.floor(s/3600), m = Math.floor((s%3600)/60); return `${h}h ${m}m`; }
function shortDateH(d) { return d ? d.slice(5) : ''; }

function buildHLine(id, labels, data, color, unit) {
  destroyHChart(id);
  const ctx = document.getElementById(id); if (!ctx) return;
  hCharts[id] = new Chart(ctx, {
    type: 'line',
    data: { labels, datasets: [{ data, borderColor: color, backgroundColor: color+'22', borderWidth: 2, pointRadius: 3, tension: 0.3, spanGaps: true }] },
    options: { ...hChartDefaults, scales: { ...hChartDefaults.scales, y: { ...hChartDefaults.scales.y, ticks: { ...hChartDefaults.scales.y.ticks, callback: v => v+(unit||'') } } } }
  });
}
function buildHBar(id, labels, data, color, unit) {
  destroyHChart(id);
  const ctx = document.getElementById(id); if (!ctx) return;
  hCharts[id] = new Chart(ctx, {
    type: 'bar',
    data: { labels, datasets: [{ data, backgroundColor: color+'bb', borderRadius: 4 }] },
    options: { ...hChartDefaults, scales: { ...hChartDefaults.scales, y: { ...hChartDefaults.scales.y, ticks: { ...hChartDefaults.scales.y.ticks, callback: v => v+(unit||'') } } } }
  });
}
function buildSleepHChart(id, labels, deep, rem, light) {
  destroyHChart(id);
  const ctx = document.getElementById(id); if (!ctx) return;
  const toH = arr => arr.map(v => v ? +(v/3600).toFixed(2) : null);
  hCharts[id] = new Chart(ctx, {
    type: 'bar',
    data: { labels, datasets: [
      { label:'Deep', data: toH(deep), backgroundColor:'#1f6feb', borderRadius:2 },
      { label:'REM',  data: toH(rem),  backgroundColor: accent2+'bb', borderRadius:2 },
      { label:'Light',data: toH(light), backgroundColor: textMuted2+'88', borderRadius:2 },
    ]},
    options: { ...hChartDefaults,
      plugins: { legend: { display:true, labels:{color:textMuted2,boxWidth:12,font:{size:11}} } },
      scales: { ...hChartDefaults.scales, x:{...hChartDefaults.scales.x,stacked:true}, y:{...hChartDefaults.scales.y,stacked:true,ticks:{...hChartDefaults.scales.y.ticks,callback:v=>v+'h'}} }
    }
  });
}

async function loadWellness() {
  const res = await fetch('/api/garmin/wellness?days=30');
  const json = await res.json();
  const rows = json.wellness || [];
  if (!rows.length) return;
  const labels = rows.map(r => shortDateH(r.date));
  const lastWith = f => { for (let i=rows.length-1;i>=0;i--) if (rows[i][f]!=null) return rows[i][f]; return null; };
  document.getElementById('statSteps').textContent   = lastWith('steps')?.toLocaleString() || '—';
  document.getElementById('statHR').textContent      = (lastWith('resting_hr')||'—') + (lastWith('resting_hr')?' bpm':'');
  document.getElementById('statSleep').textContent   = fmtSecH(lastWith('sleep_sec'));
  document.getElementById('statBattery').textContent = (lastWith('body_battery_high')||'—') + (lastWith('body_battery_high')?'%':'');
  document.getElementById('statHRV').textContent     = lastWith('hrv_weekly_avg') ? Math.round(lastWith('hrv_weekly_avg'))+' ms' : '—';
  document.getElementById('statStress').textContent  = lastWith('avg_stress') || '—';
  buildHBar('stepsChart', labels, rows.map(r=>r.steps), accent2);
  buildHLine('hrChart', labels, rows.map(r=>r.resting_hr), accent2, ' bpm');
  buildSleepHChart('sleepChart', labels, rows.map(r=>r.deep_sleep_sec), rows.map(r=>r.rem_sleep_sec), rows.map(r=>r.light_sleep_sec));
  buildHLine('batteryChart', labels, rows.map(r=>r.body_battery_high), success2, '%');
  buildHLine('hrvChart', labels, rows.map(r=>r.hrv_weekly_avg), warning2, ' ms');
  buildHLine('stressChart', labels, rows.map(r=>r.avg_stress), '#a371f7');
}

async function syncWellness() {
  const btn = event.target;
  btn.disabled = true; btn.textContent = 'Syncing...';
  try {
    const res = await fetch('/api/garmin/sync/wellness', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({days:30})});
    const data = await res.json();
    btn.textContent = data.ok ? `✓ Synced ${data.added} days` : 'Error';
    if (data.ok) loadWellness();
  } catch { btn.textContent = 'Failed'; }
  setTimeout(() => { btn.disabled=false; btn.textContent='⟳ Sync Wellness'; }, 4000);
}

loadWellness();
loadFitness();

// ── Garmin fitness numbers (VO2 max, Training Readiness / Status, HRV, threshold, endurance) ──
async function loadFitness() {
  const el = document.getElementById('fitnessGrid');
  if (!el) return;
  const d = await (await fetch('/api/fitness')).json();
  const f = d.fitness;
  if (!f) { el.innerHTML = '<p class="muted">Nothing from Garmin yet — it arrives with the next Garmin sync.</p>'; return; }
  document.getElementById('fitnessSub').textContent = `from Garmin · ${grDate(f.date, {day: 'numeric', month: 'short'})}`;
  const tile = (label, value, sub) => value == null || value === '' ? '' :
    `<div class="fit-tile"><span class="metric-label">${label}</span><span class="fit-value">${value}</span>${sub ? `<span class="muted fit-sub">${sub}</span>` : ''}</div>`;
  const r = f.readiness || {}, s = f.status || {}, h = f.hrv || {}, lt = f.lactate || {};
  const pace = p => p ? `${Math.floor(p / 60)}:${String(p % 60).padStart(2, '0')}<small> /km</small>` : null;
  el.innerHTML = [
    tile('Training Readiness', r.score, [r.level, r.recovery_h ? `${r.recovery_h} h recovery` : ''].filter(Boolean).map(grEsc).join(' · ')),
    tile('Training Status', s.label ? grEsc(s.label) : null, [s.acwr ? `load ratio ${(+s.acwr).toFixed(1)}` : '', s.balance ? grEsc(s.balance) : ''].filter(Boolean).join(' · ')),
    tile('VO2 max', f.vo2max ? (+f.vo2max).toFixed(1) : null, 'running'),
    tile('HRV status', h.status ? grEsc(h.status) : null, [h.last_night ? `last night ${h.last_night} ms` : '', h.week_avg ? `7-day ${h.week_avg} ms` : '',
          h.low && h.high ? `normal ${h.low}–${h.high}` : ''].filter(Boolean).join(' · ')),
    tile('Lactate threshold', pace(lt.pace) || (lt.hr ? `${lt.hr}<small> bpm</small>` : null), lt.pace && lt.hr ? `at ${lt.hr} bpm` : ''),
    tile('Endurance Score', f.endurance && f.endurance.score, f.endurance && f.endurance.level ? grEsc(f.endurance.level) : ''),
    tile('Hill Score', f.hill && f.hill.score, ''),
  ].join('') || '<p class="muted">Garmin didn\'t send any fitness numbers.</p>';
  const hist = Object.entries(d.vo2_history || {});
  if (hist.length >= 2 && typeof Chart !== 'undefined') {
    document.getElementById('vo2Wrap').style.display = '';
    destroyHChart('vo2Chart');
    buildHLine('vo2Chart', hist.map(([k]) => shortDateH(k)), hist.map(([, v]) => v), '#22c55e', '');
  }
}
