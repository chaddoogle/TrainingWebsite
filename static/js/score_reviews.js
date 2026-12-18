// Score → Weekly reviews: one week in full, the rest in a table to pick it from, then zones and running form.

const RV = {n: 12, i: 0}, rvE = s => grEsc(cText(s));
async function rvLoad() {
  document.getElementById('rvSpan').innerHTML = [12, 26, 52].map(n => `<button aria-pressed="${RV.n === n}" onclick="RV.n = ${n}; rvLoad()">${n} weeks</button>`).join('');
  const n = RV.n, d = await cGet('/api/review?weeks=' + n);
  if (n !== RV.n) return;
  if (!d.weeks) { document.getElementById('rvWeek').innerHTML = suFail('your weeks'); return; }
  RV.weeks = d.weeks; RV.i = Math.min(RV.i, d.weeks.length - 1);
  const min = m => m ? cHours(m * 60) : '0h 00';
  document.getElementById('rvTable').innerHTML = `<table class="tb picks"><thead><tr><th>Week</th><th>Distance</th><th>Runs</th><th>Quality runs</th><th>Time training</th><th>Effort</th><th>Sleep a night</th><th>Weight</th></tr></thead><tbody>${d.weeks.map((w, i) => `<tr onclick="rvPick(${i})" aria-selected="false">
      <th scope="row"><button class="rv-pick">${w.current ? 'This week' : suDay(w.week_start) + ' to ' + suDay(w.week_end)}</button></th><td>${w.km} km</td><td>${w.runs}</td><td>${w.quality_runs}${w.junk_runs ? ` <span class="warn">${w.junk_runs} junk</span>` : ''}</td><td>${min(w.time.total_min)}</td><td>${w.load.total}</td><td${w.sleep_h && w.sleep_h < 6 ? ' class="warn"' : ''}>${w.sleep_h ? `${w.sleep_h} h` : 'None'}</td><td>${w.weight_kg ? `${w.weight_kg} kg` : 'None'}</td></tr>`).join('')}</tbody></table>`;
  rvShow();
}
function rvPick(i) { RV.i = i; rvShow(); document.querySelector('.sr-main').scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'}); }
function rvStep(n) { RV.i = Math.max(0, Math.min(RV.weeks.length - 1, RV.i + n)); rvShow(); }
function rvShow() {
  const w = RV.weeks[RV.i], nx = w.next_week, t = w.time, many = (n, s) => `${n} ${s}${n === 1 ? '' : 's'}`;
  document.getElementById('rvTitle').textContent = w.current ? 'This week' : `${suDay(w.week_start)} to ${suDate(w.week_end)}`;
  document.getElementById('rvPrev').disabled = RV.i >= RV.weeks.length - 1; document.getElementById('rvNext').disabled = RV.i === 0;
  document.querySelectorAll('#rvTable tbody tr').forEach((r, i) => r.setAttribute('aria-selected', i === RV.i));
  const parts = [['running', t.running_min], ...(t.sport_min ? [[t.sport_label, t.sport_min]] : []), ['classes', t.martial_min], ['gym', t.gym_min]].filter(x => x[1]).map(x => `${x[0]} ${cDur(x[1])}`).join(', ');
  const tiles = [['Running', `${w.km} km`, `${many(w.runs, 'run')}${w.km_change_pct != null ? `, ${Math.abs(w.km_change_pct)}% ${w.km_change_pct < 0 ? 'less' : 'more'} than the week before` : ''}`],
    ['Time training', t.total_min ? cHours(t.total_min * 60) : '0h 00', parts ? parts[0].toUpperCase() + parts.slice(1) : 'Nothing logged'],
    ['Effort', w.load.total, w.chronic_load ? `Usually ${w.chronic_load}` : ''],
    ['Quality and easy runs', `${w.quality_runs} and ${w.easy_runs}`, [w.quality_km ? `${w.quality_km} km of quality` : '', w.speed_runs ? many(w.speed_runs, 'speed session') : '', w.longest_km ? `longest run ${w.longest_km} km` : ''].filter(Boolean).join(', ')],
    ...(w.junk_runs ? [['Junk runs', w.junk_runs, w.junk.map(j => j.name).join(', '), `/run/${w.junk[0].id}`, true]] : []),
    ['Classes and gym', many(w.sessions + w.strength_days, 'session'), `${many(w.sessions, 'class').replace('classs', 'classes')}${w.sessions_hard ? `, ${w.sessions_hard} hard` : ''}${w.session_rating ? `, average effort ${w.session_rating}` : ''}; ${w.strength_days} in the gym`],
    ['Sleep a night', w.sleep_h ? suHrs(w.sleep_h) : null, w.sleep_debt_h ? `${w.sleep_debt_h} hours short of 8 a night` : '', null, w.sleep_h && w.sleep_h < 6],
    ...(w.weight_kg ? [['Weight', `${w.weight_kg} kg`, w.weight_change != null ? `${Math.abs(w.weight_change)} kg ${w.weight_change < 0 ? 'down' : 'up'}` : '']] : [])];
  const list = a => `<ul>${a.map(x => `<li>${rvE(x)}</li>`).join('')}</ul>`;
  document.getElementById('rvWeek').innerHTML = `<div class="su-numbers fit">${tiles.map(suTile).join('')}</div>
    ${w.changes.length ? `<div class="pn"><h2>${w.current ? 'So far' : 'What to change'}</h2>${list(w.changes)}</div>` : ''}
    ${nx ? `<div class="pn"><h2>Next week: ${nx.km} km${nx.phase ? `, ${rvE(nx.phase).toLowerCase()} phase` : ''}</h2>
      <div class="rv-days">${(nx.days || []).map(d => `<a href="/#${d.date}"><span>${cFmt(d.date, {weekday: 'short', day: 'numeric'})}</span><b>${d.run ? `${rvE(d.run.type)}, ${d.run.km} km` : 'No run'}</b>${d.strength ? `<span>Strength ${rvE(d.strength)}</span>` : ''}${d.classes.map(c => `<span>${rvE(c)}</span>`).join('')}</a>`).join('')}</div>
      ${(nx.check || []).length ? `<h3>Check before the week</h3>${list(nx.check)}` : ''}${(nx.why || []).length ? `<h3>Why</h3>${list(nx.why)}` : ''}</div>` : ''}`;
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
function grRefresh() { cBust(); rvLoad(); anLoad(); }
Promise.all([rvLoad(), anLoad()]).then(() => { const at = location.hash && document.querySelector(location.hash); if (at) at.scrollIntoView(); });
