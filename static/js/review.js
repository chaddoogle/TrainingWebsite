// /review: one card per Monday–Sunday week, newest first.
let rvChart = null;

function rvStat(label, value, sub) {
  return `<div class="rv-stat"><span class="metric-label">${label}</span><span class="rv-value">${value}</span>${sub ? `<span class="muted rv-sub">${sub}</span>` : ''}</div>`;
}

function rvCard(w) {
  const title = w.current ? 'This week (so far)'
    : `${grDate(w.week_start, {day: 'numeric', month: 'short'})} – ${grDate(w.week_end, {day: 'numeric', month: 'short', year: 'numeric'})}`;
  const chg = w.km_change_pct == null ? '' : `${w.km_change_pct > 0 ? '+' : ''}${w.km_change_pct}% vs week before`;
  const next = w.next_week ? `<div class="rv-next"><div class="eyebrow">Next week's plan</div>
      <div>${w.next_week.phase ? grEsc(w.next_week.phase) + ' · ' : ''}<strong>${w.next_week.km}</strong> km · ${w.next_week.quality_runs} quality run${w.next_week.quality_runs === 1 ? '' : 's'}${w.next_week.long_km ? ` · long run ${w.next_week.long_km} km` : ''}${w.next_week.strength ? ` · ${w.next_week.strength} strength` : ''}</div>
      ${(w.next_week.days || []).length ? `<div class="rv-next-days">${w.next_week.days.map(d => `<div class="rv-next-day">
          <span class="rv-next-dow">${grDate(d.date, {weekday: 'short'})}</span>
          <span>${d.run ? `${grEsc(d.run.type)} <span class="muted">${d.run.km} km</span>` : '<span class="muted">no run</span>'}</span>
          ${d.strength ? `<span>Strength ${grEsc(d.strength)}</span>` : ''}
          ${d.classes.length ? `<span class="muted">${d.classes.map(grEsc).join(', ')}</span>` : ''}</div>`).join('')}</div>` : ''}
      ${(w.next_week.check || []).length ? `<div class="rv-check"><div class="eyebrow">Check before the week</div><ul>${w.next_week.check.map(c => `<li>${grEsc(c)}</li>`).join('')}</ul></div>` : ''}
      ${(w.next_week.why || []).length ? `<p class="why-line"><strong>Why:</strong> ${w.next_week.why.map(grEsc).join(' · ')}</p>` : ''}</div>` : '';
  return `<section class="card rv-week${w.current ? ' is-current' : ''}">
    <div class="card-header-row"><h2 class="card-title" style="margin:0;">${title}</h2>
    </div>
    <div class="rv-stats">
      ${rvStat('Relative effort', `${w.load.total}`, `runs ${w.load.running} · ${grEsc(w.load_label || 'classes & gym')} ${w.load.martial_arts_and_gym}${w.chronic_load ? ` · <span title="Median of the ${w.usual_weeks} weeks with exercise in the 6 before this one (weeks off are ignored)">usual ${w.chronic_load}</span>` : ''}`)}
      ${rvStat('Time exercising', grHours(w.time.total_min), rvTimeSplit(w.time))}
      ${rvStat('Running', `${w.km} km`, `${w.runs} run${w.runs === 1 ? '' : 's'}${chg ? ' · ' + chg : ''}`)}
      ${rvStat('Quality / easy', `${w.quality_runs} / ${w.easy_runs}`, `${w.quality_km} km quality${w.speed_runs ? ` · ${w.speed_runs} speed` : ''}${w.easy_avg_hr ? ` · easy avg ${w.easy_avg_hr} bpm` : ''}`)}
      ${w.junk_runs ? rvStat('⚠ Junk runs', `${w.junk_runs}`, w.junk.map(j => `<a href="/run/${j.id}" title="${grEsc(j.why)}">${grEsc(j.name)}</a>`).join(' · ')) : ''}
      ${rvStat('Longest run', w.longest_km ? `${w.longest_km} km` : '—')}
      ${rvStat('Martial arts', `${w.sessions}`, `${w.sessions_hard} hard${w.session_rating ? ` · avg ${w.session_rating}/10` : ''}`)}
      ${rvStat('Strength', `${w.strength_days}`, 'sessions logged')}
      ${w.food ? rvStat('Food', `${w.food.kcal.toLocaleString()} kcal`, `target ${w.food.kcal_target.toLocaleString()} · carbs ${w.food.carbs_gkg}/${w.food.carbs_target} g/kg · protein ${w.food.protein_gkg} g/kg${w.food.under ? ` · ${w.food.under} training day${w.food.under === 1 ? '' : 's'} short on carbs` : ''} (${w.food.days} days logged)`) : ''}
      ${rvStat('Sleep', w.sleep_h ? `${w.sleep_h} h` : '—', [w.sleep_score ? `score ${w.sleep_score}` : '', w.sleep_debt_h ? `${w.sleep_debt_h} h debt vs 8 h` : ''].filter(Boolean).join(' · '))}
      ${rvStat('Weight', w.weight_kg ? `${w.weight_kg} kg` : '—', w.weight_change != null ? `${w.weight_change > 0 ? '+' : ''}${w.weight_change} kg` : '')}
    </div>
    ${w.changes.length ? `<div class="rv-changes"><div class="eyebrow">${w.current ? 'So far' : 'For next time'}</div><ul>${w.changes.map(c => `<li>${grEsc(c)}</li>`).join('')}</ul></div>` : ''}
    ${next}
  </section>`;
}

function rvTimeSplit(t) {
  return [['running', t.running_min], ...(t.sport_min ? [[grEsc(t.sport_label), t.sport_min]] : []), ['martial arts', t.martial_min], [`gym${t.gym_estimated ? ' (est.)' : ''}`, t.gym_min]]
    .filter(([, m]) => m).map(([l, m]) => `${l} ${grHours(m)}`).join(' · ') || 'nothing logged';
}

async function loadReview() {
  const n = document.getElementById('rvWeeks').value;
  const d = await (await fetch(`/api/review?weeks=${n}`)).json();
  document.getElementById('rvWeeksList').innerHTML = d.weeks.map(rvCard).join('');
  const css = getComputedStyle(document.documentElement);
  const accent = css.getPropertyValue('--accent').trim(), muted = css.getPropertyValue('--text-muted').trim();
  const asc = [...d.weeks].reverse();
  if (rvChart) rvChart.destroy();
  if (typeof Chart === 'undefined') return;
  rvChart = new Chart(document.getElementById('rvChart'), {
    data: {labels: asc.map(w => grDate(w.week_start, {day: 'numeric', month: 'short'})), datasets: [
      {type: 'bar', label: 'Running km', data: asc.map(w => w.km), backgroundColor: accent, borderRadius: 4, yAxisID: 'km'},
      {type: 'line', label: 'Relative effort', data: asc.map(w => w.load.total), borderColor: muted, backgroundColor: muted, tension: 0.3, yAxisID: 'load'},
    ]},
    options: {responsive: true, maintainAspectRatio: false, plugins: {legend: {labels: {boxWidth: 12, color: muted}}},
      scales: {x: {grid: {display: false}}, km: {position: 'left', beginAtZero: true, title: {display: true, text: 'km', color: muted}},
               load: {position: 'right', beginAtZero: true, grid: {display: false}, title: {display: true, text: 'relative effort', color: muted}}}},
  });
}
loadReview();
