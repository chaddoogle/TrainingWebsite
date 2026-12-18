// Score: the app as one timeline. Hero statement → the score (lanes over time) → spec row → this week → instruments.
// Every day, run, class or night opens the inspector, which holds that day's actions.

const SC = {zoom: 'weeks', px: {season: 7, weeks: 24}, today: cToday(), items: [], date: null, opts: {}, strOpts: {}};
// Lanes: [key, name, height]. Each lane's label shows its latest value (filled in by scDraw).
const LANES = [['ruler', '', 46], ['hrv', 'Heart rate variability', 120], ['sleep', 'Sleep', 96], ['effort', 'Training effort', 150], ['race', 'Marathon prediction', 120]];
const NS = 'http://www.w3.org/2000/svg';
const e = s => grEsc(cText(s));

// ── Hero and the week: what matters right now, in one statement and one paragraph ──
async function scHero() {
  const [w, rd, brief, todo, rec] = await Promise.all([cWeek(), cReadiness(), cGet('/api/briefing'), cTodo(), cGet('/api/recovery')]);
  SC.week = w; SC.rd = rd;
  const d = (w.days || []).find(x => x.date === SC.today);
  const items = d ? cDayItems(d, SC.today, brief) : [];
  const now = cNowMin();
  const next = items.find(i => !['run', 'uni'].includes(i.kind) && i.tag !== 'went' && (cMin(i.start) == null || cMin(i.start) + (i.dur || 0) >= now));
  const ran = d && (d.runs || []).length;
  const line = next ? `${cClean(next.title).replace(/ - /, ' ')}${next.start ? ' at ' + next.start : ''}.` : ran ? 'Done for today.' : 'Rest day.';
  const st = document.getElementById('scStatement');
  st.innerHTML = `${e(line)} <mark>${rd.score != null ? `Readiness ${rd.score}.` : 'No readiness yet.'}</mark>`;
  st.onclick = () => scOpenDay(SC.today);
  // One paragraph with the numbers that matter, instead of a row of stat boxes
  const p = w.plan || {};
  document.getElementById('scAdvice').innerHTML = `${e(rd.advice || '')} This week you've run <b>${w.km} of ${p.planned_km || '—'} km</b>
    (${w.runs_done} of ${w.run_target} runs) and been to ${w.mt_count} classes.${p.event ? ` ${e(p.event)} in ${p.weeks_to_go} weeks: predicted <b>${e((p.predicted_time || '—').replace(/:\d\d$/, ''))}</b>${p.goal_time ? `, goal ${e(p.goal_time.replace(/:00$/, ''))}` : ''}.` : ''}`;
  document.getElementById('scParts').innerHTML = (rd.parts || []).map(x => `<span title="${e(x.detail)}">${e(x.name)} <b class="${x.score < (rd.low_at || 45) ? 'warn' : ''}">${x.score}</b></span>`).join('');
  // Waiting for you: recovery prompt, classes to log, injury check-ins
  const n = todo.sessions.length + todo.checks.length, r = rec.prompt;
  document.getElementById('scTodo').innerHTML =
    (r ? `<button class="sc-callout" onclick="scOpenRecovery()">${r.kind === 'travel' ? 'Travel day' : 'Consider swapping'} ${e(r.when)}: ${e(r.planned || r.text || '')}</button>` : '')
    + (n ? `<button class="sc-callout" onclick="scOpenTodo()">${n} thing${n > 1 ? 's' : ''} to log</button>` : '');
  SC.todo = todo; SC.rec = r;
  if (!SC.calDone) { SC.calDone = true; cCalendar(document.getElementById('scCal'), {onPick: d => scOpenDay(d)}); }
}

// ── The score: four real charts on one time axis ──
async function scScore() {
  const from = cAdd(SC.today, -91);
  const ahead = [7, 14, 21].map(n => cWeek(cAdd(SC.today, n)));
  const [rd, acts, well, loads, pred, ev, ...weeks] = await Promise.all([cReadiness(), cGet('/api/activities?limit=200'), cGet('/api/garmin/wellness?days=120'),
    cGet('/api/loads?days=120'), cGet('/api/predictions?distance=Marathon'), cGet('/api/events'), cWeek(), ...ahead]);
  SC.rd = rd;
  const race = (pred.event && pred.event.date) || null;
  const to = race && cDays(SC.today, race) < 200 ? cAdd(race, 6) : cAdd(SC.today, 27);
  const runsBy = {}, wellBy = {}, planBy = {};
  (acts.activities || []).filter(a => a.type === 'Run').forEach(a => (runsBy[a.date] = runsBy[a.date] || []).push(a));
  (well.wellness || []).forEach(w => { wellBy[w.date] = w; });
  weeks.flatMap(w => w.days || []).forEach(d => { if (d.date >= SC.today) planBy[d.date] = d; });
  SC.data = {from, to, runsBy, wellBy, loads: loads.days || {}, planBy, pred, race, events: ev.events || []};
  scDraw();
}

const scSleepOf = w => w ? (w.deep_sleep_sec || 0) + (w.light_sleep_sec || 0) + (w.rem_sleep_sec || 0) : 0;
const scMean = a => a.reduce((t, v) => t + v, 0) / a.length;

function scDraw() {
  const D = SC.data; if (!D) return;
  const px = SC.px[SC.zoom], n = cDays(D.from, D.to) + 1, W = n * px;
  const y0 = {}, hh = {}; let H = 0; LANES.forEach(([k, , h]) => { y0[k] = H; hh[k] = h; H += h; });
  const X = iso => cDays(D.from, iso) * px, M = iso => X(iso) + px / 2;
  const days = Array.from({length: n}, (_, i) => cAdd(D.from, i)), past = days.filter(d => d <= SC.today);
  const o = [], lab = {};
  const T = (x, y, t, cls = '', anchor = '') => `<text x="${x}" y="${y}" class="${cls}"${anchor ? ` text-anchor="${anchor}"` : ''}>${e(t)}</text>`;
  const L = (x1, y1, x2, y2, cls) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="${cls}"/>`;
  const R = (x, y, w, h, cls) => `<rect x="${x}" y="${y}" width="${Math.max(0, w)}" height="${Math.max(0, h)}" class="${cls}"/>`;
  const P = (pts, cls) => pts.length > 1 ? `<polyline points="${pts.map(p => p.join(',')).join(' ')}" class="${cls}"/>` : '';

  // Ruler: months, week starts, today, races and fights
  o.push(L(M(SC.today), 24, M(SC.today), H, 'today'), T(M(SC.today) + 4, 38, 'Today', 'r-today'));
  days.forEach(d => { const dt = cDate(d), x = X(d);
    if (dt.getDate() === 1 || d === D.from) o.push(T(x + 3, 17, cFmt(d, {month: 'long'}), 'r-month'));
    if (dt.getDay() === 1) { o.push(L(x, 24, x, H, 'wk')); if (SC.zoom === 'weeks') o.push(T(x + 3, 38, dt.getDate(), 'r-day')); } });
  D.events.forEach(ev => { if (ev.event_date >= D.from && ev.event_date <= D.to) o.push(L(M(ev.event_date), 24, M(ev.event_date), H, 'ev'), T(M(ev.event_date) - 4, 38, ev.name, 'r-ev', 'end')); });
  LANES.slice(1).forEach(([k]) => o.push(L(0, y0[k], W, y0[k], 'lane')));

  // Heart rate variability: last night's value against your usual range (the 4 weeks before it)
  const hv = days.map(d => (D.wellBy[d] || {}).hrv_last_night || null);
  const band = days.map((d, i) => { const prev = hv.slice(Math.max(0, i - 28), i).filter(Boolean); if (prev.length < 7 || d > SC.today) return null;
    const m = scMean(prev), sd = Math.sqrt(scMean(prev.map(v => (v - m) ** 2))); return [m - sd, m + sd]; });
  const hvAll = hv.filter(Boolean).concat(band.filter(Boolean).flat());
  if (hvAll.length) {
    const lo = Math.min(...hvAll) - 4, hi = Math.max(...hvAll) + 4, top = y0.hrv + 12, h = hh.hrv - 24, Y = v => top + h * (1 - (v - lo) / (hi - lo));
    const bi = days.map((d, i) => band[i] ? i : -1).filter(i => i >= 0);
    if (bi.length > 1) o.push(`<polygon class="band" points="${bi.map(i => `${M(days[i])},${Y(band[i][1])}`).concat(bi.slice().reverse().map(i => `${M(days[i])},${Y(band[i][0])}`)).join(' ')}"/>`);
    o.push(P(days.map((d, i) => hv[i] && [M(d), Y(hv[i])]).filter(Boolean), 'hrv'));
    days.forEach((d, i) => { if (hv[i] && band[i] && hv[i] < band[i][0]) o.push(`<circle cx="${M(d)}" cy="${Y(hv[i])}" r="3" class="low"/>`); });
    const li = hv.map((v, i) => v && days[i] <= SC.today ? i : -1).filter(i => i >= 0).pop();
    if (li != null) { const b = band[li]; lab.hrv = [`${Math.round(hv[li])} ms`, b ? `usual ${Math.round(b[0])}–${Math.round(b[1])}${hv[li] < b[0] ? ' · below' : ''}` : 'last night', b && hv[li] < b[0]]; }
  }

  // Sleep: hours a night against 8 hours; short nights (under 6 h) in red
  const sTop = y0.sleep + 10, sH = hh.sleep - 20, sY = hrs => sTop + sH * (1 - Math.min(hrs, 10) / 10);
  o.push(L(0, sY(8), W, sY(8), 'ref'));
  past.forEach(d => { const s = scSleepOf(D.wellBy[d]) / 3600; if (s) o.push(R(X(d) + px * .18, sY(s), px * .64, sTop + sH - sY(s), s < 6 ? 'bar warn' : 'bar')); });
  const sl = past.map(d => scSleepOf(D.wellBy[d])).filter(Boolean);
  if (sl.length) lab.sleep = [cHours(sl[sl.length - 1]), `4-week average ${cHours(scMean(sl.slice(-28)))} · line at 8 h`, sl[sl.length - 1] < 6 * 3600];

  // Training effort per day (runs light, classes and gym grey); planned runs ahead as outlines, sized by km
  const eff = past.map(d => { const l = D.loads[d] || {}; return [l.run || 0, l.mt || 0]; });
  const kmAll = Object.values(D.runsBy).flat(), perKm = kmAll.length ? kmAll.reduce((t, r) => t + (r.load || 0), 0) / Math.max(1, kmAll.reduce((t, r) => t + r.distance_km, 0)) : 6;
  const planned = days.filter(d => d >= SC.today && D.planBy[d] && D.planBy[d].plan && !D.planBy[d].plan.rest && !(D.planBy[d].runs || []).length);
  const eMax = Math.max(40, ...eff.map(([a, b]) => a + b), ...planned.map(d => (D.planBy[d].plan.distance_km || 0) * perKm));
  const eTop = y0.effort + 22, eH = hh.effort - 34, eY = v => eTop + eH * (1 - v / eMax);
  past.forEach((d, i) => { const [r, m] = eff[i]; const x = X(d) + px * .15, w = px * .7;
    if (m) o.push(R(x, eY(m), w, eTop + eH - eY(m), 'e-class'));
    if (r) o.push(R(x, eY(r + m), w, eY(m) - eY(r + m), 'e-run')); });
  planned.forEach(d => { const p = D.planBy[d].plan, v = (p.distance_km || 0) * perKm, x = X(d) + px * .15;
    o.push(R(x, eY(v), px * .7, eTop + eH - eY(v), d === SC.today ? 'e-plan next' : p.hard ? 'e-plan q' : 'e-plan'));
    if (px >= 20) o.push(T(M(d), eY(v) - 4, p.distance_km, 'tiny', 'middle')); });
  days.forEach(d => { if (cDate(d).getDay() !== 1 || d > SC.today) return;
    const wk = Array.from({length: 7}, (_, k) => cAdd(d, k)).filter(x => x <= SC.today).reduce((t, x) => t + ((D.loads[x] || {}).run || 0) + ((D.loads[x] || {}).mt || 0), 0);
    if (px * 7 > 60 && wk) o.push(T(X(d) + 4, y0.effort + 14, Math.round(wk), 'tiny')); });
  const rd = SC.rd || {};
  lab.effort = [`${rd.acute_load ?? '—'} this week`, `usual ${rd.chronic_week_load ?? '—'} a week · numbers are weekly totals · white = runs, grey = classes & gym, dashed = planned`];

  // Marathon: the prediction so far, the goal, and the line you'd need from today to the race
  const Pr = D.pred || {}, hist = (Pr.history || []).filter(h => h.seconds && h.date >= D.from), goal = (Pr.goal || {}).seconds;
  const vals = hist.map(h => h.seconds).concat(goal ? [goal] : []);
  if (vals.length) {
    const lo = Math.min(...vals) - 180, hi = Math.max(...vals) + 180, rTop = y0.race + 14, rH = hh.race - 28, Y = s => rTop + rH * (s - lo) / (hi - lo);
    if (goal) o.push(L(0, Y(goal), W, Y(goal), 'goal'), T(X(SC.today) - 6, Y(goal) - 5, `goal ${grDuration(goal)}`, 'tiny ink', 'end'));
    o.push(P(hist.map(h => [M(h.date), Y(h.seconds)]), 'pred'));
    const last = hist[hist.length - 1];
    if (last) o.push(`<circle cx="${M(last.date)}" cy="${Y(last.seconds)}" r="3" class="race"/>`, T(M(last.date) - 6, Y(last.seconds) + 16, grDuration(last.seconds).replace(/:\d\d$/, ''), 'tiny ink', 'end'));
    if (last && goal && D.race) o.push(P([[M(last.date), Y(last.seconds)], [M(D.race), Y(goal)]], 'need'),
      T(M(D.race) - 6, Y(goal) + 14, (Pr.event || {}).name || 'Race', 'tiny ink', 'end'), `<circle cx="${M(D.race)}" cy="${Y(goal)}" r="4" class="race"/>`);
    if (last) lab.race = [grDuration(last.seconds), goal ? `goal ${grDuration(goal)} · ${Math.round((last.seconds - goal) / 60)} min to find · dotted = the pace of improvement you need` : 'predicted now'];
  }

  const svg = document.getElementById('scSvg');
  svg.setAttribute('width', W); svg.setAttribute('height', H); svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.innerHTML = o.join('') + `<line id="scHair" class="hair" x1="-9" x2="-9" y1="0" y2="${H}"/>${R(0, 0, W, H, 'hit')}`;
  document.getElementById('scLaneNames').innerHTML = LANES.map(([k, name, h]) => `<div style="height:${h}px">${name ? `${k === 'race' ? `<button class="ln-name" onclick="scOpenRace()">${e(name)} →</button>` : `<span class="ln-name">${e(name)}</span>`}
    ${lab[k] ? `<span class="ln-val${lab[k][2] ? ' warn' : ''}">${e(lab[k][0])}</span><span class="ln-note">${e(lab[k][1])}</span>` : '<span class="ln-note">No data yet</span>'}` : ''}</div>`).join('');
  SC.geo = {px, from: D.from};
  const sc = document.getElementById('scScroll');
  if (!SC.scrolled) { sc.scrollLeft = X(SC.today) - sc.clientWidth * .7; SC.scrolled = true; }
}

// Hover: a hairline and a readout of that day; click opens it
function scDayAt(ev) {
  const r = document.getElementById('scSvg').getBoundingClientRect();
  return cAdd(SC.geo.from, Math.floor((ev.clientX - r.left) / SC.geo.px));
}
function scHover(ev) {
  if (!SC.geo) return;
  const d = scDayAt(ev), D = SC.data, tip = document.getElementById('scTip'), x = cDays(D.from, d) * SC.geo.px + SC.geo.px / 2;
  const hair = document.getElementById('scHair'); hair.setAttribute('x1', x); hair.setAttribute('x2', x);
  const w = D.wellBy[d] || {}, l = D.loads[d] || {}, runs = D.runsBy[d] || [], p = D.planBy[d];
  const rows = [w.hrv_last_night && ['HRV', Math.round(w.hrv_last_night) + ' ms'], scSleepOf(w) && ['Sleep', cHours(scSleepOf(w))],
    (l.run || l.mt) && ['Effort', `${Math.round((l.run || 0) + (l.mt || 0))}${l.mt ? ` (classes & gym ${Math.round(l.mt)})` : ''}`],
    ...runs.map(r => ['Run', `${r.name} · ${r.distance_km} km`]), p && p.plan && !runs.length && !p.plan.rest && ['Plan', `${p.plan.type} · ${p.plan.distance_km} km`]].filter(Boolean);
  tip.innerHTML = `<b>${e(cFmt(d, {weekday: 'long', day: 'numeric', month: 'short'}))}</b>${rows.map(([k, v]) => `<div><span>${k}</span>${e(v)}</div>`).join('') || '<div>Nothing recorded</div>'}`;
  const wr = document.querySelector('.sc-score').getBoundingClientRect();
  tip.style.left = Math.min(ev.clientX - wr.left + 16, wr.width - 250) + 'px'; tip.style.top = (ev.clientY - wr.top + 16) + 'px'; tip.hidden = false;
}

// ── Inspector ──
function scShow(html) {
  document.getElementById('scInspectorBody').innerHTML = html;
  const a = document.getElementById('scInspector'); a.classList.add('open'); a.setAttribute('aria-hidden', 'false');
}
function scClose() { const a = document.getElementById('scInspector'); a.classList.remove('open'); a.setAttribute('aria-hidden', 'true'); SC.date = null; }

async function scOpenDay(date, open) {
  SC.date = date;
  const [w, brief] = await Promise.all([cWeek(date), date === SC.today ? cGet('/api/briefing') : null]);
  const d = (w.days || []).find(x => x.date === date); if (!d) return;
  SC.items = cDayItems(d, w.today, brief); SC.day = d; SC.gyms = w.gyms || [];
  const wl = d.wellness || {}, sleep = (wl.deep_sleep_sec || 0) + (wl.light_sleep_sec || 0) + (wl.rem_sleep_sec || 0);
  const tele = [['Sleep', sleep ? cHours(sleep) : null], ['HRV', wl.hrv_last_night ? Math.round(wl.hrv_last_night) + ' ms' : null], ['Resting HR', wl.resting_hr ? wl.resting_hr + ' bpm' : null],
                ['Body battery', wl.body_battery_high], ['Stress', wl.avg_stress], ['Steps', wl.steps ? Number(wl.steps).toLocaleString('en-GB') : null]].filter(t => t[1] != null);
  const canAdd = date >= w.today && !d.plan_strength;
  scShow(`<div class="sc-label">${date === w.today ? 'Today' : date < w.today ? 'Looking back' : 'Planned'}</div>
    <h2 class="sc-ins-title">${e(cFmt(date, {weekday: 'long', day: 'numeric', month: 'long'}))}</h2>
    ${tele.length ? `<div class="sc-ins-tele">${tele.map(([k, v]) => `<div><span>${k}</span><b>${e(v)}</b></div>`).join('')}</div>` : ''}
    <ol class="sc-ins-list">${SC.items.map((it, i) => `<li class="t-${it.tag}${open === i ? ' open' : ''}" id="scIt${i}">
        <button class="sc-ins-row" onclick="scToggle(${i})"><span class="sc-no">${it.start || ""}</span>
          <span><b>${e(cClean(it.title))}</b><small>${e([it.start, it.sub].filter(Boolean).join(' · '))}</small></span><span class="sc-tag">${e(scTag(it))}</span></button>
        <div class="sc-ins-detail" id="scDet${i}"></div></li>`).join('') || '<li class="sc-empty">Nothing on this day.</li>'}</ol>
    ${canAdd ? `<button class="sc-btn wide" onclick="scStrengthOptions(this)">+ Add a strength session</button><div id="scStrOpts"></div>` : ''}`);
  if (open != null) scDetail(open);
}
const scTag = it => ({run: it.tag === 'junk' ? 'Junk' : it.tag === 'quality' ? 'Quality' : 'Run', plan: it.chosen ? 'Your pick' : 'Plan', class: {went: 'Went', missed: 'Missed', unlogged: 'Log it', planned: 'Later'}[it.tag],
  gym: it.tag === 'went' ? 'Done' : 'Strength', calrun: 'Calendar', event: 'Event', train: 'Train', meal: 'Eat', uni: 'Uni', sport: 'Plan'})[it.kind] || '';

function scToggle(i) {
  const li = document.getElementById('scIt' + i);
  li.classList.toggle('open');
  if (li.classList.contains('open')) scDetail(i);
}

async function scDetail(i) {
  const it = SC.items[i], box = document.getElementById('scDet' + i), r = it.ref || {}, date = it.date;
  const row = (k, v) => v ? `<div class="sc-row"><span>${k}</span><span>${v}</span></div>` : '';
  if (it.kind === 'run') {
    box.innerHTML = row('Distance', r.distance_km + ' km') + row('Time', grDuration(r.duration_sec)) + row('Pace', grPace(r.avg_pace_sec_km) + ' /km')
      + row('Heart rate', r.avg_hr ? r.avg_hr + ' bpm' : '') + row('Effort', r.load) + row('Kind', e(r.run_kind_why || r.run_kind || ''))
      + `<a class="sc-btn" href="/run/${r.id}">Open the run →</a>`;
  } else if (it.kind === 'plan') {
    const parts = cStepParts(r.steps), tot = parts.reduce((t, p) => t + p.weight, 0) || 1, c = SC.day.plan_clothing, sh = SC.day.plan_shoe;
    box.innerHTML = `<div class="sc-steps">${parts.map(p => `<span class="st-${p.kind}" style="flex:${p.weight / tot}" title="${e(p.label + ' · ' + p.amount + ' · ' + (p.target || ''))}"></span>`).join('')}</div>
      ${(r.steps || []).map(s => row(e(s.label), e([s.reps > 1 ? s.reps + ' × ' + s.amount : s.amount, s.target].filter(Boolean).join(' · ')))).join('')}
      ${row('Heart rate', e(r.target_hr || ''))}${row('Why', e(r.why || ''))}
      ${c ? row('Wear', e(c.summary + (c.extras && c.extras.length ? ' + ' + c.extras.join(', ') : ''))) : ''}${sh ? row('Shoes', e(sh.nick || sh.name)) : ''}
      <div class="sc-label">Swap it for</div><div class="sc-opts" id="scOpts${i}">Loading…</div>`;
    const s = await cSuggest(date), opts = (s.suggestions || []).filter(o => o.type !== r.type).slice(0, 6);
    SC.opts[date] = opts;
    document.getElementById('scOpts' + i).innerHTML = opts.map((o, k) => `<button class="sc-chip" onclick="scSwap(this,'${date}',${k})">${e(o.type)} · ${o.distance_km} km</button>`).join('')
      + (r.chosen ? `<button class="sc-chip lit" onclick="scSwap(this,'${date}',null)">Back to the plan's run</button>` : '');
  } else if (it.kind === 'class') {
    const past = date <= SC.today;
    box.innerHTML = row('Calendar', e(r.calendar_name || '')) + row('Length', r.duration_min ? r.duration_min + ' min' : '') + row('Recovery', e(r.recovery_label || ''))
      + (past ? `<div class="sc-opts"><button class="sc-chip${it.tag === 'went' ? ' lit' : ''}" onclick="scClass(this,${i},{attended:true})">Went</button>
          <button class="sc-chip${it.tag === 'missed' ? ' lit' : ''}" onclick="scClass(this,${i},{attended:false,rating:null})">Didn't go</button></div>
          <div class="sc-label">How hard, 1–10</div><div class="sc-rate">${Array.from({length: 10}, (_, k) => k + 1).map(n =>
          `<button class="${Math.round(r.rating) === n ? 'lit' : ''}" onclick="scClass(this,${i},{attended:true,rating:${n}})">${n}</button>`).join('')}</div>` : '<p class="sc-sub">Log it once it has happened.</p>');
  } else if (it.kind === 'gym') {
    const gyms = SC.gyms;
    box.innerHTML = (r.done ? row('Workout', e((r.workout || {}).title || 'Done')) : '')
      + (!r.done && gyms.length > 1 ? row('Gym', `<select onchange="scGym(this,'${date}','${r.kind}',this.value)">${gyms.map(g => `<option${g === r.gym ? ' selected' : ''}>${e(g)}</option>`).join('')}</select>`) : row('Gym', e(r.gym || '')))
      + (r.gym_notes || []).map(n => `<p class="sc-sub">${e(n)}</p>`).join('')
      + (r.exercises || []).map(x => row(e(x.name), e([x.dose, x.target && x.target.text].filter(Boolean).join(' · ')))).join('')
      + (r.why ? row('Why', e(r.why)) : '')
      + (r.chosen ? `<button class="sc-chip" onclick="scStrength(this,'${date}',null)">Remove from this day</button>` : '')
      + `<a class="sc-btn" href="/train?tab=strength">Strength log →</a>`;
  } else {
    box.innerHTML = row('When', e([it.start, it.dur ? cDur(it.dur) : ''].filter(Boolean).join(' · '))) + row('Where', e(r.location || r.calendar || r.calendar_name || ''))
      + row('Leave', e(r.leave || '')) + row('Clash', e(r.clash || ''));
  }
}

async function scStrengthOptions(btn) {
  const date = SC.date, r = await cGet('/api/strength/options?date=' + date);
  SC.strOpts[date] = r.options || [];
  btn.remove();
  document.getElementById('scStrOpts').innerHTML = (r.notes || []).map(n => `<p class="sc-sub">${e(n)}</p>`).join('')
    + SC.strOpts[date].map((o, k) => `<button class="sc-option" onclick="scStrength(this,'${date}',${k})"><b>${e(o.type)}</b><small>~${o.duration_min} min · ${(o.exercises || []).length} exercises${o.gym ? ' · ' + e(o.gym) : ''}</small></button>`).join('');
}

// ── Actions (each re-reads everything it changed) ──
const scAfter = (open) => async () => { await Promise.all([scHero(), scScore()]); if (SC.date) scOpenDay(SC.date, open); };
const scClass = (b, i, f) => cAct(b, () => cLogClass(SC.items[i].ref, SC.items[i].date, f), scAfter(i));
const scSwap = (b, date, k) => cAct(b, () => cChooseRun(date, k == null ? null : SC.opts[date][k].type), scAfter());
const scStrength = (b, date, k) => cAct(b, () => k == null ? cChooseStrength(date, null) : cChooseStrength(date, SC.strOpts[date][k].kind, SC.strOpts[date][k].light), scAfter());
const scGym = (s, date, kind, gym) => cAct(null, () => cSetGym(date, kind, gym), scAfter());

function scOpenRecovery() {
  const p = SC.rec; if (!p) return;
  scShow(`<div class="sc-label">${p.kind === 'travel' ? 'Travel day' : 'Consider swapping'} · ${e(p.when)}</div>
    <h2 class="sc-ins-title">${e(p.planned || p.text || '')}</h2><p class="sc-sub">${(p.reasons || []).map(e).join('; ')}</p>
    <div class="sc-opts col">${p.options.map(o => `<button class="sc-option" onclick="scRec(this,'${p.day}','${o.id}')"><b>${e(o.label)}</b><small>${e(o.detail)}</small></button>`).join('')}
    ${p.kind === 'travel' ? '' : `<button class="sc-chip" onclick="scRec(this,'${p.day}','dismiss')">Not ${e(p.when)}</button>`}</div>`);
}
const scRec = (b, day, opt) => cAct(b, () => cRecovery(day, opt), async () => { scClose(); await scAfter()(); });

function scOpenTodo() {
  const t = SC.todo;
  scShow(`<div class="sc-label">To log</div><h2 class="sc-ins-title">What happened?</h2>
    <ol class="sc-ins-list">${t.checks.map(x => `<li class="open"><div class="sc-ins-row"><span class="sc-no"></span><span><b>How's your ${e(x.label)}?</b><small>Last ${x.pain}/10 · 0 = no pain</small></span></div>
      <div class="sc-ins-detail"><div class="sc-rate">${Array.from({length: 11}, (_, k) => `<button onclick="scInj(this,${x.id},${k})">${k}</button>`).join('')}</div>
      <button class="sc-chip" onclick="scHeal(this,${x.id})">Healed</button></div></li>`).join('')}
    ${t.sessions.map((m, i) => `<li class="open"><div class="sc-ins-row"><span class="sc-no">${e(m.time || "")}</span><span><b>${e(m.title)}</b><small>${e(cFmt(m.date))} · ${e(m.time || '')}</small></span></div>
      <div class="sc-ins-detail"><div class="sc-opts"><button class="sc-chip" onclick="scPend(this,${i},{attended:true})">Went</button><button class="sc-chip" onclick="scPend(this,${i},{attended:false,rating:null})">Didn't go</button></div>
      <div class="sc-rate">${Array.from({length: 10}, (_, k) => `<button onclick="scPend(this,${i},{attended:true,rating:${k + 1}})">${k + 1}</button>`).join('')}</div></div></li>`).join('')}</ol>`);
}
const scTodoAfter = async () => { await scAfter()(); if (SC.todo.sessions.length + SC.todo.checks.length) scOpenTodo(); else scClose(); };
const scPend = (b, i, f) => cAct(b, () => cLogClass(SC.todo.sessions[i], SC.todo.sessions[i].date, f), scTodoAfter);
const scInj = (b, id, p) => cAct(b, () => cInjuryCheck(id, p), scTodoAfter);
const scHeal = (b, id) => cAct(b, () => cInjuryResolve(id), scTodoAfter);

function scOpenRace() {
  const P = SC.data.pred || {}, w = SC.week.plan || {};
  scShow(`<div class="sc-label">${e((P.event || {}).name || 'Marathon')} · ${(P.event || {}).weeks_to_go ?? '—'} weeks</div>
    <h2 class="sc-ins-title">${P.now ? grDuration(P.now.seconds) : '—'}</h2><p class="sc-sub">predicted now${(P.goal || {}).seconds ? ' · goal ' + grDuration(P.goal.seconds) : ''}</p>
    ${(P.now && P.now.sources || []).map(s => `<div class="sc-row"><span>${e(s.label || s.name || s.key)}</span><span>${s.seconds ? grDuration(s.seconds) : ''}${s.weight != null ? ' · ' + Math.round(s.weight * 100) + ' %' : ''}</span></div>`).join('')}
    ${(P.notes || []).map(n => `<p class="sc-sub">${e(n)}</p>`).join('')}
    ${w.goal_pace ? `<div class="sc-row"><span>Goal pace</span><span>${e(w.goal_pace)}</span></div>` : ''}
    <a class="sc-btn" href="/progress?tab=predictions">Pacing plan and every distance →</a>`);
}

// ── Wiring ──
const scSvg = document.getElementById('scSvg');
scSvg.addEventListener('click', ev => { if (SC.geo) scOpenDay(scDayAt(ev)); });
scSvg.addEventListener('mousemove', scHover);
scSvg.addEventListener('mouseleave', () => { document.getElementById('scTip').hidden = true; });
document.querySelectorAll('.sc-zoom button').forEach(b => b.addEventListener('click', () => {
  const sc = document.getElementById('scScroll'), frac = (sc.scrollLeft + sc.clientWidth / 2) / sc.scrollWidth;
  SC.zoom = b.dataset.z; document.querySelectorAll('.sc-zoom button').forEach(x => x.classList.toggle('on', x === b));
  scDraw(); sc.scrollLeft = frac * sc.scrollWidth - sc.clientWidth / 2;
}));
document.addEventListener('keydown', ev => { if (ev.key === 'Escape') scClose(); });
function scTick() { document.getElementById('scClock').textContent = cFmt(SC.today, {weekday: 'long', day: 'numeric', month: 'long'}); }
function grRefresh() { cBust(); scHero(); scScore(); }

scTick();
scHero(); scScore();
