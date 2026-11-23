// Progress → PBs: best time at each distance inside any run (Strava best efforts).

function pbPace(sec, metres) {
  if (!sec || !metres) return '';
  const p = sec / (metres / 1000);
  return `${Math.floor(p / 60)}:${String(Math.round(p % 60)).padStart(2, '0')} /km`;
}

async function loadPBs(data) {
  const el = document.getElementById('pbBoard');
  if (!el) return;
  const d = data || await (await fetch('/api/pbs')).json();
  document.getElementById('pbScanNote').textContent = d.runs_to_scan
    ? `${d.runs_to_scan} older run${d.runs_to_scan === 1 ? '' : 's'} not scanned yet` : 'All runs scanned ✓';
  if (!d.pbs.length) {
    el.innerHTML = '<p class="muted">No best efforts yet. They fill in as you sync, or press <em>Scan history</em>.</p>';
    return;
  }
  const cell = r => r ? `<strong>${grDuration(r.elapsed_sec)}</strong> <span class="muted">${pbPace(r.elapsed_sec, r.distance_m)}</span><br>
      <a href="/run/${r.run_id}" class="muted pb-run">${grEsc(r.run_name)} · ${grDate(r.date, {day: 'numeric', month: 'short', year: 'numeric'})}</a>` : '<span class="muted">—</span>';
  const est = p => {
    if (!p.estimate) return '<span class="muted">—</span>';
    const gap = p.best ? p.best.elapsed_sec - p.estimate : null;
    const note = gap == null ? 'not run yet'
      : gap >= 5 ? `<span class="pb-in-reach">PB in reach: ${grDuration(gap)} quicker</span>`
      : gap > -5 ? 'right on your PB' : `${grDuration(-gap)} off your PB`;
    const why = (p.estimate_sources || []).map(s => `${s.label}: ${grDuration(s.seconds)} (${s.weight}%)`).join('\n');
    return `<span class="pb-est" title="${grEsc(why)}"><strong>${grDuration(p.estimate)}</strong> <span class="muted">${pbPace(p.estimate, p.metres)}</span></span><br><span class="muted pb-run">${note}</span>`;
  };
  el.innerHTML = `<table class="run-table pb-table"><thead><tr><th>Distance</th><th>All-time best</th><th>Last 12 months</th><th title="Each distance on its own evidence: your recent best efforts and races (at that distance count most), Garmin's race predictor and your threshold pace. Hover an estimate to see its sources.">Estimate now</th><th>Efforts</th></tr></thead>
    <tbody>${d.pbs.map(p => `<tr><td><strong>${grEsc(p.name)}</strong></td><td>${cell(p.best)}</td>
      <td>${!p.best ? cell(null) : p.year_best && p.year_best.activity_id === p.best.activity_id ? '<span class="muted">same</span>' : cell(p.year_best)}</td>
      <td>${est(p)}</td><td class="muted">${p.count || ''}</td></tr>`).join('')}</tbody></table>`;
}

async function scanPBs() {
  const btn = document.getElementById('pbScanBtn');
  btn.disabled = true; btn.textContent = 'Scanning… (up to 150 runs)';
  try {
    const r = await (await fetch('/api/pbs/scan', {method: 'POST'})).json();
    if (!r.ok) throw new Error(r.error || 'failed');
    loadPBs(r);
  } catch (e) {
    document.getElementById('pbScanNote').textContent = `Couldn't scan: ${e.message}`;
  }
  btn.disabled = false; btn.textContent = 'Scan history';
}

document.addEventListener('DOMContentLoaded', () => loadPBs());
