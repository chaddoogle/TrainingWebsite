// Running → Predictions: pick a distance; see today's estimate, its sources and how it's
// changed week by week (with your PB). The marathon shows the full marathon tracker instead.

let PRED_DIST = null, predChart = null;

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
  if (!d.ok) { PRED_DIST = 'Marathon'; return; }
  try { localStorage.setItem('grPredDist', d.distance); } catch (e) {}
  bar.innerHTML = d.distances.map(n => `<button class="btn btn-sm ${n === d.distance ? 'btn-primary' : 'btn-secondary'}" onclick="loadPredictions('${n}')">${grEsc(n.replace('Half-Marathon', 'Half'))}</button>`).join('');

  const isMarathon = d.distance === 'Marathon';
  document.getElementById('predCard').style.display = isMarathon ? 'none' : '';
  const mt = document.getElementById('marathonCard');
  if (mt) mt.style.display = isMarathon ? '' : 'none';
  if (isMarathon) { if (typeof loadMarathon === 'function') loadMarathon(); return; }

  document.getElementById('predTitle').innerHTML = `&#127919; ${grEsc(d.distance)} prediction`;
  document.getElementById('predNow').textContent = predTime(d.now && d.now.seconds);
  document.getElementById('predPace').textContent = d.now ? predPace(d.now.seconds, d.metres) : 'Not enough evidence yet';
  document.getElementById('predPb').textContent = predTime(d.pb && d.pb.seconds);
  document.getElementById('predPbSub').innerHTML = d.pb
    ? `${predPace(d.pb.seconds, d.metres)} · <a href="/run/${d.pb.run_id}">${grEsc(d.pb.run)}</a>, ${grDate(d.pb.date, {day: 'numeric', month: 'short', year: 'numeric'})}`
    : 'No best effort at this distance yet';
  const gap = d.now && d.pb ? d.pb.seconds - d.now.seconds : null;
  document.getElementById('predSub').textContent = gap == null ? '' : gap >= 5 ? `PB in reach: ${grDuration(gap)} quicker` : gap > -5 ? 'Right on your PB' : `${grDuration(-gap)} off your PB`;
  document.getElementById('predSources').innerHTML = d.now && d.now.sources.length
    ? `<table class="run-table"><tbody>${d.now.sources.map(s => `<tr><td>${grEsc(s.label)}</td><td>${predTime(s.seconds)}</td>
        <td class="muted">${predPace(s.seconds, d.metres)}</td><td><div class="split-bar" style="width:${Math.max(4, s.weight)}%"></div></td><td class="muted">${s.weight}%</td></tr>`).join('')}</tbody></table>`
    : '<p class="muted">No recent best efforts, races, Garmin prediction or threshold pace to go on.</p>';

  if (typeof Chart === 'undefined') return;
  if (predChart) predChart.destroy();
  const css = getComputedStyle(document.documentElement);
  const grid = css.getPropertyValue('--border').trim() || '#333', txt = css.getPropertyValue('--text-muted').trim() || '#999';
  const pts = d.history.filter(h => h.seconds);
  const vals = pts.map(h => h.seconds).concat(d.pb ? [d.pb.seconds] : []);
  predChart = new Chart(document.getElementById('predChart'), {
    type: 'line',
    data: {
      labels: d.history.map(h => grDate(h.date, {day: 'numeric', month: 'short'})),
      datasets: [
        {label: 'Estimate', data: d.history.map(h => h.seconds), borderColor: '#3b82f6', backgroundColor: '#3b82f622', fill: true, tension: 0.3, spanGaps: true, pointRadius: 2},
        ...(d.pb ? [{label: 'PB', data: d.history.map(() => d.pb.seconds), borderColor: '#f59e0b', borderDash: [5, 4], pointRadius: 0, borderWidth: 1.5}] : []),
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: {legend: {labels: {color: txt, boxWidth: 12}},
                tooltip: {callbacks: {label: c => `${c.dataset.label}: ${predTime(c.parsed.y)} (${predPace(c.parsed.y, d.metres)})`}}},
      scales: {
        x: {ticks: {color: txt, maxTicksLimit: 9}, grid: {color: grid}},
        y: {reverse: true, suggestedMin: vals.length ? Math.min(...vals) * 0.97 : undefined, suggestedMax: vals.length ? Math.max(...vals) * 1.03 : undefined,
            ticks: {color: txt, callback: v => predTime(v)}, grid: {color: grid}},
      },
    },
  });
}

document.addEventListener('DOMContentLoaded', () => loadPredictions());
