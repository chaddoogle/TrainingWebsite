// Score's shared data and actions.
// Reads the same /api/* as the old pages; every write goes through one of the c* actions below.

const C = {cache: {}};

function cGet(url) {
  if (!C.cache[url]) C.cache[url] = fetch(url).then(r => r.json()).catch(() => { delete C.cache[url]; return {}; });
  return C.cache[url];
}
function cBust() { C.cache = {}; }
async function cSend(url, body, method = 'POST') {
  const r = await (await fetch(url, {method, headers: {'Content-Type': 'application/json'},
    body: body ? JSON.stringify(body) : undefined})).json();
  if (!r.ok) throw new Error(r.error || 'That did not work');
  cBust();
  return r;
}

// ── Dates and times ──
const cIso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const cToday = () => cIso(new Date());
const cDate = iso => new Date(iso + 'T12:00:00');
const cAdd = (iso, n) => { const d = cDate(iso); d.setDate(d.getDate() + n); return cIso(d); };
const cMonday = iso => { const d = cDate(iso); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return cIso(d); };
const cDays = (a, b) => Math.round((cDate(b) - cDate(a)) / 864e5);
const cMin = t => { const m = /(\d{1,2}):(\d{2})/.exec(t || ''); return m ? +m[1] * 60 + +m[2] : null; };
const cHM = m => `${String(Math.floor(m / 60) % 24).padStart(2, '0')}:${String(Math.round(m % 60)).padStart(2, '0')}`;
const cNowMin = () => { const d = new Date(); return d.getHours() * 60 + d.getMinutes(); };
const cFmt = (iso, o) => cDate(iso).toLocaleDateString('en-GB', o || {weekday: 'short', day: 'numeric', month: 'short'});
const cDur = min => min >= 60 ? `${Math.floor(min / 60)} h${min % 60 ? ' ' + Math.round(min % 60) + ' min' : ''}` : `${Math.round(min)} min`;
const cHours = sec => sec ? `${Math.floor(sec / 3600)}h ${String(Math.round(sec % 3600 / 60)).padStart(2, '0')}` : '—';
const cClean = s => String(s || '').replace(/^[\p{Extended_Pictographic}\uFE0F\u200D\s]+/u, '');   // titles without a leading emoji

// ── Data ──
const cWeek = iso => cGet('/api/week?start=' + cMonday(iso || cToday()));
const cReadiness = () => cGet('/api/readiness');
const cSuggest = date => cGet('/api/suggestions' + (date && date !== cToday() ? '?date=' + date : ''));


// Everything on one day as items with a time, sorted. Briefing items (today only) add timed calendar events.
function cDayItems(d, today, brief) {
  const items = [], past = d.date < today;
  const add = it => items.push({date: d.date, ...it});
  (d.runs || []).forEach(r => add({kind: 'run', start: (r.start_time || '').slice(0, 5) || null, dur: (r.duration_sec || 0) / 60,
    title: r.name, sub: `${r.distance_km} km · ${grPace(r.avg_pace_sec_km)} /km${r.avg_hr ? ' · ' + r.avg_hr + ' bpm' : ''}`,
    tag: r.run_kind || 'easy', ref: r}));
  const p = d.plan;
  let calRun = null;
  if (p && !p.club && !p.rest && !(d.runs || []).length && !past) {
    calRun = (d.planned || []).find(x => !x.club) || null;
    add({kind: 'plan', start: (calRun && calRun.time) || (d.plan_clothing && d.plan_clothing.start) || p.start_time || null,
      dur: p.duration_min || 45, title: `${p.type} · ${p.distance_km} km`, sub: [p.target_pace, p.target_hr].filter(Boolean).join(' · '),
      tag: p.hard ? 'quality' : 'easy', ref: p, chosen: !!p.chosen});
  }
  if (!past) (d.planned || []).filter(x => x !== calRun).forEach(x => add({kind: 'calrun', start: x.time, dur: x.duration_min || 40,
    title: cClean(x.title), sub: x.club ? 'Club run' : 'Run in your calendar', tag: 'easy', ref: x}));
  (d.mt || []).forEach((m, i) => {
    const went = m.attended != null ? m.attended : m.assumed_attended;
    const ahead = d.date > today || (d.date === today && (cMin(m.time) ?? 0) + (m.duration_min || 60) > cNowMin());
    add({kind: 'class', start: m.time, dur: m.duration_min || 60, title: m.title || m.kind_label || 'Class',
      sub: [m.calendar_name, m.rating != null ? `rated ${m.rating}/10` : '', m.recovery_label].filter(Boolean).join(' · '),
      tag: went === 1 || went === true ? 'went' : went === 0 || went === false ? 'missed' : ahead ? 'planned' : 'unlogged', ref: m, idx: i});
  });
  const st = d.plan_strength;
  if (st && (st.done || !past)) {
    const wk = st.workout || {}, g = st.gym_time || {};
    add({kind: 'gym', start: st.done ? (wk.start || null) : (g.time || null), dur: st.duration_min || 45,
      title: cClean(st.type), sub: st.done ? (wk.title || 'Done') : `${(st.exercises || []).length} exercises${st.gym ? ' · ' + st.gym : ''}`,
      tag: st.done ? 'went' : 'planned', ref: st});
  }
  (d.plan_sport || []).forEach(t => add({kind: 'sport', start: t.time || null, dur: t.duration_min || 45,
    title: t.type || t.title || 'Session', sub: t.distance_km ? t.distance_km + ' km' : '', tag: 'planned', ref: t}));
  (d.uni || []).forEach(u => add({kind: 'uni', start: u.time || null, dur: 120, title: u.title,
    sub: u.kind === 'exam' ? 'Exam' : 'Deadline', tag: 'uni', ref: u}));
  if (brief && brief.items && d.date === brief.date) brief.items.forEach(b => {
    const s = cMin(b.start);
    const dup = items.some(it => cMin(it.start) === s && (b.kind === 'run' || b.kind === 'gym' || cClean(b.title) === cClean(it.title)));
    if (!dup) add({kind: b.kind === 'event' ? 'event' : b.kind, start: b.start, dur: Math.max(15, (cMin(b.end) || s + 30) - s),
      title: cClean(b.title), sub: [b.location, b.leave ? 'leave ' + b.leave : ''].filter(Boolean).join(' · '), tag: b.kind, ref: b});
  });
  return items.sort((a, b) => (cMin(a.start) ?? 9999) - (cMin(b.start) ?? 9999));
}

// Overlapping items side by side: each gets lane and lanes (for a time column)
function cLanes(items) {
  const timed = items.filter(i => cMin(i.start) != null);
  let group = [], end = -1;
  const flush = () => { const n = Math.max(...group.map(g => g.lane)) + 1; group.forEach(g => g.lanes = n); group = []; };
  timed.forEach(it => {
    const s = cMin(it.start), e = s + Math.max(it.dur || 30, 20);
    if (s >= end && group.length) flush();
    const used = group.filter(g => cMin(g.start) + Math.max(g.dur || 30, 20) > s).map(g => g.lane);
    it.lane = 0; while (used.includes(it.lane)) it.lane++;
    group.push(it); end = Math.max(end, e);
  });
  if (group.length) flush();
  return timed;
}

// ── Actions ──
const cSessionBody = (m, date, fields) => ({account_id: m.account_id, calendar_name: m.calendar_name, title: m.title,
  date, time: m.time, duration_min: m.duration_min, ...fields});
const cLogClass = (m, date, fields) => cSend(`/api/calendar/session/${encodeURIComponent(m.event_id)}`, cSessionBody(m, date || m.date, fields));
const cChooseRun = (date, type) => type ? cSend('/api/plan/choice', {date, type}) : cSend('/api/plan/choice?date=' + date, null, 'DELETE');
const cChooseStrength = (date, kind, light) => kind ? cSend('/api/strength/choice', {date, kind, light: !!light})
  : cSend('/api/strength/choice?date=' + date, null, 'DELETE');
const cSetGym = (date, kind, gym) => cSend('/api/strength/gym', {date, kind, gym});
const cRecovery = (day, option) => cSend('/api/recovery', {day, option});
const cInjuryCheck = (id, pain) => cSend(`/api/injuries/${id}/check`, {pain});
const cInjuryResolve = id => cSend(`/api/injuries/${id}/resolve`);

// Things waiting for you: classes to log and injury check-ins
async function cTodo() {
  const [p, inj] = await Promise.all([cGet('/api/sessions/pending'), cGet('/api/injuries')]);
  return {sessions: p.pending || [], checks: (inj.injuries || []).filter(x => x.needs_check)};
}

// Run steps as proportional parts (for bars): [{label, target, kind, weight}]
function cStepParts(steps) {
  const out = [];
  (steps || []).forEach(s => {
    const n = parseFloat(s.amount) || 1, unit = /km/.test(s.amount) ? 5.5 : /m\b/.test(s.amount) && !/min/.test(s.amount) ? 0.0055 : 1;
    const reps = s.reps || 1;
    for (let i = 0; i < reps; i++) {
      out.push({label: s.label, target: s.target, kind: s.kind, amount: s.amount, weight: n * unit});
      if (s.recovery && i < reps - 1) out.push({label: 'Recovery', target: s.recovery, kind: 'recovery', amount: s.recovery, weight: parseFloat(s.recovery) || 1});
    }
  });
  return out;
}

// The app's sentences use spaced em dashes ("Take it steadier today — HRV 74"); show them as a colon instead
const cText = s => s == null ? '' : String(s).replace(/\s+—\s+/g, ': ');

// ── The week calendar (Outlook's own events, laid out like Outlook) ──
// cCalendar(el, {start, onPick(date, event), onDraw(events)}): a Mon–Sun grid of hours with your Outlook events, done runs, classes
// (went / missed), gym, trains, meals and study blocks; ‹ Today › move a week; clicking anything calls onPick(date), with the event if it was one.
const CAL = {h0: 6, h1: 23, px: 44};
const cCalKind = (ev, kinds) => {
  const c = ev.categories || [], s = ev.subject || '';
  if (ev._activity || s.startsWith('✅')) return 'done';
  if (c.includes('George Runs Gym')) return 'gym';
  if (c.includes('George Runs Travel')) return 'travel';
  if (c.includes('George Runs Fuel')) return 'meal';
  if (c.includes('George Runs Study')) return 'study';
  if (c.includes('George Runs') || /\b(run|parkrun|jog)\b/i.test(s)) return 'plan';
  if (kinds[ev._calendar]) return kinds[ev._calendar] === 'kickboxing' ? 'kick' : 'class';
  if (/^[🏁🥊]/u.test(s)) return 'race';
  return 'other';
};
// The week's events as {date, start, end, dur, title, kind, where, cal, state}; all-day ones have allDay and no times
async function cWeekEvents(start) {
  const today = cToday();
  const data = await cGet('/api/calendar/week?start=' + start);
  const kinds = data.session_kinds || {}, sess = data.sessions || {}, linked = new Set((data.activities || []).map(a => a.outlook_event_id).filter(Boolean));
  const items = [];
  (data.events || []).forEach(ev => {
    const d = (ev.start.dateTime || ev.start.date || '').slice(0, 10), kind = cCalKind(ev, kinds);
    if (ev.isAllDay) { items.push({date: d, allDay: true, title: cText(cClean(ev.subject)), kind, where: cClean((ev.location || {}).displayName || ''), cal: ev._calendar}); return; }
    const done = linked.has(ev.id) || kind === 'done';
    if (d < today && kind === 'plan' && !done) return;   // a planned run that didn't happen just goes, as on the Calendar page
    const t = ev.start.dateTime.slice(11, 16), end = ev.end.dateTime.slice(11, 16), s = sess[ev.id] || {};
    const went = s.attended != null ? s.attended : s.assumed_attended;
    items.push({date: d, start: t, end, dur: Math.max(15, (cMin(end) - cMin(t) + 1440) % 1440 || 30), title: cText(cClean(ev.subject)),
      kind: done ? 'done' : kind, where: cClean((ev.location || {}).displayName || ''), cal: ev._calendar,
      state: (kind === 'class' || kind === 'kick') ? (went === 1 ? 'went' : went === 0 ? 'missed' : '') : ''});
  });
  (data.activities || []).forEach(a => { if (a.outlook_event_id && (data.events || []).some(ev => ev.id === a.outlook_event_id) || !a.start_time) return;
    items.push({date: a.date, start: a.start_time.slice(0, 5), dur: Math.round(a.duration_sec / 60), title: `${a.name} · ${a.distance_km} km`, kind: 'done', where: ''}); });
  return items.map((it, k) => ({...it, k}));
}
async function cCalendar(el, opts = {}) {
  const start = cMonday(opts.start || cToday()), today = cToday();
  el.calWeek = start;
  const items = await cWeekEvents(start);
  if (el.calWeek !== start) return;   // another week was asked for meanwhile
  const days = Array.from({length: 7}, (_, i) => cAdd(start, i)), H = (CAL.h1 - CAL.h0) * CAL.px;
  const y = t => (cMin(t) - CAL.h0 * 60) / 60 * CAL.px;
  const col = d => { const its = cLanes(items.filter(i => i.date === d && !i.allDay && cMin(i.start) >= CAL.h0 * 60 - 30));
    return `<div class="cal-col${d === today ? ' is-today' : ''}${d < today ? ' is-past' : ''}" data-date="${d}">
      ${its.map(i => `<button class="cal-ev k-${i.kind}${i.state ? ' s-' + i.state : ''}${i.dur / 60 * CAL.px < 36 ? ' is-short' : ''}" data-date="${d}" data-k="${i.k}" title="${grEsc(`${i.start}–${i.end || ''} ${i.title}${i.where ? ' · ' + i.where : ''}`)}"
        style="top:${Math.max(0, y(i.start))}px;height:${Math.max(18, i.dur / 60 * CAL.px - 2)}px;left:calc(${i.lane / i.lanes * 100}% + 2px);width:calc(${100 / i.lanes}% - 4px)">
        <b>${grEsc(i.title)}</b><span>${i.start}${i.where ? ' · ' + grEsc(i.where) : ''}${i.state === 'went' ? ' · went' : i.state === 'missed' ? " · didn't go" : ''}</span></button>`).join('')}
      ${d === today ? `<i class="cal-now" style="top:${y(cHM(cNowMin()))}px"></i>` : ''}</div>`; };
  el.innerHTML = `<div class="cal-bar"><button class="cal-nav" data-go="-7" aria-label="Previous week">‹</button><button class="cal-nav cal-today" data-go="0">Today</button>
      <button class="cal-nav" data-go="7" aria-label="Next week">›</button><b>${cFmt(start, {day: 'numeric', month: 'long'})} – ${cFmt(cAdd(start, 6), {day: 'numeric', month: 'long', year: 'numeric'})}</b></div>
    <div class="cal-grid"><div class="cal-head"><span></span>${days.map(d => `<button class="cal-day${d === today ? ' is-today' : ''}" data-date="${d}"><small>${cFmt(d, {weekday: 'short'})}</small>${cDate(d).getDate()}</button>`).join('')}</div>
      <div class="cal-allday"><span>all day</span>${days.map(d => `<div>${items.filter(i => i.allDay && i.date === d).map(a => `<button class="cal-ev k-${a.kind}" data-date="${d}" data-k="${a.k}"><b>${grEsc(a.title)}</b></button>`).join('')}</div>`).join('')}</div>
      <div class="cal-scroll"><div class="cal-body" style="height:${H}px"><div class="cal-hours">${Array.from({length: CAL.h1 - CAL.h0}, (_, k) => `<span style="top:${k * CAL.px}px">${String(CAL.h0 + k).padStart(2, '0')}:00</span>`).join('')}</div>
        ${days.map(col).join('')}</div></div></div>`;
  el.querySelectorAll('[data-go]').forEach(b => b.onclick = () => cCalendar(el, {...opts, start: +b.dataset.go ? cAdd(start, +b.dataset.go) : cToday()}));
  el.querySelectorAll('[data-date]').forEach(b => b.addEventListener('click', ev => { ev.stopPropagation(); if (opts.onPick) opts.onPick(b.dataset.date, items[b.dataset.k]); }));
  const sc = el.querySelector('.cal-scroll'); sc.scrollTop = Math.max(0, y('06:40'));
  if (opts.onDraw) opts.onDraw(items);
}

// What a page loads: [id of the part it fills, loader]. Scripts are shared between pages, so a part that isn't on this page is skipped.
const C_PARTS = [];
function cPage(...parts) {
  const here = parts.filter(([id]) => document.getElementById(id)).map(p => p[1]);
  C_PARTS.push(...here);
  here.forEach(f => f());
}
// A link to a section: keep it in place while the parts above it load and grow, until you scroll yourself
addEventListener('DOMContentLoaded', () => {
  const to = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
  if (!to) return;
  const keep = new ResizeObserver(() => to.scrollIntoView()), stop = () => keep.disconnect();
  keep.observe(document.body); setTimeout(stop, 10000);
  ['wheel', 'touchmove', 'keydown', 'pointerdown'].forEach(k => addEventListener(k, stop, {once: true, passive: true}));
});
function grRefresh() { cBust(); C_PARTS.forEach(f => f()); }
