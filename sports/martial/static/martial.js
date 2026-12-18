// Martial arts plugin. Home: classes a week. Settings → Classes: every class with whether you went and how hard it was, and semester dates.

const MT = {days: 60, cal: ''}, mtE = s => grEsc(cText(s));

async function attLoad(range) {
  if (range) MT.range = range;
  const d = await cGet('/api/sessions/attendance' + (MT.range ? '?range=' + MT.range : ''));
  if (!d.kinds) { document.getElementById('attNow').innerHTML = suFail('your classes'); return; }
  MT.range = d.range.key;
  document.getElementById('attRange').innerHTML = d.ranges.map(r => `<button aria-pressed="${r.key === d.range.key}" onclick="attLoad('${r.key}')">${mtE(r.label)}</button>`).join('');
  const kinds = ['muaythai', 'kickboxing'].map(k => d.kinds[k]).filter(Boolean);
  document.getElementById('attNow').innerHTML = kinds.flatMap(k => [[mtE(k.label), `${k.avg ?? 0} a week`, `${k.total} classes, ${k.confirmed} confirmed`], [`${mtE(k.label)}, last 4 weeks`, `${k.last4 ?? 0} a week`, k.this_week != null ? `${k.this_week} this week` : '']]).map(suTile).join('');
  suGroup('attCharts', kinds.map((k, i) => ({name: mtE(k.label), kind: 'bar', series: [{cls: i ? 'mt-kick' : 'su-class', values: k.per_week}], fmt: n => `${n} class${n === 1 ? '' : 'es'}`, when: suWeek})), d.weeks, d.range.label);
}
async function attDates() {
  const d = await cGet('/api/sessions/attendance'), box = document.getElementById('attDates');
  if (!d.semesters) { box.innerHTML = suFail('your semester dates'); return; }
  box.innerHTML = d.semesters.map((s, i) => `<label>Name <input name="name" value="${mtE(s.name)}"></label><label>From <input type="date" name="start" value="${s.start}"></label><label>To <input type="date" name="end" value="${s.end}"></label><i style="width:100%"></i>`).join('') + '<button class="sc-chip">Save dates</button> <p role="alert"></p>';
}
function attSave(ev) {
  ev.preventDefault();
  const f = new FormData(ev.target), [names, starts, ends] = ['name', 'start', 'end'].map(k => f.getAll(k));
  suSave(ev.submitter, ev.target.querySelector('[role="alert"]'), () => cSend('/api/settings/semesters', {semesters: names.map((name, i) => ({name, start: starts[i], end: ends[i]}))}), attDates);
}

async function mtLoad() {
  document.getElementById('mtSpan').innerHTML = [30, 60, 90].map(d => `<button aria-pressed="${MT.days === d}" onclick="MT.days = ${d}; mtLoad()">${d} days</button>`).join('');
  const days = MT.days, d = await cGet('/api/sessions?days=' + days), box = document.getElementById('mtList');
  if (days !== MT.days) return;
  if (!d.sessions) { box.innerHTML = suFail('your classes'); return; }
  MT.list = d.sessions; const cals = [...new Set(d.sessions.map(s => s.calendar_name))];
  if (MT.cal && !cals.includes(MT.cal)) MT.cal = '';
  document.getElementById('mtCals').innerHTML = cals.length < 2 ? '' : ['', ...cals].map(c => { const s = (d.stats || {})[c]; return `<button aria-pressed="${MT.cal === c}" data-cal="${mtE(c)}" onclick="MT.cal = this.dataset.cal; mtLoad()">${mtE(c) || 'All'}${s && s.attendance_rate != null ? ` <span>${Math.round(s.attendance_rate * 100)}%</span>` : ''}</button>`; }).join('');
  const now = cToday(), past = MT.list.map((s, i) => [s, i]).filter(([s]) => s.session_date <= now && (!MT.cal || s.calendar_name === MT.cal)).sort(([a], [b]) => (a.session_date + (a.session_time || '')) < (b.session_date + (b.session_time || '')) ? 1 : -1);
  const row = ([s, i]) => {
    const went = s.attended ?? s.assumed_attended, sure = s.attended != null, rate = s.rating ?? s.assumed_rating;
    return `<tr class="${went ? '' : 'mt-off'}"><th scope="row">${cFmt(s.session_date)}<small>${s.session_time || ''}</small></th><td>${mtE(s.title || s.calendar_name)}<small>${mtE(s.calendar_name)}${s.duration_min ? `, ${cDur(s.duration_min)}` : ''}</small></td>
      <td><span class="mt-went"><button class="sc-chip${sure && went ? ' lit' : ''}" aria-pressed="${sure && !!went}" onclick="mtWent(this, ${i}, true)">Went</button><button class="sc-chip${sure && !went ? ' lit' : ''}" aria-pressed="${sure && !went}" onclick="mtWent(this, ${i}, false)">Didn't go</button></span>${sure || went == null ? '' : `<small>${went ? 'Probably went' : "Probably didn't go"}</small>`}</td>
      <td>${went ? `<select aria-label="Effort, 1 to 10" onchange="mtRate(this, ${i})"><option value="">None</option>${Array.from({length: 19}, (_, k) => 1 + k / 2).map(n => `<option${n === rate ? ' selected' : ''}>${n}</option>`).join('')}</select>${s.rating == null && rate != null ? '<small>Estimate</small>' : ''}` : ''}</td>
      <td>${went ? s.re_score ?? '' : ''}</td><td class="muted">${went ? mtE(s.recovery_label || '') : ''}<small class="warn" role="alert"></small></td></tr>`; };
  box.innerHTML = past.length ? `<table class="tb mt-tb"><thead><tr><th>Date</th><th>Class</th><th>Did you go?</th><th>How hard, of 10</th><th>Effort</th><th>Recovery</th></tr></thead><tbody>${past.map(row).join('')}</tbody></table>`
    : MT.list.length ? '<p class="muted">No classes in this time.</p>' : '<p class="muted">No class calendars yet. Choose them in <a href="/settings?tab=connections">Connections</a>, under Outlook Calendar.</p>';
}
const mtUrl = i => `/api/sessions/${encodeURIComponent(MT.list[i].event_id)}`, mtLine = b => b.closest('tr').querySelector('[role="alert"]');
// Pressing the one that's already lit takes your answer back
function mtWent(b, i, went) { const on = b.getAttribute('aria-pressed') === 'true'; suSave(b, mtLine(b), () => cSend(mtUrl(i) + '/attendance', {attended: on ? null : went}), mtLoad); }
function mtRate(s, i) { suSave(s, mtLine(s), () => cSend(mtUrl(i) + '/rating', {rating: s.value ? +s.value : null}), mtLoad); }

cPage(['attNow', attLoad], ['mtList', mtLoad], ['attDates', attDates]);
