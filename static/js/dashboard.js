// Extracted from templates/dashboard.html — page script for /dashboard.
// ── Readiness / today / week ──────────────────────────────────────────────────
let rdBands = {ready: 65, low: 45};   // replaced by the thresholds for your training style
function rdColor(score) {
  const css = getComputedStyle(document.documentElement);
  if (score >= rdBands.ready) return css.getPropertyValue('--success').trim();
  if (score >= rdBands.low) return css.getPropertyValue('--warning').trim();
  return css.getPropertyValue('--danger').trim();
}

// What to wear for a run (weather.py): conditions line, kit, extras
function wearBlock(c, compact) {
  if (!c) return '';
  const wx = `${Math.round(c.feels)}°C feels-like${c.rain_chance >= 30 ? ` · ${c.rain_chance}% rain` : ''}${c.wind >= 20 ? ` · ${c.wind} km/h wind` : ''}${c.dark ? ' · dark' : ''}`;
  return `<div class="wear${compact ? ' wear-compact' : ''}">
    <div class="wear-head"><span class="eyebrow">What to wear</span><span class="muted">${grEsc(wx)} · ${grEsc(c.start)}</span></div>
    <div class="wear-kit"><strong>${grEsc(c.top)}</strong> · ${grEsc(c.bottoms)}</div>
    ${c.extras && c.extras.length ? `<ul class="wear-extras">${c.extras.map(x => `<li>${grEsc(x)}</li>`).join('')}</ul>` : ''}
    ${c.gaps && c.gaps.length && !compact ? `<div class="wear-gaps">Worth getting: ${grEsc(c.gaps.join(', '))}</div>` : ''}
  </div>`;
}

// Which shoes to wear (shoes.suggest_for)
function shoeLine(s) {
  if (!s) return '';
  return `<div class="shoe-line">👟 <span class="eyebrow">Shoes</span> <strong>${grEsc(s.nick || s.name)}</strong>`
    + `${s.model ? ` <span class="muted">${grEsc(s.model)}</span>` : ''}<div class="muted shoe-line-why">${grEsc(s.why)}</div></div>`;
}

function gymTimeLine(g) {
  if (!g) return '';
  if (!g.time) return `<p class="why-line" style="margin:0.3rem 0;">🕒 ${grEsc(g.why)}</p>`;
  return `<div class="gym-time">🕒 ${g.in_calendar ? '📅 In Outlook' : 'Go'} at <strong>${grEsc(g.time)}</strong>–${grEsc(g.end)}`
    + (g.alternatives && g.alternatives.length ? ` <span class="muted">or ${g.alternatives.map(grEsc).join(' / ')}</span>` : '')
    + `<div class="muted" style="font-size:0.78rem;">${grEsc(g.why)}</div></div>`;
}
// A run as blocks: warm-up, reps with recoveries, cool-down (workout_steps.py)
function stepsBlock(steps) {
  if (!steps || !steps.length) return '';
  return `<ol class="run-steps">${steps.map(st => `<li class="step step-${grEsc(st.kind)}">
      <span class="step-amt">${st.reps ? `${grEsc(String(st.reps))} × ` : ''}${grEsc(st.amount)}</span>
      <span class="step-lbl">${grEsc(st.label)}</span>
      ${st.target ? `<span class="step-tgt">${grEsc(st.target)}</span>` : ''}
      ${st.recovery ? `<span class="step-rec">↺ ${grEsc(st.recovery)}</span>` : ''}</li>`).join('')}</ol>`;
}
// The main efforts in a few words, e.g. "6–8 × 30 s hill efforts · 6 × 20 s strides"
function stepsShort(steps) {
  const key = (steps || []).filter(x => x.reps || x.kind === 'work' || x.kind === 'steady');
  return key.map(x => `${x.reps ? x.reps + ' × ' : ''}${x.amount} ${x.label.toLowerCase()}`).join(' · ');
}

function whyLine(text) {
  return text ? `<p class="why-line"><strong>Why:</strong> ${grEsc(text)}</p>` : '';
}

async function loadReadiness() {
  const r = await (await fetch('/api/readiness')).json();
  const ring = document.getElementById('rdRing');
  if (r.score == null) {
    document.getElementById('rdAdvice').textContent = r.advice;
    document.getElementById('rdLabel').textContent = 'No data';
    return;
  }
  if (r.ready_at != null) rdBands = {ready: r.ready_at, low: r.low_at};
  const C = 2 * Math.PI * 52, col = rdColor(r.score);
  ring.setAttribute('stroke-dasharray', `${C * r.score / 100} ${C}`);
  ring.style.stroke = col;
  document.getElementById('rdScore').textContent = r.score;
  document.getElementById('rdScore').style.color = col;
  document.getElementById('rdLabel').textContent = r.label;
  document.getElementById('rdAdvice').textContent = r.advice;
  document.getElementById('rdWhy').innerHTML = r.why ? `<strong>Why:</strong> ${grEsc(r.why)}` : '';
  const flags = [];
  (r.injuries || []).forEach(t => flags.push(t));
  (r.hard_yesterday || []).forEach(k => flags.push(`${k === 'Gym' ? '🏋️ Heavy gym' : '🥊 Hard ' + k} yesterday`));
  (r.hard_today || []).forEach(k => flags.push(`${k === 'Gym' ? '🏋️ Heavy gym' : '🥊 Hard ' + k} today`));
  document.getElementById('rdFlags').innerHTML = flags.map(f => `<span class="chip">${f}</span>`).join('');
  document.getElementById('rdParts').innerHTML = r.parts.map(p => `
    <div class="rd-part">
      <div class="rd-part-top"><span>${grEsc(p.name)}</span><strong style="color:${rdColor(p.score)}">${p.score}</strong></div>
      <div class="rd-bar"><div style="width:${p.score}%;background:${rdColor(p.score)}"></div></div>
      <div class="rd-detail">${grEsc(p.detail)}</div>
    </div>`).join('');
}

// This week's data, shared by the Today list and the week strip (one request)
let _curWeek = null;
function currentWeek() {
  if (!_curWeek || Date.now() - _curWeek.at > 5000)
    _curWeek = {at: Date.now(), p: fetch(`/api/week?start=${isoLocal(new Date())}`).then(r => r.json())};
  return _curWeek.p;
}

function todayRow(icon, title, sub, time, cls) {
  return `<button class="today-row${cls ? ' ' + cls : ''}" onclick="openTodayDetail()">
    <span class="today-ico">${icon}</span>
    <span class="today-main"><span class="today-title">${title}</span>${sub ? `<span class="today-sub">${sub}</span>` : ''}</span>
    <span class="today-time">${time ? grEsc(time) : ''}</span></button>`;
}

function openTodayDetail() {
  const today = weekData && weekData.today;
  if (!today) return;
  if (weekOffset !== 0) { weekOffset = 0; selectedDay = today; loadWeek(); }
  else if (selectedDay !== today) selectDay(today);
  setTimeout(() => document.getElementById('dayDetail').scrollIntoView({behavior: 'smooth', block: 'start'}), 150);
}

// Every session today as a short row; the full details are on the day card below
async function loadTodayPlan() {
  const [data, w] = await Promise.all([fetch('/api/suggestions').then(r => r.json()), currentWeek()]);
  const el = document.getElementById('todayPlan');
  const d = (w.days || []).find(x => x.date === w.today) || {runs: [], planned: [], mt: [], plan_sport: [], uni: []};
  const rows = [];   // [sort time, html]
  let calRun = null; // your calendar's event for the planned run (shown as one row with it)
  const done = data.done_today || [];
  if (done.length) {
    const km = Math.round(done.reduce((t, r) => t + r.distance_km, 0) * 100) / 100;
    rows.push([done[0].start_time || '00:00', todayRow('✅', `Run done · ${km} km`,
      grEsc(done.map(r => `${r.name} · ${grDuration(r.duration_sec)}${r.avg_pace_sec_km ? ' · ' + grPace(r.avg_pace_sec_km) + ' /km' : ''}`).join(' + ')),
      (done[0].start_time || '').slice(0, 5), 'is-done')]);
  } else {
    const s = (data.suggestions || [])[0];
    if (s) {
      const c = data.clothing, sh = data.shoe;
      const sub = [stepsShort(s.steps) || s.target_pace, s.target_hr ? '♥ ' + s.target_hr : '', c ? '🧥 ' + c.top + (c.bottoms !== 'Shorts' ? ' + ' + c.bottoms : '') : '',
                   sh ? '👟 ' + (sh.nick || sh.name) : ''].filter(Boolean).map(grEsc).join(' · ');
      calRun = s.from_plan ? (d.planned || []).find(p => !p.club) : null;
      const t = (calRun && calRun.time) || (c && c.start);
      rows.push([t || '99', todayRow(s.icon || '🏃', `${grEsc(s.type)} · <strong>${s.distance_km} km</strong>`,
        sub + (calRun ? ' · 📅 in your calendar' : ''), t)]);
    }
  }
  (d.planned || []).filter(p => p !== calRun).forEach(p => rows.push([p.time || '99', todayRow('📅', grEsc(p.title),
    `${p.duration_min || '?'} min · ${grEsc(p.calendar || '')}${p.club ? ' · club run' : ''}`, p.time)]));
  const st = d.plan_strength;
  if (st && st.done) {
    const wk = st.workout || {};
    rows.push([wk.start || '00:00', todayRow('✅', grEsc(st.type), grEsc(wk.title || 'Lifting') + (wk.end ? ` · until ${grEsc(wk.end)}` : ''), wk.start, 'is-done')]);
  } else if (st) {
    const g = st.gym_time || {};
    rows.push([g.time || '98', todayRow('🏋️', grEsc(st.type),
      `${st.exercises.length} exercises · ~${st.duration_min} min${st.gym ? ' · ' + grEsc(st.gym) : ''}`, g.time)]);
  }
  (d.mt || []).forEach(m => {
    const att = m.attended != null ? m.attended : m.assumed_attended;
    const state = att === 1 || att === true ? ' · ✓ went' : att === 0 || att === false ? ' · didn’t go' : '';
    rows.push([m.time || '99', todayRow(m.icon || '🥊', grEsc(m.title || 'Session'),
      `${m.duration_min ? m.duration_min + ' min · ' : ''}${grEsc(m.calendar_name || '')}${state}`, m.time, att === 0 || att === false ? 'is-missed' : '')]);
  });
  (d.plan_sport || []).forEach(t => rows.push([t.time || '97', todayRow(t.icon || '•', grEsc(t.type || t.title || 'Session'),
    t.distance_km ? `${t.distance_km} km` : t.duration_min ? `${t.duration_min} min` : '', t.time)]));
  (d.uni || []).forEach(u => rows.push([u.time || '00:00', todayRow(u.kind === 'exam' ? '📚' : '📝', grEsc(u.title),
    u.kind === 'exam' ? 'Exam' : 'Deadline', u.time)]));
  rows.sort((x, y) => x[0].localeCompare(y[0]));
  el.innerHTML = `<div class="eyebrow">Today</div>
    ${rows.length ? `<div class="today-list">${rows.map(r => r[1]).join('')}</div>` : '<p class="muted" style="margin:0.4rem 0;">Rest day — nothing planned.</p>'}
    <div class="today-actions"><button class="btn btn-ghost btn-sm" onclick="openTodayDetail()">Details ↓</button>
      <a href="/calendar" class="btn btn-ghost btn-sm">Calendar →</a></div>`;
}

// ── Week strip + day detail ─────────────────────────────────────────────────
let weekData = null, weekOffset = 0, selectedDay = null;

function isoLocal(d) { return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; }

function shiftDashWeek(delta) {
  weekOffset = delta === 0 ? 0 : weekOffset + delta;
  selectedDay = null;
  loadWeek();
}

// Is this class from a 2nd calendar of its kind (e.g. LFF beside EUMT)? It gets its own colour.
function extraCal(m) {
  const kind = m.kind || 'muaythai', all = (weekData && weekData.class_calendars) || {};
  const first = Object.keys(all).filter(c => all[c] === kind).sort()[0];
  if (!first) return false;
  return (m.calendar_name || '') !== first;
}

function mtStatus(m) {
  const att = m.attended != null ? m.attended : m.assumed_attended;
  if (!m.past) return {cls: 'pill-planned', icon: m.icon || '🥊', txt: m.time || 'MT'};
  if (att === 0 || att === false) return {cls: 'pill-missed', icon: '✗', txt: m.time || 'MT'};
  const r = m.rating != null ? m.rating : m.assumed_rating;
  const q = m.attended == null ? '?' : '';
  return {cls: '', icon: m.icon || '🥊', txt: `${m.time || 'MT'}${att ? ' ✓' + q : ' ?'}${r != null && att ? ' ' + Math.round(r) : ''}`};
}

async function loadWeek() {
  const anchor = new Date(); anchor.setDate(anchor.getDate() + weekOffset * 7);
  const w = weekOffset === 0 ? await currentWeek() : await (await fetch(`/api/week?start=${isoLocal(anchor)}`)).json();
  weekData = w;
  const startLbl = grDate(w.start, {day: 'numeric', month: 'short'});
  document.getElementById('weekTitle').textContent =
    w.is_current ? 'This week' : weekOffset === -1 ? 'Last week' : weekOffset === 1 ? 'Next week' : `Week of ${startLbl}`;
  document.getElementById('weekTodayBtn').style.display = w.is_current ? 'none' : '';
  document.getElementById('weekHeadline').innerHTML =
    `<strong>${w.runs_done}</strong> / ${w.run_target} runs · <strong>${w.km}</strong> km`
    + Object.entries(w.session_counts || {}).filter(([k, n]) => n || k === 'muaythai')
        .map(([k, n]) => ` · <strong>${n}</strong> ${w.kinds[k].label}`).join('')
    + (w.totals ? `<div class="week-totals muted">Relative effort <strong>${w.totals.load.total}</strong>`
        + ` (runs ${w.totals.load.running} · ${grEsc(w.totals.load_label || 'classes & gym')} ${w.totals.load.martial_arts_and_gym})`
        + ` · <strong>${grHours(w.totals.time.total_min)}</strong> exercising</div>` : '');
  const wk = document.getElementById('weekKm');   // subtle "this week" km under the page title
  if (wk && w.is_current) wk.textContent = `${wk.parentNode.firstChild.nodeType === 3 ? ' · ' : ''}${w.km}${w.plan ? ` / ${w.plan.planned_km}` : ''} km this week`;
  document.getElementById('weekProgress').style.width = Math.min(100, w.runs_done / w.run_target * 100) + '%';
  const pb = document.getElementById('planBar');
  if (w.plan) {
    const pl = w.plan;
    pb.style.display = '';
    pb.innerHTML = `<div class="plan-bar-main">
        ${pl.event ? `<span class="plan-event">🏁 ${grEsc(pl.event)}</span>
          <span class="chip">Week ${pl.week_number} of ${pl.total_weeks}</span>
          <span class="chip phase-${pl.phase}">${grEsc(pl.phase_label)}</span>
          <span class="muted">${pl.weeks_to_go} week${pl.weeks_to_go === 1 ? '' : 's'} to go</span>`
        : `<span class="plan-event">🥊 ${grEsc(pl.phase_label)}</span>`}
        <span class="muted">· ${pl.planned_km} km planned${pl.long_km ? ` · long run ${pl.long_km} km` : ''}</span>
        ${pl.event ? `<span class="chip goal-chip" onclick="editGoal(${pl.event_id}, '${pl.goal_time || ''}')" title="Click to change">🎯 ${pl.goal_time
            ? `Goal ${pl.goal_time.replace(/:00$/, '')} (${grEsc(pl.goal_pace)}) · predicted ${pl.predicted_time} ${pl.goal_gap_min > 0 ? `<span style="color:var(--warning)">+${pl.goal_gap_min} min</span>` : '<span style="color:var(--success)">on track</span>'}`
            : `Set a goal time · predicted ${pl.predicted_time}`}</span>` : ''}</div>
      ${(pl.notes || []).map(n => `<span class="chip">${grEsc(n)}</span>`).join('')}
      ${(pl.why || []).length ? `<p class="why-line"><strong>Why:</strong> ${pl.why.map(grEsc).join(' · ')}</p>` : ''}`;
  } else pb.style.display = 'none';

  document.getElementById('weekStrip').innerHTML = w.days.map(d => {
    const isToday = d.date === w.today, past = d.date < w.today;
    // The plan's run and your calendar's run event for it are one run: one pill, at the calendar's time
    const showPlan = !past && d.plan && !d.plan.club && !d.runs.length;
    const calRun = showPlan ? d.planned.find(p => !p.club) : null;
    const pills = d.runs.map(r => `<span class="pill pill-run${r.run_kind === 'junk' ? ' pill-junk' : ''}" title="${grEsc(r.run_kind_why || '')}">${r.run_kind === 'junk' ? '⚠' : '🏃'} ${r.distance_km} km</span>`).join('')
      + d.mt.map(m => { const st = mtStatus(m); return `<span class="pill pill-${m.kind || 'muaythai'}${extraCal(m) ? ' pill-extra' : ''} ${st.cls}" title="${grEsc(m.calendar_name || '')}">${st.icon} ${st.txt}</span>`; }).join('')
      + (past ? [] : d.planned.filter(p => p !== calRun)).map(p => `<span class="pill pill-plan">○ ${grEsc(p.time)} run</span>`).join('')   // a planned run you didn't do just goes
      + (d.uni || []).map(u => `<span class="pill pill-uni">${u.kind === 'exam' ? '📚' : '📝'} ${grEsc(u.kind === 'exam' ? 'Exam' : 'Due')}</span>`).join('')
      + (showPlan ? `<span class="pill pill-program"${d.plan_clothing ? ` title="${grEsc('Wear: ' + d.plan_clothing.summary)}"` : ''}>◇ ${calRun ? grEsc(calRun.time) + ' ' : ''}${grEsc(shortType(d.plan.type))} ${d.plan.distance_km} km${d.plan_clothing ? ` · ${Math.round(d.plan_clothing.feels)}°` : ''}</span>` : '')
      + (d.plan_strength && d.plan_strength.done ? `<span class="pill pill-strength">🏋️ Gym ${grEsc(d.plan_strength.kind === '+' ? '' : d.plan_strength.kind)} ✓</span>`
         : !past && d.plan_strength ? `<span class="pill pill-program pill-strength">🏋️ Gym ${d.plan_strength.kind}${d.plan_strength.gym_time && d.plan_strength.gym_time.time ? ' ' + grEsc(d.plan_strength.gym_time.time) : ''}</span>` : '')
      + (typeof grSportPills === 'function' ? grSportPills(d, past) : '');   // sport plugin (e.g. sports/triathlon/static/tri.js)
    const empty = !pills ? `<span class="day-empty">${past ? 'Rest' : ''}</span>` : '';
    return `<button class="day-cell${isToday ? ' is-today' : ''}${d.date === selectedDay ? ' is-selected' : ''}" onclick="selectDay('${d.date}')">
      <div class="day-name">${grDate(d.date, {weekday: 'short'})}<span>${Number(d.date.slice(8))}</span></div>
      ${pills}${empty}</button>`;
  }).join('');
  if (!selectedDay && w.is_current) selectedDay = w.today;
  if (selectedDay) renderDayDetail(selectedDay); else document.getElementById('dayDetail').style.display = 'none';
}

async function editGoal(eventId, current) {
  const v = prompt('Goal finish time (h:mm, e.g. 3:36). Leave empty to remove.', current ? current.replace(/:00$/, '') : '');
  if (v === null) return;
  const r = await (await fetch(`/api/events/${eventId}/goal`, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({goal_time: v})})).json();
  if (!r.ok) { alert(r.error); return; }
  loadWeek(); loadTodayPlan();
}

function shortType(t) {
  return ({'Long Run': 'Long', 'Easy Run': 'Easy', 'Tempo Run': 'Tempo', 'Marathon-pace Run': 'MP',
           'Hills & Strides': 'Hills', 'Fight Conditioning': 'Rounds', 'Shakeout': 'Shakeout',
           'Marathon-pace Long Run': 'Long + MP', 'Threshold Intervals': 'Threshold'})[t] || t;
}

function openDayFromRun(dateStr) {
  const mon = d => { const x = new Date(d + 'T12:00:00'); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
  weekOffset = Math.round((mon(dateStr) - mon(isoLocal(new Date()))) / (7 * 864e5));
  selectedDay = dateStr;
  loadWeek().then(() => document.querySelector('.week-card').scrollIntoView({behavior: 'smooth', block: 'start'}));
}

function selectDay(dateStr) {
  selectedDay = selectedDay === dateStr ? null : dateStr;
  document.querySelectorAll('.day-cell').forEach(c => c.classList.toggle('is-selected', c.getAttribute('onclick').includes(`'${selectedDay}'`)));
  if (selectedDay) renderDayDetail(selectedDay); else document.getElementById('dayDetail').style.display = 'none';
}

function fmtSleep(sec) { if (!sec) return null; const h = Math.floor(sec/3600), m = Math.round((sec%3600)/60); return `${h}h ${String(m).padStart(2,'0')}m`; }

function gymPicker(st, dateStr) {
  const names = (weekData && weekData.gyms) || [];
  const notes = (st.gym_notes || []).map(n => `<div class="plan-line muted" style="font-size:0.8rem;">↺ ${grEsc(n)}</div>`).join('');
  if (names.length < 2) return st.gym ? `<div class="plan-line muted" style="font-size:0.82rem;">At ${grEsc(st.gym)}</div>${notes}` : notes;
  return `<div class="plan-line" style="font-size:0.85rem;">At <select onchange="setSessionGym('${dateStr}', '${st.kind}', this.value)">
    ${names.map(n => `<option value="${grEsc(n)}"${n === st.gym ? ' selected' : ''}>${grEsc(n)}</option>`).join('')}</select></div>${notes}`;
}

async function setSessionGym(dateStr, kind, gym) {
  await fetch('/api/strength/gym', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({date: dateStr, kind, gym})});
  loadWeek();
}

// ── Done run on the day card: title, key numbers and the run's shape (auto splits) ──
function runShape(segs) {
  if (!segs || segs.length < 2) return '';
  const total = segs.reduce((t, s) => t + s.sec, 0) || 1;
  const reps = segs.filter(s => s.kind === 'rep');
  const mmss = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  const recs = segs.filter(s => s.kind === 'recovery');
  const repSec = reps.length ? reps[Math.floor(reps.length / 2)].sec : 0;
  const repPace = reps.length ? Math.round(reps.reduce((t, s) => t + s.sec, 0) / (reps.reduce((t, s) => t + s.distance, 0) / 1000)) : null;
  const summary = reps.length ? [
      segs[0].kind === 'easy' ? `${mmss(segs[0].sec)} easy` : '',
      `${reps.length > 1 ? reps.length + ' × ' : ''}${mmss(repSec)} ${grEsc(reps[0].label.replace(/ \d+\/\d+$/, '').toLowerCase())} at ${grPace(repPace)}/km`
        + (recs.length ? ` (${mmss(recs[Math.floor(recs.length / 2)].sec)} recovery)` : ''),
      segs[segs.length - 1].kind === 'easy' && segs.length > 1 ? `${mmss(segs[segs.length - 1].sec)} cool-down` : '',
    ].filter(Boolean).join(' · ') : '';
  return `<div class="run-shape" title="Where your pace changed">${segs.map(s => `<span class="shape-seg shape-${s.kind}" style="flex:${s.sec / total}"
      title="${grEsc(s.label)} · ${mmss(s.sec)} · ${grPace(s.pace)}/km${s.hr ? ' · ' + s.hr + ' bpm' : ''}"></span>`).join('')}</div>
    ${summary ? `<div class="run-shape-text">${summary}</div>` : ''}`;
}

function dayRunBlock(a) {
  const m = [[`${a.distance_km}`, 'km'], [grPace(a.avg_pace_sec_km), '/km'], [grDuration(a.duration_sec), ''],
             a.avg_hr ? [`${a.avg_hr}`, 'bpm'] : null, a.load != null ? [`${a.load}`, 'effort'] : null].filter(Boolean);
  return `<a class="day-run" href="/run/${a.id}" title="Splits, map and charts">
    <div class="day-run-head"><span class="day-run-name">${grEsc(a.name)}</span>${grKindBadge(a)}</div>
    <div class="day-run-sub">${a.start_time ? grEsc(a.start_time) : ''}${a.elevation_m ? ` · ${Math.round(a.elevation_m)} m climb` : ''}</div>
    <div class="day-run-stats">${m.map(([v, u]) => `<span><strong>${v}</strong>${u ? ` <small>${u}</small>` : ''}</span>`).join('')}</div>
    ${runShape(a.segments)}</a>`;
}

// ── Done lifting session: exercises with their sets as chips ──
function dayLiftBlock(st, w) {
  const mins = (() => { if (!w.start || !w.end) return null; const [a, b] = [w.start, w.end].map(t => +t.slice(0, 2) * 60 + +t.slice(3, 5)); return b > a ? b - a : null; })();
  const rows = (w.lines || []).map(l => {
    const i = l.indexOf(': ');
    const name = i > 0 ? l.slice(0, i) : l, sets = i > 0 ? l.slice(i + 2).split(', ') : [];
    return `<div class="lift-row"><span class="lift-name">${grEsc(name)}</span>
      <span class="lift-sets">${sets.map(x => `<span class="set-chip">${grEsc(x.replace(' kg × ', '×').replace(' reps', ''))}</span>`).join('')}</span></div>`;
  }).join('');
  return `<div class="day-lift">
    <div class="day-run-head"><span class="day-run-name">${grEsc(w.title || 'Lifting')}</span><span class="kind-badge kind-easy">✓ ${grEsc(st.type.replace(' · done', ''))}</span></div>
    <div class="day-run-sub">${w.start ? grEsc(w.start) + (w.end ? '–' + grEsc(w.end) : '') : ''}${mins ? ` · ${mins} min` : ''}${(w.lines || []).length ? ` · ${w.lines.length} exercises` : ''}</div>
    ${rows ? `<div class="lift-grid">${rows}</div>` : ''}</div>`;
}

async function renderDayDetail(dateStr) {
  const d = weekData.days.find(x => x.date === dateStr); if (!d) return;
  const el = document.getElementById('dayDetail');
  const isPast = dateStr < weekData.today, isToday = dateStr === weekData.today;
  const w = d.wellness || {};
  const well = [
    w.sleep_sec && ['Sleep', fmtSleep(w.sleep_sec)],
    w.body_battery_high != null && ['Body Battery', w.body_battery_high],
    w.resting_hr && ['Resting HR', `${w.resting_hr} bpm`],
    w.hrv_weekly_avg && ['HRV', `${Math.round(w.hrv_weekly_avg)} ms`],
    w.avg_stress != null && ['Stress', w.avg_stress],
    w.steps && ['Steps', Number(w.steps).toLocaleString('en-GB')],
  ].filter(Boolean);

  let html = `<div class="day-detail-head">
      <h3>${grDate(dateStr, {weekday: 'long', day: 'numeric', month: 'long'})}</h3>
      <button class="btn btn-ghost btn-sm" onclick="selectDay('${dateStr}')">Close</button></div>`;
  if (well.length) html += `<div class="day-well">${well.map(([l, v]) => `<div class="metric"><span class="metric-label">${l}</span><span class="metric-value">${v}</span></div>`).join('')}</div>`;

  const fwDay = lastWeight && lastWeight.fight && lastWeight.fight.fight_week
    && lastWeight.fight.fight_week.days.find(x => x.date === dateStr);
  if (fwDay) {
    html += `<div class="day-section"><div class="eyebrow">Fight week · ${grEsc(fwDay.label)}</div>
      <div class="day-row" style="display:block;"><ul style="margin:0;padding-left:1.1rem;">${fwDay.items.map(i => `<li style="font-size:0.85rem;margin:0.15rem 0;">${grEsc(i)}</li>`).join('')}</ul></div></div>`;
  }
  if ((d.uni || []).length) {
    html += `<div class="day-section"><div class="eyebrow">Uni</div>` + d.uni.map(u => `
      <div class="day-row"><div><strong>${u.kind === 'exam' ? '📚' : '📝'} ${grEsc(u.title)}</strong>
      <div class="muted" style="font-size:0.8rem;">${u.time ? grEsc(u.time) : 'All day'} · ${u.kind === 'exam' ? 'Exam — nothing hard today or the day before' : 'Deadline — quality runs kept off today'}</div></div></div>`).join('') + `</div>`;
  }
  html += `<div class="day-cols"><div class="day-col">`;
  // ── Run: what you ran, else the plan as steps, your calendar slot, and other options folded away
  const calLines = (isPast ? [] : d.planned).map(p => `<div class="run-cal">📅 ${d.plan && !p.club ? 'In your calendar at ' + grEsc(p.time) : grEsc(p.time) + ' · ' + grEsc(p.title)} · ${p.duration_min || '?'} min
      <span class="muted">${grEsc(p.calendar)}${p.club ? (isPast ? ' · club run, no matching run' : ' · 🔒 club run') : (isPast ? ' · missed' : '')}</span></div>`).join('');
  html += `<div class="day-section"><div class="eyebrow">Run</div>`;
  if (d.runs.length) {
    html += d.runs.map(dayRunBlock).join('');
  } else if (!isPast && d.plan) {
    const pw = d.plan;
    html += `<div class="sug-mini plan-workout">
        <div class="plan-head"><div style="font-weight:700;">${pw.icon || '🏃'} ${grEsc(pw.type)}</div>
          <div class="muted">${pw.distance_km} km${pw.duration_min ? ` · ~${pw.duration_min} min` : ''}${pw.target_hr ? ` · ♥ ${grEsc(pw.target_hr)}` : ''}</div></div>
        ${stepsBlock(pw.steps) || `<p class="plan-desc">${grEsc(pw.description)}</p>`}
        ${calLines}${whyLine(pw.why)}${wearBlock(d.plan_clothing)}${shoeLine(d.plan_shoe)}
        ${pw.chosen ? `<button class="btn btn-ghost btn-sm" onclick="chooseRun('${dateStr}', null)">↩ Back to the plan's run</button>` : ''}
        <div class="run-msg muted" style="font-size:0.8rem;"></div></div>`;
  } else if (calLines) {
    html += calLines;
  } else {
    html += `<p class="muted day-none">${isPast ? 'No runs logged.' : d.plan_rest && !d.plan_strength && !(d.plan_sport || []).length ? 'Rest day.' : 'No run planned.'}</p>`;
  }
  if (!isPast && !d.runs.length) html += `<div id="daySug"></div>`;
  html += `</div>`;

  html += `</div><div class="day-col">`;
  html += `<div class="day-section"><div class="eyebrow">Sessions</div>`;
  if (!d.mt.length) html += `<p class="muted day-none">No sessions.</p>`;
  d.mt.forEach((m, i) => {
    const att = m.attended != null ? m.attended : m.assumed_attended;
    const r = m.rating != null ? m.rating : m.assumed_rating;
    const on = (x) => x ? ' is-on' : '';
    html += `<div class="session-row${att === 0 || att === false ? ' is-missed' : ''}">
      <div class="session-info"><strong>${m.icon || '🥊'} ${grEsc(m.title || 'Session')}</strong>
        <div class="muted" style="font-size:0.8rem;">${grEsc(m.time || '')}${m.duration_min ? ` · ${m.duration_min} min` : ''} · ${grEsc(m.calendar_name || '')}
        ${m.re_score != null && att ? ` · Effort ${m.re_score} (${grEsc(m.recovery_label || '')})` : ''}</div></div>`;
    if (!m.past) {
      html += `<span class="chip">Upcoming</span>`;
    } else {
      html += `<div class="session-controls">
        <div class="seg">
          <button class="seg-btn${on(m.attended === 1)}" onclick="saveDaySession('${dateStr}', ${i}, {attended:true})">✓ Went</button>
          <button class="seg-btn${on(m.attended === 0)}" onclick="saveDaySession('${dateStr}', ${i}, {attended:false, rating:null})">✗ Didn't go</button>
        </div>
        ${m.attended == null && att != null ? `<span class="muted" style="font-size:0.72rem;">assumed ${att ? 'went' : 'missed'}</span>` : ''}
        ${att === 0 || att === false ? '' : `<div class="rate-row">${Array.from({length: 10}, (_, k) => k + 1).map(n =>
          `<button class="rate-btn${on(m.rating != null && Math.round(m.rating) === n)}${m.rating == null && r != null && Math.round(r) === n ? ' is-assumed' : ''}"
             onclick="saveDaySession('${dateStr}', ${i}, {attended:true, rating:${n}})">${n}</button>`).join('')}</div>`}
      </div>`;
    }
    html += `</div>`;
  });
  html += `</div>`;

  if (d.plan_strength && d.plan_strength.done) {
    const st = d.plan_strength, w = st.workout || {};
    html += `<div class="day-section"><div class="eyebrow">Strength</div>${dayLiftBlock(st, w)}</div>`;
  } else if (!isPast && d.plan_strength) {
    const st = d.plan_strength;
    html += `<div class="day-section"><div class="eyebrow">Strength</div>
      <div class="sug-mini"><div style="font-weight:700;">${st.icon} ${grEsc(st.type)} <span class="muted" style="font-weight:400;">· ~${st.duration_min} min</span></div>
        ${gymTimeLine(st.gym_time)}${gymPicker(st, dateStr)}
        <ul class="st-plan-list">${st.exercises.map(e => `<li><strong>${grEsc(e.name)}</strong> — ${grEsc(e.dose)}${e.target ? ` <span class="st-target" title="${grEsc(e.target.rule)}">· ${grEsc(e.target.target.text)}</span>` : ''}</li>`).join('')}</ul>
        <p class="plan-desc" style="margin:0.3rem 0 0;">${grEsc(st.description)}</p>${whyLine(st.why)}
        <a href="/strength" class="btn btn-ghost btn-sm">Log it in Strength →</a>
        ${st.chosen ? `<button class="btn btn-ghost btn-sm" onclick="chooseStrength('${dateStr}', null)">↩ Remove from this day</button>` : ''}</div></div>`;
  } else if (!isPast) {
    html += `<div class="day-section"><div class="eyebrow">Strength</div><div id="dayStr"><span class="muted">No session planned.</span></div></div>`;
  }
  if (typeof grSportDetail === 'function') html += grSportDetail(d, isPast);   // sport plugin (e.g. sports/triathlon/static/tri.js)
  html += `</div></div>`;   // .day-cols
  el.innerHTML = html;
  el.style.display = '';

  if (!isPast) {
    const data = await (await fetch(`/api/suggestions?date=${dateStr}`)).json();
    if (selectedDay !== dateStr) return;
    const notes = (data.context && data.context.notes) || [];
    if (d.plan && !(data.suggestions || []).some(x => x.from_plan)) {
      const card = el.querySelector('.plan-workout');
      if (card) card.insertAdjacentHTML('beforeend',
        `<div class="chip" style="margin-top:0.6rem;">Not ${isToday ? 'today' : 'this day'}: ${grEsc(notes.join('; ') || 'swapped for an easier session')} — see the options below</div>`);
    }
    if (!d.plan_strength) loadStrengthOptions(dateStr);
    const box = document.getElementById('daySug');
    if (!box) return;
    const others = (data.suggestions || []).filter(x => !(d.plan && x.from_plan)).slice(0, 8);
    if (!others.length) return;
    dayRunOptions[dateStr] = others;
    const adjusted = notes.length ? `<div class="chip" style="margin:0.3rem 0;">Adjusted for today: ${grEsc(notes.join('; '))}</div>` : '';
    box.innerHTML = `<details class="run-options"${d.plan ? '' : ' open'}>
      <summary>${d.plan ? `${others.length} other runs you could do instead` : `Suggested ${isToday ? 'today' : 'for this day'}`}</summary>
      ${adjusted}
      ${others.map((x, i) => `<details class="run-option"><summary>
          <span>${x.icon || '🏃'} <strong>${grEsc(x.type)}</strong></span>
          <span class="muted">${x.time_based && x.duration_min ? `${x.duration_min} min` : `${x.distance_km} km`} · ${grEsc(x.intensity || '')}</span>
          <span class="run-option-short muted">${grEsc(stepsShort(x.steps))}</span></summary>
        ${stepsBlock(x.steps)}${x.target_hr ? `<div class="plan-line">♥ ${grEsc(x.target_hr)}</div>` : ''}${whyLine(x.why)}
        <button class="btn btn-primary btn-sm" onclick="chooseRun('${dateStr}', ${i})">Do this instead</button></details>`).join('')}
    </details>`;
  }
}

// Strength sessions you could add on a day with none planned (strength_plan.options)
const dayStrOptions = {};
async function loadStrengthOptions(dateStr) {
  const box = document.getElementById('dayStr');
  if (!box) return;
  const r = await (await fetch(`/api/strength/options?date=${dateStr}`)).json();
  if (selectedDay !== dateStr || !r.ok) return;
  dayStrOptions[dateStr] = r.options;
  box.innerHTML = `<details class="run-options">
      <summary>No session planned — ${r.options.length} you could do</summary>
      ${(r.notes || []).map(n => `<div class="chip" style="margin:0.3rem 0;">${grEsc(n)}</div>`).join('')}
      ${r.options.map((s, i) => `<details class="run-option"><summary>
          <span>🏋️ <strong>${grEsc(s.type)}</strong></span><span class="muted">~${s.duration_min} min${s.gym ? ' · ' + grEsc(s.gym) : ''}</span>
          <span class="run-option-short muted">${grEsc(s.exercises.slice(0, 4).map(e => e.name).join(' · '))}${s.exercises.length > 4 ? ' …' : ''}</span></summary>
        <ul class="st-plan-list">${s.exercises.map(e => `<li><strong>${grEsc(e.name)}</strong> — ${grEsc(e.dose)}${e.target ? ` <span class="st-target" title="${grEsc(e.target.rule)}">· ${grEsc(e.target.target.text)}</span>` : ''}</li>`).join('')}</ul>
        <p class="plan-desc" style="margin:0.3rem 0;">${grEsc(s.description)}</p>
        <button class="btn btn-primary btn-sm" onclick="chooseStrength('${dateStr}', ${i})">Add to this day</button></details>`).join('')}
    </details>`;
}

async function chooseStrength(dateStr, idx) {
  const s = idx == null ? null : (dayStrOptions[dateStr] || [])[idx];
  const res = await fetch(`/api/strength/choice${s ? '' : '?date=' + dateStr}`, s
    ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({date: dateStr, kind: s.kind, light: !!s.light})}
    : {method: 'DELETE'});
  const r = await res.json();
  if (!r.ok) { alert(r.error || 'Could not change the session'); return; }
  _curWeek = null;
  await loadWeek();
  loadTodayPlan();
}

// Pick a different run for a day (or null = back to the plan); the Outlook run event follows
const dayRunOptions = {};
async function chooseRun(dateStr, idx) {
  const opt = idx == null ? null : (dayRunOptions[dateStr] || [])[idx];
  const res = await fetch(`/api/plan/choice${opt ? '' : '?date=' + dateStr}`, opt
    ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({date: dateStr, type: opt.type})}
    : {method: 'DELETE'});
  const r = await res.json();
  if (!r.ok) { alert(r.error || 'Could not change the run'); return; }
  _curWeek = null;
  await loadWeek();
  loadTodayPlan();
  const c = r.calendar || {}, msg = document.querySelector('#dayDetail .run-msg');
  if (msg) msg.textContent = c.updated ? '📅 Outlook run event updated.' : c.added ? '📅 Added to Outlook.'
    : (c.errors || []).length ? 'Outlook not updated: ' + c.errors[0] : '';
}

async function saveDaySession(dateStr, idx, fields) {
  const m = weekData.days.find(x => x.date === dateStr).mt[idx];
  const res = await fetch(`/api/calendar/session/${encodeURIComponent(m.event_id)}`, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({account_id: m.account_id, calendar_name: m.calendar_name, title: m.title,
                          date: dateStr, time: m.time, duration_min: m.duration_min, ...fields}),
  });
  const data = await res.json();
  if (!data.ok) { alert(data.error || 'Could not save'); return; }
  await loadWeek();          // refresh pills, counts and the open day
  loadReadiness(); loadTodayPlan(); loadPending();   // ratings change load → readiness/suggestions
}

// ── Sessions to log banner ──────────────────────────────────────
let pendingSessions = [];
async function loadPending() {
  const [data, inj] = await Promise.all([
    fetch('/api/sessions/pending').then(r => r.json()),
    fetch('/api/injuries').then(r => r.json()),
  ]);
  pendingSessions = data.pending || [];
  const checks = (inj.injuries || []).filter(x => x.needs_check);
  const card = document.getElementById('pendingCard');
  if (!pendingSessions.length && !checks.length) { card.style.display = 'none'; return; }
  card.style.display = '';
  const n = pendingSessions.length + checks.length;
  document.getElementById('pendingTitle').textContent = `You have ${n} thing${n > 1 ? 's' : ''} to log`;
  const checkRows = checks.map(x => `<div class="session-row">
      <div class="session-info"><strong>🩹 How's your ${grEsc(x.label)} today?</strong>
        <div class="muted" style="font-size:0.8rem;">Last: ${x.pain}/10 on ${grDate(x.last_check)} · 0 = no pain</div></div>
      <div class="session-controls"><div class="rate-row">${Array.from({length: 11}, (_, k) => k).map(p =>
        `<button class="rate-btn" onclick="checkInjury(${x.id}, ${p})">${p}</button>`).join('')}</div>
        <button class="btn btn-ghost btn-sm" onclick="resolveInjury(${x.id})">Healed</button></div></div>`).join('');
  document.getElementById('pendingList').innerHTML = checkRows + pendingSessions.map((m, i) => {
    const needsAttend = m.attended == null;
    // Build attendance hint
    let attendHint = '';
    if (needsAttend && m.manually_set >= 3) {
      const pct = Math.round((m.attendance_rate ?? 0) * 100);
      const usually = pct >= 80 ? 'almost always' : pct >= 55 ? 'usually' : pct >= 35 ? 'sometimes' : 'rarely';
      attendHint = `<span class="muted" style="font-size:0.72rem;margin-left:0.4rem;">(you ${usually} go · ${pct}%)</span>`;
    }
    return `<div class="session-row">
      <div class="session-info"><strong>${m.icon} ${grEsc(m.title || 'Session')}</strong>
        <div class="muted" style="font-size:0.8rem;">${grDate(m.date)} · ${grEsc(m.time || '')}${m.duration_min ? ` · ${m.duration_min} min` : ''}
        ${needsAttend ? '' : ' · went, not rated yet'}</div></div>
      <div class="session-controls">
        ${needsAttend ? `<div style="display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap;">
          <div class="seg">
            <button class="seg-btn" onclick="logPending(${i}, {attended:true})">✓ Went</button>
            <button class="seg-btn" onclick="logPending(${i}, {attended:false, rating:null})">✗ Didn't go</button>
          </div>${attendHint}</div>` : ''}
        <div class="rate-row">${Array.from({length: 10}, (_, k) => k + 1).map(r =>
          `<button class="rate-btn${m.assumed_rating != null && Math.round(m.assumed_rating) === r ? ' is-assumed' : ''}"
             onclick="logPending(${i}, {attended:true, rating:${r}})">${r}</button>`).join('')}</div>
      </div></div>`;
  }).join('');
}

async function logPending(i, fields) {
  const m = pendingSessions[i];
  const res = await fetch(`/api/calendar/session/${encodeURIComponent(m.event_id)}`, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({account_id: m.account_id, calendar_name: m.calendar_name, title: m.title,
                          date: m.date, time: m.time, duration_min: m.duration_min, ...fields}),
  });
  const data = await res.json();
  if (!data.ok) { alert(data.error || 'Could not save'); return; }
  loadPending(); loadWeek(); loadReadiness(); loadTodayPlan();
}

// ── Injuries ────────────────────────────────────────────────────
let injPain = 3;
function toggleInjuryForm() { const f = document.getElementById('injuryForm'); f.style.display = f.style.display === 'none' ? '' : 'none'; }
function setInjPain(p) { injPain = p; document.querySelectorAll('#injPain .rate-btn').forEach((b, i) => b.classList.toggle('is-on', i + 1 === p)); }

async function loadInjuries() {
  const data = await (await fetch('/api/injuries')).json();
  const sel = document.getElementById('injPart');
  if (!sel.options.length) {
    sel.innerHTML = data.body_parts.map(b => `<option>${b}</option>`).join('');
    document.getElementById('injPain').innerHTML = Array.from({length: 10}, (_, k) => k + 1)
      .map(p => `<button class="rate-btn" onclick="setInjPain(${p})">${p}</button>`).join('');
    setInjPain(3);
  }
  const list = document.getElementById('injuryList');
  if (!data.injuries.length) { list.innerHTML = '<p class="muted" style="font-size:0.88rem;">No niggles logged. 👍</p>'; return; }
  list.innerHTML = (data.advice ? `<div class="chip" style="margin-bottom:0.6rem;">Running: ${grEsc(data.advice)}</div>` : '')
    + data.injuries.map(x => {
      const spark = x.checks.slice(-10).map(c => `<span title="${c.date}: ${c.pain}/10" style="height:${4 + c.pain * 2.4}px;background:${c.pain >= 7 ? 'var(--danger)' : c.pain >= 4 ? 'var(--warning)' : 'var(--success)'}"></span>`).join('');
      return `<div class="day-row injury-row">
        <div><strong>${grEsc(x.label.charAt(0).toUpperCase() + x.label.slice(1))}</strong> ${x.resolved ? '<span class="chip">Healed</span>' : `<span class="chip">${x.pain}/10</span>`}
          <div class="muted" style="font-size:0.78rem;">Since ${grDate(x.started)}${x.notes ? ' · ' + grEsc(x.notes) : ''}${x.affects_running ? '' : ' · doesn’t limit running'}</div></div>
        <div class="pain-spark">${spark}</div>
        <div style="display:flex;gap:0.3rem;">${x.resolved ? '' : `<button class="btn btn-ghost btn-sm" onclick="resolveInjury(${x.id})">Healed</button>`}
          <button class="btn btn-ghost btn-sm" onclick="deleteInjury(${x.id})" title="Delete">✕</button></div></div>`;
    }).join('');
}

async function saveInjury() {
  await fetch('/api/injuries', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({
    body_part: document.getElementById('injPart').value, side: document.getElementById('injSide').value,
    pain: injPain, notes: document.getElementById('injNotes').value})});
  document.getElementById('injNotes').value = ''; toggleInjuryForm();
  refreshBody();
}
async function checkInjury(id, pain) { await fetch(`/api/injuries/${id}/check`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({pain})}); refreshBody(); }
async function resolveInjury(id) { await fetch(`/api/injuries/${id}/resolve`, {method: 'POST'}); refreshBody(); }
async function deleteInjury(id) { if (!confirm('Delete this injury and its history?')) return; await fetch(`/api/injuries/${id}`, {method: 'DELETE'}); refreshBody(); }
function refreshBody() { loadInjuries(); loadPending(); loadReadiness(); loadTodayPlan(); loadWeek(); loadBalance(); }

// ── Weight ──────────────────────────────────────────────────────
function sparkline(points, w = 260, h = 56) {
  if (points.length < 2) return '';
  const ys = points.map(p => p.kg), lo = Math.min(...ys), hi = Math.max(...ys), span = (hi - lo) || 1;
  const pt = (p, i) => [(i / (points.length - 1)) * w, h - 4 - ((p.kg - lo) / span) * (h - 8)];
  const xy = points.map((p, i) => pt(p, i).join(',')).join(' ');
  const dots = points.map((p, i) => { const [x, y] = pt(p, i);
    return `<circle cx="${x}" cy="${y}" r="6" class="spark-hit" onclick="showWeighIn('${p.date}', ${p.kg})"><title>${grDate(p.date)}: ${p.kg} kg</title></circle>`; }).join('');
  return `<div style="flex:1;min-width:160px;"><svg viewBox="0 0 ${w} ${h}" class="spark"><polyline points="${xy}" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linejoin="round"/>${dots}</svg>
    <div class="muted" id="weighInDetail" style="font-size:0.78rem;min-height:1em;">Click a point to see that weigh-in</div></div>`;
}
function showWeighIn(d, kg) {
  const series = (lastWeight && lastWeight.series) || [];
  const i = series.findIndex(x => x.date === d), prev = i > 0 ? series[i - 1] : null;
  document.getElementById('weighInDetail').innerHTML = `<strong>${grDate(d, {weekday: 'long', day: 'numeric', month: 'short'})}: ${kg} kg</strong>`
    + (prev ? ` · ${(kg - prev.kg) >= 0 ? '+' : ''}${(kg - prev.kg).toFixed(1)} kg vs ${grDate(prev.date)}` : '');
}

let lastWeight = null, fwWeighIn = null;
function setWeighIn(v) {
  fwWeighIn = v;
  document.querySelectorAll('#fwWeighIn .seg-btn').forEach(b => b.classList.toggle('is-on', b.dataset.v === v));
}

async function loadWeight() {
  const w = await (await fetch('/api/weight')).json();
  lastWeight = w;
  if (!document.getElementById('weightCard')) return;   // Today only needs the data (fight-week notes in the week card)
  const el = document.getElementById('weightBody');
  const events = (await (await fetch('/api/events')).json()).events || [];
  const fights = events.filter(e => e.event_type === 'fight');
  if (!w.has_data) {
    el.innerHTML = '<p class="muted" style="font-size:0.88rem;">No weigh-ins yet — they sync from your Garmin scale with Sync All.</p>';
    document.getElementById('weightSub').textContent = '';
    return;
  }
  const ch = w.weekly_change;
  document.getElementById('weightSub').textContent = `Garmin scale · last ${grDate(w.latest.date)}`;
  const chg = w.weekly_change;
  document.getElementById('weightHeadline').innerHTML = `<strong>${w.current}</strong> kg`
    + (chg != null ? ` <span class="muted">${chg > 0 ? '+' : ''}${chg} kg this week</span>` : '');
  let html = `<div style="display:flex;align-items:flex-end;gap:1.5rem;flex-wrap:wrap;">
      <div class="metric"><span class="metric-label">${w.current_basis === 'latest' ? 'Latest (fight week)' : '7-day avg'}</span><span class="metric-value" style="font-size:1.6rem;">${w.current}<small> kg</small></span></div>
      ${ch != null ? `<div class="metric"><span class="metric-label">Last week</span><span class="metric-value">${ch > 0 ? '+' : ''}${ch}<small> kg</small></span></div>` : ''}
      ${sparkline(w.series.slice(-60))}</div>`;
  if (w.fight) {
    const f = w.fight, col = {too_fast: 'var(--danger)', losing_fast: 'var(--warning)', behind: 'var(--warning)'}[f.status] || 'var(--success)';
    const wi = f.weigh_in === 'day_before' ? 'day-before weigh-in' : f.weigh_in === 'day_of' ? 'same-day weigh-in' : null;
    html += `<div class="fight-weight" style="border-left-color:${col};">
        <strong>🥊 ${grEsc(f.name)}</strong> · ${grDate(f.date)} · target ${f.target} kg${wi ? ` · ${wi}${f.weigh_in_time ? ' ' + grEsc(f.weigh_in_time) : ''}` : ''}
        ${f.needs_weigh_in_info ? `<div style="font-size:0.85rem;color:var(--warning);margin-top:0.2rem;">When's the weigh-in — the day before or the day of? Set it below so the fight-week cut is planned safely.</div>` : `
        <div class="muted" style="font-size:0.8rem;">Fight-week cut up to ${f.acute_limit_pct}% → be around <strong>${f.walk_around} kg</strong> by fight week${f.to_lose > 0 && f.status !== 'fight_week' ? ` · ${f.to_lose} kg to go in ${f.weeks_left} weeks (safe pace ≤ ${f.safe_per_week} kg/week)` : ''}</div>`}
        <div style="font-size:0.85rem;margin-top:0.2rem;color:${col};">${grEsc(f.message)}</div></div>`;
    if (f.fight_week) html += renderFightWeek(f.fight_week, f);
  }
  if (fights.length) {
    const sel = fights.find(x => x.id === (w.fight && w.fight.id)) || fights[0];
    fwWeighIn = sel.weigh_in || null;
    html += `<div class="fight-target-form">
      <select id="fwEvent" onchange="prefillFight()">${fights.map(f => `<option value="${f.id}" ${f.id === sel.id ? 'selected' : ''}>${grEsc(f.name)} (${grDate(f.event_date)})</option>`).join('')}</select>
      <input id="fwKg" type="number" step="0.1" placeholder="Target kg" value="${sel.target_weight_kg || ''}" />
      <div class="seg" id="fwWeighIn">
        <button class="seg-btn${sel.weigh_in === 'day_before' ? ' is-on' : ''}" data-v="day_before" onclick="setWeighIn('day_before')">Weigh-in day before</button>
        <button class="seg-btn${sel.weigh_in === 'day_of' ? ' is-on' : ''}" data-v="day_of" onclick="setWeighIn('day_of')">Day of</button>
      </div>
      <input id="fwTime" type="time" title="Weigh-in time (optional)" value="${sel.weigh_in_time || ''}" />
      <button class="btn btn-primary btn-sm" onclick="saveFightWeight()">Save</button></div>`;
    window._fights = fights;
  }
  el.innerHTML = html;
}

function prefillFight() {
  const f = (window._fights || []).find(x => String(x.id) === document.getElementById('fwEvent').value);
  if (!f) return;
  document.getElementById('fwKg').value = f.target_weight_kg || '';
  document.getElementById('fwTime').value = f.weigh_in_time || '';
  setWeighIn(f.weigh_in || null);
}

function renderFightWeek(fw, f) {
  return `<details class="fight-week"${f.status === 'fight_week' || fw.exceeds_safe ? ' open' : ''}><summary><strong>Fight-week plan</strong>
      <span class="muted"> · ${fw.plan_kg} kg planned${fw.uses_water_cut ? ' · includes a water cut' : ' · no water cut needed'}</span></summary>
    ${fw.warning ? `<div class="fw-warning">⚠️ ${grEsc(fw.warning)}</div>` : ''}
    ${fw.days.map(d => `<div class="fw-day${d.date === new Date().toISOString().slice(0,10) ? ' is-today' : ''}">
        <div class="fw-when"><strong>${grDate(d.date)}</strong><span>${d.offset === 0 ? 'Weigh-in' : `${-d.offset} day${d.offset === -1 ? '' : 's'} out`}</span></div>
        <div><div class="fw-label">${grEsc(d.label)}</div><ul>${d.items.map(i => `<li>${grEsc(i)}</li>`).join('')}</ul></div></div>`).join('')}
    <div class="fw-day"><div class="fw-when"><strong>After</strong><span>Rehydrate</span></div>
      <div><div class="fw-label">Rehydrate & refuel</div><ul>${fw.rehydrate.map(i => `<li>${grEsc(i)}</li>`).join('')}</ul></div></div>
    <p class="muted" style="font-size:0.75rem;margin-top:0.5rem;">⚠️ ${grEsc(fw.safety)}</p></details>`;
}

async function saveFightWeight() {
  if (!fwWeighIn) { alert("Choose whether the weigh-in is the day before or the day of the fight."); return; }
  await fetch(`/api/events/${document.getElementById('fwEvent').value}/target-weight`, {method: 'POST',
    headers: {'Content-Type': 'application/json'}, body: JSON.stringify({
      target_weight_kg: document.getElementById('fwKg').value, weigh_in: fwWeighIn,
      weigh_in_time: document.getElementById('fwTime').value})});
  loadWeight();
  if (selectedDay) renderDayDetail(selectedDay);
}

// ── Balance ─────────────────────────────────────────────────────
const BAL_LABELS = {running: 'Running', sessions: 'Sessions', sleep: 'Sleep', body: 'Body'};
let balanceWeeks = [], balanceSel = null, balanceSleep = null;
async function loadBalance() {
  const data = await (await fetch('/api/balance?weeks=8')).json();
  balanceWeeks = data.weeks || []; balanceSleep = data.sleep;
  balanceSel = balanceSel || (balanceWeeks[balanceWeeks.length - 1] || {}).week_start;
  renderBalance();
}
function selectBalanceWeek(ws) { balanceSel = ws; renderBalance(); }
function openBalanceWeek(ws) {
  const thisMon = balanceWeeks[balanceWeeks.length - 1].week_start;
  weekOffset = Math.round((new Date(ws) - new Date(thisMon)) / (7 * 864e5));
  selectedDay = null; loadWeek();
  document.querySelector('.week-card').scrollIntoView({behavior: 'smooth', block: 'start'});
}
function renderBalance() {
  document.getElementById('balanceBars').innerHTML = balanceWeeks.map(w => `
    <button class="bal-col${w.partial ? ' is-partial' : ''}${w.week_start === balanceSel ? ' is-selected' : ''}" onclick="selectBalanceWeek('${w.week_start}')" title="Week of ${grDate(w.week_start)}: ${w.score ?? '—'}">
      <div class="bal-score">${w.score ?? '—'}</div>
      <div class="bal-bar"><div style="height:${w.score || 0}%;background:${rdColor(w.score || 0)};"></div></div>
      <div class="bal-label">${grDate(w.week_start, {day: 'numeric', month: 'short'})}${w.uni_count ? ' 📚' : ''}</div></button>`).join('');
  const cur = balanceWeeks.find(w => w.week_start === balanceSel) || {parts: {}};
  const isNow = cur === balanceWeeks[balanceWeeks.length - 1];
  document.getElementById('balanceNow').innerHTML = `<div class="eyebrow">${isNow ? 'This week so far' : 'Week of ' + grDate(cur.week_start)}</div>`
    + Object.entries(cur.parts).map(([k, v]) => `
      <div class="rd-part"><div class="rd-part-top"><span>${BAL_LABELS[k]}</span><strong style="color:${v == null ? 'var(--text-muted)' : rdColor(v)}">${v ?? '—'}</strong></div>
      <div class="rd-bar"><div style="width:${v || 0}%;background:${rdColor(v || 0)}"></div></div></div>`).join('')
    + (cur.uni_count ? `<div class="rd-detail">📚 ${cur.uni_count} exam/deadline${cur.uni_count > 1 ? 's' : ''}</div>` : '')
    + (isNow && balanceSleep ? `<div class="rd-detail" style="margin-top:0.5rem;">Sleep: usually ${balanceSleep.avg_bed}–${balanceSleep.avg_wake}, ±${balanceSleep.spread_min} min</div>` : '')
    + `<button class="btn btn-ghost btn-sm" style="margin-top:0.6rem;" onclick="openBalanceWeek('${cur.week_start}')">Open this week →</button>`;
}

// ── Sleep ───────────────────────────────────────────────────────
const STAGE_COL = {deep: '#3b5bdb', light: '#2aa7ff', rem: '#8b6cff', awake: '#ff9f1c'};
function hm(sec) { if (!sec) return '—'; const h = Math.floor(sec / 3600), m = Math.round((sec % 3600) / 60); return `${h}h ${String(m).padStart(2,'0')}m`; }
let sleepData = null, sleepSel = null;
async function loadSleep() {
  sleepData = await (await fetch('/api/sleep')).json();
  if (!sleepData.has_data) {
    document.getElementById('sleepBody').innerHTML = '<p class="muted" style="font-size:0.88rem;">No sleep data yet — it syncs from Garmin.</p>';
    return;
  }
  sleepSel = sleepData.last.date;
  renderSleep();
}

function selectNight(dateStr) { sleepSel = sleepSel === dateStr ? sleepData.last.date : dateStr; renderSleep(); }

function renderSleep() {
  const s = sleepData, el = document.getElementById('sleepBody');
  const L = s.nights.find(n => n.date === sleepSel) || s.last, st = L.stages, tot = Object.values(st).reduce((a, b) => a + b, 0) || 1;
  const isLast = L.date === s.last.date;
  document.getElementById('sleepSub').innerHTML = isLast ? `Last night · ${grDate(L.date)}`
    : `Night of ${grDate(L.date)} · <a href="#" onclick="selectNight('${s.last.date}');return false;">back to last night</a>`;
  const bed = L.sleep_start ? L.sleep_start.slice(11, 16) : null, wake = L.sleep_end ? L.sleep_end.slice(11, 16) : null;
  const stat = (lbl, v) => v == null || v === '' ? '' : `<div class="metric"><span class="metric-label">${lbl}</span><span class="metric-value">${v}</span></div>`;
  const maxSec = Math.max(...s.nights.map(n => n.sleep_sec), s.target_h * 3600);
  const name = k => k === 'rem' ? 'REM' : k[0].toUpperCase() + k.slice(1);
  el.innerHTML = `<div class="sleep-grid">
    <div>
      <div style="display:flex;align-items:flex-end;gap:1.5rem;flex-wrap:wrap;margin-bottom:0.8rem;">
        <div class="metric"><span class="metric-label">Slept</span><span class="metric-value" style="font-size:1.7rem;">${hm(L.sleep_sec)}</span></div>
        ${L.sleep_score ? `<div class="metric"><span class="metric-label">Sleep score</span><span class="metric-value" style="font-size:1.7rem;color:${rdColor(L.sleep_score)}">${L.sleep_score}</span></div>` : ''}
        ${bed && wake ? stat('Bed → wake', `${bed} → ${wake}`) : ''}
      </div>
      <div class="stage-bar">${Object.entries(st).filter(([, v]) => v).map(([k, v]) => `<div style="width:${v / tot * 100}%;background:${STAGE_COL[k]}" title="${name(k)}: ${hm(v)}"></div>`).join('')}</div>
      <div class="stage-legend">${Object.entries(st).filter(([, v]) => v).map(([k, v]) =>
        `<span><i style="background:${STAGE_COL[k]}"></i>${name(k)} ${hm(v)} · ${Math.round(v / tot * 100)}%</span>`).join('')}</div>
      <div class="sleep-stats">
        ${stat('HRV', L.hrv_last_night ? `${Math.round(L.hrv_last_night)}<small> ms</small>` : null)}
        ${stat('Resting HR', L.resting_hr ? `${L.resting_hr}<small> bpm</small>` : null)}
        ${stat('Breathing', L.avg_respiration ? `${Number(L.avg_respiration).toFixed(1)}<small> /min</small>` : null)}
        ${stat('SpO₂', L.avg_spo2 ? `${Math.round(L.avg_spo2)}<small>%</small>` : null)}
        ${stat('Sleep stress', L.avg_sleep_stress != null ? Math.round(L.avg_sleep_stress) : null)}
        ${stat('Restless', L.restless_moments != null ? L.restless_moments : null)}
        ${stat('Body Battery', L.body_battery_high != null ? L.body_battery_high : null)}
      </div>
    </div>
    <div>
      <div class="eyebrow">Last ${s.nights.length} nights · click a night for details</div>
      <div class="sleep-bars">${s.nights.map(n => {
        const h = n.sleep_sec / maxSec * 100, t = Object.values(n.stages).reduce((a, b) => a + b, 0) || n.sleep_sec;
        const segs = ['awake', 'rem', 'light', 'deep'].map(k => n.stages[k] ? `<div style="flex:${n.stages[k] / t};background:${STAGE_COL[k]}"></div>` : '').join('');
        return `<button class="sleep-col${n.date === L.date ? ' is-selected' : ''}" onclick="selectNight('${n.date}')" title="${grDate(n.date)}: ${hm(n.sleep_sec)}${n.score ? ' · score ' + n.score : ''}">
          <div class="sleep-stack" style="height:${h}%">${segs || `<div style="flex:1;background:${STAGE_COL.light}"></div>`}</div>
          <span>${grDate(n.date, {weekday: 'narrow'})}</span></button>`;
      }).join('')}</div>
      <div class="sleep-summary">
        <span class="chip">7-night avg ${s.avg7.sleep_h} h${s.avg7.score ? ` · score ${Math.round(s.avg7.score)}` : ''}</span>
        <span class="chip" style="${s.debt_h >= 5 ? 'color:var(--warning)' : ''}">Sleep debt ${s.debt_h} h this week (vs ${s.target_h} h/night)</span>
        ${s.consistency ? `<span class="chip">Usually ${s.consistency.avg_bed}–${s.consistency.avg_wake} · ±${s.consistency.spread_min} min</span>` : ''}
      </div>
    </div></div>`;
}


// ── Timeframe selector ────────────────────────────────────────────────────────
let currentDays = 30;

document.querySelectorAll('.tf-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tf-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentDays = parseInt(btn.dataset.days);
    loadPeriodStats();
    loadSummary();
  });
});

async function loadSummary() {
  const res = await fetch(`/api/training/summary?days=${currentDays}`);
  const data = await res.json();
  document.getElementById('summaryText').textContent = data.summary || '';
}

async function loadPeriodStats() {
  if (!window._runsLoaded) { window._runsLoaded = true; loadRecentRunsForDashboard(); }
  const res = await fetch(`/api/stats?days=${currentDays}`);
  const data = await res.json();
  const p = data.period || {};

  const dLabel = currentDays === 365 ? '1-year' : `${currentDays}-day`;
  document.getElementById('periodLabel').textContent = `${dLabel} km`;
  document.getElementById('paceLabel').textContent = `Avg Pace (${dLabel})`;
  document.getElementById('runsLabel').textContent = `Runs (${dLabel})`;

  document.getElementById('periodKm').textContent = (p.period_km || 0) + ' km';
  document.getElementById('weeklyAvg').textContent = (p.avg_weekly_km || 0) + ' km';
  document.getElementById('runCount').textContent = p.run_count || 0;
  document.getElementById('totalKm').textContent = (p.total_km || 0) + ' km';

  const pace = p.avg_pace_sec_km;
  if (pace) {
    const m = Math.floor(pace / 60), s = pace % 60;
    document.getElementById('avgPace').textContent = `${m}:${String(s).padStart(2,'0')} /km`;
  } else {
    document.getElementById('avgPace').textContent = '—';
  }

  const title = data.chart_type === 'monthly' ? 'Monthly Mileage' : 'Weekly Mileage';
  document.getElementById('weeklyChartTitle').textContent = title;
  buildWeeklyChart(data.weekly || [], data.chart_type);
  buildPaceChart(data.pace_trend || []);
  buildFiveKChart(data.fiveK_trend || []);
  renderPRs(data.prs || {});

  // Also refresh recent runs (only on first load to avoid flicker)
  if (!window._runsLoaded) {
    window._runsLoaded = true;
    loadRecentRunsForDashboard();
  }
}

// ── Wellness ──────────────────────────────────────────────────────────────────

// ── Marathon pace tracker ─────────────────────────────────────────────────────
let marathonChart = null;
const MT_COLORS = {races: '--success', hard: '--mt-hard', garmin: '--warning', strava: '--mt-strava', hr: '--text-muted'};
function mtFmt(sec) {
  if (sec == null) return null;
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
  return `${h}:${String(m).padStart(2, '0')}`;
}
function mtGap(g) {
  if (g == null) return '';
  const css = getComputedStyle(document.documentElement);
  const col = css.getPropertyValue(g > 0 ? '--warning' : '--success').trim();
  return `<strong style="color:${col}">${g > 0 ? '+' + g + ' min' : Math.abs(g) + ' min under'}</strong>`;
}
function showNoMarathon(card) {
  const pc = document.getElementById('predCard');
  if (pc) { pc.style.display = ''; document.getElementById('predGrid').innerHTML = '<p class="muted">Not enough evidence for a marathon estimate yet.</p>'; }
}

async function loadMarathon() {
  const d = await (await fetch('/api/marathon')).json();
  const card = document.getElementById('marathonCard');
  // On Running → Predictions the card only shows while "Marathon" is the chosen distance
  const chosen = typeof PRED_DIST !== 'undefined' && PRED_DIST ? PRED_DIST : 'Marathon';
  if (!d.ok || (!d.event && !d.best) || chosen !== 'Marathon') { card.style.display = 'none'; if (chosen === 'Marathon' && !d.best) showNoMarathon(card); return; }
  card.style.display = '';
  const css = getComputedStyle(document.documentElement), v = n => css.getPropertyValue(n).trim();
  document.getElementById('mtSub').textContent = d.event
    ? `${d.event.name} · ${d.event.weeks_to_go} weeks to go${d.goal ? ` · goal ${d.goal.time.replace(/:00$/, '')} (${d.goal.pace})` : ''}` : '';
  const best = d.best ? `<div class="mt-best">
      <div class="eyebrow">Best estimate</div>
      <div class="mt-time" style="color:${v('--accent')}">${d.best.time}</div>
      <div class="plan-line">${grEsc(d.best.pace)}${d.goal ? ' · ' + mtGap(d.best.gap_min) + ' vs goal' : ''}</div>
      ${d.sources.length > 1 ? `<div class="why-line" style="margin:0.25rem 0 0;">Range ${d.best.low} – ${d.best.high}</div>` : ''}
      <div class="why-line" style="margin:0.25rem 0 0;">${d.weekly_km} km/week · longest run ${d.longest_km} km (6 wks)</div>
    </div>` : `<div class="mt-best"><div class="eyebrow">Best estimate</div><div class="muted">Not enough data yet — add a race below.</div></div>`;
  const rows = d.sources.map(s => `<div class="mt-src">
      <span class="mt-dot" style="background:${v(MT_COLORS[s.key])}"></span>
      <div class="mt-src-main"><div><strong>${grEsc(s.label)}</strong> <span class="muted">· ${s.share}% of estimate</span></div>
        <div class="why-line" style="margin:0;">${grEsc(s.from)}</div></div>
      <div class="mt-src-time"><strong>${s.time}</strong><div class="why-line" style="margin:0;">${d.goal ? mtGap(s.gap_min) : grEsc(s.pace)}</div></div>
    </div>`).join('');
  document.getElementById('mtGrid').innerHTML = `${best}<div class="mt-sources">${rows || '<p class="muted">No sources yet.</p>'}</div>`;
  document.getElementById('mtNotes').innerHTML = (d.notes || []).map(n => `<p class="why-line">${grEsc(n)}</p>`).join('')
    + `<p class="why-line">Shorter efforts scale to the half with fade ${d.fade_k}${d.fade_from_garmin ? ' (calibrated from your Garmin 5K and half predictions)' : ''},
       then half → marathon ×${d.fade_ratio} for your weekly volume (Vickers &amp; Vertosick found plain Riegel runs 10+ min fast at the marathon).</p>`;
  const sv = document.getElementById('mtStrava');
  if (sv && d.strava_prediction && !sv.value) sv.value = mtFmtFull(d.strava_prediction);
  document.getElementById('mtResults').innerHTML = (d.results || []).map(r => `<span class="chip">${grEsc(r.name || 'Race')} ·
      ${r.distance_km} km in ${grDuration(r.time_sec)} · ${grDate(r.date, {day: 'numeric', month: 'short'})}
      <button class="mt-x" title="Remove" onclick="mtDeleteResult(${r.id})">×</button></span>`).join('');

  const labels = d.trend.map(t => grDate(t.week_end, {day: 'numeric', month: 'short'}));
  const line = (key, label, extra) => ({label, data: d.trend.map(t => t[key] ?? null), borderColor: v(MT_COLORS[key] || '--accent'),
    backgroundColor: v(MT_COLORS[key] || '--accent'), spanGaps: true, tension: 0.3, borderWidth: 1.5, pointRadius: 2, ...extra});
  const ds = [{label: 'Best estimate', data: d.trend.map(t => t.best), borderColor: v('--accent'), backgroundColor: v('--accent'),
               borderWidth: 3, tension: 0.3, spanGaps: true, pointRadius: 3}];
  for (const [k, l] of [['races', 'Races'], ['hard', 'Quality runs'], ['hr', 'Pace vs HR']])
    if (d.trend.some(t => t[k])) ds.push(line(k, l, {borderDash: [4, 3]}));
  if (d.goal) ds.push({label: `Goal ${d.goal.time.replace(/:00$/, '')}`, data: d.trend.map(() => d.goal.seconds),
                       borderColor: v('--success'), borderWidth: 1.5, pointRadius: 0, borderDash: [2, 3]});
  if (marathonChart) marathonChart.destroy();
  if (typeof Chart === 'undefined') return;
  marathonChart = new Chart(document.getElementById('marathonChart'), {
    type: 'line', data: {labels, datasets: ds},
    options: {responsive: true, maintainAspectRatio: false,
      plugins: {legend: {labels: {boxWidth: 12, color: v('--text-muted')}},
                tooltip: {callbacks: {label: c => `${c.dataset.label}: ${mtFmt(c.parsed.y)}`}}},
      scales: {x: {grid: {display: false}},
               y: {reverse: true, ticks: {callback: x => mtFmt(x)}, title: {display: true, text: 'Predicted time (faster ↑)', color: v('--text-muted')}}}},
  });
}
async function mtAddResult() {
  const body = {name: document.getElementById('mtName').value, distance_km: document.getElementById('mtDist').value,
                time: document.getElementById('mtTime').value, date: document.getElementById('mtDate').value};
  const r = await (await fetch('/api/marathon/results', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                                          body: JSON.stringify(body)})).json();
  if (!r.ok) { alert(r.error); return; }
  document.getElementById('mtTime').value = ''; document.getElementById('mtName').value = '';
  loadMarathon();
}
function mtFmtFull(sec) {
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), x = Math.round(sec % 60);
  return `${h}:${String(m).padStart(2, '0')}:${String(x).padStart(2, '0')}`;
}
async function mtSetStrava() {
  const r = await (await fetch('/api/marathon/strava', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({time: document.getElementById('mtStrava').value})})).json();
  if (!r.ok) { alert(r.error); return; }
  loadMarathon();
}
async function mtDeleteResult(id) {
  await fetch(`/api/marathon/results/${id}`, {method: 'DELETE'});
  loadMarathon();
}

// ── Init ──────────────────────────────────────────────────────────────────────

// ── Morning briefing (briefing.py): the day's timeline with bike leave-by times, wear, eat, sleep ──
async function loadBriefing() {
  const card = document.getElementById('briefingCard');
  if (new Date().getHours() >= 22) { card.style.display = 'none'; return; }
  const b = await (await fetch('/api/briefing')).json();
  if (!b.ok || b.empty) { card.style.display = 'none'; return; }
  const icon = {run: '&#127939;', gym: '&#127947;', train: '&#128646;', meal: '&#127837;', event: '&#128197;'};
  const now = new Date().toTimeString().slice(0, 5);
  card.style.display = '';
  card.innerHTML = `<div class="eyebrow">Today · ${grDate(b.date, {weekday: 'long', day: 'numeric', month: 'short'})}</div>
    <div class="brief-items">${b.items.map(i => `<div class="brief-item kind-${i.kind}${i.end < now ? ' past' : ''}${i.clash ? ' clash' : ''}">
        <span class="brief-time">${grEsc(i.start)}</span><span class="brief-ico">${icon[i.kind] || icon.event}</span>
        <span class="brief-title">${grEsc(i.title)}${i.where ? `<span class="muted"> · ${grEsc(i.where)}</span>` : ''}</span>
        ${i.leave ? `<span class="brief-leave" title="${i.travel_min} min by bike from ${grEsc(i.from || '')}">leave ${grEsc(i.leave)}</span>` : ''}
        ${i.clash ? `<span class="brief-clash">&#9888; ${grEsc(i.clash)}</span>` : ''}</div>`).join('')}</div>
    ${b.lines.length ? `<div class="brief-lines">${b.lines.map(l => `<span>${l.icon} ${grEsc(l.text)}</span>`).join('')}</div>` : ''}`;
}

// ── Fuelling: Cronometer food vs training (fuelling.py) — Today line and Body card ──
async function loadFuelling() {
  const line = document.getElementById('fuelLine'), card = document.getElementById('fuelCard');
  const r = await (await fetch('/api/fuelling?days=14')).json();
  if (!r.connected) { if (line) line.style.display = 'none'; if (card) card.style.display = 'none'; return; }
  const y = r.yesterday;
  if (line && y) {
    line.style.display = '';
    line.className = 'fuel-line' + (y.under ? ' under' : '');
    line.innerHTML = `&#127860; Yesterday ${y.kcal.toLocaleString()} kcal (target ${y.kcal_target.toLocaleString()}) · carbs ${y.carbs_gkg} g/kg`
      + ` (target ${y.carbs_target} for a ${grEsc(y.label)}) · protein ${y.protein_gkg} g/kg`;
  }
  if (!card) return;
  card.style.display = '';
  const days = r.days || [];
  const logged = days.filter(d => d.eaten && !d.today);
  const under = logged.filter(d => d.under).length;
  document.getElementById('fuelSub').textContent = logged.length
    ? `${logged.length} days logged · ${under} training day${under === 1 ? '' : 's'} short on carbs` : 'No food logged in Cronometer yet';
  const bar = (pct) => `<span class="fuel-bar"><span style="width:${Math.min(pct || 0, 130) / 1.3}%"></span><i style="left:${100 / 1.3}%"></i></span>`;
  document.getElementById('fuelBody').innerHTML = `<div class="fuel-rows">${days.slice().reverse().map(d => {
    const t = d.target || {};
    return `<div class="fuel-row${d.under ? ' under' : ''}">
      <span class="fuel-day">${grDate(d.date)}${d.today ? ' · so far' : ''}<span class="muted">${grEsc(t.label || '')}${(t.what || []).length ? ' · ' + grEsc(t.what.join(', ')) : ''}</span>
        ${t.cut ? `<span class="fuel-cut" title="${grEsc((t.notes || []).join(' '))}">${grEsc(t.cut)}${t.fibre_max_g && d.eaten ? ` · fibre ${Math.round(d.eaten.fibre_g || 0)}/${t.fibre_max_g} g · salt ${Math.round(d.eaten.sodium_mg || 0)}/${t.sodium_max_mg} mg` : ''}${t.water_l ? ` · water ${t.water_l} L` : ''}</span>` : ''}</span>
      ${d.eaten ? `<span class="fuel-metric">${Math.round(d.eaten.kcal).toLocaleString()} <small>/ ${(t.kcal || 0).toLocaleString()} kcal</small>${bar(d.kcal_pct)}</span>
      <span class="fuel-metric">${d.carbs_gkg} <small>/ ${t.carbs_gkg} g/kg carbs</small>${bar(d.carbs_pct)}</span>
      <span class="fuel-metric">${d.protein_gkg} <small>g/kg protein</small></span>` : '<span class="muted">nothing logged</span>'}
    </div>`; }).join('')}</div>`;
}

// ── Recovery: "consider swapping" when sleep / HRV / load look poor (recovery.py) ──
async function loadRecovery() {
  const card = document.getElementById('recoveryCard');
  const r = await (await fetch('/api/recovery')).json();
  const p = r.prompt;
  if (!p) { card.style.display = 'none'; return; }
  card.style.display = '';
  const travel = p.kind === 'travel';
  card.classList.toggle('travel', travel);
  card.innerHTML = `<div class="eyebrow">${travel ? '&#128646; Travel day' : 'Consider swapping'} · ${grEsc(p.when)}</div>
    <div class="recovery-why">${p.moved ? grEsc(p.text) + ' — ' + p.reasons.map(grEsc).join('; ') + '.'
      : `<strong>${grEsc(p.planned)}</strong> planned ${grEsc(p.when)}, but: ${p.reasons.map(grEsc).join('; ')}.`}</div>
    <div class="recovery-opts">${p.options.map(o => `<button class="btn btn-ghost btn-sm" onclick="acceptRecovery('${p.day}','${o.id}')"
        title="${grEsc(o.detail)}">${grEsc(o.label)}<span class="muted"> · ${grEsc(o.detail)}</span></button>`).join('')}
      ${travel ? '' : `<button class="btn btn-ghost btn-sm muted" onclick="acceptRecovery('${p.day}','dismiss')">Not ${grEsc(p.when)}</button>`}</div>`;
}

async function acceptRecovery(day, option) {
  const card = document.getElementById('recoveryCard');
  card.querySelectorAll('button').forEach(b => b.disabled = true);
  const r = await (await fetch('/api/recovery', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({day, option})})).json();
  if (!r.ok) { card.querySelector('.recovery-why').textContent = r.error || 'Could not change the plan'; return; }
  if (!['dismiss', 'travel_keep'].includes(option) && typeof grRefresh === 'function') { _curWeek = null; grRefresh(); }
  else loadRecovery();
}

// ── Init ──────────────────────────────────────────────────────────────────────
// This script is shared by Today, Progress and Body. Each loader only runs when
// its card is on the current page (including indirect calls like refreshBody()).
const GR_LOADERS = {
  loadBriefing: 'briefingCard', loadPending: 'pendingCard', loadReadiness: 'rdScore', loadRecovery: 'recoveryCard', loadTodayPlan: 'todayPlan', loadWeek: 'weekStrip',
  loadSleep: 'sleepCard', loadInjuries: 'injuryCard', loadBalance: 'balanceCard',
  loadPeriodStats: 'statsGrid', loadSummary: 'summaryText', loadMarathon: 'marathonCard',
};
for (const [name, id] of Object.entries(GR_LOADERS)) {
  const fn = window[name];
  window[name] = function (...args) { return document.getElementById(id) ? fn.apply(this, args) : undefined; };
}
Object.keys(GR_LOADERS).forEach(name => window[name]());
if (document.getElementById('weightCard') || document.getElementById('weekStrip')) loadWeight();
if (document.getElementById('fuelLine') || document.getElementById('fuelCard')) loadFuelling();
// Called by the on-load sync when nothing new needs a full reload (wellness, calendar)
function grRefresh() {
  Object.keys(GR_LOADERS).forEach(name => window[name]());
  if (document.getElementById('weightCard') || document.getElementById('weekStrip')) loadWeight();
  if (document.getElementById('fuelLine') || document.getElementById('fuelCard')) loadFuelling();
  if (document.getElementById('recentRuns')) loadRecentRunsForDashboard();
}
