// Score → Races: what's coming, what you could run now and the pacing for it, personal bests, then exams.

const raE = s => grEsc(cText(s)), raId = id => document.getElementById(id), raTime = s => s ? grDuration(s) : 'None';
const raAway = d => { const n = cDays(cToday(), d); return n === 0 ? 'Today' : n === 1 ? 'Tomorrow' : n < 21 ? `In ${n} days` : `In ${Math.round(n / 7)} weeks`; };

// ── Events ──
async function raEvents() {
  const r = await cGet('/api/events'), box = raId('raEvents');
  if (!r.events) { box.innerHTML = suFail('your events'); return; }
  const kinds = Object.fromEntries([...raId('evType').options].map(o => [o.value, o.text]));
  box.innerHTML = [...r.events].sort((a, b) => a.event_date < b.event_date ? -1 : 1).map(ev => `<article class="pn"><p class="ss-when"><span class="muted">${cFmt(ev.event_date, {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'})}</span></p>
      <h2>${raE(cClean(ev.name))}</h2><p class="su-val">${raAway(ev.event_date)}</p><p class="pn-note">${kinds[ev.event_type] || raE(ev.event_type)}, priority ${ev.priority} of 10${ev.notes ? `. ${raE(ev.notes)}` : ''}</p>
      ${ev.event_type === 'race' ? `<form class="pn-form" onsubmit="raGoal(event, ${ev.id})"><label>Goal time, h:mm <input name="goal_time" value="${raE((ev.goal_time || '').replace(/:00$/, ''))}" placeholder="None" size="8" pattern="\\d{1,2}:\\d{2}(:\\d{2})?" title="Hours and minutes, like 3:36"></label><button class="sc-chip">Save goal</button></form>`
        : ev.target_weight_kg ? `<p class="pn-note" style="margin-top:10px">Weigh in at ${ev.target_weight_kg} kg. <a href="/body">Weight plan</a></p>` : ''}
      <div class="pn-links"><button class="sc-link" onclick="raDelete(this, ${ev.id})">Delete</button><span class="warn" role="alert"></span></div></article>`).join('') || '<p class="muted">Nothing coming up.</p>';
}
const raLine = b => b.closest('.pn').querySelector('[role="alert"]');
function raGoal(ev, id) { ev.preventDefault(); const b = ev.submitter; return suSave(b, raLine(b), () => cSend(`/api/events/${id}/goal`, {goal_time: ev.target.goal_time.value}), () => Promise.all([raEvents(), raPredict()])); }
function raDelete(b, id) { if (suSure(b, 'Delete it, and from Outlook')) suSave(b, raLine(b), () => cSend('/api/events/' + id, null, 'DELETE'), raEvents); }
function raAdd(ev) {
  ev.preventDefault();
  const v = id => raId(id).value.trim(), type = v('evType');
  const notes = typeof grSportEventNotes === 'function' ? grSportEventNotes(type, v('evNotes')) : v('evNotes');   // the sport plugin's extra fields
  suSave(ev.submitter, raId('raAddMsg'), () => cSend('/api/events', {name: v('evName'), event_date: v('evDate'), event_type: type, priority: +v('evPriority') || 7, notes}), async () => { ev.target.reset(); await Promise.all([raEvents(), raPredict()]); });
}

// ── Predictions ──
async function raPredict(name) {
  try { name = name || localStorage.getItem('grPredDist'); } catch (e) {}
  const want = name || 'Marathon', d = await cGet('/api/predictions?distance=' + encodeURIComponent(want)), full = d.distance === 'Marathon';
  if (!d.ok) { raId('raNow').innerHTML = d.error ? `<p class="muted">${raE(d.error)}</p>` : suFail('your predictions'); return; }
  try { localStorage.setItem('grPredDist', d.distance); } catch (e) {}
  raId('raDist').innerHTML = d.distances.map(x => `<button aria-pressed="${x === d.distance}" onclick="raPredict('${x}')">${raE(x.replace('Half-Marathon', 'Half'))}</button>`).join('');
  const m = full ? await cGet('/api/marathon') : {}, now = (d.now || {}).seconds, goal = (d.goal || {}).seconds, pb = d.pb, pace = s => `${suPace(s / d.metres * 1000)} /km`;
  const gap = (s, ref) => Math.abs(s - ref) < 1 ? 'level' : `${raTime(Math.abs(s - ref))} ${s > ref ? 'slower' : 'faster'}`;
  raId('raNow').innerHTML = [['Predicted now', raTime(now), now ? pace(now) : 'Not enough to go on yet'],
    ...(d.event ? [[raE(cClean(d.event.name)), raAway(d.event.date), cFmt(d.event.date, {day: 'numeric', month: 'long', year: 'numeric'})]] : []),
    ...(goal ? [['Goal', raTime(goal), pace(goal)], ['Prediction against goal', now ? gap(now, goal).replace(/ (slower|faster)$/, '') : null, now ? (now > goal ? 'Slower than the goal' : 'Faster than the goal') : '', null, now > goal]] : []),
    ['Personal best', pb ? raTime(pb.seconds) : 'None', pb ? `${raE(pb.run)}, ${suDate(pb.date)}` : 'No run at this distance yet', pb && `/run/${pb.run_id}`],
    ...(full && m.weekly_km != null ? [['Running, last 6 weeks', `${m.weekly_km} km a week`, `Longest run ${m.longest_km} km`]] : [])].map(suTile).join('');
  const h = d.history, has = k => h.some(x => x[k]);
  suGroup('raChart', [{name: 'Predicted time, faster is higher', kind: 'line', flip: true, units: 'time', tight: 60, dots: true,
    series: [{cls: '', label: 'Prediction', values: h.map(x => x.seconds)}, ...(has('races') ? [{cls: 'alt', label: 'From races', values: h.map(x => x.races ?? null)}] : []), ...(has('lt') ? [{cls: 'alt2', label: 'From threshold pace', values: h.map(x => x.lt ?? null)}] : [])],
    refs: [...(goal ? [[goal, `Goal ${raTime(goal)}`]] : []), ...(pb ? [[pb.seconds, `Personal best ${raTime(pb.seconds)}`]] : [])], fmt: s => `${raTime(Math.round(s))}, ${pace(s)}`, axis: s => raTime(Math.round(s)), when: suDate}], h.map(x => x.date), d.distance);
  const src = full && m.sources ? m.sources.map(s => [s.label, s.from, s.seconds, s.share]) : ((d.now || {}).sources || []).map(s => [s.label, s.from, s.seconds, s.weight]);
  raId('raMore').innerHTML = `<div class="pn"><h2>Where it comes from</h2>${src.length ? `<div class="tb-wrap"><table class="tb"><thead><tr><th>Source</th><th>Time</th><th>Counts for</th></tr></thead><tbody>${src.map(s => `<tr><th scope="row">${raE(s[0])}<small>${raE(s[1] || '')}</small></th><td>${raTime(s[2])}</td><td>${s[3]}%</td></tr>`).join('')}</tbody></table></div>` : '<p class="pn-note">No recent race, Garmin prediction or threshold pace.</p>'}
      ${(full && m.notes || d.notes || []).map(x => `<p class="pn-note" style="margin-top:8px">${raE(x)}</p>`).join('')}</div>
    ${full ? `<div class="pn"><h2>Race results</h2><p class="pn-note">Races, parkruns and time trials you add here are used for the prediction when Garmin has none.</p>
      ${(m.results || []).length ? `<table class="tb"><tbody>${m.results.map(r => `<tr><th scope="row">${raE(r.name || 'Race')}<small>${suDate(r.date)}</small></th><td>${r.distance_km} km</td><td>${raTime(r.time_sec)}</td><td><button class="sc-link" onclick="raResultDelete(this, ${r.id})">Delete</button></td></tr>`).join('')}</tbody></table>` : ''}
      <details${(m.results || []).length ? '' : ' open'}><summary>Add a result</summary><form class="pn-form" onsubmit="raResult(event)"><label>Name <input name="name" maxlength="80"></label><label>Distance <select name="distance_km"><option value="5">5 km</option><option value="10">10 km</option><option value="16.09">10 miles</option><option value="21.0975">Half marathon</option><option value="42.195">Marathon</option></select></label>
        <label>Time <input name="time" placeholder="25:30" size="8" required></label><label>Date <input type="date" name="date" required></label><button class="sc-chip">Save result</button></form></details>
      <details><summary>Strava's marathon prediction</summary><form class="pn-form" onsubmit="raStrava(event)"><label>Type it in, Strava doesn't share it <input name="time" placeholder="3:45:00" size="8" value="${m.strava_prediction ? raTime(m.strava_prediction) : ''}"></label><button class="sc-chip">Save</button></form></details><p class="warn" role="alert"></p></div>` : ''}`;
  raId('raMore').classList.toggle('pn-two', full); raId('raMore').style.marginTop = '10px';
  if (full) raPace(); else raId('raPace').innerHTML = '';
}
const raAgain = () => raPredict('Marathon');
function raResult(ev) { ev.preventDefault(); const f = Object.fromEntries(new FormData(ev.target)); suSave(ev.submitter, raLine(ev.target), () => cSend('/api/marathon/results', f), raAgain); }
function raStrava(ev) { ev.preventDefault(); const time = ev.target.time.value; suSave(ev.submitter, raLine(ev.target), () => cSend('/api/marathon/strava', {time}), raAgain); }
function raResultDelete(b, id) { if (suSure(b, 'Delete it')) suSave(b, raLine(b), () => cSend('/api/marathon/results/' + id, null, 'DELETE'), raAgain); }

async function raPace(which = 'goal') {
  const d = await cGet('/api/pacing?target=' + which), box = raId('raPace'), open = (box.querySelector('details') || {}).open;
  if (!d.ok) { box.innerHTML = d.error ? `<div class="pn" style="margin-top:10px"><h2>Pacing</h2><p class="pn-note">${raE(d.error)}</p></div>` : ''; return; }
  box.innerHTML = `<div class="pn" style="margin-top:10px"><div class="card-header-row sr-head" style="border:0;margin:0"><h2 style="color:var(--ink);margin-right:auto">Pacing for ${raE(d.total.replace(/:00$/, ''))}</h2><div class="sr-kinds">${[['goal', d.goal && `Goal ${d.goal}`], ['predicted', d.predicted && `Predicted ${d.predicted}`]].filter(x => x[1]).map(([k, l]) => `<button aria-pressed="${d.which === k}" onclick="raPace('${k}')">${raE(l)}</button>`).join('')}</div></div>
    <p class="pn-note">${raE(d.avg_pace)} /km on average. Your watch should show about ${raE(d.watch_pace)}, because GPS measures slightly long. The first 2 km are about 5 seconds a km slower. ${d.weather ? `Forecast: feels like ${Math.round(d.weather.feels)}°C, ${d.weather.rain_chance}% chance of rain.` : raE(d.weather_note || '')}</p>
    <div class="tb-wrap"><table class="tb ra-marks"><tbody><tr><th scope="row">Distance</th>${d.checkpoints.map(c => `<td>${raE(c.label)}</td>`).join('')}</tr><tr><th scope="row">Clock</th>${d.checkpoints.map(c => `<td><b>${raE(c.time)}</b></td>`).join('')}</tr></tbody></table></div>
    <p class="pn-note" style="margin-top:10px">Gels at ${d.gels.map(g => `${raE(g.time)} (km ${g.km})`).join(', ')}.</p>
    <details${open ? ' open' : ''}><summary>Every km</summary><div class="tb-wrap"><table class="tb"><thead><tr><th>km</th><th>Pace</th><th>On your watch</th><th>Clock</th></tr></thead><tbody>${d.rows.map(r => `<tr><th scope="row">${r.km}</th><td>${raE(r.pace)}</td><td>${raE(r.watch_pace)}</td><td>${raE(r.split)}</td></tr>`).join('')}</tbody></table></div></details></div>`;
}

// ── Personal bests ──
async function raPbs(d) {
  d = d || await cGet('/api/pbs'); const box = raId('raPbs');
  if (!d.pbs) { box.innerHTML = suFail('your personal bests'); return; }
  raId('raScan').innerHTML = d.runs_to_scan ? `${d.runs_to_scan} older runs not read yet. <button class="sc-link" onclick="raScan(this)">Read them</button>` : '';
  const run = (r, m) => r ? `<b>${raTime(r.elapsed_sec)}</b> <span class="muted">${suPace(r.elapsed_sec / r.distance_m * 1000)} /km</span><small><a href="/run/${r.run_id}">${raE(r.run_name)}</a>, ${suDate(r.date)}</small>` : '<span class="muted">None</span>';
  const near = p => { const g = p.best && p.best.elapsed_sec - p.estimate; return !p.best ? '' : g >= 5 ? `${raTime(g)} faster than your best` : g > -5 ? 'Level with your best' : `${raTime(-g)} slower than your best`; };
  box.innerHTML = d.pbs.length ? `<table class="tb"><thead><tr><th>Distance</th><th>Best ever</th><th>Best in the last 12 months</th><th>Predicted now</th></tr></thead><tbody>${d.pbs.map(p => `<tr><th scope="row">${raE(p.name)}</th><td>${run(p.best)}</td>
      <td>${p.best && p.year_best && p.year_best.activity_id === p.best.activity_id ? '<span class="muted">The same run</span>' : run(p.year_best)}</td><td>${p.estimate ? `<b>${raTime(p.estimate)}</b> <span class="muted">${suPace(p.estimate / p.metres * 1000)} /km</span><small>${near(p)}</small>` : '<span class="muted">None</span>'}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">No bests yet. They come from Strava when you sync.</p>';
}
async function raScan(b) { b.textContent = 'Reading, up to 150 runs'; let r; await suSave(b, null, async () => { r = await cSend('/api/pbs/scan'); }, () => raPbs(r)); }

// ── Exams ──
async function raExams() {
  const r = await cGet('/api/uni'), box = raId('raExams'), span = x => `${suDay(x.start)} to ${suDay(x.end)}`;
  if (!r.exams) { box.innerHTML = suFail('your exams'); return; }
  raId('raTerm').innerHTML = !r.university ? '<a href="/settings">Choose your university</a> for term dates' : r.period ? `${raE(r.period.label)}, ${span(r.period)}` : r.next_diet ? `${raE(r.next_diet.label)}, ${span(r.next_diet)}` : '';
  const open = new Set([...box.querySelectorAll('details[open]')].map(x => x.dataset.key));
  box.innerHTML = r.exams.map(x => `<article class="pn"><p class="muted">${cFmt(x.date, {weekday: 'long', day: 'numeric', month: 'long'})}${x.time ? `, ${raE(x.time)}` : ''}</p><h2>${raE(x.course)}</h2><p class="su-val">${raAway(x.date)}</p>
      <p class="pn-note">${[x.code, x.place, x.source === 'manual' ? 'added by you' : ''].filter(Boolean).map(raE).join(', ')}</p>
      ${x.topics.length ? `<details data-key="${raE(x.course + x.date)}"${open.has(x.course + x.date) ? ' open' : ''}><summary>${x.done_n} of ${x.topics.length} topics revised</summary>${x.topics.map(t => `<label class="ra-topic"><input type="checkbox" data-course="${raE(x.folder)}" data-topic="${grEsc(t.topic)}"${t.done ? ' checked' : ''} onchange="raTopic(this)"> ${raE(t.topic)}</label>`).join('')}</details>` : `<p class="pn-note">${x.folder ? 'No topics found in that folder.' : 'No folder in your notes matches this course.'}</p>`}
      ${x.source === 'manual' && x.id ? `<div class="pn-links"><button class="sc-link" onclick="raExamDelete(this, '${raE(x.id)}')">Delete</button></div>` : ''}<p class="warn" role="alert"></p></article>`).join('') || '<p class="muted">No exams coming up. They appear once your timetable is in your calendar.</p>';
}
function raTopic(c) { suSave(c, raLine(c), () => cSend('/api/uni/topic', {course: c.dataset.course, topic: c.dataset.topic, done: c.checked}), raExams); }
function raExamAdd(ev) { ev.preventDefault(); const f = Object.fromEntries(new FormData(ev.target)); suSave(ev.submitter, raId('raExamMsg'), () => cSend('/api/uni/exams', f), async () => { ev.target.reset(); await raExams(); }); }
function raExamDelete(b, id) { if (suSure(b, 'Delete it')) suSave(b, raLine(b), () => cSend('/api/uni/exams/' + id, null, 'DELETE'), raExams); }

function grRefresh() { cBust(); raEvents(); raPredict(); raPbs(); raExams(); }
Promise.all([raEvents(), raPredict(), raPbs(), raExams()]).then(() => { const at = location.hash && document.querySelector(location.hash); if (at) at.scrollIntoView(); });
