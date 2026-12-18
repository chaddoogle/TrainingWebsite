// Score → Strength: the next sessions, what to lift, how strong you are, then the log.
// The body figures, their hover boxes and the imports are strength.js's; loadStrength here replaces its page drawing.

const SS = {edit: null};
const ssE = s => grEsc(cText(s));
// One blue, lighter the stronger
Object.assign(ST_LEVEL_COLORS, {Untrained: '#33507f', Beginner: '#466ba3', Novice: '#6590c6', Intermediate: '#8db6e2', Advanced: '#bcd8f4', Elite: '#f3f8ff'});
const ssKg = kg => `${Math.round(kg * 10) / 10} kg`;
const ssSet = (kg, bw) => kg ? ssKg(kg) : bw === false ? '0 kg' : 'BW';

async function loadStrength() {
  cBust();
  const [d, w1, w2] = await Promise.all([cGet('/api/strength'), cWeek(), cWeek(cAdd(cToday(), 7))]);
  ssNext([w1, w2]);
  if (!d.lifts) { document.getElementById('ssTargets').innerHTML = '<p class="warn">Couldn\'t load your lifts. Reload the page to try again.</p>'; return; }
  stData = d;
  SS.bw = new Set(d.catalog.filter(l => l.bodyweight).map(l => l.key));
  ssTargets(d); ssLifts(d); ssMuscles(d); ssLog();
  const sel = document.querySelector('[name="lift"]'), h = d.hevy || {}, last = d.log[0];
  if (!sel.options.length) { sel.innerHTML = [...d.catalog].sort((a, b) => a.name.localeCompare(b.name)).map(l => `<option value="${l.key}">${ssE(l.name)}</option>`).join(''); ssLift(sel); }
  document.querySelectorAll('.sr-add [type="date"]').forEach(x => { x.value = x.value || cToday(); });
  const who = document.getElementById('stPerson'); who.value = who.value || d.lifter_name || '';
  document.getElementById('ssSource').textContent = `${h.connected ? 'Hevy workouts come in when you sync.' : 'Hevy workouts come in through Strava when you sync.'}${last ? ` Last one ${cFmt(last.date, {weekday: 'long', day: 'numeric', month: 'long'})}.` : ''}`;
}

// ── Next sessions: this week and next ──
function ssNext(weeks) {
  const box = document.getElementById('ssNext'), days = weeks.flatMap(w => w.days || []);
  if (!days.length) { box.innerHTML = '<p class="warn">Couldn\'t load your plan. Reload the page to try again.</p>'; return; }
  const next = days.filter(d => d.date >= cToday() && d.plan_strength && !d.plan_strength.done);
  box.innerHTML = next.map(d => { const s = d.plan_strength, t = s.gym_time || {};
    return `<article class="ss-card"><p class="ss-when"><a href="/#${d.date}">${cFmt(d.date, {weekday: 'long', day: 'numeric', month: 'long'})}</a><span>${[t.time, s.gym, `${s.duration_min} min`].filter(Boolean).map(ssE).join(', ')}</span></p>
      <h2>${ssE(cClean(s.type))}</h2>
      <ol>${(s.exercises || []).map(x => `<li><b>${ssE(x.name)}</b><span>${ssE(x.dose || '')}</span>${x.target ? `<strong>${ssE(x.target.target.text)}</strong>` : ''}</li>`).join('')}</ol>
      ${(s.gym_notes || []).length ? `<details><summary>Swapped for this gym</summary>${s.gym_notes.map(n => `<p>${ssE(n)}</p>`).join('')}</details>` : ''}</article>`; }).join('')
    || '<p class="muted">No strength session planned this week or next. You can add one from any day on Today.</p>';
}

// ── Targets: one box a lift, most recent first ──
function ssTargets(d) {
  document.getElementById('ssTargets').innerHTML = (d.targets || []).map(t => `<article class="ss-box"><h2>${ssE(t.name)}</h2><p class="ss-big">${ssE(t.target.text)}</p>
      <p class="ss-why">${ssE(t.rule[0].toUpperCase() + t.rule.slice(1)).replace(/ kg/g, '&nbsp;kg')}</p><footer>Last ${ssSet(t.last.weight_kg, SS.bw.has(t.key))} × ${t.last.reps}, ${cFmt(t.last.date, {day: 'numeric', month: 'short'})}</footer></article>`).join('')
    || '<p class="muted">No lifts logged in the last 120 days.</p>';
}

// ── Lifts on one ladder: a fifth of the bar is one level ──
function ssLifts(d) {
  document.getElementById('ssOverall').textContent = d.overall != null ? `${d.overall_level} overall, at ${ssKg(d.bodyweight)}` : d.bodyweight ? '' : 'No bodyweight yet. Sync your Garmin scale to get levels.';
  const max = l => SS.bw.has(l.key) && d.bodyweight ? (l.e1rm >= d.bodyweight ? `BW + ${ssKg(l.e1rm - d.bodyweight)}` : 'Under bodyweight') : ssKg(l.e1rm);
  const trains = l => Object.values(d.groups).filter(g => (g.lifts || []).some(x => x.name === l.name)).map(g => g.key).join(' ');
  const row = l => `<tr data-in="${trains(l)}"><th scope="row">${ssE(l.name)}</th><td><span class="ss-lab">Best set</span>${ssE(l.best_set)}<small>${cFmt(l.date, {day: 'numeric', month: 'short'})}</small></td><td><span class="ss-lab">One-rep max</span>${max(l)}</td>
    <td class="ss-rung"><div class="ss-bar" role="img" aria-label="${l.level}, ${l.score} out of 100"><i style="width:${l.score}%;background:${ST_LEVEL_COLORS[l.level] || ''}"></i></div></td>
    <td><b>${l.level}</b><small>${l.next ? `${ssKg(l.next.gap)} to ${l.next.level}` : 'Top level'}</small></td></tr>`;
  const head = `<thead><tr><th>Lift</th><th>Best set</th><th>One-rep max</th><th class="ss-rung"><div class="ss-steps">${d.levels.map(x => `<span>${x}</span>`).join('')}</div></th><th>Level</th></tr></thead>`;
  const part = (rows, title) => rows.length ? `<tbody>${title ? `<tr class="ss-part"><th colspan="5" scope="rowgroup">${title}</th></tr>` : ''}${rows.map(row).join('')}</tbody>` : '';
  const other = d.lifts.filter(l => !l.standard && !l.rough || !l.level), rated = d.lifts.filter(l => l.level);
  document.getElementById('ssLifts').innerHTML = !d.lifts.length ? '<p class="muted">No lifts logged in the last 120 days.</p>'
    : `<table>${head}${part(rated.filter(l => l.standard))}${part(rated.filter(l => l.rough), 'Machines, cables and dumbbells: a rough guide')}</table>`
    + (other.length ? `<details class="ss-how"><summary>${other.length} more logged without a level</summary>${other.map(l => `<p>${ssE(l.name)}: ${ssE(l.best_set)}</p>`).join('')}</details>` : '');
}

// ── Muscles: each named beside the figure, with a line to where it is ──
const SS_FRONT = ['shoulders', 'chest', 'biceps', 'forearms', 'abs', 'quads'];   // pointed at on the front figure, top to bottom; the rest on the back one
function ssMuscles(d) {
  document.getElementById('stBodies').innerHTML = stFigure(ST_FRONT_MUSCLES, d.groups, 'Front') + stFigure(ST_BACK_MUSCLES, d.groups, 'Back');
  const back = [...new Set(ST_BACK_MUSCLES.map(m => m[0]))].filter(k => !SS_FRONT.includes(k));
  const call = g => `<li class="ss-call" data-group="${g.key}"><b>${ssE(g.name)}</b><div class="ss-bar"><i class="${g.rough ? 'is-rough' : ''}" style="width:${g.score ?? 0}%;background:${stColor(g)}"></i></div>
      <span>${g.score == null ? 'No lift yet' : g.level}${d.weakest.includes(g.key) ? ', <b class="warn" style="display:inline;font-size:inherit">weakest</b>' : ''}</span>${(g.suggest || []).length ? `<small>For a full rating: ${g.suggest.map(ssE).join(' or ')}</small>` : ''}</li>`;
  document.getElementById('ssFront').innerHTML = SS_FRONT.filter(k => d.groups[k]).map(k => call(d.groups[k])).join('');
  document.getElementById('ssBack').innerHTML = [...back, ...Object.keys(d.groups).filter(k => !back.includes(k) && !SS_FRONT.includes(k))].filter(k => d.groups[k]).map(k => call(d.groups[k])).join('');
  ssLeaders();
}
function ssLeaders() {
  const body = document.querySelector('.ss-body'), at = body.getBoundingClientRect(), figs = body.querySelectorAll('.st-figure');
  if (!figs.length) return;
  document.getElementById('ssLines').innerHTML = [...body.querySelectorAll('.ss-call')].map(li => {
    const left = li.parentElement.id === 'ssFront', parts = [...figs[left ? 0 : 1].querySelectorAll(`[data-group="${li.dataset.group}"]`)];
    if (!parts.length) return '';
    const boxes = parts.map(p => p.getBoundingClientRect()).sort((a, b) => left ? a.left - b.left : b.right - a.right), m = boxes[0], l = li.getBoundingClientRect();   // the side of the body nearest the name
    const x1 = (left ? l.right + 10 : l.left - 10) - at.left, y1 = l.top + 12 - at.top, x2 = m.left + m.width / 2 - at.left, y2 = m.top + m.height / 2 - at.top;
    return `<g data-group="${li.dataset.group}"><path d="M${x1} ${y1}H${x1 + (left ? 24 : -24)}L${x2} ${y2}"/><circle cx="${x2}" cy="${y2}" r="2.5"/></g>`; }).join('');
}
new ResizeObserver(ssLeaders).observe(document.querySelector('.ss-body'));
// Point at a lift and the muscles it counts towards light up; point at a muscle and its lifts do
const ssBoth = document.querySelector('.ss-both');
const ssLight = (groups, row) => {
  ssBoth.querySelectorAll('.ss-body [data-group]').forEach(x => x.classList.toggle('is-on', groups.includes(x.dataset.group)));
  ssBoth.querySelectorAll('tr[data-in]').forEach(x => x.classList.toggle('is-on', row ? x === row : x.dataset.in.split(' ').some(k => groups.includes(k))));
};
ssBoth.addEventListener('pointerover', ev => {
  const row = ev.target.closest('tr[data-in]'), g = ev.target.closest('[data-group]');
  ssLight(row ? row.dataset.in.split(' ') : g ? [g.dataset.group] : [], row);
});
ssBoth.addEventListener('pointerleave', () => ssLight([]));

// ── Log: a card a session, a line an exercise ──
// The name you logged it under: strava:<id>:<name>:<set>, or <app>:<name>:<set>:<date> from a CSV
const ssName = s => { const r = s.raw || ''; return (/^strava:[^:]+:(.+):\d+$/.exec(r) || /^(?:hevy|strong):(.+?):[^:]*:\d{1,4}[ -]/.exec(r) || [])[1] || s.name; };
function ssLog() {
  const set = s => `${s.sets > 1 ? s.sets + ' × ' : ''}${s.reps}`;
  document.getElementById('ssLog').innerHTML = stData.log.map(day => {
    const by = []; day.sets.forEach(s => { const n = ssName(s), l = by[by.length - 1]; if (l && l[0] === n) l[1].push(s); else by.push([n, [s]]); });
    const line = sets => { const out = []; sets.forEach(s => { const l = out[out.length - 1]; if (l && l[0] === s.weight_kg) l[1].push(set(s)); else out.push([s.weight_kg, [set(s)], s.lift_key]); });
      return out.map(([kg, r, key]) => `<span>${ssSet(kg, SS.bw.has(key))} × ${r.join(', ')}</span>`).join(' '); };
    const edit = SS.edit === day.date;
    return `<article class="ss-card"><div class="ss-day"><h2>${cFmt(day.date, {weekday: 'long', day: 'numeric', month: 'long'})}</h2><button class="sc-link" onclick="SS.edit = ${edit ? 'null' : `'${day.date}'`}; ssLog()">${edit ? 'Done' : 'Edit'}</button></div>
      ${by.map(([n, sets]) => `<div class="ss-ex"><b>${ssE(n)}</b>${edit ? sets.map(s => `<p>${ssSet(s.weight_kg, SS.bw.has(s.lift_key))} × ${set(s)} <button class="sc-link" onclick="ssDelete(this, ${s.id})">Delete</button></p>`).join('') : `<p>${line(sets)}</p>`}</div>`).join('')}</article>`;
  }).join('') || '<p class="muted">Nothing logged yet.</p>';
}
// Deleting can't be undone, so the button asks first
async function ssDelete(b, id) {
  if (!b.dataset.sure) { b.dataset.sure = 1; b.textContent = 'Really delete?'; return; }
  b.disabled = true;
  try { await cSend(`/api/strength/sets/${id}`, null, 'DELETE'); await loadStrength(); }
  catch (x) { b.disabled = false; delete b.dataset.sure; b.textContent = "Didn't delete. Try again"; }
}

// ── Adding ──
function ssLift(sel) { document.getElementById('ssKg').textContent = SS.bw.has(sel.value) ? 'Added weight, kg' : 'Weight, kg'; }
const ssWhy = x => x instanceof TypeError || x instanceof SyntaxError ? "That didn't save: the app didn't answer. Check it's running, then try again." : `That didn't save: ${x.message}`;
async function ssAdd(ev) {
  ev.preventDefault();
  const f = ev.target, v = Object.fromEntries(new FormData(f)), msg = document.getElementById('ssAddMsg'), btn = ev.submitter, name = f.lift.selectedOptions[0].text;
  msg.className = ''; msg.textContent = 'Saving…'; btn.disabled = true;
  try { const r = await cSend('/api/strength/sets', v); msg.textContent = r.added ? `Saved: ${name}, ${ssSet(+v.weight_kg, SS.bw.has(v.lift))} × ${v.reps}.` : "That's already in your log."; f.weight_kg.value = f.reps.value = ''; await loadStrength(); }
  catch (x) { msg.className = 'warn'; msg.textContent = ssWhy(x); }
  btn.disabled = false;
}
async function ssImport(go) {
  try { await go(); } catch (x) { document.getElementById('stImportMsg').textContent = ssWhy(x); }
}
function grRefresh() { loadStrength(); }
loadStrength();
