// Console: pick what you came to do (Train / Recover / Plan / Log / Review); the window shows just that flow,
// with every action for it. Sources down the side sync one app at a time. #train etc. keeps the choice.

const CO = {today: cToday(), intent: 'train', opts: {}, strOpts: {}, open: {}};
const e = s => grEsc(cText(s));
const INTENTS = ['train', 'recover', 'plan', 'log', 'review'];
const coRow = (k, v) => v ? `<div class="co-kv"><span>${k}</span><span>${v}</span></div>` : '';
const coAgo = ts => { const m = Math.round((Date.now() / 1000 - ts) / 60);
  return m < 2 ? 'synced just now' : m < 60 ? `synced ${m} min ago` : m < 1440 ? `synced ${Math.round(m / 60)} h ago` : `synced ${Math.round(m / 1440)} d ago`; };

// ── Load everything the five flows share ──
async function coLoad() {
  const [w, rd, brief, todo, rec] = await Promise.all([cWeek(), cReadiness(), cGet('/api/briefing'), cTodo(), cGet('/api/recovery')]);
  Object.assign(CO, {w, rd, brief, todo, rec: rec.prompt, gyms: w.gyms || []});
  CO.d = w.days.find(x => x.date === CO.today);
  CO.items = CO.d ? cDayItems(CO.d, CO.today, brief) : [];
  coHeader(); coSubs(); coQuestions(); await coRender();
}

function coHeader() {
  const now = cNowMin(), its = CO.items, rd = CO.rd;
  const next = its.find(i => !['run', 'uni', 'meal'].includes(i.kind) && i.tag !== 'went' && (cMin(i.start) == null || cMin(i.start) + (i.dur || 0) >= now));
  const more = next ? its.filter(i => i !== next && i.kind === next.kind && cMin(i.start) > cMin(next.start)).length : 0;
  document.getElementById('coLine1').textContent = next ? `${cClean(next.title).replace(' - ', ' ')}${next.start ? ' at ' + next.start : ''}${more ? `, then ${more} more` : ''}.`
    : (CO.d && CO.d.runs.length) ? 'Done for today.' : 'Nothing else today.';
  document.getElementById('coLine2').textContent = rd.score != null ? `Readiness ${rd.score}: ${(rd.advice || '').split(' — ')[0].replace(/\.$/, '').toLowerCase()}.` : '';
}

function coSubs() {
  const d = CO.d || {}, p = d.plan, n = CO.todo.sessions.length + CO.todo.checks.length, W = CO.w.plan || {};
  const ran = (d.runs || []).reduce((t, r) => t + r.distance_km, 0);
  const sub = {train: ran ? `Ran ${ran.toFixed(1)} km` : p && !d.plan_rest ? `${p.type} · ${p.distance_km} km` : 'No run planned',
    recover: CO.rd.score != null ? `Readiness ${CO.rd.score}${CO.rec ? ' · 1 suggestion' : ''}` : 'No data yet',
    plan: `${CO.w.km} of ${W.planned_km || '—'} km`, log: n ? `${n} waiting` : 'Nothing waiting', review: 'The last 4 weeks'};
  INTENTS.forEach(k => { document.getElementById('coSub-' + k).textContent = sub[k]; });
  document.querySelectorAll('.co-src[data-last]').forEach(b => { const t = +b.dataset.last; if (t) b.querySelector('.co-src-when').textContent = coAgo(t); });
  document.getElementById('coSideFoot').innerHTML = `${e(W.event || 'Race')}<b>${W.weeks_to_go ?? '—'} weeks</b>${e(W.phase_label || '')} · week ${W.week_number || '—'} of ${W.total_weeks || '—'}`;
}

// ── Questions: the app's own reasoning, one at a time ──
function coQuestions() {
  const W = CO.w.plan || {}, d = CO.d || {}, nextRun = CO.w.days.find(x => x.date >= CO.today && x.plan && !x.plan_rest && !(x.runs || []).length);
  const qs = [
    [`Why is readiness ${CO.rd.score ?? '—'}?`, CO.rd.why],
    [`Why ${W.planned_km} km this week?`, (W.why || []).map(e).join('<br>')],
    nextRun && [`Why ${nextRun.plan.type.toLowerCase()} on ${cFmt(nextRun.date, {weekday: 'long'})}?`, e(nextRun.plan.why || nextRun.plan.description || '')],
    nextRun && nextRun.plan_shoe && [`Why ${nextRun.plan_shoe.nick || nextRun.plan_shoe.name}?`, e(nextRun.plan_shoe.why || '')],
    nextRun && nextRun.plan_clothing && [`What should I wear on ${cFmt(nextRun.date, {weekday: 'long'})}?`,
      e(`${nextRun.plan_clothing.summary}${(nextRun.plan_clothing.extras || []).length ? ' + ' + nextRun.plan_clothing.extras.join(', ') : ''}. Feels like ${Math.round(nextRun.plan_clothing.feels)} °C at ${nextRun.plan_clothing.start}, ${nextRun.plan_clothing.rain_chance}% chance of rain.`)],
    [`How far off the goal am I?`, W.goal_gap_min != null ? e(`Predicted ${W.predicted_time} (${W.predicted_pace}) against a goal of ${W.goal_time} (${W.goal_pace}): ${W.goal_gap_min} minutes to find in ${W.weeks_to_go} weeks.`) : ''],
  ].filter(q => q && q[1]);
  document.getElementById('coQs').innerHTML = qs.map(([q, a], i) => `<div class="co-q"><button aria-expanded="false" onclick="coQ(this)">${e(q)}<span aria-hidden="true">+</span></button>
    <div class="co-a" hidden>${i === 0 ? e(a) : a}</div></div>`).join('');
}
function coQ(b) { const a = b.nextElementSibling, open = a.hidden; a.hidden = !open; b.setAttribute('aria-expanded', open); b.querySelector('span').textContent = open ? '−' : '+'; }

// ── The window ──
async function coRender() {
  const k = CO.intent;
  document.querySelectorAll('.co-intent').forEach(a => a.setAttribute('aria-selected', a.dataset.intent === k));
  const [cap, href, label] = {train: ["Today's run, strength and classes, with every swap.", '/train', 'Every run'],
    recover: ['How ready you are, and what to change if you are not.', '/body', 'Sleep, injuries, weight'],
    plan: ['This week and next, day by day. Change any run.', '/plan', 'Calendar and races'],
    log: ['Classes and injuries the app is waiting to hear about.', '/plan', 'Calendar'],
    review: ['Each finished week against your usual, and what to change.', '/progress?tab=review', 'Full weekly reviews']}[k];
  document.getElementById('coCaption').textContent = cap;
  const more = document.getElementById('coMore'); more.href = href; more.textContent = label + ' ↗';
  document.getElementById('coMain').innerHTML = await ({train: coTrain, recover: coRecover, plan: coPlan, log: coLog, review: coReview})[k]();
  if (k === 'train') coTrainAfter();
  if (k === 'plan') cCalendar(document.getElementById('coCal'), {onPick: d => { const row = document.getElementById('coOpt-' + d); if (!row) return; row.parentElement.scrollIntoView({block: 'center'}); if (!row.innerHTML) coChange(null, d); }});
}

// Train: the run, strength and classes for today
async function coTrain() {
  const d = CO.d || {}, p = d.plan, runs = d.runs || [];
  let run;
  if (runs.length) run = runs.map(r => `<div class="co-card"><div class="co-card-h"><b>${e(r.name)}</b><span class="co-pill done">Done</span></div>
      ${coRow('Distance', r.distance_km + ' km')}${coRow('Pace', grPace(r.avg_pace_sec_km) + ' /km')}${coRow('Heart rate', r.avg_hr ? r.avg_hr + ' bpm' : '')}
      <a class="co-btn ghost" href="/run/${r.id}">Open the run ↗</a></div>`).join('');
  else if (p && !d.plan_rest) {
    const parts = cStepParts(p.steps), tot = parts.reduce((t, x) => t + x.weight, 0) || 1, c = d.plan_clothing, sh = d.plan_shoe;
    run = `<div class="co-card"><div class="co-card-h"><b>${e(p.type)} · ${p.distance_km} km</b><span class="co-pill">${p.chosen ? 'Your pick' : p.hard ? 'Quality' : 'Easy'}</span></div>
      <div class="co-steps">${parts.map(x => `<span class="st-${x.kind}" style="flex:${x.weight / tot}" title="${e(x.label + ' · ' + x.amount)}"></span>`).join('')}</div>
      ${(p.steps || []).map(s => coRow(e(s.label), e([s.reps > 1 ? s.reps + ' × ' + s.amount : s.amount, s.target].filter(Boolean).join(' · ')))).join('')}
      ${coRow('Heart rate', e(p.target_hr || ''))}${coRow('When', e(p.start_time || (c && c.start) || ''))}
      ${c ? coRow('Wear', e(c.summary + ((c.extras || []).length ? ' + ' + c.extras.join(', ') : ''))) : ''}${sh ? coRow('Shoes', e(sh.nick || sh.name)) : ''}
      <div class="co-sub-h">Not feeling it? Do this instead</div><div class="co-chips" id="coSwap">Loading…</div></div>`;
  } else run = `<div class="co-card"><div class="co-card-h"><b>No run today</b></div><p class="co-muted">A rest day in the plan. If you want to run anyway:</p><div class="co-chips" id="coSwap">Loading…</div></div>`;
  const st = d.plan_strength;
  const strength = st ? `<div class="co-card"><div class="co-card-h"><b>${e(cClean(st.type))}</b><span class="co-pill${st.done ? ' done' : ''}">${st.done ? 'Done' : st.gym_time && st.gym_time.time ? st.gym_time.time : 'Today'}</span></div>
      ${!st.done && CO.gyms.length > 1 ? coRow('Gym', `<select onchange="coGym(this,'${st.kind}',this.value)">${CO.gyms.map(g => `<option${g === st.gym ? ' selected' : ''}>${e(g)}</option>`).join('')}</select>`) : coRow('Gym', e(st.gym || ''))}
      ${(st.exercises || []).map(x => coRow(e(x.name), e([x.dose, x.target && x.target.text].filter(Boolean).join(' · ')))).join('')}
      ${st.chosen ? `<button class="co-btn ghost" onclick="coStr(this,null)">Remove from today</button>` : ''}</div>`
    : `<div class="co-card"><div class="co-card-h"><b>No strength session today</b></div><div id="coStrOpts"><button class="co-btn ghost" onclick="coStrOpts(this)">Show what I could do</button></div></div>`;
  const classes = CO.items.filter(i => i.kind === 'class');
  const cls = classes.length ? `<div class="co-card">${classes.map(it => coClassRow(it, CO.items.indexOf(it))).join('')}</div>` : '';
  return `<div class="co-cols"><div><h3>Run</h3>${run}</div><div><h3>Strength</h3>${strength}${cls ? '<h3>Classes</h3>' + cls : ''}</div></div>`;
}
function coClassRow(it, i) {
  const r = it.ref, can = it.tag !== 'planned';
  return `<div class="co-class"><div><b>${e(cClean(it.title))}</b><small>${e([it.start, r.calendar_name].filter(Boolean).join(' · '))}</small></div>
    ${can ? `<div class="co-seg"><button class="${it.tag === 'went' ? 'on' : ''}" onclick="coClass(this,${i},{attended:true})">Went</button><button class="${it.tag === 'missed' ? 'on' : ''}" onclick="coClass(this,${i},{attended:false,rating:null})">Didn't go</button></div>
      <select aria-label="How hard" onchange="coClass(this,${i},{attended:true,rating:+this.value})"><option value="">How hard?</option>${Array.from({length: 10}, (_, k) => `<option${Math.round(r.rating) === k + 1 ? ' selected' : ''}>${k + 1}</option>`).join('')}</select>`
      : `<span class="co-muted">Later today</span>`}</div>`;
}
async function coTrainAfter() {
  const box = document.getElementById('coSwap'); if (!box) return;
  const p = (CO.d || {}).plan, s = await cSuggest(CO.today), opts = (s.suggestions || []).filter(o => !p || o.type !== p.type).slice(0, 5);
  CO.opts[CO.today] = opts;
  box.innerHTML = opts.map((o, k) => `<button class="co-chip" onclick="coSwap(this,'${CO.today}',${k})">${e(o.type)} · ${o.distance_km} km</button>`).join('')
    + (p && p.chosen ? `<button class="co-chip on" onclick="coSwap(this,'${CO.today}',null)">Back to the plan's run</button>` : '');
}
async function coStrOpts(btn) {
  const r = await cGet('/api/strength/options?date=' + CO.today); CO.strOpts = r.options || [];
  btn.parentElement.innerHTML = (r.notes || []).map(n => `<p class="co-muted">${e(n)}</p>`).join('')
    + CO.strOpts.map((o, k) => `<button class="co-option" onclick="coStr(this,${k})"><b>${e(o.type)}</b><small>~${o.duration_min} min · ${(o.exercises || []).length} exercises${o.gym ? ' · ' + e(o.gym) : ''}</small><span>Add to today</span></button>`).join('');
}

// Recover: readiness by part, the suggestion, injuries
async function coRecover() {
  const rd = CO.rd, p = CO.rec, lvl = cScoreLevel(rd);
  const nights = CO.w.days.filter(x => x.date <= CO.today).map(x => { const w = x.wellness || {}, s = (w.deep_sleep_sec || 0) + (w.light_sleep_sec || 0) + (w.rem_sleep_sec || 0);
    return `<tr><td>${e(cFmt(x.date, {weekday: 'short', day: 'numeric'}))}</td><td class="${s && s < 21600 ? 'warn' : ''}">${s ? cHours(s) : '—'}</td><td>${w.hrv_last_night ? Math.round(w.hrv_last_night) + ' ms' : '—'}</td><td>${w.resting_hr || '—'}</td><td>${w.body_battery_high ?? '—'}</td></tr>`; }).join('');
  return `<div class="co-cols"><div><h3>Readiness</h3><div class="co-card"><div class="co-score"><b class="lv-${lvl}">${rd.score ?? '—'}</b><span>${e(rd.label || '')}<br><small>ready at ${rd.ready_at}+, low under ${rd.low_at}</small></span></div>
      ${(rd.parts || []).map(x => `<div class="co-meter"><span>${e(x.name)}</span><i><u style="width:${x.score}%" class="${x.score < rd.low_at ? 'warn' : ''}"></u></i><b>${x.score}</b><small>${e(x.detail)}</small></div>`).join('')}
      ${(rd.flags || []).map(f => `<p class="co-flag">${e(f)}</p>`).join('')}</div>
      <h3>This week's nights</h3><div class="co-card flush"><table class="co-table"><tr><th>Woke</th><th>Sleep</th><th>HRV</th><th>Resting HR</th><th>Body battery</th></tr>${nights}</table></div></div>
    <div><h3>What to change</h3>${p ? `<div class="co-card"><div class="co-card-h"><b>${e(p.planned || p.text || '')}</b><span class="co-pill">${e(p.when)}</span></div>
        <p class="co-muted">${(p.reasons || []).map(e).join('; ')}</p>
        ${p.options.map(o => `<button class="co-option" onclick="coRec(this,'${p.day}','${o.id}')"><b>${e(o.label)}</b><small>${e(o.detail)}</small><span>Do this</span></button>`).join('')}
        ${p.kind === 'travel' ? '' : `<button class="co-btn ghost" onclick="coRec(this,'${p.day}','dismiss')">Keep the plan</button>`}</div>`
      : `<div class="co-card"><p class="co-muted">No swap suggested for today or tomorrow: your planned sessions still fit.</p></div>`}
      <h3>Injuries</h3>${CO.todo.checks.length ? CO.todo.checks.map(coInjury).join('') : '<div class="co-card"><p class="co-muted">No injuries waiting for a check-in.</p></div>'}</div></div>`;
}
const coInjury = x => `<div class="co-card"><div class="co-card-h"><b>How's your ${e(x.label)}?</b><span class="co-pill">last ${x.pain}/10</span></div>
  <div class="co-rate">${Array.from({length: 11}, (_, k) => `<button onclick="coInj(this,${x.id},${k})">${k}</button>`).join('')}</div>
  <p class="co-muted">0 = no pain.</p><button class="co-btn ghost" onclick="coHeal(this,${x.id})">It's healed</button></div>`;

// Plan: this week and next, a row per day; each run can be changed in place
async function coPlan() {
  const next = await cWeek(cAdd(CO.w.start, 7));
  CO.planDays = {};
  const block = (w, title) => `<h3>${title}</h3><div class="co-card flush">${w.days.map(d => {
    CO.planDays[d.date] = d;
    const its = cDayItems(d, w.today), run = its.find(i => i.kind === 'run' || i.kind === 'plan'), cls = its.filter(i => i.kind === 'class').length, gym = its.find(i => i.kind === 'gym');
    const past = d.date < CO.today, isToday = d.date === CO.today;
    return `<div class="co-day${past ? ' past' : ''}${isToday ? ' today' : ''}"><span class="co-day-d">${e(cFmt(d.date, {weekday: 'short', day: 'numeric'}))}</span>
      <span class="co-day-run">${run ? e(cClean(run.title)) : '<i>No run</i>'}${run && run.kind === 'run' ? ' <small>done</small>' : run && run.chosen ? ' <small>your pick</small>' : ''}</span>
      <span class="co-day-rest">${[gym && cClean(gym.title), cls && `${cls} class${cls > 1 ? 'es' : ''}`].filter(Boolean).map(e).join(' · ')}</span>
      ${!past && !(d.runs || []).length ? `<button class="co-link" onclick="coChange(this,'${d.date}')">Change</button>` : '<span></span>'}
      <div class="co-day-opts" id="coOpt-${d.date}"></div></div>`; }).join('')}</div>`;
  const W = CO.w.plan || {};
  return `<h3>Calendar · click a day to change its run</h3><div class="cal" id="coCal"></div>` + block(CO.w, `This week · ${CO.w.km} of ${W.planned_km} km`) + block(next, `Next week · ${(next.plan || {}).planned_km ?? '—'} km planned`)
    + `<p class="co-muted">${(W.notes || []).map(n => e(cClean(n))).join(' ')}</p>`;
}
async function coChange(btn, date) {
  const box = document.getElementById('coOpt-' + date);
  if (box.innerHTML) { box.innerHTML = ''; return; }
  box.innerHTML = '<span class="co-muted">Loading…</span>';
  const d = CO.planDays[date], s = await cSuggest(date), p = d.plan;
  CO.opts[date] = (s.suggestions || []).filter(o => !p || o.type !== p.type).slice(0, 6);
  box.innerHTML = `<div class="co-chips">${CO.opts[date].map((o, k) => `<button class="co-chip" onclick="coSwap(this,'${date}',${k})">${e(o.type)} · ${o.distance_km} km</button>`).join('')}
    ${p && p.chosen ? `<button class="co-chip on" onclick="coSwap(this,'${date}',null)">Back to the plan's run</button>` : ''}</div>`;
}

// Log: everything waiting for an answer
async function coLog() {
  const t = CO.todo;
  if (!t.sessions.length && !t.checks.length) return '<div class="co-empty"><b>Nothing to log.</b><p class="co-muted">Classes appear here once they have happened; injuries when a check-in is due.</p></div>';
  return `${t.sessions.length ? `<h3>Classes</h3><div class="co-card">${t.sessions.map((m, i) => `<div class="co-class"><div><b>${e(m.title)}</b><small>${e(cFmt(m.date, {weekday: 'long', day: 'numeric', month: 'short'}))} · ${e(m.time || '')} · ${e(m.calendar_name || '')}</small></div>
      <div class="co-seg"><button onclick="coPend(this,${i},{attended:true})">Went</button><button onclick="coPend(this,${i},{attended:false,rating:null})">Didn't go</button></div>
      <select aria-label="How hard" onchange="coPend(this,${i},{attended:true,rating:+this.value})"><option value="">How hard?</option>${Array.from({length: 10}, (_, k) => `<option>${k + 1}</option>`).join('')}</select></div>`).join('')}</div>` : ''}
    ${t.checks.length ? `<h3>Injuries</h3>${t.checks.map(coInjury).join('')}` : ''}`;
}

// Review: finished weeks against your usual
async function coReview() {
  const r = await cGet('/api/review?weeks=5'), weeks = (r.weeks || []).filter(w => !w.current).slice(-4).reverse();
  if (!weeks.length) return '<div class="co-empty"><b>No finished weeks yet.</b></div>';
  const last = weeks[0];
  return `<h3>Week by week</h3><div class="co-card flush"><table class="co-table"><tr><th>Week of</th><th>km</th><th>Runs</th><th>Quality</th><th>Classes</th><th>Load</th><th>Usual</th><th>Sleep</th></tr>
    ${weeks.map(w => `<tr><td>${e(cFmt(w.week_start, {day: 'numeric', month: 'short'}))}</td><td>${w.km}</td><td>${w.runs}</td><td>${w.quality_runs}</td><td>${w.sessions}</td>
      <td class="${w.load.total > w.chronic_load * 1.5 ? 'warn' : ''}">${w.load.total}</td><td>${w.chronic_load}</td><td class="${w.sleep_h && w.sleep_h < 7 ? 'warn' : ''}">${w.sleep_h ?? '—'} h</td></tr>`).join('')}</table></div>
    <h3>What to change, from the week of ${e(cFmt(last.week_start, {day: 'numeric', month: 'long'}))}</h3>
    <div class="co-card">${(last.changes || []).map(c => `<p class="co-change">${e(c)}</p>`).join('') || '<p class="co-muted">Nothing: that week went to plan.</p>'}</div>`;
}

// ── Actions: each one writes, then re-reads ──
const coAfter = () => coLoad();
const coClass = (b, i, f) => cAct(b, () => cLogClass(CO.items[i].ref, CO.today, f), coAfter);
const coPend = (b, i, f) => cAct(b, () => cLogClass(CO.todo.sessions[i], CO.todo.sessions[i].date, f), coAfter);
const coSwap = (b, date, k) => cAct(b, () => cChooseRun(date, k == null ? null : CO.opts[date][k].type), coAfter);
const coStr = (b, k) => cAct(b, () => k == null ? cChooseStrength(CO.today, null) : cChooseStrength(CO.today, CO.strOpts[k].kind, CO.strOpts[k].light), coAfter);
const coGym = (s, kind, gym) => cAct(null, () => cSetGym(CO.today, kind, gym), coAfter);
const coRec = (b, day, opt) => cAct(b, () => cRecovery(day, opt), coAfter);
const coInj = (b, id, p) => cAct(b, () => cInjuryCheck(id, p), coAfter);
const coHeal = (b, id) => cAct(b, () => cInjuryResolve(id), coAfter);
function coSync(btn, app) { btn.querySelector('.co-src-when').textContent = 'syncing…'; grSync([app]); }

// ── Wiring ──
function coRoute() { const k = location.hash.slice(1); CO.intent = INTENTS.includes(k) ? k : 'train'; if (CO.w) coRender(); }
window.addEventListener('hashchange', coRoute);
function grRefresh() { cBust(); coLoad(); }
coRoute(); coLoad();
