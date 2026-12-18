// Score: the app on one time axis. Left: the chosen day, with its sessions and their actions (today to start with).
// Right: the week calendar, then the timeline; clicking a day or an event in either opens it on the left.

const SC = {zoom: 'weeks', today: cToday(), items: [], date: null, opts: {}, strOpts: {}};
// Lanes: [key, name, height, how to read it]
const LANES = [['ruler', '', 44], ['run', 'Running', 150, 'km a day, with the week\'s total. Outlined runs are planned; filled outlines are quality runs.'],
  ['class', 'Classes and gym', 84, 'Effort a day'], ['sleep', 'Sleep', 100, 'Hours a night, line at 8. Amber is under 6.'],
  ['hrv', 'Heart rate variability', 116, 'Shaded is your usual range. Amber is below it.'], ['weight', 'Weight', 130, 'Dots are weigh-ins, the line is your 7-day average. Dotted is the target.'],
  ['race', 'Marathon prediction', 120, 'Dotted is the goal.']];
const e = s => grEsc(cText(s));
// Rows a sport plugin adds (SCORE_SCRIPTS): {name, note, unit, values: {date: n}, today() → html for today's column}
const SC_ROWS = [];
function scAddRow(row) { if (!SC_ROWS.includes(row)) SC_ROWS.push(row); scDraw(); scToday(); }
function scToday() { const el = document.getElementById('scExtra'); if (el) el.innerHTML = SC_ROWS.map(r => r.today()).join(''); }

// ── What today needs: readiness, the week, and anything waiting for an answer ──
async function scHero() {
  const [w, rd, todo, rec] = await Promise.all([cWeek(), cReadiness(), cTodo(), cGet('/api/recovery')]);
  Object.assign(SC, {week: w, rd, todo, rec: rec.prompt});
}
// The calendar, kept on the week it's showing unless another is asked for
function scCalendar(start) {
  const el = document.getElementById('scCal'), shown = el.querySelector('.cal-day');
  return cCalendar(el, {start: start || (shown ? shown.dataset.date : el.calWeek), onPick: scPick, onDraw: items => {
    SC.shown = items; scTipOff(); scMark(); scWk(el.querySelector('.cal-day').dataset.date); rvShow(el.querySelector('.cal-day').dataset.date); if (document.getElementById('rvPast').open) scPast();
    el.querySelectorAll('.cal-ev[title]').forEach(b => { b.setAttribute('aria-label', b.title); b.removeAttribute('title'); });   // scTip shows it instead
    el.querySelector('.cal-today').addEventListener('click', () => { SC.calAt = SC.today; scOpenDay(SC.today); });
    if (scNarrow.matches) el.querySelectorAll('.cal-nav[data-go]:not(.cal-today)').forEach(b => { b.onclick = () => scCalShift(Math.sign(b.dataset.go)); b.setAttribute('aria-label', b.dataset.go < 0 ? 'Earlier days' : 'Later days'); }); }});
}
// The week's training as one total split into parts. Pointing at a part (or pressing it) picks out its sessions in the calendar.
async function scWk(start) {
  const d = await cWeek(start), box = document.getElementById('scWk'), t = (d.totals || {}).time || {total_min: 0, running_min: 0, martial_min: 0, gym_min: 0};   // a week to come has no totals yet
  if (document.querySelector('#scCal .cal-day').dataset.date !== start) return;   // another week was opened meanwhile
  if (!d.days) { box.innerHTML = ''; return; }
  const left = d.days.filter(x => x.date >= SC.today).map(x => [x.plan && !(x.runs || []).length ? x.plan.duration_min || 0 : 0, x.plan_strength && !x.plan_strength.done ? x.plan_strength.duration_min || 0 : 0]);
  const toRun = left.reduce((a, x) => a + x[0], 0), toLift = left.reduce((a, x) => a + x[1], 0);
  const ahead = start > SC.today, parts = (ahead ? [['run', 'Running', toRun, ''], ['gym', 'Gym', toLift, '']] : [['run', 'Running', t.running_min, d.km ? `${d.km} km` : ''], ['class', 'Classes', t.martial_min, d.mt_count ? `${d.mt_count} session${d.mt_count > 1 ? 's' : ''}` : ''], ['gym', 'Gym', t.gym_min, ''],
    ['other', 'Other', t.total_min - t.running_min - t.martial_min - t.gym_min, ''], ['plan', 'Still planned', toRun + toLift, [toRun && 'runs', toLift && 'gym'].filter(Boolean).join(' and ')]]).filter(p => p[2] > 0);
  const big = m => cDur(m).replace(/ ?(h|min)/g, '<small> $1</small>'), now = start === cMonday(SC.today);
  box.innerHTML = `<p>${ahead ? 'Planned training' : now ? 'Training this week' : 'Training that week'}</p><strong>${big(ahead ? toRun + toLift : t.total_min)}</strong>
    <div class="wk-bar" aria-hidden="true">${parts.map(p => `<i data-part="${p[0]}" style="flex-grow:${p[2]}"></i>`).join('')}</div>
    <div class="wk-parts">${parts.map(p => `<button data-part="${p[0]}" aria-pressed="false" style="flex-grow:${p[2]}"><span>${p[1]}</span><b>${cDur(p[2])}</b>${p[3] ? `<small>${p[3]}</small>` : ''}</button>`).join('')}</div>`;
  document.getElementById('scCal').toggleAttribute('data-ahead', ahead); SC.part = null; scPart();
}
function scPart(over) {
  const on = over || SC.part, cal = document.getElementById('scCal'), box = document.getElementById('scWk');
  if (on) cal.dataset.part = box.dataset.on = on; else { delete cal.dataset.part; delete box.dataset.on; }
  box.querySelectorAll('[data-part]').forEach(x => { x.classList.toggle('is-on', x.dataset.part === on); if (x.tagName === 'BUTTON') x.setAttribute('aria-pressed', x.dataset.part === SC.part); });
}
// Every week and the training totals, under the review. Charts need the fold open to know their width.
function scPast() { rvPast(); suTraining(); }
// On a phone seven columns are too thin to read, so it shows three days, and ‹ › move by three
const scNarrow = matchMedia('(max-width: 600px)');
const scCalFirst = days => Math.max(0, Math.min(4, cDays(days[0].dataset.date, SC.calAt || SC.date || SC.today) - 1));
function scCalWindow() {
  const el = document.getElementById('scCal'), days = [...el.querySelectorAll('.cal-day')]; if (!days.length) return;
  const i = scCalFirst(days), off = k => scNarrow.matches && (k < i || k > i + 2);
  ['.cal-head', '.cal-allday', '.cal-body'].forEach(q => [...el.querySelector(q).children].slice(1).forEach((x, k) => x.classList.toggle('cal-off', off(k))));
  if (scNarrow.matches) el.querySelector('.cal-bar b').textContent = `${cFmt(days[i].dataset.date, {day: 'numeric', month: 'short'})} to ${cFmt(days[i + 2].dataset.date, {day: 'numeric', month: 'short'})}`;
}
function scCalShift(n) {
  const days = [...document.querySelectorAll('#scCal .cal-day')], i = scCalFirst(days), edge = n < 0 ? i === 0 : i === 4;
  SC.calAt = edge ? cAdd(days[0].dataset.date, n < 0 ? -2 : 8) : cAdd(days[0].dataset.date, Math.max(0, Math.min(4, i + 3 * n)) + 1);
  if (edge) scCalendar(SC.calAt); else scCalWindow();
}
scNarrow.addEventListener('change', () => scCalendar());

// ── The timeline: five charts on one time axis ──
async function scScore() {
  const from = cAdd(SC.today, -91);
  const ahead = [7, 14, 21].map(n => cWeek(cAdd(SC.today, n)));
  const [rd, acts, well, loads, pred, ev, weight, ...weeks] = await Promise.all([cReadiness(), cGet('/api/activities?limit=200'), cGet('/api/garmin/wellness?days=120'),
    cGet('/api/loads?days=120'), cGet('/api/predictions?distance=Marathon'), cGet('/api/events'), cGet('/api/weight'), cWeek(), ...ahead]);
  SC.rd = rd;
  const race = (pred.event && pred.event.date) || null;
  const to = race && cDays(SC.today, race) < 200 ? cAdd(race, 6) : cAdd(SC.today, 27);
  const runsBy = {}, wellBy = {}, planBy = {};
  (acts.activities || []).filter(a => a.type === 'Run').forEach(a => (runsBy[a.date] = runsBy[a.date] || []).push(a));
  (well.wellness || []).forEach(w => { wellBy[w.date] = w; });
  weeks.flatMap(w => w.days || []).forEach(d => { if (d.date >= SC.today) planBy[d.date] = d; });
  SC.data = {from, to, runsBy, wellBy, loads: loads.days || {}, planBy, pred, race, events: ev.events || [], weight, kgBy: Object.fromEntries((weight.series || []).map(x => [x.date, x.kg]))};
  scDraw();
}

const scSleepOf = w => w ? (w.deep_sleep_sec || 0) + (w.light_sleep_sec || 0) + (w.rem_sleep_sec || 0) : 0;
const scMean = a => a.reduce((t, v) => t + v, 0) / a.length;

function scDraw() {
  const D = SC.data; if (!D) return;
  const sc = document.getElementById('scScroll'), n = cDays(D.from, D.to) + 1, px = SC.zoom === 'weeks' ? 26 : Math.max(4, sc.clientWidth / n), W = n * px;
  const lanes = [...LANES, ...SC_ROWS.map((r, i) => ['x' + i, r.name, 72, r.note])], y0 = {}, hh = {};
  const X = iso => cDays(D.from, iso) * px, M = iso => X(iso) + px / 2, near = px >= 20;
  // Event names sit left of their line, dropping a row where they'd run into another; the ruler grows to hold them
  const taken = [[0, M(SC.today) - 24, M(SC.today) + 24]], evs = D.events.filter(ev => ev.event_date >= D.from && ev.event_date <= D.to).map(ev => {
    const x = M(ev.event_date), from = x - 10 - ev.name.length * 7.2; let row = 0;
    while (taken.some(([r, a, b]) => r === row && x > a && from < b)) row++;
    taken.push([row, from, x]); return {...ev, row}; });
  lanes[0] = ['ruler', '', 44 + 16 * Math.max(0, ...evs.map(ev => ev.row)), ''];
  let H = 0; lanes.forEach(([k, , h]) => { y0[k] = H; hh[k] = h; H += h; });
  const days = Array.from({length: n}, (_, i) => cAdd(D.from, i)), past = days.filter(d => d <= SC.today);
  const o = [], has = {run: true, class: true, ...Object.fromEntries(SC_ROWS.map((r, i) => ['x' + i, true]))};
  const T = (x, y, t, cls = '', anchor = '') => `<text x="${x}" y="${y}" class="${cls}"${anchor ? ` text-anchor="${anchor}"` : ''}>${e(t)}</text>`;
  const L = (x1, y1, x2, y2, cls) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="${cls}"/>`;
  const R = (x, y, w, h, cls) => `<rect x="${x}" y="${y}" width="${Math.max(0, w)}" height="${Math.max(0, h)}" class="${cls}"/>`;
  const P = (pts, cls) => pts.length > 1 ? `<polyline points="${pts.map(p => p.join(',')).join(' ')}" class="${cls}"/>` : '';
  const after = M(SC.today) + px * .36 + 8;   // the empty space right of today holds each line's latest value

  // Ruler: months, week starts, today, races and fights
  days.forEach(d => { const dt = cDate(d), x = X(d);
    if (dt.getDate() === 1 || (d === D.from && (32 - dt.getDate()) * px > 90)) o.push(T(x + 3, 16, cFmt(d, {month: 'long'}), 'r-month'));
    if (dt.getDay() === 1) { o.push(L(x, 24, x, H, 'wk')); if (near && d !== SC.today) o.push(T(x + 3, 37, dt.getDate(), 'tiny')); } });
  lanes.slice(1).forEach(([k]) => o.push(L(0, y0[k], W, y0[k], 'lane')));
  o.push(L(M(SC.today), 42, M(SC.today), H, 'today'), T(M(SC.today), 37, 'Today', 'r-today', 'middle'));
  evs.forEach(ev => o.push(L(M(ev.event_date), 24, M(ev.event_date), H, 'ev')));
  evs.forEach(ev => o.push(T(M(ev.event_date) - 5, 37 + 16 * ev.row, ev.name, 'r-ev', 'end')));

  // Running: km a day, the week's total at its Monday, and the runs still planned as outlines
  const kmOf = d => (D.runsBy[d] || []).reduce((t, r) => t + r.distance_km, 0), num = v => String(Math.round(v * 10) / 10);
  const planned = days.filter(d => d >= SC.today && D.planBy[d] && D.planBy[d].plan && !D.planBy[d].plan.rest && !(D.planBy[d].runs || []).length);
  // Up close, the scale fits the last 6 weeks and the plan; a longer run fills the row with a break in its bar
  const kMax = Math.max(10, ...(near ? past.slice(-42) : past).map(kmOf), ...planned.map(d => D.planBy[d].plan.distance_km || 0));
  const kTop = y0.run + 42, kH = hh.run - 50, kY = v => kTop + kH * (1 - v / kMax);
  past.forEach(d => { const km = kmOf(d), v = Math.min(km, kMax); if (!km) return;
    o.push(R(X(d) + px * .14, kY(v), px * .72, kTop + kH - kY(v), 'run')); if (km > v) o.push(R(X(d), kTop + 12, px, 4, 'cut')); if (near) o.push(T(M(d), kY(v) - 4, num(km), 'tiny ink', 'middle')); });
  planned.forEach(d => { const p = D.planBy[d].plan, v = p.distance_km || 0;
    o.push(R(X(d) + px * .14, kY(v), px * .72, kTop + kH - kY(v), p.hard ? 'run-plan q' : 'run-plan')); if (near) o.push(T(M(d), kY(v) - 4, num(v), 'tiny', 'middle')); });
  if (near) days.filter(d => cDate(d).getDay() === 1 && d <= SC.today).forEach(d => { const wk = Array.from({length: 7}, (_, k) => kmOf(cAdd(d, k))).reduce((t, v) => t + v, 0);
    if (wk) o.push(T(X(d) + 4, y0.run + 17, `${num(wk)} km`, 'week')); });

  // Classes and gym: effort a day
  const mt = past.map(d => (D.loads[d] || {}).mt || 0), mMax = Math.max(20, ...mt), mTop = y0.class + 10, mH = hh.class - 18;
  past.forEach((d, i) => { if (mt[i]) o.push(R(X(d) + px * .14, mTop + mH * (1 - mt[i] / mMax), px * .72, mH * mt[i] / mMax, 'class')); });

  // Sleep: hours a night against 8 hours; nights under 6 h in amber
  const sTop = y0.sleep + 10, sH = hh.sleep - 18, sY = hrs => sTop + sH * (1 - Math.min(hrs, 10) / 10);
  past.forEach(d => { const s = scSleepOf(D.wellBy[d]) / 3600; if (s) o.push(R(X(d) + px * .14, sY(s), px * .72, sTop + sH - sY(s), s < 6 ? 'sleep warn' : 'sleep')); });
  o.push(L(0, sY(8), W, sY(8), 'ref'));
  const sl = past.filter(d => scSleepOf(D.wellBy[d]));
  if (sl.length) { has.sleep = true; const v = scSleepOf(D.wellBy[sl[sl.length - 1]]);
    o.push(T(after, sY(8) + 22, `${cHours(v)} last night`, 'now'), T(after, sY(8) + 39, `${cHours(scMean(sl.slice(-28).map(d => scSleepOf(D.wellBy[d]))))} on average over 4 weeks`, 'tiny')); }

  // Heart rate variability: each night against your usual range (the 4 weeks before it)
  const hv = days.map(d => (D.wellBy[d] || {}).hrv_last_night || null);
  const band = days.map((d, i) => { const prev = hv.slice(Math.max(0, i - 28), i).filter(Boolean); if (prev.length < 7 || d > SC.today) return null;
    const m = scMean(prev), sd = Math.sqrt(scMean(prev.map(v => (v - m) ** 2))); return [m - sd, m + sd]; });
  const hvAll = hv.filter(Boolean).concat(band.filter(Boolean).flat());
  if (hvAll.length) {
    has.hrv = true;
    const lo = Math.min(...hvAll) - 4, hi = Math.max(...hvAll) + 4, top = y0.hrv + 10, h = hh.hrv - 20, Y = v => top + h * (1 - (v - lo) / (hi - lo));
    const bi = days.map((d, i) => band[i] ? i : -1).filter(i => i >= 0);
    if (bi.length > 1) o.push(`<polygon class="band" points="${bi.map(i => `${M(days[i])},${Y(band[i][1])}`).concat(bi.slice().reverse().map(i => `${M(days[i])},${Y(band[i][0])}`)).join(' ')}"/>`);
    o.push(P(days.map((d, i) => hv[i] && [M(d), Y(hv[i])]).filter(Boolean), 'hrv'));
    days.forEach((d, i) => { if (hv[i] && band[i] && hv[i] < band[i][0]) o.push(`<circle cx="${M(d)}" cy="${Y(hv[i])}" r="3.5" class="low"/>`); });
    const li = hv.map((v, i) => v && days[i] <= SC.today ? i : -1).filter(i => i >= 0).pop();
    if (li != null) { const b = band[li], y = Math.min(Math.max(Y(hv[li]), y0.hrv + 22), y0.hrv + hh.hrv - 28);
      o.push(T(after, y, `${Math.round(hv[li])} ms ${days[li] === SC.today ? 'last night' : 'on ' + cFmt(days[li], {weekday: 'long'})}`, 'now'), b ? T(after, y + 17, `usually ${Math.round(b[0])} to ${Math.round(b[1])}`, 'tiny') : ''); }
  }

  // Weight: each weigh-in, the 7-day average, and the way to your target: down to fight week, then the last cut to the weigh-in
  const wt = (D.weight.series || []).filter(x => x.date >= D.from), aim = D.weight.fight;
  if (wt.length) {
    has.weight = true;
    const avg = past.map(d => [d, wt.filter(x => x.date <= d && x.date > cAdd(d, -7)).map(x => x.kg)]).filter(([, v]) => v.length).map(([d, v]) => [d, scMean(v)]), now = D.weight.current;
    const path = aim ? [[SC.today, now], [cAdd(aim.weigh_in_date, -6), aim.walk_around], [aim.weigh_in_date, aim.target]].filter(([d], i) => !i || d > SC.today) : [];
    const kgs = wt.map(x => x.kg).concat(path.map(p => p[1])), lo = Math.min(...kgs), hi = Math.max(...kgs), top = y0.weight + 14, h = hh.weight - 30, Y = v => top + h * (hi - v) / (hi - lo || 1);
    wt.forEach(x => o.push(`<circle cx="${M(x.date)}" cy="${Y(x.kg)}" r="${near ? 2.5 : 1.5}" class="kg"/>`));
    const pts = p => p.map(([d, v]) => [M(d), Y(v)]), ch = D.weight.weekly_change, ly = Math.max(Y(now) - 24, y0.weight + 18);
    o.push(P(pts(avg), 'hrv'), P(pts(path), 'need'));
    path.slice(1).forEach(([d, v]) => o.push(`<circle cx="${M(d)}" cy="${Y(v)}" r="4" class="race"/>`, d === aim.weigh_in_date ? T(M(d) + 9, Y(v) + 4, `${v} kg weigh-in`, 'tiny ink') : T(M(d) - 9, Y(v) + 14, `${v} kg by fight week`, 'tiny ink', 'end')));
    o.push(T(after, ly, `${now} kg now`, 'now'), ch != null ? T(after, ly + 16, ch ? `${Math.abs(ch).toFixed(1)} kg ${ch < 0 ? 'down' : 'up'} on last week` : 'the same as last week', 'tiny') : '');
  }

  // Marathon: the prediction so far, the goal, and the line you'd need from today to the race
  const Pr = D.pred || {}, hist = (Pr.history || []).filter(h => h.seconds && h.date >= D.from), goal = (Pr.goal || {}).seconds, last = hist[hist.length - 1];
  if (last) {
    has.race = true;
    const vals = hist.map(h => h.seconds).concat(goal ? [goal] : []), lo = Math.min(...vals) - 120, hi = Math.max(...vals) + 120, rTop = y0.race + 22, rH = hh.race - 52, Y = s => rTop + rH * (s - lo) / (hi - lo);
    const hm = s => grDuration(s).replace(/:\d\d$/, '');
    if (goal) o.push(L(0, Y(goal), W, Y(goal), 'ref'), T(after, Y(goal) - 6, `${hm(goal)} goal`, 'tiny ink'));
    o.push(P(hist.map(h => [M(h.date), Y(h.seconds)]), 'pred'), `<circle cx="${M(last.date)}" cy="${Y(last.seconds)}" r="3.5" class="race"/>`,
      T(after, Y(last.seconds) + 20, `${hm(last.seconds)} now${goal && last.seconds > goal ? `, ${Math.round((last.seconds - goal) / 60)} minutes to find` : ''}`, 'now'));
    if (goal && D.race) o.push(P([[M(last.date), Y(last.seconds)], [M(D.race), Y(goal)]], 'need'), `<circle cx="${M(D.race)}" cy="${Y(goal)}" r="4" class="race"/>`);
  }

  // Plugin rows: a count a day
  SC_ROWS.forEach((r, i) => { const top = y0['x' + i] + 20, h = hh['x' + i] - 28, max = Math.max(3, ...Object.values(r.values));
    past.forEach(d => { const v = r.values[d]; if (v) o.push(R(X(d) + px * .14, top + h * (1 - v / max), px * .72, h * v / max, 'extra'), near ? T(M(d), top + h * (1 - v / max) - 4, v, 'tiny ink', 'middle') : ''); }); });

  const svg = document.getElementById('scSvg');
  svg.setAttribute('width', W); svg.setAttribute('height', H); svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.innerHTML = `<rect id="scSel" class="sel" y="24" width="${px}" height="${H - 24}" x="-99"/><rect id="scHov" class="hov" y="24" width="${px}" height="${H - 24}" x="0"/>` + o.join('') + `<line id="scHair" class="hair" x1="-9" x2="-9" y1="24" y2="${H}"/>${R(0, 0, W, H, 'hit')}`;
  document.getElementById('scLaneNames').innerHTML = lanes.map(([k, name, h, note]) => `<div style="height:${h}px">${k === 'ruler'
    ? `<span class="sc-zoom" role="group" aria-label="Zoom">${[['weeks', 'Weeks'], ['season', 'Season']].map(([z, t]) => `<button aria-pressed="${SC.zoom === z}" onclick="scZoom('${z}')">${t}</button>`).join('')}</span>`
    : `${{race: 1, weight: 1}[k] ? `<button class="ln-name" onclick="${k === 'race' ? 'scOpenRace' : 'scOpenWeight'}()">${e(name)}</button>` : `<b class="ln-name">${e(name)}</b>`}<span class="ln-note">${e(has[k] ? note : 'No data yet')}</span>`}</div>`).join('');
  SC.geo = {px, from: D.from};
  scMark();
  if (!SC.scrolled) { sc.scrollLeft = X(SC.today) - Math.min(sc.clientWidth * .64, sc.clientWidth - 222); SC.scrolled = true; }
}
// The chosen day, marked on the timeline and the calendar's header
function scMark() {
  document.querySelectorAll('#scCal .cal-day, #scCal .cal-col').forEach(x => x.classList.toggle('is-picked', x.dataset.date === SC.date));
  scCalWindow();
  const r = document.getElementById('scSel'); if (r && SC.geo) r.setAttribute('x', SC.date ? cDays(SC.geo.from, SC.date) * SC.geo.px : -99);
}
function scZoom(z) {
  const sc = document.getElementById('scScroll'), mid = (sc.scrollLeft + sc.clientWidth / 2) / sc.scrollWidth;
  SC.zoom = z; scDraw(); sc.scrollLeft = mid * sc.scrollWidth - sc.clientWidth / 2;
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
  scGlow(d);
  tip.innerHTML = scDayTip(d);
  const wr = document.querySelector('.sc-chart').getBoundingClientRect();
  tip.style.left = Math.min(ev.clientX - wr.left + 16, wr.width - 250) + 'px'; tip.style.top = (ev.clientY - wr.top + 16) + 'px'; tip.hidden = false;
}
// What one day holds, for the hover readout on the timeline and the calendar's dates
function scDayTip(d) {
  const D = SC.data, w = D.wellBy[d] || {}, l = D.loads[d] || {}, runs = D.runsBy[d] || [], p = D.planBy[d];
  const rows = [...D.events.filter(ev => ev.event_date === d).map(ev => ['Event', ev.name]), w.hrv_last_night && ['HRV', Math.round(w.hrv_last_night) + ' ms'], scSleepOf(w) && ['Sleep', cHours(scSleepOf(w))], D.kgBy[d] && ['Weight', `${D.kgBy[d]} kg`],
    (l.run || l.mt) && ['Effort', `${Math.round((l.run || 0) + (l.mt || 0))}${l.mt ? `, ${Math.round(l.mt)} of it classes and gym` : ''}`],
    ...runs.map(r => ['Run', `${r.name} · ${r.distance_km} km`]), p && p.plan && !runs.length && !p.plan.rest && ['Plan', `${p.plan.type} · ${p.plan.distance_km} km`],
    ...SC_ROWS.map(r => r.values[d] && [r.name, `${r.values[d]} ${r.unit}`])].filter(Boolean);
  return `<b>${e(cFmt(d, {weekday: 'long', day: 'numeric', month: 'short'}))}</b>${rows.map(([k, v]) => `<div><span>${k}</span>${e(v)}</div>`).join('') || `<div>${d > SC.today ? 'Nothing planned' : 'Nothing recorded'}</div>`}`;
}
// One day lit up in the timeline and the calendar together
function scGlow(d) {
  if (SC.glow === d) return;
  SC.glow = d;
  const h = document.getElementById('scHov');
  if (h && SC.geo) { h.style.opacity = d ? '' : 0; if (d) h.style.transform = `translateX(${cDays(SC.geo.from, d) * SC.geo.px}px)`; }
  document.querySelectorAll('#scCal .cal-day, #scCal .cal-col').forEach(x => x.classList.toggle('is-hover', x.dataset.date === d));
}
// Calendar: an event's full details, or the day's, beside the pointer; its row on the left lights up, and the other way round
const scEvTip = document.getElementById('scEvTip');
function scTipOff() { scEvTip.hidden = true; document.querySelectorAll('.is-linked').forEach(x => x.classList.remove('is-linked')); }
function scTipAt(ev, html) {
  scEvTip.innerHTML = html; scEvTip.hidden = false;
  const r = scEvTip.getBoundingClientRect();
  scEvTip.style.left = Math.max(8, ev.clientX + 18 + r.width > innerWidth ? ev.clientX - r.width - 14 : ev.clientX + 18) + 'px';
  scEvTip.style.top = Math.max(8, Math.min(ev.clientY + 14, innerHeight - r.height - 8)) + 'px';
}
function scEventTip(it) {
  const row = (k, v) => v ? `<div><span>${k}</span>${e(v)}</div>` : '';
  return `<b>${e(it.title)}</b>${row('When', it.allDay ? 'All day' : `${it.start}${it.end ? ' to ' + it.end : ''}, ${cDur(it.dur)}`)}${row('Where', it.where)}${row('Calendar', it.cal !== 'Calendar' && it.cal)}${row('You', {went: 'Went', missed: "Didn't go"}[it.state])}`;
}
function scCalHover(ev) {
  if (ev.pointerType !== 'mouse') return;
  const b = ev.target.closest('[data-date]'), it = b && b.dataset.k != null ? SC.shown[b.dataset.k] : null;
  scGlow(b ? b.dataset.date : null);
  if (b !== SC.over) { SC.over = b; scTipOff();
    if (it && it.date === SC.date) { const row = document.getElementById('scIt' + scFind(it)); if (row) row.classList.add('is-linked'); } }
  if (it) scTipAt(ev, scEventTip(it)); else if (b && b.classList.contains('cal-day') && SC.data) scTipAt(ev, scDayTip(b.dataset.date)); else scEvTip.hidden = true;
}
function scDayHover(ev) {
  if (ev.pointerType !== 'mouse') return;
  const li = ev.target.closest('.sc-list > li[id]');
  if (li === SC.overRow) return;
  SC.overRow = li; scTipOff();
  const i = li ? +li.id.slice(4) : -1, it = li && (SC.cal || []).find(x => x.date === SC.date && scFind(x) === i);
  if (it) document.querySelectorAll(`#scCal .cal-ev[data-date="${it.date}"][data-k="${it.k}"]`).forEach(x => x.classList.add('is-linked'));
}

// ── The chosen day ──
const scDayEl = document.getElementById('scDay');
// Keyboard focus stays put when the panel is redrawn: on the same button if it's still there, else on the heading
function scShow(html, view = 'day') {
  const a = document.activeElement, had = scDayEl.contains(a), act = had && a.getAttribute('onclick');
  scDayEl.innerHTML = html; SC.view = view;
  if (had) { const h = scDayEl.querySelector('h1'); h.tabIndex = -1; ([...scDayEl.querySelectorAll('[onclick]')].find(b => b.getAttribute('onclick') === act) || h).focus({preventScroll: true}); }
}
const scBack = '<button class="sc-link" onclick="scOpenDay(SC.date)">Back</button>';   // from a detail to the day it was opened on
const scToToday = '<button class="sc-link" onclick="scOpenDay(SC.today)">Back to today</button>';

// ── Saving: what happened, in words, with Undo where the app can put it back ──
const scNote = document.getElementById('scNote');
function scSay(text, undo, bad) {
  clearTimeout(SC.noteT);
  scNote.innerHTML = `<span role="${bad ? 'alert' : 'status'}">${e(text)}</span>${undo ? '<button class="sc-link">Undo</button>' : ''}${bad ? '<button class="sc-link">Close</button>' : ''}`;
  scNote.classList.toggle('bad', !!bad); scNote.hidden = false;
  const b = scNote.querySelector('button'); if (b) b.onclick = undo || (() => { scNote.hidden = true; });
  if (text !== 'Saving…' && !bad) SC.noteT = setTimeout(scHush, undo ? 10000 : 5000);
}
function scHush() { if (scNote.matches(':hover, :focus-within')) SC.noteT = setTimeout(scHush, 3000); else scNote.hidden = true; }
function scAct(...a) { if (!SC.busy) SC.job = scSave(...a); return SC.job; }   // one save at a time
async function scSave(btn, fn, after, done, undo) {
  SC.busy = true; if (btn) btn.disabled = true; scSay('Saving…');
  let saved = false;
  try { await fn(); saved = true; scSay(done, undo && (() => { scSay('Saving…'); SC.job.then(() => scAct(null, undo, after, 'Undone.')); })); await after(); }
  catch (x) {
    if (btn) btn.disabled = false;
    scSay(saved ? `${done} The page couldn't refresh, so reload it to see the change.` : x instanceof TypeError || x instanceof SyntaxError ? "That didn't save: the app didn't answer. Check it's running, then try again." : `That didn't save: ${x.message}`, null, true);
  } finally { SC.busy = false; }
}
// From the chart or calendar; on a phone the day sits above them, so go to it
async function scPick(date, ev) {
  await scOpenDay(date, ev);
  const it = ev && scDayEl.querySelector('.sc-list .open');
  if (matchMedia('(max-width: 1000px)').matches) (it || scDayEl).scrollIntoView({block: 'start'}); else if (it) it.scrollIntoView({block: 'nearest'});
}
// Which row of the day a calendar event is: the app's own runs, gym and classes go by kind, anything else by name
const SC_KIND = {done: ['run', 'gym'], plan: ['plan', 'calrun', 'run'], gym: ['gym'], class: ['class'], kick: ['class']};
function scFind(ev) {
  const ks = SC_KIND[ev.kind], same = it => cText(cClean(it.title)) === ev.title, at = it => it.start === ev.start;
  if (!ks) return SC.items.findIndex(it => same(it) && (at(it) || ev.allDay) || it.kind === 'uni' && at(it));
  const of = f => SC.items.findIndex(it => ks.includes(it.kind) && f(it)), both = of(it => same(it) && at(it));
  if (both >= 0) return both;
  const time = of(at); if (time >= 0) return time;
  return SC.items.filter(it => ks.includes(it.kind)).length === 1 && !ks.includes('class') ? of(() => true) : -1;
}

const scFail = () => scShow(`<h1>Couldn't load this day</h1><p class="sc-ready">The app didn't answer. It may be restarting.</p><button class="sc-btn" onclick="location.reload()">Try again</button>`);
async function scOpenDay(date, open) {
  const moved = SC.date !== date, shown = [...document.querySelectorAll('#scCal .cal-day:not(.cal-off)')].map(x => x.dataset.date);
  SC.date = date; scUrl(date);
  if (moved && shown.length && !shown.includes(date)) { SC.calAt = date; if (!document.querySelector(`#scCal .cal-day[data-date="${date}"]`)) scCalendar(date); }
  const slow = setTimeout(() => scDayEl.classList.add('is-loading'), 200);
  scMark(); scNight(date);
  const [w, brief, cal] = await Promise.all([cWeek(date), date === SC.today ? cGet('/api/briefing') : null, cWeekEvents(cMonday(date))]);
  clearTimeout(slow);
  if (SC.date !== date) return;   // another day was picked meanwhile
  scDayEl.classList.remove('is-loading');
  const d = (w.days || []).find(x => x.date === date);
  if (!d || !SC.week || !SC.week.days) return scFail();   // cGet gives {} when a request fails
  const isToday = date === SC.today, rd = SC.rd || {}, p = (SC.week || {}).plan || {};
  SC.cal = cal; SC.items = cDayItems(d, w.today, brief);
  // Everything else in the calendar that day. Runs, gym and classes the day leaves out (not done) only show if clicked.
  cal.filter(ev => ev.date === date).forEach(ev => { if (scFind(ev) < 0 && (!SC_KIND[ev.kind] || open && open.k === ev.k))
    SC.items.push({kind: 'event', date, start: ev.start || null, dur: ev.dur, title: ev.title, sub: [ev.allDay ? 'All day' : '', ev.where].filter(Boolean).join(' · '), tag: 'event', ref: {location: ev.where, calendar: ev.cal}}); });
  SC.items.sort((a, b) => (cMin(a.start) ?? 9999) - (cMin(b.start) ?? 9999));
  if (open && open.title) { const ev = open; open = scFind(ev); if (open < 0) open = SC.items.findIndex(it => it.title === ev.title && it.start === ev.start); if (open < 0) open = null; }
  SC.day = d; SC.gyms = w.gyms || [];
  const n = isToday ? SC.todo.sessions.length + SC.todo.checks.length : 0, r = isToday && SC.rec;
  scShow(`<div class="sc-daynav"><button title="Left arrow key" onclick="scStep(-1)">Day before</button><button title="Right arrow key" onclick="scStep(1)">Day after</button>${isToday ? '' : scToToday}</div>
    <h1>${e(cFmt(date, {weekday: 'long', day: 'numeric', month: 'long'}))}</h1>
    ${isToday && rd.score != null ? `<p class="sc-ready"><b>Readiness ${rd.score}.</b> ${e(rd.advice || '')}</p>
      <details class="sc-parts"><summary>Readiness parts</summary>${(rd.parts || []).map(x => `<div class="sc-row"><span>${e(x.name)}</span><span><b class="${x.score < (rd.low_at || 45) ? 'warn' : ''}">${x.score}</b> ${e(x.detail)}</span></div>`).join('')}</details>` : ''}
    ${r ? `<button class="sc-btn" onclick="scOpenRecovery()">${r.kind === 'travel' ? 'Travelling' : 'Consider swapping'} ${e(r.when)}: ${e(r.planned || r.text || '')}</button>` : ''}
    ${n ? `<section class="sc-todo" aria-label="To log">${scTodoItems()[0]}${n > 1 ? `<button class="sc-link" onclick="scOpenTodo()">${n - 1} more to log</button>` : ''}</section>` : ''}
    <ol class="sc-list">${SC.items.map((it, i) => `<li class="t-${it.tag}${open === i ? ' open' : ''}" id="scIt${i}">
        <button class="sc-item" aria-expanded="${open === i}" onclick="scToggle(${i})"><span class="sc-at">${it.start || ''}</span>
          <span><b>${e(cClean(it.title))}</b>${it.sub ? `<small>${e(it.sub)}</small>` : ''}</span><span class="sc-tag">${e(scTag(it))}</span></button>
        <div class="sc-detail" id="scDet${i}"></div></li>`).join('') || `<li class="sc-sub">${date < SC.today ? 'Nothing recorded.' : 'Nothing planned.'}</li>`}</ol>
    ${date >= w.today && !d.plan_strength ? '<button class="sc-link" onclick="scStrengthOptions(this)">Add a strength session</button><div id="scStrOpts"></div>' : ''}
    ${isToday ? '<div id="scExtra"></div>' : ''}
    ${isToday ? `<p class="sc-foot">This week: ${SC.week.km} of ${p.planned_km || '—'} km, ${SC.week.runs_done} of ${SC.week.run_target} runs, ${SC.week.mt_count} class${SC.week.mt_count === 1 ? '' : 'es'}.</p>` : ''}
    ${isToday && p.event ? `<p class="sc-foot">${e(p.event)}: ${p.weeks_to_go} weeks. ${p.predicted_time ? `Predicted ${e(p.predicted_time.replace(/:\d\d$/, ''))}${p.goal_time ? `, goal ${e(p.goal_time.replace(/:\d\d$/, ''))}` : ''}. ` : ''}<button class="sc-link" onclick="scOpenRace()">Prediction details</button></p>` : ''}`);
  scToday();
  if (open != null) scDetail(open);
}
// Day before / after
function scStep(n) { SC.step = true; scOpenDay(cAdd(SC.date, n)); }
// Each day has its own address, so refresh, Back and bookmarks keep your place. Stepping day by day is one step Back.
const scUrlDay = () => /^#\d{4}-\d\d-\d\d$/.test(location.hash) && !isNaN(cDate(location.hash.slice(1))) ? location.hash.slice(1) : SC.today;
function scUrl(date) {
  const step = SC.step; SC.step = false;
  if (scUrlDay() === date) return;
  history[step && (history.state || {}).step ? 'replaceState' : 'pushState']({step}, '', date === SC.today ? location.pathname : '#' + date);
}
addEventListener('popstate', () => scOpenDay(scUrlDay()));

// ── The night ──
// The night you woke from that day, drawn left to right: heart rate on top, the four sleep stages under it, and its length measured along the
// bottom. A dot plays the night back; pointing at the drawing moves it there. A day that hasn't come yet shows last night.
const NT = {ms: 60000, trail: 170, top: 12, hr: 74, row: 19, left: 104};
const NT_STAGES = [['awake', 'Awake'], ['rem', 'REM'], ['light', 'Light'], ['deep', 'Deep']];
async function scNight(date) {
  const el = document.getElementById('scNight'), day = date > SC.today ? SC.today : date;
  const [nd, well, wk] = await Promise.all([cGet('/api/garmin/night?date=' + day), cGet('/api/garmin/wellness?days=120'), cWeek(day)]);
  if (SC.date !== date || !el.clientWidth) return;
  const rows = well.wellness || [], w = rows.find(r => r.date === day) || ((wk.days || []).find(x => x.date === day) || {}).wellness || {}, n = nd.night || {};
  const total = scSleepOf(w), hm = t => t ? t.slice(11, 16) : '', secs = k => w[k + '_sleep_sec'] || 0, all = NT_STAGES.reduce((t, [k]) => t + secs(k), 0);
  const week = rows.filter(r => r.date <= day && scSleepOf(r)).sort((a, b) => a.date < b.date ? 1 : -1).slice(0, 7).map(scSleepOf), short = week.reduce((t, v) => t + Math.max(0, 28800 - v), 0);
  const stats = [['HRV', w.hrv_last_night, ' ms'], ['Resting heart rate', w.resting_hr, ' bpm'], ['Breathing', w.avg_respiration, ' a minute'], ['Blood oxygen', w.avg_spo2, '%'],
    ['Stress asleep', w.avg_sleep_stress, ''], ['Restless moments', w.restless_moments, ''], ['Body battery', w.body_battery_high, '%']].filter(x => x[1] != null).map(([k, v, u]) => [k, Math.round(v) + u]);
  if (week.length === 7) stats.push(['7-night average', cHours(scMean(week))], ['Sleep debt', `${cHours(short)} over those 7`]);
  const open = (el.querySelector('details') || {}).open;
  const W = el.clientWidth, x0 = NT.left, y0 = NT.top + NT.hr + 10, H = y0 + 4 * NT.row, X = t => x0 + (t - n.start) / (n.end - n.start) * (W - x0), at = t => new Date(t).toISOString().slice(11, 16);
  const v = (n.hr || []).map((p, i) => scMean(n.hr.slice(Math.max(0, i - 2), i + 3).map(q => q[1]))), lo = Math.min(...v), hi = Math.max(...v);
  const pts = v.length > 5 ? n.hr.map((p, i) => [X(p[0]), NT.top + NT.hr * (hi - v[i]) / (hi - lo || 1), p[1]]) : null, line = pts && `<polyline class="n-hr" points="${pts.map(p => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ')}"/>`;
  const hours = []; if (n.start) for (let t = Math.ceil(n.start / 36e5) * 36e5; t < n.end; t += 36e5) hours.push(t);
  el.innerHTML = `<p>${day === SC.today ? 'Last night' : `Sleep, ${cFmt(day, {weekday: 'long', day: 'numeric', month: 'long'})}`}</p>
    <div class="nt-head"><strong class="${total && total < 21600 ? 'warn' : ''}">${total ? cHours(total).replace('h ', '<small>h</small> ') : '<small>No sleep recorded</small>'}</strong>${w.sleep_score ? `<span>Score ${w.sleep_score}</span>` : ''}<output id="scNightNow"></output>
      ${pts ? `<button class="sc-link" onclick="scStill(this)">${SC.still ? 'Play' : 'Pause'}</button>` : ''}</div>
    ${n.start ? `<div class="nt-draw" style="height:${H}px"><svg width="${W}" height="${H}" role="img" aria-label="Heart rate and sleep stages from ${at(n.start)} to ${at(n.end)}">
        ${hours.map(t => `<line class="nt-hour" x1="${X(t)}" x2="${X(t)}" y1="${NT.top}" y2="${H}"/>`).join('')}
        ${pts ? `<text x="0" y="${NT.top + 18}">Heart rate</text><text class="dim" x="0" y="${NT.top + 35}">${Math.round(lo)} to ${Math.round(hi)} bpm</text>${line}` : ''}
        ${NT_STAGES.map(([k, name], i) => `<g data-st="${k}"><rect class="nt-hit" x="0" y="${y0 + i * NT.row}" width="${W}" height="${NT.row}"/><text x="0" y="${y0 + i * NT.row + 14}">${name}</text><text class="dim" x="${x0 - 12}" y="${y0 + i * NT.row + 14}" text-anchor="end">${secs(k) ? cHours(secs(k)) : ''}</text>
          ${n.stages.filter(s => s[2] === k).map(([a, b]) => `<rect class="st-${k}" x="${X(a).toFixed(1)}" y="${y0 + i * NT.row + 4}" width="${Math.max(1.5, X(b) - X(a)).toFixed(1)}" height="${NT.row - 7}"/>`).join('')}</g>`).join('')}</svg>
        ${pts ? `<div class="n-lit"><svg width="${W}" height="${H}">${line}</svg></div><i class="n-hair"></i><i class="n-dot"><i></i></i>` : ''}</div>
      <div class="sc-dim" style="margin-left:${x0}px"><span>${at(n.start)}</span><b>${cHours((n.end - n.start) / 1000)}<span class="sc-wide">including time awake</span></b><span>${at(n.end)}</span></div>`
    : all ? `<ul class="nt-sum">${NT_STAGES.filter(([k]) => secs(k)).map(([k, name]) => `<li>${name} ${cHours(secs(k))}</li>`).join('')}</ul>` : ''}
    ${stats.length ? `<details class="sc-parts"${open ? ' open' : ''}><summary>More sleep data</summary><div class="nt-stats">${stats.map(([k, t]) => `<div class="sc-row"><span>${k}</span><span>${t}</span></div>`).join('')}</div></details>` : ''}`;
  SC.night = pts && {date: day, left: el.querySelector('.nt-draw').getBoundingClientRect().left, pts, n, at, at0: SC.night && SC.night.date === day ? SC.night.at0 : 0};
  const draw = el.querySelector('.nt-draw');
  if (draw && pts) {
    draw.onpointermove = ev => { SC.night.hold = Math.max(0, Math.min(1, (ev.clientX - draw.getBoundingClientRect().left - x0) / (W - x0))); if (SC.still) scNightAt(SC.night.hold, 0); };
    draw.onpointerdown = draw.onpointermove;
    draw.onpointerleave = () => { if (SC.night.hold != null) SC.night.at0 = SC.night.hold; SC.night.hold = null; if (SC.still) document.getElementById('scNightNow').textContent = ''; };
  }
  scReplay();
}
// Where the dot is, f of the way through the night. Moved with transforms only, so it costs next to nothing.
function scNightAt(f, dt) {
  const N = SC.night, el = document.getElementById('scNight'), dot = el.querySelector('.n-dot'), lit = el.querySelector('.n-lit'), P = N.pts, x = P[0][0] + f * (P[P.length - 1][0] - P[0][0]);
  if (!N.i || P[N.i][0] > x) N.i = 0;
  while (N.i < P.length - 2 && P[N.i + 1][0] <= x) N.i++;
  const a = P[N.i], b = P[N.i + 1], g = Math.max(0, Math.min(1, (x - a[0]) / (b[0] - a[0] || 1))), bpm = a[2] + (b[2] - a[2]) * g;
  N.beat = ((N.beat || 0) + dt / 60000 * bpm) % 1;
  const fade = N.hold != null ? 1 : Math.min(1, f * 30, (1 - f) * 30), ring = dot.firstChild;
  dot.style.transform = `translate(${x}px, ${a[1] + (b[1] - a[1]) * g}px) scale(${1 + .4 * Math.exp(-7 * N.beat)})`; dot.style.opacity = fade;
  ring.style.transform = `scale(${1 + 2.6 * N.beat})`; ring.style.opacity = .55 * (1 - N.beat) ** 2;
  // whole screen pixels: at 70 % zoom a 1px line between two of them isn't drawn at all in some frames (Firefox)
  const d = devicePixelRatio || 1;
  el.querySelector('.n-hair').style.cssText = `width:${Math.max(1, Math.round(d)) / d}px;transform:translateX(${Math.round((N.left + x) * d) / d - N.left}px);opacity:${fade * .5}`;
  lit.style.transform = `translateX(${x - NT.trail}px)`; lit.style.opacity = fade; lit.firstChild.style.transform = `translateX(${NT.trail - x}px)`;
  const ms = N.n.start + f * (N.n.end - N.n.start), st = N.n.stages.find(s => s[0] <= ms && ms < s[1]), says = `${N.at(ms)}, ${st ? {deep: 'deep sleep', light: 'light sleep', rem: 'REM', awake: 'awake'}[st[2]] + ', ' : ''}${Math.round(bpm)} bpm`;
  const out = document.getElementById('scNightNow'); if (N.says !== says && (N.hold != null || performance.now() - (N.said || 0) > 400)) { N.says = says; N.said = performance.now(); out.textContent = says; }
}
// Stops with Pause, when your computer asks for less motion, and in a hidden tab
SC.still = (localStorage.getItem('scStill') ?? String(+matchMedia('(prefers-reduced-motion: reduce)').matches)) === '1';
document.documentElement.classList.toggle('still', SC.still);
function scStill(btn) {
  SC.still = !SC.still; localStorage.setItem('scStill', +SC.still); document.documentElement.classList.toggle('still', SC.still); sqLights();
  btn.textContent = SC.still ? 'Play' : 'Pause'; scReplay();
}
function scReplay() {
  cancelAnimationFrame(SC.raf);
  const N = SC.night; let last = null;
  if (!N) return;
  if (SC.still) { scNightAt(N.hold ?? N.at0, 0); return; }
  const step = t => {
    SC.raf = requestAnimationFrame(step);
    const dt = last == null ? 0 : Math.min(t - last, 100); last = t;
    if (N.hold == null) N.at0 = (N.at0 + dt / NT.ms) % 1;
    scNightAt(N.hold ?? N.at0, dt);
  };
  SC.raf = requestAnimationFrame(step);
}
let scNightT; addEventListener('resize', () => { clearTimeout(scNightT); scNightT = setTimeout(() => SC.date && scNight(SC.date), 150); });
const scRate = (call, lit) => `<div class="sc-label">Effort, 1 (easy) to 10 (maximum)</div><div class="sc-rate">${Array.from({length: 10}, (_, k) => k + 1).map(n =>
  `<button class="${lit === n ? 'lit' : ''}" onclick="${call(n)}">${n}</button>`).join('')}</div>`;
const scTag = it => ({run: it.tag === 'junk' ? 'Junk' : it.tag === 'quality' ? 'Quality' : 'Done', plan: it.chosen ? 'Your pick' : 'Planned', class: {went: 'Went', missed: 'Missed', unlogged: 'Log it', planned: ''}[it.tag],
  gym: it.tag === 'went' ? 'Done' : 'Planned', calrun: 'Calendar', event: '', train: '', meal: '', uni: '', sport: 'Planned'})[it.kind] || '';

function scToggle(i) {
  const li = document.getElementById('scIt' + i);
  li.querySelector('.sc-item').setAttribute('aria-expanded', li.classList.toggle('open'));
  if (li.classList.contains('open')) scDetail(i);
}

async function scDetail(i) {
  const it = SC.items[i], box = document.getElementById('scDet' + i), r = it.ref || {}, date = it.date;
  const row = (k, v) => v ? `<div class="sc-row"><span>${k}</span><span>${v}</span></div>` : '';
  if (it.kind === 'run') {
    box.innerHTML = row('Distance', r.distance_km + ' km') + row('Time', grDuration(r.duration_sec)) + row('Pace', grPace(r.avg_pace_sec_km) + ' /km')
      + row('Heart rate', r.avg_hr ? r.avg_hr + ' bpm' : '') + row('Effort', r.load) + row('Kind', e(r.run_kind_why || r.run_kind || ''))
      + `<a class="sc-btn" href="/run/${r.id}">Open the run</a>`;
  } else if (it.kind === 'plan') {
    const parts = cStepParts(r.steps), tot = parts.reduce((t, p) => t + p.weight, 0) || 1, c = SC.day.plan_clothing, sh = SC.day.plan_shoe;
    box.innerHTML = `<div class="sc-steps">${parts.map(p => `<span class="st-${p.kind}" style="flex:${p.weight / tot}" title="${e(p.label + ' · ' + p.amount + ' · ' + (p.target || ''))}"></span>`).join('')}</div>
      ${(r.steps || []).map(s => row(e(s.label), e([s.reps > 1 ? s.reps + ' × ' + s.amount : s.amount, s.target].filter(Boolean).join(' · ')))).join('')}
      ${row('Heart rate', e(r.target_hr || ''))}${row('Why', e(r.why || ''))}
      ${c ? row('Wear', e(c.summary + (c.extras && c.extras.length ? ' + ' + c.extras.join(', ') : ''))) : ''}${sh ? row('Shoes', e(sh.nick || sh.name)) : ''}
      <div class="sc-label">Swap it for</div><div class="sc-opts" id="scOpts${i}">Loading…</div>`;
    const s = await cSuggest(date), opts = (s.suggestions || []).filter(o => o.type !== r.type).slice(0, 6);
    SC.opts[date] = opts;
    if (!box.isConnected) return;   // another day was opened meanwhile
    document.getElementById('scOpts' + i).innerHTML = opts.map((o, k) => `<button class="sc-chip" onclick="scSwap(this,'${date}',${k})">${e(o.type)} · ${o.distance_km} km</button>`).join('')
      + (r.chosen ? `<button class="sc-chip lit" onclick="scSwap(this,'${date}',null)">Back to the plan's run</button>` : '');
  } else if (it.kind === 'class') {
    const past = it.tag !== 'planned';
    box.innerHTML = row('Calendar', e(r.calendar_name || '')) + row('Length', r.duration_min ? r.duration_min + ' min' : '') + row('Recovery', e(r.recovery_label || ''))
      + (past ? `<div class="sc-opts"><button class="sc-chip${it.tag === 'went' ? ' lit' : ''}" onclick="scClass(this,${i},{attended:true})">Went</button>
          <button class="sc-chip${it.tag === 'missed' ? ' lit' : ''}" onclick="scClass(this,${i},{attended:false,rating:null})">Didn't go</button></div>
          ${scRate(n => `scClass(this,${i},{attended:true,rating:${n}})`, Math.round(r.rating))}` : '<p class="sc-sub">Log it once it has happened.</p>');
  } else if (it.kind === 'gym') {
    const gyms = SC.gyms;
    box.innerHTML = (r.done ? row('Workout', e((r.workout || {}).title || 'Done')) : '')
      + (!r.done && gyms.length > 1 ? row('Gym', `<select onchange="scGym(this,'${date}','${r.kind}',this.value)">${gyms.map(g => `<option${g === r.gym ? ' selected' : ''}>${e(g)}</option>`).join('')}</select>`) : row('Gym', e(r.gym || '')))
      + (r.gym_notes || []).map(n => `<p class="sc-sub">${e(n)}</p>`).join('')
      + (r.exercises || []).map(x => row(e(x.name), e([x.dose, x.target && x.target.text].filter(Boolean).join(' · ')))).join('')
      + (r.why ? row('Why', e(r.why)) : '')
      + (r.chosen ? `<button class="sc-chip" onclick="scStrength(this,'${date}',null)">Remove from this day</button>` : '')
      + `<a class="sc-btn" href="/strength">Targets and strength log</a>`;
  } else {
    box.innerHTML = row('When', e(it.start ? [it.start, it.dur ? cDur(it.dur) : ''].filter(Boolean).join(' · ') : 'All day')) + row('Where', e(r.location || r.calendar || r.calendar_name || ''))
      + row('Leave', e(r.leave || '')) + row('Clash', e(r.clash || ''));
  }
}

async function scStrengthOptions(btn) {
  const date = SC.date, r = await cGet('/api/strength/options?date=' + date);
  SC.strOpts[date] = r.options || [];
  if (!btn.isConnected) return;
  btn.remove();
  document.getElementById('scStrOpts').innerHTML = (r.notes || []).map(n => `<p class="sc-sub">${e(n)}</p>`).join('')
    + SC.strOpts[date].map((o, k) => `<button class="sc-option" onclick="scStrength(this,'${date}',${k})"><b>${e(o.type)}</b><small>~${o.duration_min} min · ${(o.exercises || []).length} exercises${o.gym ? ' · ' + e(o.gym) : ''}</small></button>`).join('');
}

// ── Actions (each re-reads everything it changed) ──
const scReload = () => Promise.all([scHero(), scScore(), scCalendar(), ...C_PARTS.map(f => f())]);
const scAfter = open => { const was = SC.date; return async () => { await scReload(); if (SC.view === 'day') await scOpenDay(SC.date, SC.date === was ? open : undefined); }; };
const scClassDone = (m, f) => `${m.title || 'Class'}: ${f.attended ? 'went' : "didn't go"}${f.rating ? `, ${f.rating} out of 10` : ''}.`;
const scClassUndo = (m, date) => () => cLogClass(m, date, {attended: m.attended ?? null, rating: m.rating ?? null});
const scClass = (b, i, f) => { const {ref: m, date} = SC.items[i]; return scAct(b, () => cLogClass(m, date, f), scAfter(i), scClassDone(m, f), scClassUndo(m, date)); };
const scSwap = (b, date, k) => { const was = SC.day.plan, type = k == null ? null : SC.opts[date][k].type;
  return scAct(b, () => cChooseRun(date, type), scAfter(), `${cFmt(date, {weekday: 'long'})}'s run is ${type ? 'now ' + type : "back to the plan's"}.`, () => cChooseRun(date, was && was.chosen ? was.type : null)); };
const scStrength = (b, date, k) => { const was = SC.day.plan_strength, o = k == null ? null : SC.strOpts[date][k];
  return scAct(b, () => o ? cChooseStrength(date, o.kind, o.light) : cChooseStrength(date, null), scAfter(), `${o ? o.type + ' added to' : 'Strength removed from'} ${cFmt(date, {weekday: 'long'})}.`,
    () => o ? cChooseStrength(date, null) : cChooseStrength(date, was.kind, was.light)); };
const scGym = (s, date, kind, gym) => { const was = SC.day.plan_strength.gym; return scAct(s, () => cSetGym(date, kind, gym), scAfter(), `Gym set to ${gym}.`, () => cSetGym(date, kind, was)); };

function scOpenRecovery() {
  const p = SC.rec; if (!p) return;
  scShow(`<div class="sc-daynav">${scBack}</div>
    <h1>${p.kind === 'travel' ? 'Travelling' : 'Consider swapping'} ${e(p.when)}: ${e(p.planned || p.text || '')}</h1><p class="sc-sub">${(p.reasons || []).map(e).join('; ')}</p>
    <div class="sc-opts col">${p.options.map(o => `<button class="sc-option" onclick="scRec(this,'${p.day}','${o.id}')"><b>${e(o.label)}</b><small>${e(o.detail)}</small></button>`).join('')}
    ${p.kind === 'travel' ? '' : `<button class="sc-chip" onclick="scRec(this,'${p.day}','dismiss')">Not ${e(p.when)}</button>`}</div>`, 'detail');
}
const scRec = (b, day, opt) => scAct(b, () => cRecovery(day, opt), async () => { await scReload(); await scOpenDay(SC.today); }, opt === 'dismiss' ? "OK, the plan stays as it is." : `Done: ${(SC.rec.options.find(o => o.id === opt) || {}).label || 'plan changed'}.`);

// Everything waiting for an answer, one block each; the first one sits on today itself
function scTodoItems() {
  const t = SC.todo, day = d => d === cAdd(SC.today, -1) ? 'yesterday' : d === SC.today ? 'today' : cFmt(d, {weekday: 'long', day: 'numeric', month: 'short'});
  return [...t.checks.map(x => `<div class="sc-ask"><h2>How's your ${e(x.label)}?</h2><p class="sc-sub">It was ${x.pain} out of 10 last time. 0 is no pain.</p>
      <div class="sc-rate">${Array.from({length: 11}, (_, k) => `<button onclick="scInj(this,${x.id},${k})">${k}</button>`).join('')}</div><button class="sc-chip" onclick="scHeal(this,${x.id})">Healed</button></div>`),
    ...t.sessions.map((m, i) => `<div class="sc-ask"><h2>Did you go to ${e(m.title)}?</h2><p class="sc-sub">${day(m.date)[0].toUpperCase() + day(m.date).slice(1)}${m.time ? ` at ${e(m.time)}` : ''}</p>
      <div class="sc-opts"><button class="sc-chip" onclick="scPend(this,${i},{attended:true})">Went</button><button class="sc-chip" onclick="scPend(this,${i},{attended:false,rating:null})">Didn't go</button></div>
      ${scRate(n => `scPend(this,${i},{attended:true,rating:${n}})`)}</div>`)];
}
function scOpenTodo() { scShow(`<div class="sc-daynav">${scBack}</div><h1>To log</h1><section class="sc-todo">${scTodoItems().join('')}</section>`, 'todo'); }
const scTodoAfter = async () => { await scReload(); if (SC.view === 'todo' && SC.todo.sessions.length + SC.todo.checks.length) scOpenTodo(); else if (SC.view !== 'detail') await scOpenDay(SC.date); };
const scPend = (b, i, f) => { const m = SC.todo.sessions[i]; return scAct(b, () => cLogClass(m, m.date, f), scTodoAfter, scClassDone(m, f), scClassUndo(m, m.date)); };
const scInj = (b, id, p) => scAct(b, () => cInjuryCheck(id, p), scTodoAfter, `Saved: ${p} out of 10 today.`);
// Can't be undone here, so it asks first
const scHeal = (b, id) => { if (b.dataset.sure) return scAct(b, () => cInjuryResolve(id), scTodoAfter, 'Marked as healed.'); b.dataset.sure = 1; b.textContent = "Yes, it's healed"; };

function scOpenRace() {
  const P = SC.data.pred || {}, w = SC.week.plan || {};
  scShow(`<div class="sc-daynav">${scBack}</div>
    <h1>${e((P.event || {}).name || 'Marathon')}</h1><p class="sc-ready">${P.now ? `Predicted ${grDuration(P.now.seconds)} now` : 'No prediction yet'}${(P.goal || {}).seconds ? `, goal ${grDuration(P.goal.seconds)}` : ''}${(P.event || {}).weeks_to_go != null ? `, ${P.event.weeks_to_go} weeks to go` : ''}.</p>
    ${(P.now && P.now.sources || []).map(s => `<div class="sc-row"><span>${e(s.label || s.name || s.key)}</span><span>${s.seconds ? grDuration(s.seconds) : ''}${s.weight != null ? ' · ' + Math.round(s.weight * 100) + ' %' : ''}</span></div>`).join('')}
    ${(P.notes || []).map(n => `<p class="sc-sub">${e(n)}</p>`).join('')}
    ${w.goal_pace ? `<div class="sc-row"><span>Goal pace</span><span>${e(w.goal_pace)}</span></div>` : ''}
    <a class="sc-btn" href="/runs#predictions">Pacing plan and every distance</a>`, 'detail');
}

// Weight: where you are, the target, and the fight-week plan when it's close
function scOpenWeight(id) {
  const W = SC.data.weight, f = W.fight, fw = f && f.fight_week, fights = SC.data.events.filter(x => x.event_type === 'fight' && x.event_date >= SC.today);
  const row = (k, v) => `<div class="sc-row"><span>${k}</span><span>${v}</span></div>`, ch = W.weekly_change;
  const sel = fights.find(x => x.id === (id || (f && f.id))) || fights[0];
  const list = a => `<ul class="sc-plan">${a.map(i => `<li>${e(i)}</li>`).join('')}</ul>`;
  scShow(`<div class="sc-daynav">${scBack}</div><h1>Weight</h1>
    ${W.has_data ? `<p class="sc-ready"><b>${W.current} kg</b>${W.current_basis === 'latest' ? ' at your last weigh-in' : ', averaged over 7 days'}${ch ? `. ${Math.abs(ch).toFixed(1)} kg ${ch < 0 ? 'down' : 'up'} on last week` : ''}.</p>
      <p class="sc-sub">Last weighed ${cFmt(W.latest.date, {weekday: 'long', day: 'numeric', month: 'long'})}, ${W.latest.weight_kg} kg.</p>` : '<p class="sc-ready">No weigh-ins yet. They come from your Garmin scale when you sync.</p>'}
    ${f ? `<div class="sc-extra"><h2>${e(f.name)}, ${cFmt(f.date, {day: 'numeric', month: 'long'})}</h2>
      <p class="${['behind', 'losing_fast', 'too_fast'].includes(f.status) ? 'warn' : ''}">${f.needs_weigh_in_info ? 'Is the weigh-in the day before or on the day? Choose below so the last cut is planned safely.' : e(f.message)}</p>
      ${row('Weigh in at', `${f.target} kg`)}${row('By fight week', `${f.walk_around} kg`)}${f.to_lose > 0 && f.status !== 'fight_week' ? row('To lose', `${f.to_lose} kg in ${f.weeks_left} weeks`) + row('Safe limit', `${f.safe_per_week} kg a week`) : ''}
      ${fw ? `<details${f.status === 'fight_week' || fw.exceeds_safe ? ' open' : ''}><summary>Fight-week plan, day by day</summary>${fw.warning ? `<p class="warn">${e(fw.warning)}</p>` : ''}
        ${fw.days.map(d => `<p class="sc-label"><b>${cFmt(d.date)}${d.date === SC.today ? ', today' : ''}</b> ${e(d.label)}</p>${list(d.items)}`).join('')}<p class="sc-label"><b>After the weigh-in</b></p>${list(fw.rehydrate)}<p class="sc-sub">${e(fw.safety)}</p></details>` : ''}</div>` : ''}
    ${sel ? `<form class="sc-form" onsubmit="scSaveWeight(event)"><h2>Set a target</h2>
      <label>Fight <select name="id" onchange="scOpenWeight(+this.value)">${fights.map(x => `<option value="${x.id}"${x.id === sel.id ? ' selected' : ''}>${e(x.name)}, ${cFmt(x.event_date, {day: 'numeric', month: 'short'})}</option>`).join('')}</select></label>
      <label>Weight, kg <input type="number" name="target_weight_kg" step="0.1" min="30" max="200" value="${sel.target_weight_kg || ''}" placeholder="None"></label>
      <label>Weigh-in <select name="weigh_in" required><option value="">Choose</option>${[['day_before', 'The day before'], ['day_of', 'On the day']].map(([v, t]) => `<option value="${v}"${sel.weigh_in === v ? ' selected' : ''}>${t}</option>`).join('')}</select></label>
      <label>Time <input type="time" name="weigh_in_time" value="${e(sel.weigh_in_time || '')}"></label>
      <button class="sc-btn">Save target</button></form>` : ''}`, 'detail');
}
function scSaveWeight(ev) {
  ev.preventDefault();
  const {id, ...f} = Object.fromEntries(new FormData(ev.target));
  scAct(ev.submitter, () => cSend(`/api/events/${id}/target-weight`, f), async () => { await scScore(); if (SC.view === 'detail') scOpenWeight(+id); }, 'Target saved.');
}

// ── Wiring ──
const scSvg = document.getElementById('scSvg');
scSvg.addEventListener('click', ev => { if (SC.geo) scPick(scDayAt(ev)); });
scSvg.addEventListener('mousemove', scHover);
scSvg.addEventListener('mouseleave', () => { scGlow(null); document.getElementById('scTip').hidden = true; document.getElementById('scHair').setAttribute('x1', -9); document.getElementById('scHair').setAttribute('x2', -9); });
const scCalEl = document.getElementById('scCal');
document.getElementById('rvPast').addEventListener('toggle', ev => { if (ev.target.open) scPast(); });
scCalEl.addEventListener('pointermove', scCalHover);
const scWkEl = document.getElementById('scWk'), scPartOf = ev => (ev.target.closest('[data-part]') || {dataset: {}}).dataset.part;
scWkEl.addEventListener('pointerover', ev => { if (ev.pointerType === 'mouse') scPart(scPartOf(ev)); });
scWkEl.addEventListener('pointerleave', () => scPart());
scWkEl.addEventListener('click', ev => { const p = scPartOf(ev); if (p) { SC.part = SC.part === p ? null : p; scPart(); } });
scCalEl.addEventListener('pointerleave', () => { SC.over = null; scTipOff(); scGlow(null); });
scCalEl.addEventListener('scroll', scTipOff, true);
scDayEl.addEventListener('pointermove', scDayHover);
scDayEl.addEventListener('pointerleave', () => { SC.overRow = null; scTipOff(); });
setInterval(() => { const m = document.querySelector('.cal-now'); if (m) m.style.top = (cNowMin() - CAL.h0 * 60) / 60 * CAL.px + 'px'; }, 30000);   // the line keeps up with the clock
document.addEventListener('keydown', ev => {
  if (ev.ctrlKey || ev.altKey || ev.metaKey || ev.shiftKey || ev.target.closest('input, select, textarea')) return;
  if (ev.key === 'Escape') scOpenDay(SC.view === 'day' ? SC.today : SC.date);
  else if (SC.view === 'day' && (ev.key === 'ArrowLeft' || ev.key === 'ArrowRight')) { ev.preventDefault(); scStep(ev.key === 'ArrowLeft' ? -1 : 1); }
});
function grRefresh() { cBust(); return scAfter()(); }
// A tab left open: a new day starts on the new today, and coming back after a while re-reads everything
setInterval(() => { if (cToday() !== SC.today && !SC.busy && SC.view !== 'detail') location.reload(); }, 30000);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) SC.left = Date.now();
  else if (Date.now() - SC.left > 15 * 60000 && !SC.busy && SC.view === 'day') grRefresh();
});

const scToWeight = location.hash === '#weight';   // the link on Health
SC.date = null; const scDay0 = scHero().then(() => scOpenDay(scUrlDay())); Promise.all([scScore(), scDay0]).then(() => { if (scToWeight && SC.data) scOpenWeight(); }); SC.calAt = scUrlDay(); scCalendar(scUrlDay());
