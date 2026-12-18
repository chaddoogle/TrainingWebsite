// Home: the review of the week the calendar shows, with every week and the training totals folded under it (drawn when first opened).
// On Running: heart rate zones and running form.

const RV_URL = '/api/review?weeks=52', rvE = s => grEsc(cText(s));
// start: the Monday the calendar shows. A week that hasn't come yet keeps this week's review, which is the one that looks ahead.
async function rvShow(start) {
  const d = await cGet(RV_URL), box = document.getElementById('rvWeek');
  if (start !== cMonday(document.querySelector('#scCal .cal-day').dataset.date)) return;   // another week was opened meanwhile
  if (!d.weeks) { box.innerHTML = suFail('your weeks'); return; }
  const w = d.weeks.find(x => x.week_start === start) || (start > cToday() ? d.weeks[0] : null);
  document.getElementById('rvTitle').textContent = !w || !w.current ? `Week of ${suDate(start)}` : 'This week in review';
  document.querySelectorAll('#rvTable tbody tr').forEach(r => r.setAttribute('aria-selected', !!w && r.dataset.week === w.week_start));
  if (!w) { box.innerHTML = '<p class="muted">Reviews go back a year.</p>'; return; }
  const nx = w.next_week, many = (n, s) => `${n} ${s}${n === 1 ? '' : 's'}`, list = a => `<ul>${a.map(x => `<li>${rvE(x)}</li>`).join('')}</ul>`;
  const tiles = [['Running', `${w.km} km`, `${many(w.runs, 'run')}${w.km_change_pct != null ? `, ${Math.abs(w.km_change_pct)}% ${w.km_change_pct < 0 ? 'less' : 'more'} than the week before` : ''}`],
    ['Quality and easy runs', `${w.quality_runs} and ${w.easy_runs}`, [w.quality_km ? `${w.quality_km} km of quality` : '', w.speed_runs ? many(w.speed_runs, 'speed session') : '', w.longest_km ? `longest run ${w.longest_km} km` : ''].filter(Boolean).join(', ')],
    ...(w.junk_runs ? [['Junk runs', w.junk_runs, w.junk.map(j => j.name).join(', '), `/run/${w.junk[0].id}`, true]] : []),
    ['Effort', w.load.total, w.chronic_load ? `Usually ${w.chronic_load}` : ''],
    ['Sleep a night', w.sleep_h ? suHrs(w.sleep_h) : null, w.sleep_debt_h ? `${w.sleep_debt_h} hours short of 8 a night` : '', null, w.sleep_h && w.sleep_h < 6],
    ...(w.weight_kg ? [['Weight', `${w.weight_kg} kg`, w.weight_change != null ? `${Math.abs(w.weight_change)} kg ${w.weight_change < 0 ? 'down' : 'up'}` : '']] : [])];
  const check = (nx && nx.check) || [], why = (nx && nx.why) || [];
  box.innerHTML = `<div class="su-numbers fit">${tiles.map(suTile).join('')}</div>
    ${w.changes.length || nx ? `<div class="rv-notes">${w.changes.length ? `<div class="pn"><h2>${w.current ? 'So far' : 'What to change'}</h2>${list(w.changes)}</div>` : ''}
      ${nx ? `<div class="pn"><h2>Next week: ${nx.km} km${nx.phase ? `, ${rvE(nx.phase).toLowerCase()} phase` : ''}</h2>${check.length ? list(check) : ''}${why.length ? `<details><summary>Why this plan</summary>${list(why)}</details>` : ''}</div>` : ''}</div>` : ''}`;
}
async function rvPast() {
  const d = await cGet(RV_URL), box = document.getElementById('rvTable'), min = m => m ? cHours(m * 60) : '0h 00', shown = cMonday(document.querySelector('#scCal .cal-day').dataset.date);
  if (!d.weeks) { box.innerHTML = suFail('your weeks'); return; }
  box.innerHTML = `<table class="tb picks"><thead><tr><th>Week</th><th>Distance</th><th>Runs</th><th>Quality runs</th><th>Time training</th><th>Effort</th><th>Sleep a night</th><th>Weight</th></tr></thead><tbody>${d.weeks.map(w => `<tr data-week="${w.week_start}" onclick="rvPick('${w.week_start}')" aria-selected="${w.week_start === shown}">
      <th scope="row"><button class="rv-pick">${w.current ? 'This week' : suDay(w.week_start) + ' to ' + suDay(w.week_end)}</button></th><td>${w.km} km</td><td>${w.runs}</td><td>${w.quality_runs}${w.junk_runs ? ` <span class="warn">${w.junk_runs} junk</span>` : ''}</td><td>${min(w.time.total_min)}</td><td>${w.load.total}</td><td${w.sleep_h && w.sleep_h < 6 ? ' class="warn"' : ''}>${w.sleep_h ? `${w.sleep_h} h` : 'None'}</td><td>${w.weight_kg ? `${w.weight_kg} kg` : 'None'}</td></tr>`).join('')}</tbody></table>`;
}
// A week from the table opens in the calendar, and the review follows it
function rvPick(start) { SC.calAt = start; scCalendar(start); document.getElementById('review').scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'}); }

// ── Training ──
async function suTraining() {
  const [st, rv] = await Promise.all([cGet('/api/stats?days=30'), cGet(RV_URL)]), box = document.getElementById('suTraining');
  if (!st.period || !rv.weeks) { box.innerHTML = '<p class="warn">Couldn\'t load your training. Reload the page to try again.</p>'; return; }
  const weeks = rv.weeks.slice(0, 12).reverse(), now = weeks[weeks.length - 1], p = st.period, L = st.longest_run, R = st.best_run, B = st.best_lift;
  const on = d => cFmt(d, {day: 'numeric', month: 'short', year: 'numeric'});
  box.innerHTML = [['Last 30 days', `${p.period_km || 0} km`, `${p.run_count || 0} runs, ${p.avg_weekly_km || 0} km a week`], ['All runs', `${suInt(p.total_km || 0)} km`, ''],
    ['Longest run', L && `${L.distance_km} km`, L ? `${L.name}, ${on(L.date)}` : '', L && `/run/${L.id}`],
    ['Best run', R && `${R.distance} in ${grDuration(R.elapsed_sec)}`, R ? `${R.name}, ${on(R.date)}` : '', R && `/run/${R.id}`],
    ['Best lift', B && grEsc(B.best_set), B ? `${B.name}, ${on(B.date)}` : '', '/strength']].map(suTile).join('');
  const col = f => weeks.map(f), when = suWeek, other = (now.load_label || 'classes & gym').replace('&', 'and');
  suGroup('suTrainingCharts', [
    {name: 'Distance a week', kind: 'bar', series: [{cls: 'run', values: col(w => w.km)}], fmt: v => `${Math.round(v * 10) / 10} km`, when},
    {name: 'Effort a week', kind: 'bar', series: [{cls: 'run', label: 'Running', values: col(w => w.load.running)}, {cls: 'su-class', label: other[0].toUpperCase() + other.slice(1), values: col(w => w.load.martial_arts_and_gym)}], fmt: suInt, when},
    {name: 'Time training a week', kind: 'bar', series: [{cls: 'su-plain', values: col(w => w.time.total_min / 60)}], fmt: suHrs, axis: v => v + 'h', units: 'hours', when}], weeks.map(w => w.week_start), '12 weeks');
}

async function anLoad() {
  const d = await cGet('/api/analysis'), mix = document.getElementById('anMix');
  if (!d.zones) { mix.innerHTML = suFail('your zones'); return; }
  const z = d.zones, wk = z.weeks || [], f = d.form || {}, j = d.junk || {}, ago = m => m.days_ago == null ? 'None in 6 weeks' : m.days_ago === 0 ? 'Today' : m.days_ago === 1 ? 'Yesterday' : `${m.days_ago} days ago`;
  document.getElementById('anZones').textContent = z.zones ? z.zones.map(x => `Zone ${x.zone}: ${x.low} to ${x.high}`).join(',  ') : '';
  mix.innerHTML = (d.mix || []).map(m => suTile([rvE(m.label), ago(m), m.run ? m.run.name : '', m.run && `/run/${m.run.id}`, !m.ok])).join('');
  suGroup('anChart', [{name: 'Minutes a week in each zone', kind: 'bar', series: [0, 1, 2, 3, 4].map(i => ({cls: `z${i + 1}`, label: `Zone ${i + 1}`, values: wk.map(w => w.mins[i])})), fmt: v => `${Math.round(v)} min`, when: s => { const w = wk.find(x => x.week_start === s); return `${suWeek(s)}, ${w.easy_pct ?? 0}% easy`; }, tick: suDay, key: 'Amber numbers above are kinds of run you have not done for 2 weeks.'}], wk.map(w => w.week_start), '12 weeks');
  document.getElementById('anNotes').innerHTML = `<div class="pn">${z.verdict ? `<p>${rvE(z.verdict)}</p>` : ''}${(j.runs || []).map(r => `<p class="pn-note"><a href="/run/${r.id}">${rvE(r.name)}</a>, ${suDay(r.date)}: ${rvE(r.why)}</p>`).join('')}</div>`;
  const fw = f.weeks || [];
  suGroup('anForm', (f.metrics || []).map(m => { const s = (f.summary || []).find(x => x.key === m.key) || {};
    return {name: `${rvE(m.label)}${s.now != null ? `, ${s.now} ${rvE(m.unit)}` : ''}`, kind: 'line', dots: true, tight: .5, series: [{cls: '', values: fw.map(w => w[m.key] ?? null)}], fmt: v => `${Math.round(v * 10) / 10} ${m.unit}`, axis: v => Math.round(v * 10) / 10, when: suWeek,
      key: s.change_pct == null ? '' : s.change_pct === 0 ? 'The same as 8 weeks ago' : `${s.change_pct > 0 ? 'Up' : 'Down'} ${Math.abs(s.change_pct)}% on 8 weeks ago`}; }), fw.map(w => w.week_start), 'by week');
  document.getElementById('anFormNotes').innerHTML = (f.notes || []).length ? `<div class="pn"><ul>${f.notes.map(x => `<li>${rvE(x)}</li>`).join('')}</ul></div>` : '';
}
cPage(['anMix', anLoad]);
