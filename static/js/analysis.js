// Running → Analysis: intensity mix, time in HR zones, running form trends (analysis.py)
let anData = null, anZoneChart = null, anFormChart = null, anMetric = 'avg_cadence';
const AN_ZONE_COLORS = ['#7f93ad', '#2fbf71', '#f2c94c', '#f2994a', '#eb5757'];

async function loadAnalysis() {
  if (!document.getElementById('anMix')) return;
  anData = await (await fetch('/api/analysis')).json();
  const mix = anData.mix || [];
  document.getElementById('anMix').innerHTML = mix.map(m => `<div class="an-mix-item ${m.ok ? 'is-ok' : 'is-due'}">
      <div class="an-mix-head">${m.ok ? '✓' : '✗'} <strong>${grEsc(m.label)}</strong></div>
      <div class="muted">${m.days_ago == null ? 'not in the last 6 weeks' : m.days_ago === 0 ? 'today' : `${m.days_ago} days ago`}</div>
      ${m.run ? `<a href="/run/${m.run.id}" class="an-mix-run">${grEsc(m.run.name)}</a>` : ''}</div>`).join('');
  const j = anData.junk || {counts: {}};
  const c = j.counts || {};
  document.getElementById('anJunk').innerHTML = `<p style="font-size:0.85rem; margin:0.5rem 0;">Last 2 weeks:
      <span class="kind-badge kind-quality">${c.quality || 0} quality</span><span class="kind-badge kind-speed">${c.speed || 0} speed</span>
      <span class="kind-badge kind-easy">${c.easy || 0} easy</span><span class="kind-badge kind-junk">${c.junk || 0} junk</span></p>
    ${(j.runs || []).map(r => `<div class="an-junk">⚠ <a href="/run/${r.id}">${grEsc(r.name)}</a> <span class="muted">${grDate(r.date)} — ${grEsc(r.why)}</span></div>`).join('')}`;
  anDrawZones();
  anDrawForm();
}

function anCss(v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); }

function anDrawZones() {
  const z = anData.zones, weeks = z.weeks || [];
  document.getElementById('anZoneVerdict').textContent = z.verdict || '';
  document.getElementById('anZoneSrc').textContent = z.zones
    ? 'Zones: ' + z.zones.map(x => `Z${x.zone} ${x.low}–${x.high}`).join(' · ') + (z.zone_source ? ` (${z.zone_source})` : '') : '';
  if (typeof Chart === 'undefined') return;
  if (anZoneChart) anZoneChart.destroy();
  const muted = anCss('--text-muted');
  anZoneChart = new Chart(document.getElementById('anZones'), {
    data: {labels: weeks.map(w => grDate(w.week_start, {day: 'numeric', month: 'short'})), datasets: [
      ...[0, 1, 2, 3, 4].map(i => ({type: 'bar', label: `Z${i + 1}`, data: weeks.map(w => w.mins[i]), backgroundColor: AN_ZONE_COLORS[i], stack: 'z', yAxisID: 'min'})),
      {type: 'line', label: 'Easy %', data: weeks.map(w => w.easy_pct), borderColor: anCss('--accent'), backgroundColor: anCss('--accent'), tension: 0.3, yAxisID: 'pct'},
    ]},
    options: {responsive: true, maintainAspectRatio: false, plugins: {legend: {labels: {boxWidth: 12, color: muted}},
        tooltip: {callbacks: {footer: items => { const w = weeks[items[0].dataIndex]; return w.estimated ? `${w.estimated} run(s) estimated from average HR` : ''; }}}},
      scales: {x: {stacked: true, grid: {display: false}}, min: {stacked: true, beginAtZero: true, title: {display: true, text: 'minutes', color: muted}},
               pct: {position: 'right', min: 0, max: 100, grid: {display: false}, title: {display: true, text: 'easy %', color: muted}}}},
  });
}

function anDrawForm() {
  const f = anData.form, weeks = f.weeks || [];
  document.getElementById('anMetricBtns').innerHTML = (f.metrics || []).map(m =>
    `<button class="btn btn-ghost btn-sm${m.key === anMetric ? ' is-active' : ''}" onclick="anMetric='${m.key}';anDrawForm()">${grEsc(m.label)}</button>`).join('');
  document.getElementById('anFormSum').innerHTML = (f.summary || []).map(s => `<div class="metric"><span class="metric-label">${grEsc(s.label)}</span>
      <span class="metric-value">${s.now}<small> ${grEsc(s.unit)}</small></span>
      <span class="muted" style="font-size:0.72rem;">${s.change_pct == null ? '' : `${s.change_pct > 0 ? '+' : ''}${s.change_pct} % vs 8 wks ago`}</span></div>`).join('');
  document.getElementById('anFormNotes').innerHTML = (f.notes || []).map(n => `<li>${grEsc(n)}</li>`).join('');
  if (typeof Chart === 'undefined') return;
  if (anFormChart) anFormChart.destroy();
  const m = (f.metrics || []).find(x => x.key === anMetric) || {}, muted = anCss('--text-muted');
  anFormChart = new Chart(document.getElementById('anForm'), {
    type: 'line',
    data: {labels: weeks.map(w => grDate(w.week_start, {day: 'numeric', month: 'short'})),
      datasets: [{label: `${m.label} (${m.unit})`, data: weeks.map(w => w[anMetric]), borderColor: anCss('--accent'), backgroundColor: anCss('--accent'), tension: 0.3, spanGaps: true}]},
    options: {responsive: true, maintainAspectRatio: false, plugins: {legend: {labels: {boxWidth: 12, color: muted}},
        tooltip: {callbacks: {afterLabel: c => `${weeks[c.dataIndex].runs} easy run(s) · ${grPace(weeks[c.dataIndex].pace)} /km`}}},
      scales: {x: {grid: {display: false}}}},
  });
}

window.addEventListener('load', loadAnalysis);   // after Chart.js (end of <body>)
