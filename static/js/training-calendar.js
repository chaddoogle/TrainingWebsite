// Extracted from templates/training.html — page script for /training.
// Only loaded when outlook_connected (see the template).
const HOUR_PX = 60, CAL_START = 6, CAL_END = 23, TOTAL_H = CAL_END - CAL_START;
// Calendar palette: separate from the app theme so every event type gets its own colour.
const CAL_LIGHT = document.documentElement.getAttribute('data-theme') === 'light';
const CAL_TYPE_COLORS = CAL_LIGHT
  ? {done:'#0a7fd6', planned:'#5b6f88', locked:'#d92d3f', muaythai:'#d92d3f', kickboxing:'#0e9f6e', gym:'#6a4fe0', event:'#a07800', travel:'#0e7490', fuel:'#b45309', study:'#4338ca'}
  : {done:'#2aa7ff', planned:'#7f93ad', locked:'#ff5c6c', muaythai:'#ff5c6c', kickboxing:'#34d399', gym:'#b18cff', event:'#ffd166', travel:'#22d3ee', fuel:'#f59e0b', study:'#818cf8'};
// A 2nd (3rd…) class calendar of the same kind (e.g. LFF beside EUMT) gets its own colour
const EXTRA_CAL_COLORS = CAL_LIGHT ? ['#c026d3', '#0f766e', '#4d7c0f'] : ['#e879f9', '#2dd4bf', '#a3e635'];
const CAL_TYPE_LABELS = {done:'Completed run', planned:'Planned run', locked:'Muay Thai', muaythai:'Muay Thai',
                         kickboxing:'Kickboxing', gym:'Gym', event:'Race / fight', travel:'Train', fuel:'Meal', study:'Study'};
const COLOR_PALETTE = CAL_LIGHT
  ? ['#a16207','#475569','#9d174d','#4d7c0f','#57534e','#1e40af','#7c2d12','#0f766e']
  : ['#fbbf24','#cbd5e1','#f472b6','#a3e635','#d6d3d1','#93c5fd','#fdba74','#2dd4bf'];
const CAL_COLOR_MAP = {};
let _colorIdx = 0;

function getCalColor(key) {
  if (!key || key === '') key = 'Other';
  if (key.startsWith('cal:')) {
    if (!CAL_COLOR_MAP[key]) CAL_COLOR_MAP[key] = EXTRA_CAL_COLORS[Object.keys(CAL_COLOR_MAP).filter(k => k.startsWith('cal:')).length % EXTRA_CAL_COLORS.length];
    return CAL_COLOR_MAP[key];
  }
  if (key === 'running') return CAL_TYPE_COLORS.done;
  if (CAL_TYPE_COLORS[key]) return CAL_TYPE_COLORS[key];
  if (!CAL_COLOR_MAP[key]) { CAL_COLOR_MAP[key] = COLOR_PALETTE[_colorIdx % COLOR_PALETTE.length]; _colorIdx++; }
  return CAL_COLOR_MAP[key];
}

// Which legend/colour bucket an Outlook event belongs to
function eventColorKey(ev) {
  if ((ev.categories || []).includes('George Runs Gym')) return 'gym';
  if ((ev.categories || []).includes('George Runs Travel')) return 'travel';
  if ((ev.categories || []).includes('George Runs Fuel')) return 'fuel';
  if ((ev.categories || []).includes('George Runs Study')) return 'study';
  if (ev._activity || actByEventId[ev.id] || (ev.subject || '').startsWith('✅')) return 'done';
  if (isRunEvent(ev) && (sessionKinds[ev._calendar] || isLockedCalendar(ev._calendar))) return 'planned';
  if (sessionKinds[ev._calendar]) {
    const k = sessionKinds[ev._calendar];
    const first = Object.keys(sessionKinds).filter(c => sessionKinds[c] === k).sort()[0];   // e.g. EUMT for Muay Thai
    return ev._calendar === first ? k : 'cal:' + ev._calendar;
  }
  if (isLockedCalendar(ev._calendar)) return 'muaythai';
  if (/^[🏁🥊]/u.test(ev.subject || '') && ev.isAllDay) return 'event';
  if (isRunEvent(ev)) return 'planned';
  return ev._calendar || 'Other';
}

function weekMonday(date) {
  const d = new Date(date); d.setHours(0,0,0,0);
  const dow = d.getDay(); d.setDate(d.getDate()-(dow===0?6:dow-1)); return d;
}

let currentWeekStart = weekMonday(new Date());
function isoDate(d) { return d.toISOString().slice(0,10); }

function fmtWeekLabel(start) {
  const end = new Date(start); end.setDate(end.getDate()+6);
  if (start.getMonth() === end.getMonth())
    return `${start.toLocaleDateString('en-GB',{day:'numeric',month:'short'})} – ${end.getDate()} ${end.toLocaleDateString('en-GB',{month:'short',year:'numeric'})}`;
  return `${start.toLocaleDateString('en-GB',{day:'numeric',month:'short'})} – ${end.toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})}`;
}

function shiftWeek(delta) { currentWeekStart = new Date(currentWeekStart); currentWeekStart.setDate(currentWeekStart.getDate()+delta*7); loadWeekView(); }
function goToToday() { currentWeekStart = weekMonday(new Date()); loadWeekView(); }

async function loadWeekView() {
  const startStr = isoDate(currentWeekStart);
  document.getElementById('weekLabel').textContent = fmtWeekLabel(currentWeekStart);
  try {
    const res = await fetch(`/api/calendar/week?start=${startStr}`);
    const data = await res.json();
    weekSessions = data.sessions || {};
    sessionCalendars = data.session_calendars || [];
    sessionKinds = data.session_kinds || {};
    kindInfo = data.kinds || kindInfo;
    renderWeek(data.events||[], data.activities||[]);
  } catch(e) { console.error('Week load error',e); }
}

let actByEventId = {}, weekSessions = {}, sessionCalendars = [], sessionKinds = {}, kindInfo = {};
function kindIcon(ev) { const k = sessionKinds[ev._calendar] || 'muaythai'; return (kindInfo[k] || {}).icon || '🥊'; }
// Runs in session calendars (e.g. "Muay Thai Run 5k") are runs, not sessions
function isSessionEvent(ev) {
  return (sessionCalendars.includes(ev._calendar) || isLockedCalendar(ev._calendar)) && !RUN_PATTERN.test(ev.subject || '');
}
function sessionState(ev) {
  const s = weekSessions[ev.id] || {};
  const attended = s.attended != null ? s.attended : (s.assumed_attended != null ? (s.assumed_attended ? 1 : 0) : null);
  const rating = s.rating != null ? s.rating : s.assumed_rating;
  return {s, attended, rating, confirmed: s.attended != null, rated: s.rating != null};
}
function addMinutes(dateStr, hhmm, sec) {
  const d = new Date(`${dateStr}T${hhmm}:00`); d.setSeconds(d.getSeconds() + Math.max(sec || 0, 600));
  const pad = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:00`;
}

function renderWeek(events, activities) {
  actByEventId = {};
  for (const a of activities) if (a.outlook_event_id) actByEventId[a.outlook_event_id] = a;
  // Completed runs go in the day grid at the time they happened. Runs already
  // shown through their ✅ Outlook event aren't drawn twice; runs with no start
  // time stay in the all-day row.
  // Match runs to planned runs the same day (within 2 h) straight away, even
  // before a sync has linked them in Outlook — e.g. a 07:27 run and a 07:30 club run
  const hhmm = t => parseInt(t.slice(0, 2)) * 60 + parseInt(t.slice(3, 5));
  for (const a of activities) {
    if (a.outlook_event_id || !a.start_time) continue;
    const cands = events.filter(ev => !ev.isAllDay && !actByEventId[ev.id] && (ev.start.dateTime || '').slice(0, 10) === a.date
      && isRunEvent(ev) && !(ev.subject || '').startsWith('✅')
      && Math.abs(hhmm(ev.start.dateTime.slice(11, 16)) - hhmm(a.start_time)) <= 120);
    if (!cands.length) continue;
    cands.sort((x, y) => Math.abs(hhmm(x.start.dateTime.slice(11, 16)) - hhmm(a.start_time)) - Math.abs(hhmm(y.start.dateTime.slice(11, 16)) - hhmm(a.start_time)));
    actByEventId[cands[0].id] = a;
    a._matchedEventId = cands[0].id;
  }
  const shownEventIds = new Set(events.map(e => e.id));
  const timedRunIds = new Set();
  const runBlocks = [];
  for (const a of activities) {
    if ((a.outlook_event_id && shownEventIds.has(a.outlook_event_id)) || a._matchedEventId) { timedRunIds.add(a.id); continue; }
    if (!a.start_time) continue;
    timedRunIds.add(a.id);
    runBlocks.push({
      id: `act_${a.id}`, _activity: a, _calendar: '', isAllDay: false, categories: [],
      subject: `🏃 ${a.distance_km} km${a.name && a.name !== 'Run' ? ' · ' + a.name : ''}`,
      start: {dateTime: `${a.date}T${a.start_time.slice(0,5)}:00`},
      end: {dateTime: addMinutes(a.date, a.start_time.slice(0,5), a.duration_sec)},
    });
  }
  events = events.concat(runBlocks);
  // Planned runs (incl. Muay Thai club runs) from past days that didn't happen aren't shown
  const todayStr = isoDate(new Date());
  events = events.filter(ev => {
    const d = (ev.start && (ev.start.dateTime || ev.start.date) || '').slice(0, 10);
    const missedRun = d < todayStr && !ev._activity && !actByEventId[ev.id] && !isSessionEvent(ev)
      && isRunEvent(ev) && !(ev.subject || '').startsWith('✅');
    return !missedRun;
  });
  const today = isoDate(new Date());
  const days = [];
  for (let i = 0; i < 7; i++) {
    const d = new Date(currentWeekStart); d.setDate(d.getDate() + i); days.push(d);
  }
  const DAY_NAMES = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
  const totalPx = TOTAL_H * HOUR_PX;

  // ── Day header cells (after the fixed corner div)
  const hGrid = document.getElementById('dayHeadersGrid');
  while (hGrid.children.length > 1) hGrid.removeChild(hGrid.lastChild);
  days.forEach((d, i) => {
    const ds = isoDate(d), isToday = ds === today;
    const cell = document.createElement('div');
    cell.style.cssText = `text-align:center;padding:6px 2px;font-size:0.82rem;border-left:1px solid var(--border);font-weight:${isToday?700:400};color:${isToday?'var(--accent)':'var(--text-muted)'};`;
    cell.innerHTML = `${DAY_NAMES[i]}<span style="display:block;font-size:1rem;font-weight:${isToday?700:500};color:${isToday?'var(--accent)':'var(--text)'}">${d.getDate()}</span>`;
    hGrid.appendChild(cell);
  });

  // ── All-day row cells (after the fixed "all day" label div)
  const adGrid = document.getElementById('allDayGrid');
  while (adGrid.children.length > 1) adGrid.removeChild(adGrid.lastChild);
  days.forEach(d => {
    const ds = isoDate(d);
    const acts = activities.filter(a => a.date === ds && !timedRunIds.has(a.id));
    const ods  = events.filter(e => e.isAllDay && (e.start.date === ds || (e.start.dateTime||'').slice(0,10) === ds));
    const cell = document.createElement('div');
    cell.style.cssText = 'border-left:1px solid var(--border);padding:2px;min-height:28px;overflow:hidden;min-width:0;';
    for (const a of acts) {
      const c = getCalColor('running');
      const chip = document.createElement('div');
      chip.title = `${a.name} — click to edit`;
      chip.style.cssText = `background:${c}22;border-left:2px solid ${c};color:${c};padding:1px 4px;border-radius:3px;font-size:0.68rem;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-bottom:1px;cursor:pointer;`;
      chip.textContent = `🏃 ${a.distance_km}km${a.outlook_event_id ? ' ✓' : ''}`;
      chip.addEventListener('click', e => { e.stopPropagation(); openActivityOverlay(a, chip); });
      cell.appendChild(chip);
    }
    for (const e of ods) {
      const c = getCalColor(eventColorKey(e));
      cell.insertAdjacentHTML('beforeend', `<div title="${escHtml(e.subject)}" style="background:${c}22;border-left:2px solid ${c};color:${c};padding:1px 4px;border-radius:3px;font-size:0.68rem;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-bottom:1px;">${escHtml(e.subject)}</div>`);
    }
    adGrid.appendChild(cell);
  });

  // ── Build timed-event lists per day, compute pixel positions
  const timedByDay = Array.from({length:7}, () => []);
  for (const ev of events) {
    if (ev.isAllDay) continue;
    const dtStr = ev.start.dateTime; if (!dtStr) continue;
    const dayIdx = days.findIndex(d => isoDate(d) === dtStr.slice(0,10));
    if (dayIdx < 0) continue;
    let sh = parseInt(dtStr.slice(11,13)), sm = parseInt(dtStr.slice(14,16));
    const endStr = ev.end?.dateTime || dtStr;
    const eh = parseInt(endStr.slice(11,13)), em = parseInt(endStr.slice(14,16));
    let dur = Math.max((eh*60+em) - (sh*60+sm), 20);
    if (isLockedCalendar(ev._calendar) && isRunEvent(ev) && clubRunMinutes(ev)) dur = Math.max(clubRunMinutes(ev), 20);
    // Completed runs are drawn for the time you actually ran, not the planned slot
    const ranAct = actByEventId[ev.id] || ev._activity;
    if (ranAct && ranAct.start_time && ranAct.duration_sec) {
      sh = parseInt(ranAct.start_time.slice(0,2)); sm = parseInt(ranAct.start_time.slice(3,5));
      dur = Math.max(Math.round(ranAct.duration_sec / 60), 20);
    }
    ev._top    = Math.max((sh - CAL_START) * HOUR_PX + (sm / 60) * HOUR_PX, 0);
    ev._height = Math.max((dur / 60) * HOUR_PX, 20);
    ev._startLabel = `${String(sh).padStart(2,'0')}:${String(sm).padStart(2,'0')}`;
    timedByDay[dayIdx].push(ev);
  }
  for (let i = 0; i < 7; i++) layoutOverlaps(timedByDay[i]);

  // ── Fill time grid: time-labels col then 7 day cols
  const tGrid = document.getElementById('calTimeGrid');
  tGrid.innerHTML = '';

  // Time-labels column
  const tlCol = document.createElement('div');
  tlCol.style.cssText = `position:relative;height:${totalPx}px;`;
  for (let h = CAL_START; h < CAL_END; h++) {
    const lbl = document.createElement('div');
    lbl.style.cssText = `position:absolute;top:${(h-CAL_START)*HOUR_PX}px;right:4px;font-size:0.65rem;color:var(--text-muted);transform:translateY(-50%);user-select:none;white-space:nowrap;`;
    lbl.textContent = `${String(h).padStart(2,'0')}:00`;
    tlCol.appendChild(lbl);
  }
  tGrid.appendChild(tlCol);

  // 7 day columns — position:relative so absolute children stay inside
  for (let i = 0; i < 7; i++) {
    const ds = isoDate(days[i]), isToday = ds === today;
    const col = document.createElement('div');
    col.style.cssText = `position:relative;height:${totalPx}px;border-left:1px solid var(--border);min-width:0;overflow:hidden;`;

    // Today background behind everything (z-index:0)
    if (isToday) {
      const bg = document.createElement('div');
      bg.style.cssText = `position:absolute;inset:0;background:${CAL_TYPE_COLORS.done}0d;pointer-events:none;z-index:0;`;
      col.appendChild(bg);
    }

    // Hour and half-hour lines (z-index:0)
    for (let h = 0; h < TOTAL_H; h++) {
      const l1 = document.createElement('div');
      l1.style.cssText = `position:absolute;top:${h*HOUR_PX}px;left:0;right:0;border-top:1px solid var(--border);opacity:0.35;pointer-events:none;z-index:0;`;
      col.appendChild(l1);
      const l2 = document.createElement('div');
      l2.style.cssText = `position:absolute;top:${h*HOUR_PX+30}px;left:0;right:0;border-top:1px dashed var(--border);opacity:0.2;pointer-events:none;z-index:0;`;
      col.appendChild(l2);
    }

    // Events — z-index:2, contained within col via overflow:hidden
    for (const ev of timedByDay[i]) {
      const colorKey = eventColorKey(ev);
      const c   = getCalColor(colorKey);
      const lp  = ev._col_left  || 0;
      const wp  = ev._col_width || 100;
      const div = document.createElement('div');
      div.title = `${ev.subject} (${ev._startLabel}${ev._calendar ? ' · '+ev._calendar : ''})`;
      div.style.cssText = `position:absolute;top:${ev._top}px;height:${ev._height}px;`
        + `left:calc(${lp}% + 1px);width:calc(${wp}% - 2px);`
        + `background:${c}22;border-left:3px ${colorKey === 'planned' ? 'dashed' : 'solid'} ${c};border-radius:3px;`
        + `overflow:hidden;padding:2px 4px;box-sizing:border-box;cursor:default;z-index:2;`;
      const doneAct = actByEventId[ev.id] || ev._activity;
      const isSession = !doneAct && isSessionEvent(ev);
      const isRun = !doneAct && !isSession && isRunEvent(ev);
      const locked = isRun && (isLockedCalendar(ev._calendar) || sessionCalendars.includes(ev._calendar));
      let badge = doneAct ? ' ✎' : isRun ? (locked ? ' 🔒' : ' ▾') : '';
      if (isSession) {
        const st = sessionState(ev), past = ev.start.dateTime.slice(0,10) <= isoDate(new Date());
        badge = !past ? '' : st.attended === 0 ? ' ✗' : st.attended === 1
          ? ` ✓${st.rating != null ? ' ' + Math.round(st.rating) + '/10' : ''}` : ' ?';
        if (past && !st.confirmed) badge = badge.replace('✓', '✓?');
        if (st.attended === 0) { div.style.opacity = '0.45'; div.style.textDecoration = 'line-through'; }
      }
      // Completed runs always get a readable title, even if the Outlook event has none
      let title = ev.subject || '';
      if (doneAct) {
        const base = (ev._activity ? '' : (ev.subject || '').replace(/^✅\s*/, '').split(' – ')[0]) || doneAct.name || 'Run';
        title = `✅ ${base} · ${doneAct.distance_km} km`;
        if (!ev._activity) badge = ' ✎';
      } else if (!title) {
        title = ev._calendar || 'Event';
      }
      const timeLine = doneAct && doneAct.duration_sec
        ? `${doneAct.start_time ? doneAct.start_time.slice(0,5) : ev._startLabel} · ${fmtDurationC(doneAct.duration_sec)}`
        : ev._startLabel;
      div.title = `${title} (${timeLine}${ev._calendar ? ' · ' + ev._calendar : ''})`;
      div.innerHTML = `<div style="font-size:0.7rem;font-weight:600;color:${c};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escHtml(title)}${badge}</div>`
        + `<div style="font-size:0.62rem;color:${c};opacity:0.8;">${escHtml(timeLine)}</div>`;
      if (isSession) {
        div.style.cursor = 'pointer';
        div.addEventListener('click', e => { e.stopPropagation(); openSessionOverlay(ev, div); });
      } else if (doneAct) {
        div.style.cursor = 'pointer';
        div.addEventListener('click', e => { e.stopPropagation(); openActivityOverlay(doneAct, div); });
      } else if (isRun) {
        div.style.cursor = 'pointer';
        div.addEventListener('click', e => { e.stopPropagation(); openRunOverlay(ev, div); });
      }
      col.appendChild(div);
    }
    tGrid.appendChild(col);
  }

  updateLegend(events, activities);
  // Scroll to 7am only when showing a different week, so saving from a panel doesn't jump
  const scrollEl = document.getElementById('calScrollArea');
  const weekKey = isoDate(currentWeekStart);
  if (scrollEl && renderWeek._lastWeek !== weekKey) {
    renderWeek._lastWeek = weekKey;
    _ignoreScrollClose = true; scrollEl.scrollTop = 1 * HOUR_PX;
    setTimeout(() => { _ignoreScrollClose = false; }, 50);
  }
}

// Assign side-by-side columns for overlapping events within a single day.
// Result: each event gets _col_left (% from left edge) and _col_width (% of day col).
function layoutOverlaps(events) {
  if (!events.length) return;
  events.sort((a, b) => a._top - b._top);

  // Greedy: place each event in the first available column
  const colBottoms = []; // bottom-px of last event placed in each column
  events.forEach(ev => {
    let col = colBottoms.findIndex(bottom => ev._top >= bottom);
    if (col === -1) { col = colBottoms.length; colBottoms.push(0); }
    ev._colIdx   = col;
    colBottoms[col] = ev._top + ev._height;
  });

  const nCols = colBottoms.length || 1;
  events.forEach(ev => {
    ev._col_left  = ((ev._colIdx || 0) / nCols) * 100;
    ev._col_width = 100 / nCols;
  });
}

function updateLegend(events,activities) {
  const seen=new Set();
  if(activities.length)seen.add('done');
  for(const ev of events)seen.add(eventColorKey(ev));
  const el=document.getElementById('calLegend');if(!seen.size){el.innerHTML='';return;}
  const order=['done','planned','muaythai','kickboxing','gym','event'];
  const keys=[...seen].sort((a,b)=>(order.indexOf(a)+1||99)-(order.indexOf(b)+1||99));
  el.innerHTML=keys.map(name=>{const c=getCalColor(name),label=CAL_TYPE_LABELS[name]||(name.startsWith('cal:')?name.slice(4):name)||'Other';return`<div style="display:flex;align-items:center;gap:0.3rem;"><div style="width:10px;height:10px;border-radius:2px;background:${c};flex-shrink:0;"></div><span style="color:var(--text-muted);">${escHtml(label)}</span></div>`;}).join('');
}

// Add-to-calendar helpers
let calSuggestions=[];
async function loadCalSuggestions(){
  const res=await fetch('/api/suggestions');
  calSuggestions=(await res.json()).suggestions||[];
}

// ── Run-session overlay ─────────────────────────────────────────
const RUN_PATTERN = /\b(run|runs|running|jog|jogging|parkrun|tempo|intervals?|fartlek|strides|hill repeats?|long run|easy run|recovery run|sprints?|sprinting)\b/i;
const LOCKED_PATTERN = /muay\s*thai|\beumt\b/i;

function isRunEvent(ev) {
  const cats = ev.categories || [];
  if (['George Runs Gym', 'George Runs Fuel', 'George Runs Travel', 'George Runs Study'].some(c => cats.includes(c))) return false;   // the app's other events
  return RUN_PATTERN.test(ev.subject || '') || cats.includes('George Runs');
}
function isLockedCalendar(name) { return LOCKED_PATTERN.test(name || '') || !!(sessionKinds && sessionKinds[name]); }

function sugDurationMin(s) {
  if (s.time_based && s.duration_min) return s.duration_min;
  return (s.pace_sec_km && s.distance_km) ? Math.round(s.distance_km * s.pace_sec_km / 60) : (s.duration_min || null);
}

// Club runs in a locked session calendar (e.g. "Muay Thai Run 5k") can't be
// changed in Outlook, so they're drawn for the time the run takes: 6 min/km,
// i.e. a 5k is 30 minutes.
const CLUB_RUN_SEC_PER_KM = 360;
function clubRunMinutes(ev) {
  const m = (ev.subject || '').match(/(\d+(?:\.\d+)?)\s*k(?:m)?\b/i);
  return m ? Math.round(parseFloat(m[1]) * CLUB_RUN_SEC_PER_KM / 60) : null;
}

// The session type a run event was set to, from its title ("🏃 Tempo Run – 8 km")
function currentRunType(ev) {
  const m = (ev.subject || '').match(/^🏃\s*(.+?)(?:\s+–\s+[\d.]+\s*km)?$/);
  return m ? m[1].trim() : null;
}
function sugLabel(s) {
  return [s.type, s.distance_km ? `${s.distance_km} km` : null, s.duration_min ? `~${s.duration_min} min` : null]
    .filter(Boolean).join(' · ');
}

let overlayEvent = null;
const sugByDate = {};   // date -> {suggestions, context}

async function suggestionsFor(dateStr) {
  if (!sugByDate[dateStr]) {
    sugByDate[dateStr] = fetch(`/api/suggestions?date=${dateStr}`).then(r => r.json())
      .catch(() => ({suggestions: calSuggestions, context: {notes: []}}));
  }
  return sugByDate[dateStr];
}

let overlaySuggestions = [];
async function openRunOverlay(ev, anchorEl) {
  overlayEvent = ev; overlayActivity = null;
  const box = document.getElementById('runOverlay');
  const dateStr = ev.start.dateTime.slice(0, 10);
  if (!isLockedCalendar(ev._calendar)) {
    box.innerHTML = '<div class="muted" style="font-size:0.85rem;">Loading suggestions…</div>';
    box.style.display = 'block'; positionOverlay(box, anchorEl);
    const data = await suggestionsFor(dateStr);
    if (overlayEvent !== ev) return;   // closed or another event opened meanwhile
    overlaySuggestions = data.suggestions || [];
    overlayNotes = (data.context && data.context.notes) || [];
  }
  const locked = isLockedCalendar(ev._calendar);
  const slotMin = ev.end?.dateTime ? Math.round((new Date(ev.end.dateTime.slice(0,19)+'Z') - new Date(ev.start.dateTime.slice(0,19)+'Z')) / 60000) : null;
  let html = `<div style="display:flex;justify-content:space-between;align-items:start;gap:0.5rem;margin-bottom:0.6rem;">
      <div><div style="font-weight:600;font-size:0.9rem;">${escHtml(ev.subject)}</div>
      <div style="font-size:0.75rem;color:var(--text-muted);">${ev._startLabel}${slotMin ? ` · ${slotMin} min slot` : ''}${ev._calendar ? ' · '+escHtml(ev._calendar) : ''}</div></div>
      <button class="btn btn-ghost" style="padding:0 0.4rem;font-size:1rem;line-height:1.4;" onclick="closeRunOverlay()">×</button></div>`;
  if (locked) {
    html += `<div style="font-size:0.82rem;color:var(--text-muted);padding:0.5rem 0.6rem;background:var(--surface-2);border-radius:6px;">🔒 This run is in your ${escHtml(ev._calendar || 'Muay Thai')} calendar, so it can't be changed — it still counts as one of your runs.</div>`;
  } else if (!overlaySuggestions.length) {
    html += `<div style="font-size:0.82rem;color:var(--text-muted);">No suggested sessions yet — log a few runs first.</div>`;
  } else {
    if (overlayNotes.length) html += `<div class="chip" style="margin-bottom:0.5rem;">Adjusted: ${escHtml(overlayNotes.join('; '))}</div>`;
    const cur = currentRunType(ev);
    if (cur) html += `<div style="font-size:0.78rem;margin-bottom:0.4rem;">Currently: <strong>${escHtml(cur)}</strong> — pick another to change it.</div>`;
    html += `<label style="font-size:0.75rem;color:var(--text-muted);display:block;margin-bottom:0.25rem;">${cur ? 'Change to' : 'Suggested session'}</label>
      <select id="overlaySugSelect" style="width:100%;background:var(--surface-2);border:1px solid var(--border);border-radius:6px;padding:0.4rem 0.5rem;color:var(--text);font-size:0.85rem;margin-bottom:0.5rem;">`
      + (() => {
          // Group options by intensity so it's easy to pick easy vs hard
          const groups = {};
          overlaySuggestions.forEach((s, i) => { (groups[s.intensity || 'Other'] = groups[s.intensity || 'Other'] || []).push([s, i]); });
          const order = ['Very easy', 'Easy', 'Moderate', 'Hard', 'Very hard', 'Other'];
          return order.filter(g => groups[g]).map(g => `<optgroup label="${g}">`
            + groups[g].map(([s, i]) => `<option value="${i}">${s.icon||'🏃'} ${escHtml(sugLabel(s))}</option>`).join('')
            + '</optgroup>').join('');
        })()
      + `</select><div id="overlaySugDesc" style="font-size:0.78rem;color:var(--text-muted);margin-bottom:0.6rem;"></div>
      <button id="overlayApplyBtn" class="btn btn-primary" style="width:100%;padding:0.4rem;font-size:0.85rem;" onclick="applyRunSuggestion()">${currentRunType(ev) ? 'Change session' : 'Use this session'}</button>`;
  }
  box.innerHTML = html;
  box.style.display = 'block';

  const sel = document.getElementById('overlaySugSelect');
  if (sel) {
    const cur = currentRunType(ev);
    const idx = cur ? overlaySuggestions.findIndex(s => s.type === cur) : -1;
    if (idx >= 0) sel.value = String(idx);
    sel.addEventListener('change', () => showSugDesc(slotMin)); showSugDesc(slotMin);
  }

  positionOverlay(box, anchorEl);
}

function positionOverlay(box, anchorEl) {
  const r = anchorEl.getBoundingClientRect(), bw = box.offsetWidth, bh = box.offsetHeight;
  let left = r.right + 8; if (left + bw > window.innerWidth - 8) left = Math.max(8, r.left - bw - 8);
  const top = Math.min(Math.max(8, r.top), window.innerHeight - bh - 8);
  box.style.left = left + 'px'; box.style.top = top + 'px';
}

function secToHms(sec) {
  sec = Math.round(sec || 0); const h = Math.floor(sec/3600), m = Math.floor((sec%3600)/60), s = sec%60;
  return h ? `${h}:${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}` : `${m}:${String(s).padStart(2,'0')}`;
}
function hmsToSec(str) {
  const parts = String(str).trim().split(':').map(Number);
  if (parts.some(isNaN) || !parts.length) return null;
  return parts.reduce((acc, p) => acc * 60 + p, 0);
}

let overlayActivity = null;
function openActivityOverlay(act, anchorEl) {
  overlayEvent = null; overlayActivity = act;
  const box = document.getElementById('runOverlay');
  const inp = 'width:100%;background:var(--surface-2);border:1px solid var(--border);border-radius:6px;padding:0.35rem 0.5rem;color:var(--text);font-size:0.85rem;box-sizing:border-box;';
  const lbl = 'font-size:0.72rem;color:var(--text-muted);display:block;margin:0.4rem 0 0.15rem;';
  box.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:start;gap:0.5rem;">
      <div style="font-weight:600;font-size:0.9rem;">Edit run</div>
      <button class="btn btn-ghost" style="padding:0 0.4rem;font-size:1rem;line-height:1.4;" onclick="closeRunOverlay()">×</button></div>
    <label style="${lbl}">Name</label><input id="eaName" style="${inp}" value="${escHtml(act.name)}">
    <div style="display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0 0.5rem;">
      <div><label style="${lbl}">Date</label><input id="eaDate" type="date" style="${inp}" value="${act.date}"></div>
      <div><label style="${lbl}">Start time</label><input id="eaStart" type="time" style="${inp}" value="${act.start_time||''}"></div>
      <div><label style="${lbl}">Distance (km)</label><input id="eaDist" type="number" step="0.01" min="0" style="${inp}" value="${act.distance_km}"></div>
      <div><label style="${lbl}">Time (h:mm:ss)</label><input id="eaDur" style="${inp}" value="${secToHms(act.duration_sec)}"></div>
      <div><label style="${lbl}">Elevation (m)</label><input id="eaElev" type="number" step="1" min="0" style="${inp}" value="${act.elevation_m||0}"></div>
    </div>
    <div style="font-size:0.72rem;color:var(--text-muted);margin-top:0.5rem;">${act.outlook_event_id ? 'Changes also update the Outlook event.' : 'Not linked to an Outlook event yet.'}</div>
    <button id="eaSave" class="btn btn-primary" style="width:100%;padding:0.4rem;font-size:0.85rem;margin-top:0.6rem;" onclick="saveActivityEdit()">Save</button>`;
  box.style.display = 'block';
  positionOverlay(box, anchorEl);
}

async function saveActivityEdit() {
  const act = overlayActivity; if (!act) return;
  const btn = document.getElementById('eaSave');
  const duration_sec = hmsToSec(document.getElementById('eaDur').value);
  if (!duration_sec) { btn.textContent = 'Time must look like 42:10'; btn.style.background = 'var(--danger)'; return; }
  btn.disabled = true; btn.textContent = 'Saving...';
  const body = {
    name: document.getElementById('eaName').value,
    date: document.getElementById('eaDate').value,
    start_time: document.getElementById('eaStart').value || null,
    distance_km: parseFloat(document.getElementById('eaDist').value),
    duration_sec,
    elevation_m: parseFloat(document.getElementById('eaElev').value) || 0,
  };
  try {
    const res = await fetch(`/api/activities/${act.id}`, {method:'PATCH', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
    const data = await res.json();
    if (data.ok && data.calendar !== 'error') { closeRunOverlay(); loadWeekView(); }
    else { btn.disabled = false; btn.textContent = data.error || 'Error'; btn.style.background = 'var(--danger)'; }
  } catch { btn.disabled = false; btn.textContent = 'Error'; btn.style.background = 'var(--danger)'; }
}

// ── Muay Thai / kickboxing session overlay ──────────────────────
let overlaySession = null, overlaySessionAnchor = null;
function openSessionOverlay(ev, anchorEl) {
  overlayEvent = null; overlayActivity = null; overlaySession = ev; overlaySessionAnchor = anchorEl;
  renderSessionOverlay();
  positionOverlay(document.getElementById('runOverlay'), anchorEl);
}

function renderSessionOverlay() {
  const ev = overlaySession; if (!ev) return;
  const box = document.getElementById('runOverlay');
  const start = ev.start.dateTime, end = ev.end?.dateTime || start;
  const mins = Math.round((new Date(end.slice(0,19)+'Z') - new Date(start.slice(0,19)+'Z')) / 60000);
  const past = start.slice(0,10) <= isoDate(new Date());
  const st = sessionState(ev);
  const btn = (on, extra='') => `padding:0.35rem 0.6rem;font-size:0.82rem;border-radius:6px;cursor:pointer;border:1px solid ${on ? 'var(--accent)' : 'var(--border)'};background:${on ? 'var(--accent-dim)' : 'var(--surface-2)'};color:${on ? 'var(--accent)' : 'var(--text)'};${extra}`;
  let html = `<div style="display:flex;justify-content:space-between;align-items:start;gap:0.5rem;margin-bottom:0.6rem;">
      <div><div style="font-weight:600;font-size:0.9rem;">${kindIcon(ev)} ${escHtml(ev.subject)}</div>
      <div style="font-size:0.75rem;color:var(--text-muted);">${fmtShortDate(start.slice(0,10))} · ${start.slice(11,16)} · ${mins} min · ${escHtml(ev._calendar||'')}</div></div>
      <button class="btn btn-ghost" style="padding:0 0.4rem;font-size:1rem;line-height:1.4;" onclick="closeRunOverlay()">×</button></div>`;
  if (!past) {
    html += `<div style="font-size:0.82rem;color:var(--text-muted);padding:0.5rem 0.6rem;background:var(--surface-2);border-radius:6px;">Upcoming — you can log it once it's started.</div>`;
  } else {
    const assumedNote = !st.confirmed && st.attended != null ? ` <span style="color:var(--text-muted);font-weight:400;">(assumed ${st.attended ? 'yes' : 'no'})</span>` : '';
    html += `<div style="font-size:0.75rem;color:var(--text-muted);margin-bottom:0.3rem;">Did it happen?${assumedNote}</div>
      <div style="display:flex;gap:0.4rem;margin-bottom:0.75rem;">
        <button style="${btn(st.confirmed && st.attended === 1, 'flex:1;')}" onclick="saveSession({attended:true})">✓ Went</button>
        <button style="${btn(st.confirmed && st.attended === 0, 'flex:1;')}" onclick="saveSession({attended:false, rating:null})">✗ Didn't go</button>
      </div>`;
    if (st.attended !== 0) {
      const rNote = !st.rated && st.rating != null ? ` <span style="color:var(--text-muted);font-weight:400;">(assumed ${Number(st.rating).toFixed(1)})</span>` : '';
      html += `<div style="font-size:0.75rem;color:var(--text-muted);margin-bottom:0.3rem;">How hard was it?${rNote}</div>
        <div style="display:grid;grid-template-columns:repeat(10,1fr);gap:3px;margin-bottom:0.3rem;">`
        + Array.from({length:10}, (_,i) => i+1).map(n =>
            `<button style="${btn(st.rated && Math.round(st.rating) === n, 'padding:0.35rem 0;')}" onclick="saveSession({attended:true, rating:${n}})">${n}</button>`).join('')
        + `</div><div style="display:flex;justify-content:space-between;font-size:0.68rem;color:var(--text-muted);margin-bottom:0.5rem;"><span>Easy</span><span>Max effort</span></div>`;
      if (st.s.re_score != null) {
        html += `<div style="font-size:0.78rem;padding:0.4rem 0.6rem;background:var(--surface-2);border-radius:6px;">Effort ${st.s.re_score} · ${escHtml(st.s.recovery_label||'')} recovery</div>`;
      }
    }
    html += `<div id="sessSaveStatus" style="font-size:0.72rem;color:var(--text-muted);margin-top:0.4rem;min-height:1em;"></div>`;
  }
  box.innerHTML = html;
  box.style.display = 'block';
}

async function saveSession(fields) {
  const ev = overlaySession; if (!ev) return;
  const start = ev.start.dateTime, end = ev.end?.dateTime || start;
  const status = document.getElementById('sessSaveStatus');
  if (status) status.textContent = 'Saving…';
  try {
    const res = await fetch(`/api/calendar/session/${encodeURIComponent(ev.id)}`, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        account_id: ev._account_id, calendar_name: ev._calendar, title: ev.subject,
        date: start.slice(0,10), time: start.slice(11,16),
        duration_min: Math.round((new Date(end.slice(0,19)+'Z') - new Date(start.slice(0,19)+'Z')) / 60000),
        ...fields,
      }),
    });
    const data = await res.json();
    if (!data.ok) { if (status) status.textContent = data.error || 'Error'; return; }
    weekSessions[ev.id] = data.session || weekSessions[ev.id];
    for (const k in sugByDate) delete sugByDate[k];   // suggestions depend on session load
    renderSessionOverlay();
    const st2 = document.getElementById('sessSaveStatus'); if (st2) st2.textContent = '✓ Saved';
    loadWeekView();
  } catch { if (status) status.textContent = 'Error saving'; }
}

let overlayNotes = [];
function showSugDesc(slotMin) {
  const s = overlaySuggestions[document.getElementById('overlaySugSelect').value];
  const dur = sugDurationMin(s);
  const warn = dur ? ` <span style="color:var(--text-muted);">(~${dur} min — the calendar slot will be set to ${dur} min)</span>` : '';
  document.getElementById('overlaySugDesc').innerHTML = escHtml(s.description || '') + warn
    + (s.target_hr ? `<div style="margin-top:0.3rem;">♥ ${escHtml(s.target_hr)}</div>` : '');
}

function closeRunOverlay() {
  document.getElementById('runOverlay').style.display = 'none';
  overlayEvent = null; overlayActivity = null; overlaySession = null;
}

async function applyRunSuggestion() {
  const ev = overlayEvent; if (!ev) return;
  const s = overlaySuggestions[document.getElementById('overlaySugSelect').value];
  const btn = document.getElementById('overlayApplyBtn');
  btn.disabled = true; btn.textContent = 'Updating...';
  const title = `🏃 ${s.type}${s.distance_km ? ` – ${s.distance_km} km` : ''}`;
  const description = [s.description, s.target_pace && s.target_pace !== '—' ? `Target pace: ${s.target_pace}` : null,
                       s.target_hr ? `Target heart rate: ${s.target_hr}` : null,
                       ...(s.tips || []).map(t => `• ${t}`)].filter(Boolean).join('\n');
  try {
    const res = await fetch(`/api/calendar/events/${encodeURIComponent(ev.id)}`, {
      method: 'PATCH', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({account_id: ev._account_id, title, description,
                            start: ev.start.dateTime.slice(0, 16), duration_min: sugDurationMin(s)}),
    });
    const data = await res.json();
    if (data.ok) { closeRunOverlay(); loadWeekView(); }
    else { btn.textContent = data.error || 'Error'; btn.style.background = 'var(--danger)'; }
  } catch { btn.textContent = 'Error'; btn.style.background = 'var(--danger)'; }
}

document.addEventListener('click', e => {
  const box = document.getElementById('runOverlay');
  if (box && box.style.display !== 'none' && !box.contains(e.target)) closeRunOverlay();
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeRunOverlay(); });
let _ignoreScrollClose = false;
document.getElementById('calScrollArea')?.addEventListener('scroll', () => { if (!_ignoreScrollClose) closeRunOverlay(); });

// Init calendar tab
loadWeekView();
loadCalSuggestions();
