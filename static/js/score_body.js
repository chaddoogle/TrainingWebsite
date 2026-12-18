// Score → Body: weight against the target, injuries, and Garmin's fitness numbers.

const boE = s => grEsc(cText(s)), boId = id => document.getElementById(id);
const boSpan = (from, to) => Array.from({length: Math.max(1, cDays(from, to) + 1)}, (_, i) => cAdd(from, i));

async function boWeight() {
  const w = await cGet('/api/weight'), f = w.fight, ch = w.weekly_change;
  if (w.has_data == null) { boId('boWeight').innerHTML = suFail('your weight'); return; }
  if (!w.has_data) { boId('boWeight').innerHTML = '<p class="muted">No weigh-ins yet. They come from your Garmin scale when you sync.</p>'; return; }
  boId('boWhen').textContent = `Last weighed ${cFmt(w.latest.date, {weekday: 'long', day: 'numeric', month: 'long'})}`;
  boId('boWeight').innerHTML = [['Now', `${w.current} kg`, w.current_basis === 'latest' ? 'Your last weigh-in' : 'Average over 7 days'], ['On last week', ch != null ? `${Math.abs(ch).toFixed(1)} kg ${ch < 0 ? 'down' : 'up'}` : null, ''],
    ...(f ? [['Weigh in at', `${f.target} kg`, `${cClean(f.name)}, ${suDate(f.weigh_in_date || f.date)}`], ['By fight week', `${f.walk_around} kg`, `${f.weeks_left} weeks left`], ['To lose a week', `${f.needed_per_week} kg`, `Safe limit ${f.safe_per_week} kg`, null, f.needed_per_week > f.safe_per_week]] : [])].map(suTile).join('');
  const days = boSpan(w.series[0].date, cToday()), by = Object.fromEntries(w.series.map(x => [x.date, x.kg]));
  const avg = days.map(d => { const v = boSpan(cAdd(d, -6), d).map(x => by[x]).filter(x => x != null); return v.length ? suMean(v) : null; });
  suGroup('boChart', [{name: 'Weight', kind: 'line', series: [{cls: '', label: '7-day average', values: avg}, {cls: 'raw', label: 'Weigh-in', values: days.map(d => by[d] ?? null)}], fmt: v => `${v.toFixed(1)} kg`, axis: v => `${v} kg`,
    refs: f ? [[f.walk_around, `By fight week ${f.walk_around} kg`], [f.target, `Weigh in at ${f.target} kg`]] : []}], days, 'since your first weigh-in');
  boId('boPlan').innerHTML = `<div class="pn">${f ? `<p class="${['behind', 'losing_fast', 'too_fast'].includes(f.status) ? 'warn' : ''}">${boE(f.message)}</p>` : ''}<div class="pn-links" style="margin-top:${f ? 8 : 0}px"><a href="/#weight">Set a target weight${f ? ' and see the fight-week plan' : ''}</a></div></div>`;
}

async function boInjuries() {
  const d = await cGet('/api/injuries'), box = boId('boInjuries'), sel = document.querySelector('[name="body_part"]');
  if (!d.injuries) { box.innerHTML = suFail('your injuries'); return; }
  if (!sel.options.length) sel.innerHTML = d.body_parts.map(b => `<option>${boE(b)}</option>`).join('');
  box.innerHTML = (d.advice ? `<p style="grid-column:1/-1">${boE(d.advice)}</p>` : '') + (d.injuries.map(x => `<article class="pn"><h2>${boE(x.label[0].toUpperCase() + x.label.slice(1))}</h2><p class="su-val">${x.resolved ? 'Healed' : `${x.pain} out of 10`}</p>
      <p class="pn-note">Since ${suDate(x.started)}${x.affects_running ? '' : ', running is fine'}${x.notes ? `. ${boE(x.notes)}` : ''}</p>
      <div class="bo-pain" role="img" aria-label="Pain at each check-in: ${x.checks.map(c => c.pain).join(', ')}">${x.checks.slice(-20).map(c => `<i style="height:${6 + c.pain * 4}px" class="${c.pain >= 4 ? 'bad' : ''}" title="${suDay(c.date)}: ${c.pain} out of 10"></i>`).join('')}</div>
      ${x.resolved ? '' : `<form class="pn-form" onsubmit="boCheck(event, ${x.id})"><label>Pain today, 0 to 10 <input type="number" name="pain" min="0" max="10" required style="width:80px"></label><button class="sc-chip">Save</button></form>`}
      <div class="pn-links">${x.resolved ? '' : `<button class="sc-link" data-was="Healed" onclick="boHeal(this, ${x.id})">Healed</button>`}<button class="sc-link" onclick="boDelete(this, ${x.id})">Delete</button><span class="warn" role="alert"></span></div></article>`).join('') || '<p class="muted">None.</p>');
}
const boLine = b => b.closest('.pn').querySelector('[role="alert"]');
function boAdd(ev) { ev.preventDefault(); const f = Object.fromEntries(new FormData(ev.target)); suSave(ev.submitter, boId('boMsg'), () => cSend('/api/injuries', f), async () => { ev.target.reset(); await boInjuries(); }); }
function boCheck(ev, id) { ev.preventDefault(); const pain = +ev.target.pain.value; suSave(ev.submitter, boLine(ev.target), () => cInjuryCheck(id, pain), boInjuries); }
function boHeal(b, id) { if (suSure(b, "Yes, it's healed")) suSave(b, boLine(b), () => cInjuryResolve(id), boInjuries); }
function boDelete(b, id) { if (suSure(b, 'Delete it and its history')) suSave(b, boLine(b), () => cSend('/api/injuries/' + id, null, 'DELETE'), boInjuries); }

async function boFit() {
  const d = await cGet('/api/fitness'), f = d.fitness, hist = Object.entries(d.vo2_history || {}).sort();
  if (!f) { boId('boFit').innerHTML = d.ok ? '<p class="muted">Nothing from Garmin yet. It arrives when you sync.</p>' : suFail("Garmin's numbers"); return; }
  const r = f.readiness || {}, s = f.status || {}, h = f.hrv || {}, lt = f.lactate || {}, best = hist.length ? hist.reduce((a, b) => b[1] > a[1] ? b : a) : null;
  boId('boFit').innerHTML = [['VO2 max', f.vo2max && (+f.vo2max).toFixed(1), best ? `Highest ${best[1].toFixed(1)}, ${suDate(best[0])}` : ''], ['HRV status', h.status && boE(h.status), h.week_avg ? `7-day average ${h.week_avg} ms${h.low ? `, normal is ${h.low} to ${h.high}` : ''}` : '', null, /low|poor|unbalanced/i.test(h.status || '')],
    ['Training readiness', r.score, r.level || ''], ['Training status', s.label && boE(s.label), s.acwr ? `Load ratio ${(+s.acwr).toFixed(1)}` : ''], ['Lactate threshold', lt.pace ? `${suPace(lt.pace)} /km` : lt.hr && `${lt.hr} bpm`, lt.pace && lt.hr ? `At ${lt.hr} bpm` : ''],
    ['Endurance score', (f.endurance || {}).score, (f.endurance || {}).level || ''], ['Hill score', (f.hill || {}).score, '']].filter(x => x[1]).map(suTile).join('');
  if (hist.length < 5) return;   // fewer than that shows no trend
  const days = boSpan(hist[0][0], hist[hist.length - 1][0]), by = Object.fromEntries(hist);
  suGroup('boVo2', [{name: 'VO2 max', kind: 'line', tight: 2, series: [{cls: '', values: days.map(x => by[x] ?? null)}], fmt: v => v.toFixed(1), axis: v => v, when: suDate, key: 'Maximum oxygen use, estimated by Garmin from your runs'}], days, 'the last year');
}
function grRefresh() { cBust(); boWeight(); boInjuries(); boFit(); }
boWeight(); boInjuries(); boFit();
