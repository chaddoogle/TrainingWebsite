// Almanac: a reference database of one athlete. Hash routes, one renderer per kind of record.
// Cards carry a corner triangle (category) and a verdict bar; every list says "Showing n of N".

const AL = {today: cToday(), items: [], opts: {}, strOpts: {}};
const e = s => grEsc(cText(s));
const main = () => document.getElementById('alMain');

// ── Building blocks ──
const alCat = tag => ({quality: 'lit', went: 'ink', done: 'ink', easy: 'cool', speed: 'cool', junk: 'hot', missed: 'hot', unlogged: 'warm', planned: 'none', good: 'lit', mid: 'warm', low: 'hot'})[tag] || 'none';
function alCard({href, title, sub = '', bar = '', tag = 'none', dark = false, big = ''}) {
  const inner = `<span class="al-card-top"><span class="al-card-title">${title}</span>${big ? `<span class="al-big">${big}</span>` : ''}<span class="al-card-sub">${sub}</span></span>
    ${bar ? `<span class="al-bar${dark ? ' dark' : ''}">${bar}</span>` : ''}`;
  return href ? `<a class="al-card tri-${alCat(tag)}" href="${href}">${inner}</a>` : `<div class="al-card tri-${alCat(tag)}">${inner}</div>`;
}
const alSection = (title, body, foot = '') => `<section class="al-sec"><h2>${title}</h2>${body}${foot ? `<p class="al-foot">${foot}</p>` : ''}</section>`;
const alShowing = (n, total, what, href) => `Showing ${n} of <b>${total}</b> ${what}.${href ? ` <a href="${href}">All ${what} →</a>` : ''}`;
const alLong = iso => cFmt(iso, {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'});
const alLevel = s => s >= 65 ? 'good' : s >= 45 ? 'mid' : 'low';
const alSleep = w => (w.deep_sleep_sec || 0) + (w.light_sleep_sec || 0) + (w.rem_sleep_sec || 0);

function alItemBar(it) {
  if (it.kind === 'run') return `${it.tag === 'junk' ? 'Junk miles' : it.tag === 'quality' ? 'Quality session' : 'Easy run'} · ${e(it.ref.distance_km)} km`;
  if (it.kind === 'plan') return `${it.chosen ? 'Your pick' : 'Planned'} · ${e(it.ref.distance_km)} km`;
  if (it.kind === 'class') return {went: `Went${it.ref.rating != null ? ' · rated ' + it.ref.rating + '/10' : ''}`, missed: "Didn't go", unlogged: 'Not logged yet', planned: 'Planned'}[it.tag];
  if (it.kind === 'gym') return it.tag === 'went' ? 'Done' : `${(it.ref.exercises || []).length} exercises · ~${it.ref.duration_min} min`;
  return {event: 'In your calendar', train: 'Train', meal: 'Eat', uni: 'Uni', calrun: 'Calendar run'}[it.kind] || '';
}

// ── Home: today first, then the week and the latest records ──
async function alHome() {
  const [w, rd, brief, todo, acts, rec] = await Promise.all([cWeek(), cReadiness(), cGet('/api/briefing'), cTodo(),
    cGet('/api/activities?limit=12'), cGet('/api/recovery')]);
  const p = w.plan || {}, d = w.days.find(x => x.date === AL.today), items = d ? cDayItems(d, AL.today, brief) : [];
  const until = p.event_date ? cDays(AL.today, p.event_date) : null;
  const head = until != null ? `${until} days until <a href="#/races">the ${e(p.event)} ${p.event_date.slice(0, 4)}</a>.` : `${e(alLong(AL.today))}.`;
  const lvl = cScoreLevel(rd), below = (rd.parts || []).filter(x => x.score < (rd.ready_at || 65)).length;
  const n = todo.sessions.length + todo.checks.length;
  main().innerHTML = `<h1 class="al-h1">${head}</h1>
    ${rec.prompt ? alSection('Consider swapping', `<p class="al-prose"><b>${e(rec.prompt.planned || rec.prompt.text || '')}</b> ${e(rec.prompt.when)}: ${(rec.prompt.reasons || []).map(e).join('; ')}.</p>
      <div class="al-actions">${rec.prompt.options.map(o => `<button class="al-btn" onclick="alRec(this,'${rec.prompt.day}','${o.id}')">${e(o.label)} <small>${e(o.detail)}</small></button>`).join('')}
      <button class="al-btn ghost" onclick="alRec(this,'${rec.prompt.day}','dismiss')">Not ${e(rec.prompt.when)}</button></div>`) : ''}
    ${n ? alSection('To log', `<p class="al-prose">${n} thing${n > 1 ? 's' : ''} from the last few days still need an answer. <a href="#/todo">Log them →</a></p>`) : ''}
    ${alSection(`Today, ${e(cFmt(AL.today, {weekday: 'long', day: 'numeric', month: 'long'}))}`,
      `<p class="al-prose">You are <b>${rd.score ?? '—'}/100 ready</b> (${e((rd.label || 'no data').toLowerCase())}). ${e(rd.advice || '')}</p>
       <div class="al-grid">${items.map((it, i) => alCard({href: `#/day/${AL.today}/${i}`, title: e(cClean(it.title)), sub: e([it.start, it.sub].filter(Boolean).join(' · ')),
         bar: alItemBar(it), tag: it.tag, dark: i === 0})).join('') || alCard({title: 'Rest day', sub: 'Nothing planned.', bar: 'Recover'})}</div>`,
      `<a href="#/day/${AL.today}">The whole day →</a>`)}
    ${alSection('Readiness by signal', `<p class="al-prose">${below} of ${(rd.parts || []).length} signals are below where you're usually ready (${rd.ready_at || 65}+).${(rd.flags || []).length ? ' Red flag: ' + rd.flags.map(e).join('; ') + '.' : ''}</p>
      <dl class="al-dl wide">${(rd.parts || []).map(x => `<dt>${e(x.name)}</dt><dd><b class="${x.score < (rd.low_at || 45) ? 'warn' : ''}">${x.score}</b> ${e(x.detail)}</dd>`).join('')}</dl>`, `Overall: ${e(rd.why || '')}`)}
    ${alSection('This week', '<div class="cal" id="alCal"></div>',
      `${w.km} of ${p.planned_km || '—'} km run · ${w.mt_count} classes · <a href="#/weeks">All weeks →</a>`)}
    ${(() => { const wk = (acts.activities || []).filter(r => r.date >= w.start); return alSection('Runs this week', wk.length ? `<div class="al-grid">${wk.map(alRunCard).join('')}</div>` : '<p class="al-prose">No runs yet this week.</p>', alShowing(wk.length, acts.total, 'runs', '#/runs')); })()}`;
  cCalendar(document.getElementById('alCal'), {onPick: d => { location.hash = '#/day/' + d; }});
}

const alRunCard = r => alCard({href: `#/run/${r.id}`, title: e(r.name), sub: e(`${cFmt(r.date)} · ${r.distance_km} km · ${grPace(r.avg_pace_sec_km)} /km`),
  bar: `${{quality: 'Quality', junk: 'Junk miles', speed: 'Speed work'}[r.run_kind] || 'Easy'}${r.avg_hr ? ' · ' + r.avg_hr + ' bpm' : ''}`, tag: r.run_kind || 'easy', dark: r.run_kind === 'quality'});
const alPbCard = x => alCard({href: `#/records`, title: e(x.name), big: grDuration(x.best.elapsed_sec), sub: e(`${cFmt(x.best.date, {day: 'numeric', month: 'short', year: 'numeric'})} · ${x.best.run_name || ''}`),
  bar: x.estimate ? `Could run ${grDuration(x.estimate)} now` : `${x.count} efforts`, tag: x.estimate && x.estimate < x.best.elapsed_sec ? 'quality' : 'went'});

// ── A day: what happened or is planned, with every action for it ──
async function alDay(date, open) {
  const [w, brief] = await Promise.all([cWeek(date), date === AL.today ? cGet('/api/briefing') : null]);
  const d = (w.days || []).find(x => x.date === date); if (!d) { main().innerHTML = '<h1 class="al-h1">No such day.</h1>'; return; }
  AL.items = cDayItems(d, w.today, brief); AL.day = d; AL.gyms = w.gyms || [];
  const wl = d.wellness || {}, sl = alSleep(wl);
  const night = sl ? `You slept <b>${cHours(sl)}</b>${wl.hrv_last_night ? `, HRV ${Math.round(wl.hrv_last_night)} ms` : ''}${wl.resting_hr ? `, resting heart rate ${wl.resting_hr}` : ''}${wl.body_battery_high != null ? `; body battery peaked at ${wl.body_battery_high}` : ''}.` : 'No sleep data for this night.';
  const when = date === w.today ? 'today' : date < w.today ? 'that day' : 'planned';
  main().innerHTML = `<p class="al-crumbs"><a href="#/days">Days</a> / ${e(cFmt(date, {day: 'numeric', month: 'short', year: 'numeric'}))}</p>
    <h1 class="al-h1">${e(alLong(date))}.</h1>
    <p class="al-prose">${night} ${AL.items.length ? `${AL.items.length} thing${AL.items.length > 1 ? 's' : ''} ${when}.` : 'A rest day.'}</p>
    ${alSection('Sessions', `<div class="al-grid two">${AL.items.map((it, i) => alItemBox(it, i, open === i)).join('') || alCard({title: 'Nothing', sub: 'Rest day.', bar: 'Recover'})}</div>`)}
    ${date >= w.today && !d.plan_strength ? alSection('Strength', `<p class="al-prose">No strength session planned. <button class="al-link" onclick="alStrOpts(this,'${date}')">Show what you could do →</button></p><div id="alStr"></div>`) : ''}
    <p class="al-pager"><a href="#/day/${cAdd(date, -1)}">← ${e(cFmt(cAdd(date, -1)))}</a><a href="#/day/${cAdd(date, 1)}">${e(cFmt(cAdd(date, 1)))} →</a></p>`;
  AL.items.forEach((it, i) => { if (it.kind === 'plan') alSwapOpts(i); });
  if (open != null) document.getElementById('alItem' + open)?.scrollIntoView({block: 'center'});
}

function alItemBox(it, i, focus) {
  const r = it.ref || {}, date = it.date;
  const rows = (pairs) => `<dl class="al-dl">${pairs.filter(p => p[1]).map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>`;
  let body = '';
  if (it.kind === 'run') body = rows([['Distance', r.distance_km + ' km'], ['Time', grDuration(r.duration_sec)], ['Pace', grPace(r.avg_pace_sec_km) + ' /km'], ['Heart rate', r.avg_hr && r.avg_hr + ' bpm'], ['Why this kind', e(r.run_kind_why || '')]])
    + `<a class="al-btn" href="/run/${r.id}">The full run: map, splits, charts →</a>`;
  else if (it.kind === 'plan') { const c = AL.day.plan_clothing, sh = AL.day.plan_shoe;
    body = `<ol class="al-steps">${(r.steps || []).map(s => `<li><b>${e(s.label)}</b> ${e(s.reps > 1 ? s.reps + ' × ' + s.amount : s.amount)} <span>${e(s.target || '')}</span>${s.recovery ? `<span> · ${e(s.recovery)} easy between</span>` : ''}</li>`).join('')}</ol>`
      + rows([['Heart rate', e(r.target_hr || '')], ['Why', e(r.why || '')], ['Wear', c && e(c.summary + (c.extras && c.extras.length ? ' + ' + c.extras.join(', ') : ''))], ['Shoes', sh && e(sh.nick || sh.name)]])
      + `<p class="al-sub">Rather do something else?</p><div class="al-actions" id="alSwap${i}">…</div>`; }
  else if (it.kind === 'class') body = rows([['Calendar', e(r.calendar_name || '')], ['Length', r.duration_min && r.duration_min + ' min'], ['Recovery', e(r.recovery_label || '')]])
    + (date <= AL.today ? `<div class="al-actions"><button class="al-btn${it.tag === 'went' ? ' on' : ''}" onclick="alClass(this,${i},{attended:true})">Went</button><button class="al-btn${it.tag === 'missed' ? ' on' : ''}" onclick="alClass(this,${i},{attended:false,rating:null})">Didn't go</button></div>
      <p class="al-sub">How hard was it?</p><div class="al-rate">${Array.from({length: 10}, (_, k) => `<button class="${Math.round(r.rating) === k + 1 ? 'on' : ''}" onclick="alClass(this,${i},{attended:true,rating:${k + 1}})">${k + 1}</button>`).join('')}</div>` : '');
  else if (it.kind === 'gym') body = rows([['Gym', !r.done && AL.gyms.length > 1 ? `<select onchange="alGym(this,'${date}','${r.kind}',this.value)">${AL.gyms.map(g => `<option${g === r.gym ? ' selected' : ''}>${e(g)}</option>`).join('')}</select>` : e(r.gym || '')], ['Why', e(r.why || '')]])
    + (r.gym_notes || []).map(n => `<p class="al-sub">${e(n)}</p>`).join('')
    + `<ol class="al-steps">${(r.exercises || []).map(x => `<li><b>${e(x.name)}</b> ${e(x.dose || '')}${x.target && x.target.text ? ` <span>→ ${e(x.target.text)}</span>` : ''}</li>`).join('')}</ol>`
    + (r.chosen ? `<button class="al-btn ghost" onclick="alStr(this,'${date}',null)">Remove from this day</button>` : '');
  else body = rows([['When', e([it.start, it.dur && cDur(it.dur)].filter(Boolean).join(' · '))], ['Where', e(r.location || r.calendar || r.calendar_name || '')], ['Leave by', e(r.leave || '')], ['Clash', e(r.clash || '')]]);
  return `<div class="al-card al-item tri-${alCat(it.tag)}${focus ? ' focus' : ''}" id="alItem${i}"><span class="al-card-top"><span class="al-card-title">${e(cClean(it.title))}</span>
    <span class="al-card-sub">${e([it.start, it.sub].filter(Boolean).join(' · '))}</span>${body}</span><span class="al-bar${focus ? ' dark' : ''}">${alItemBar(it)}</span></div>`;
}

async function alSwapOpts(i) {
  const it = AL.items[i], s = await cSuggest(it.date), opts = (s.suggestions || []).filter(o => o.type !== it.ref.type).slice(0, 6);
  AL.opts[it.date] = opts;
  const box = document.getElementById('alSwap' + i); if (!box) return;
  box.innerHTML = opts.map((o, k) => `<button class="al-btn ghost" onclick="alSwap(this,'${it.date}',${k})">${e(o.type)} · ${o.distance_km} km</button>`).join('')
    + (it.chosen ? `<button class="al-btn" onclick="alSwap(this,'${it.date}',null)">Back to the plan's run</button>` : '');
}
async function alStrOpts(btn, date) {
  const r = await cGet('/api/strength/options?date=' + date); AL.strOpts[date] = r.options || [];
  btn.remove();
  document.getElementById('alStr').innerHTML = (r.notes || []).map(n => `<p class="al-prose">${e(n)}</p>`).join('')
    + `<div class="al-grid">${AL.strOpts[date].map((o, k) => `<button class="al-card tri-none al-pick" onclick="alStr(this,'${date}',${k})"><span class="al-card-top"><span class="al-card-title">${e(o.type)}</span>
      <span class="al-card-sub">~${o.duration_min} min · ${(o.exercises || []).length} exercises${o.gym ? ' · ' + e(o.gym) : ''}</span></span><span class="al-bar">Add to this day</span></button>`).join('')}</div>`;
}

// ── Lists ──
async function alRuns(page) {
  page = +page || 0; const per = 30, r = await cGet(`/api/activities?limit=${per}&offset=${page * per}`), runs = r.activities || [];
  main().innerHTML = `<h1 class="al-h1">Runs.</h1><p class="al-prose">${alShowing(runs.length, r.total, 'runs')} Newest first. The triangle is the kind of run: yellow quality, blue easy, red junk miles.</p>
    <table class="al-table"><thead><tr><th></th><th>Date</th><th>Run</th><th>Distance</th><th>Pace</th><th>Heart rate</th><th>Effort</th></tr></thead><tbody>
    ${runs.map(x => `<tr onclick="location.hash='#/run/${x.id}'"><td><i class="al-tri tri-${alCat(x.run_kind || 'easy')}"></i></td><td>${e(cFmt(x.date, {day: 'numeric', month: 'short', year: '2-digit'}))}</td>
      <td><a href="#/run/${x.id}">${e(x.name)}</a></td><td>${x.distance_km} km</td><td>${grPace(x.avg_pace_sec_km)}</td><td>${x.avg_hr || '—'}</td><td>${x.load ?? '—'}</td></tr>`).join('')}</tbody></table>
    <p class="al-pager">${page ? `<a href="#/runs/${page - 1}">← Newer</a>` : '<span></span>'}${(page + 1) * per < r.total ? `<a href="#/runs/${page + 1}">Older →</a>` : ''}</p>`;
}

async function alRun(id) {
  const r = await cGet('/api/activities?limit=200'), x = (r.activities || []).find(a => String(a.id) === String(id));
  if (!x) { location.href = '/run/' + id; return; }
  main().innerHTML = `<p class="al-crumbs"><a href="#/runs">Runs</a> / ${e(x.name)}</p><h1 class="al-h1">${e(x.name)}.</h1>
    <p class="al-prose">On <a href="#/day/${x.date}">${e(alLong(x.date))}</a> you ran <b>${x.distance_km} km</b> in ${grDuration(x.duration_sec)}, ${grPace(x.avg_pace_sec_km)} per km${x.avg_hr ? ` at ${x.avg_hr} bpm on average` : ''}.
      ${x.run_kind_why ? 'The app counts it as ' + e(x.run_kind) + ': ' + e(x.run_kind_why) + '.' : ''}</p>
    <dl class="al-dl wide">${[['Max heart rate', x.max_hr && x.max_hr + ' bpm'], ['Climb', x.elevation_m != null && Math.round(x.elevation_m) + ' m'],
      ['Cadence', x.avg_cadence && Math.round(x.avg_cadence) + ' steps a minute'], ['Effort', x.load]].filter(r => r[1]).map(([k, v]) => `<dt>${k}</dt><dd>${e(v)}</dd>`).join('')}</dl>
    <p class="al-foot"><a href="/run/${x.id}">Map, splits and charts →</a></p>`;
}

async function alClasses() {
  const r = await cGet('/api/sessions'), all = (r.sessions || []).slice().sort((a, b) => (b.session_date + b.session_time).localeCompare(a.session_date + a.session_time));
  const past = all.filter(s => s.session_date <= AL.today).slice(0, 60), went = past.filter(s => s.attended === 1).length;
  AL.classes = past;
  main().innerHTML = `<h1 class="al-h1">Classes.</h1><p class="al-prose">${alShowing(past.length, all.filter(s => s.session_date <= AL.today).length, 'classes')} You went to ${went} of them.</p>
    <table class="al-table"><thead><tr><th></th><th>Date</th><th>Class</th><th>Calendar</th><th>Went</th><th>Rating</th></tr></thead><tbody>
    ${past.map((s, i) => `<tr><td><i class="al-tri tri-${alCat(s.attended === 1 ? 'went' : s.attended === 0 ? 'missed' : 'unlogged')}"></i></td><td><a href="#/day/${s.session_date}">${e(cFmt(s.session_date, {day: 'numeric', month: 'short'}))}</a> ${e(s.session_time || '')}</td>
      <td>${e(s.title || '')}</td><td>${e(s.calendar_name || '')}</td>
      <td><button class="al-mini${s.attended === 1 ? ' on' : ''}" onclick="alClassRow(this,${i},{attended:true})">Yes</button><button class="al-mini${s.attended === 0 ? ' on' : ''}" onclick="alClassRow(this,${i},{attended:false,rating:null})">No</button></td>
      <td><select onchange="alClassRow(this,${i},{attended:true,rating:+this.value})"><option value="">—</option>${Array.from({length: 10}, (_, k) => `<option${Math.round(s.rating) === k + 1 ? ' selected' : ''}>${k + 1}</option>`).join('')}</select></td></tr>`).join('')}</tbody></table>`;
}

async function alStrength() {
  const r = await cGet('/api/strength');
  main().innerHTML = `<h1 class="al-h1">Strength.</h1><p class="al-prose">Overall you lift at <b>${e(r.overall_level || '—')}</b> level for your bodyweight (${r.bodyweight || '—'} kg).${r.weakest ? ` Weakest area: ${e([].concat(r.weakest).join(', '))}.` : ''}</p>
    ${alSection('Next session targets', `<div class="al-grid">${(r.targets || []).slice(0, 9).map(t => alCard({title: e(t.name), big: e(t.target ? t.target.text : '—'), sub: e(t.rule || ''), bar: t.last ? `Last: ${t.last.weight_kg} kg × ${t.last.reps}` : '', tag: 'planned'})).join('')}</div>`)}
    ${alSection('Lifts', `<table class="al-table"><thead><tr><th></th><th>Lift</th><th>Best set</th><th>e1RM</th><th>Level</th><th>Next level</th></tr></thead><tbody>
      ${(r.lifts || []).map(l => `<tr><td><i class="al-tri tri-${l.rough ? 'none' : 'lit'}"></i></td><td>${e(l.name)}</td><td>${e(l.best_set)}</td><td>${l.e1rm} kg</td><td>${e(l.level)}</td><td>${l.next ? `${e(l.next.level)} at ${l.next.e1rm} kg (+${l.next.gap})` : '—'}</td></tr>`).join('')}</tbody></table>`,
      `<a href="/train?tab=strength">Import from Hevy, the muscle map and the full log →</a>`)}
    ${alSection('Recent sessions', `<div class="al-grid">${(r.log || []).slice(0, 6).map(l => alCard({href: `#/day/${l.date}`, title: e(cFmt(l.date)), sub: e([...new Set(l.sets.map(s => s.name))].join(', ')), bar: `${l.sets.length} sets`, tag: 'went'})).join('')}</div>`)}`;
}

async function alNights() {
  const r = await cGet('/api/garmin/wellness?days=60'), ws = (r.wellness || []).slice().sort((a, b) => b.date.localeCompare(a.date));
  const sl = ws.map(alSleep).filter(Boolean), avg = sl.length ? sl.reduce((a, b) => a + b, 0) / sl.length : 0;
  main().innerHTML = `<h1 class="al-h1">Nights.</h1><p class="al-prose">${alShowing(ws.length, ws.length, 'nights')} On average you slept <b>${cHours(avg)}</b>. Red triangle: under 6 hours.</p>
    <table class="al-table"><thead><tr><th></th><th>Night of</th><th>Sleep</th><th>HRV</th><th>Resting HR</th><th>Body battery</th><th>Stress</th></tr></thead><tbody>
    ${ws.map(w => { const s = alSleep(w); return `<tr onclick="location.hash='#/day/${w.date}'"><td><i class="al-tri tri-${s && s < 21600 ? 'hot' : s ? 'cool' : 'none'}"></i></td><td><a href="#/day/${w.date}">${e(cFmt(w.date))}</a></td>
      <td>${s ? cHours(s) : '—'}</td><td>${w.hrv_last_night ? Math.round(w.hrv_last_night) : w.hrv_weekly_avg ? Math.round(w.hrv_weekly_avg) + ' (wk)' : '—'}</td><td>${w.resting_hr || '—'}</td><td>${w.body_battery_high ?? '—'}</td><td>${w.avg_stress ?? '—'}</td></tr>`; }).join('')}</tbody></table>
    <p class="al-foot"><a href="/body">Weight and injuries →</a></p>`;
}

async function alWeeks() {
  const r = await cGet('/api/review?weeks=12'), ws = (r.weeks || []).slice().reverse();
  main().innerHTML = `<h1 class="al-h1">Weeks.</h1><p class="al-prose">${alShowing(ws.length, ws.length, 'weeks')} Load counts runs, classes and the gym on one scale; "usual" is your median of the six weeks before.</p>
    <div class="al-grid">${ws.map(x => { const L = (x.load || {}).total || 0, U = x.chronic_load || 0, up = U ? Math.round((L / U - 1) * 100) : 0;
      return alCard({href: `#/week/${x.week_start}`, title: `Week of ${e(cFmt(x.week_start, {day: 'numeric', month: 'short'}))}`, big: `${x.km} km`,
        sub: `${x.runs} runs · ${x.sessions} classes · ${x.strength_days} gym · sleep ${x.sleep_h ?? '—'} h`, bar: U ? `Load ${L}, ${up >= 0 ? '+' : ''}${up} % vs usual` : `Load ${L}`,
        tag: Math.abs(up) > 30 ? 'hot' : x.current ? 'quality' : 'went', dark: x.current}); }).join('')}</div>`;
}

async function alWeek(start) {
  const r = await cGet('/api/review?weeks=12'), x = (r.weeks || []).find(w => w.week_start === start);
  if (!x) { location.hash = '#/weeks'; return; }
  const t = x.time || {};
  main().innerHTML = `<p class="al-crumbs"><a href="#/weeks">Weeks</a> / ${e(cFmt(start, {day: 'numeric', month: 'short'}))}</p><h1 class="al-h1">The week of ${e(cFmt(start, {day: 'numeric', month: 'long'}))}.</h1>
    <p class="al-prose">You ran <b>${x.km} km</b> in ${x.runs} runs (${x.quality_runs} quality, ${x.junk_runs} junk), went to ${x.sessions} classes and lifted on ${x.strength_days} days: ${cDur(t.total_min || 0)} of exercise.
      Load ${(x.load || {}).total} against a usual ${x.chronic_load}. You slept ${x.sleep_h ?? '—'} h a night${x.sleep_debt_h ? ` (${x.sleep_debt_h} h short of 8 h a night)` : ''}.</p>
    ${(x.changes || []).length ? alSection('What to change', `<ol class="al-steps">${x.changes.map(c => `<li>${e(typeof c === 'string' ? c : c.text || c.tip || JSON.stringify(c))}</li>`).join('')}</ol>`) : ''}
    ${alSection('Days', `<div class="al-grid seven">${Array.from({length: 7}, (_, k) => cAdd(start, k)).map(d => alCard({href: `#/day/${d}`, title: e(cFmt(d, {weekday: 'short', day: 'numeric'})), bar: 'Open', tag: 'none'})).join('')}</div>`)}`;
}

async function alRaces() {
  const [ev, pred, w] = await Promise.all([cGet('/api/events'), cGet('/api/predictions?distance=Marathon'), cWeek()]);
  const evs = (ev.events || []).slice().sort((a, b) => a.event_date.localeCompare(b.event_date)), p = w.plan || {};
  main().innerHTML = `<h1 class="al-h1">Races${evs.some(x => x.event_type === 'fight') ? ' and fights' : ''}.</h1>
    <p class="al-prose">${evs.length} on the calendar. ${p.event ? `The plan builds towards <b>${e(p.event)}</b>: ${e(p.phase_label || '')} phase, week ${p.week_number} of ${p.total_weeks}.` : ''}</p>
    <div class="al-grid">${evs.map(x => alCard({title: e(x.name), big: `${cDays(AL.today, x.event_date)} days`, sub: e(alLong(x.event_date)),
      bar: x.event_type === 'fight' ? `Fight${x.target_weight_kg ? ' · make ' + x.target_weight_kg + ' kg' : ''}` : x.goal_time ? `Goal ${x.goal_time}` : 'Race', tag: x.id === p.event_id ? 'quality' : 'planned', dark: x.id === p.event_id})).join('')}</div>
    ${pred.now ? alSection(`${e((pred.event || {}).name || 'Marathon')}: the prediction`, `<p class="al-prose">Right now you'd run about <b>${grDuration(pred.now.seconds)}</b>${(pred.goal || {}).seconds ? ` against a goal of ${grDuration(pred.goal.seconds)}` : ''}.</p>
      <div class="al-grid">${(pred.now.sources || []).map(s => alCard({title: e(s.label || s.key), big: s.seconds ? grDuration(s.seconds) : '—', sub: e(s.detail || s.from || ''), bar: s.weight != null ? `${Math.round(s.weight * (s.weight <= 1 ? 100 : 1))} % of the estimate` : '', tag: s.weight ? 'quality' : 'none'})).join('')}</div>`,
      `<a href="/progress?tab=predictions">Pacing plan and every distance →</a>`) : ''}`;
}

async function alRecords() {
  const r = await cGet('/api/pbs'), xs = (r.pbs || []).filter(x => x.best);
  main().innerHTML = `<h1 class="al-h1">Records.</h1><p class="al-prose">Your best efforts at each distance, from Strava. Yellow triangle: you could beat it now, by the current estimate.</p>
    <div class="al-grid">${xs.map(alPbCard).join('')}</div><p class="al-foot"><a href="/progress?tab=pbs">Scan more runs for best efforts →</a></p>`;
}

async function alShoes() {
  const r = await cGet('/api/shoes'), adv = {}; ((r.advice || {}).shoes || []).forEach(a => adv[a.id] = a);
  main().innerHTML = `<h1 class="al-h1">Shoes.</h1><p class="al-prose">${(r.shoes || []).length} pairs. ${((r.advice || {}).notes || []).map(e).join(' ')}</p>
    <div class="al-grid">${(r.shoes || []).map(s => { const a = adv[s.id] || {}, left = (s.retire_km || 700) - s.km;
      return alCard({title: e(s.nick || s.name), big: `${Math.round(s.km)} km`, sub: e(`${s.model || ''}${a.roles ? ' · ' + a.roles.join(', ') : ''}${a.per_week ? ' · ' + a.per_week + ' km/week' : ''}`),
        bar: left < 80 ? `${Math.round(left)} km left: replace soon` : `${Math.round(left)} km left${a.wears_out ? ' · until ' + cFmt(a.wears_out, {month: 'short', year: 'numeric'}) : ''}`, tag: left < 80 ? 'hot' : 'cool'}); }).join('')}</div>
    <p class="al-foot"><a href="/train">Change a run's shoes, photos and retiring →</a></p>`;
}

async function alDays() {
  const weeks = await Promise.all([-21, -14, -7, 0, 7].map(n => cWeek(cAdd(AL.today, n))));
  main().innerHTML = `<h1 class="al-h1">Days.</h1><p class="al-prose">The last 4 weeks and the next one. Yellow: today.</p>
    ${weeks.slice().reverse().map(w => alSection(`Week of ${e(cFmt(w.start, {day: 'numeric', month: 'short'}))}`, `<div class="al-grid seven">${w.days.map(x => { const its = cDayItems(x, w.today);
      return alCard({href: `#/day/${x.date}`, title: e(cFmt(x.date, {weekday: 'short', day: 'numeric'})), sub: e(its.map(i => cClean(i.title).replace(/ - .*/, '')).join(', ') || 'Rest'),
        bar: `${its.length || 'no'} session${its.length === 1 ? '' : 's'}`, tag: x.date === w.today ? 'quality' : x.date < w.today ? 'went' : 'planned', dark: x.date === w.today}); }).join('')}</div>`)).join('')}`;
}

async function alTodo() {
  const t = await cTodo(); AL.todo = t;
  main().innerHTML = `<h1 class="al-h1">To log.</h1>
    ${t.checks.map(x => alSection(`Your ${e(x.label)}`, `<p class="al-prose">Last ${x.pain}/10 on ${e(cFmt(x.last_check))}. How is it today? 0 = no pain.</p>
      <div class="al-rate wide">${Array.from({length: 11}, (_, k) => `<button onclick="alInj(this,${x.id},${k})">${k}</button>`).join('')}</div><button class="al-btn ghost" onclick="alHeal(this,${x.id})">Healed</button>`)).join('')}
    ${t.sessions.length ? alSection('Classes', `<div class="al-grid two">${t.sessions.map((m, i) => `<div class="al-card tri-warm"><span class="al-card-top"><span class="al-card-title">${e(m.title)}</span>
      <span class="al-card-sub">${e(cFmt(m.date))} · ${e(m.time || '')} · ${e(m.calendar_name || '')}</span>
      <div class="al-actions"><button class="al-btn" onclick="alPend(this,${i},{attended:true})">Went</button><button class="al-btn ghost" onclick="alPend(this,${i},{attended:false,rating:null})">Didn't go</button></div>
      <div class="al-rate">${Array.from({length: 10}, (_, k) => `<button onclick="alPend(this,${i},{attended:true,rating:${k + 1}})">${k + 1}</button>`).join('')}</div></span><span class="al-bar">Not logged yet</span></div>`).join('')}</div>`) : ''}
    ${!t.checks.length && !t.sessions.length ? '<p class="al-prose">Nothing to log. <a href="#/">Back to today →</a></p>' : ''}`;
}

// ── Actions ──
const alRerender = () => alRoute();
const alClass = (b, i, f) => cAct(b, () => cLogClass(AL.items[i].ref, AL.items[i].date, f), alRerender);
const alClassRow = (b, i, f) => cAct(b.tagName === 'SELECT' ? null : b, () => cLogClass({...AL.classes[i], time: AL.classes[i].session_time}, AL.classes[i].session_date, f), alRerender);
const alSwap = (b, date, k) => cAct(b, () => cChooseRun(date, k == null ? null : AL.opts[date][k].type), alRerender);
const alStr = (b, date, k) => cAct(b, () => k == null ? cChooseStrength(date, null) : cChooseStrength(date, AL.strOpts[date][k].kind, AL.strOpts[date][k].light), alRerender);
const alGym = (s, date, kind, gym) => cAct(null, () => cSetGym(date, kind, gym), alRerender);
const alRec = (b, day, opt) => cAct(b, () => cRecovery(day, opt), alRerender);
const alPend = (b, i, f) => cAct(b, () => cLogClass(AL.todo.sessions[i], AL.todo.sessions[i].date, f), alRerender);
const alInj = (b, id, p) => cAct(b, () => cInjuryCheck(id, p), alRerender);
const alHeal = (b, id) => cAct(b, () => cInjuryResolve(id), alRerender);

// ── Router ──
const ROUTES = {'': alHome, day: alDay, days: alDays, runs: alRuns, run: alRun, classes: alClasses, strength: alStrength, nights: alNights,
                weeks: alWeeks, week: alWeek, races: alRaces, records: alRecords, shoes: alShoes, todo: alTodo};
async function alRoute() {
  const [name, a, b] = location.hash.replace(/^#\/?/, '').split('/');
  const fn = ROUTES[name] || alHome;
  document.querySelectorAll('.al-index > a').forEach(x => x.classList.toggle('on', x.getAttribute('href') === '#/' + (name || '')));
  try { await fn(a, b == null ? undefined : +b); } catch (err) { main().innerHTML = `<h1 class="al-h1">Couldn't open this page.</h1><p class="al-prose">${e(err.message)}</p>`; }
}
function grRefresh() { cBust(); alRoute(); }
window.addEventListener('hashchange', () => { alRoute(); scrollTo(0, 0); });
alRoute();
