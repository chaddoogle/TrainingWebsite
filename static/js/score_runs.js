// Running: every run as a card, grouped by month, the latest months first. Filters and search cover all of them.
// shoes.js draws the shoes and calls loadActivities() whenever a shoe, a filter or a run's shoe changes.

let currentPage = 0;          // shoes.js passes this back to loadActivities; everything is on one page here
let SR_RUNS = null, SR_KIND = '', SR_ALL = false;
const SR_KINDS = {quality: 'Quality', speed: 'Speed', easy: 'Easy', junk: 'Junk'};
const srKind = a => [SR_KINDS[a.run_kind], a.run_kind === 'quality' && GR_TYPE[a.run_type]].filter(Boolean).join(', ');
const srMonth = iso => grDate(iso, {month: 'long', year: 'numeric'});

async function loadActivities() {
  try {
    const all = [];
    for (let total = 1; all.length < total;) {
      const d = await (await fetch(`/api/activities?type=Run&limit=200&offset=${all.length}`)).json();
      if (!d.activities.length) break;
      all.push(...d.activities); total = d.total;
    }
    SR_RUNS = all;
  } catch (e) {
    if (!SR_RUNS) document.getElementById('activityList').innerHTML = '<p class="warn">Couldn\'t load your runs. Reload the page to try again.</p>';
    return;
  }
  srRender();
}

function srRender() {
  if (!SR_RUNS) return;
  const words = document.getElementById('srSearch').value.toLowerCase().split(/\s+/).filter(Boolean);
  const pool = SR_RUNS.filter(a => (!GR_SHOE_ONLY || a.shoe_id === GR_SHOE_ONLY) && (!GR_SHOE_FILTER || a.shoe_issue)
    && words.every(w => `${a.name} ${srKind(a)} ${srMonth(a.date)} ${a.shoe_strava || a.shoe_garmin || ''}`.toLowerCase().includes(w)));
  document.getElementById('srKinds').innerHTML = [['', 'All'], ...Object.entries(SR_KINDS)].map(([k, l]) =>
    `<button aria-pressed="${SR_KIND === k}" onclick="SR_KIND = '${k}'; srRender()">${l} <span>${k ? pool.filter(a => a.run_kind === k).length : pool.length}</span></button>`).join('');
  const months = {};
  pool.filter(a => !SR_KIND || a.run_kind === SR_KIND).forEach(a => (months[a.date.slice(0, 7)] ||= []).push(a));
  const picked = words.length || SR_KIND || GR_SHOE_ONLY || GR_SHOE_FILTER, all = Object.values(months), shown = SR_ALL || picked ? all : all.slice(0, 2);
  document.getElementById('activityList').innerHTML = shown.map(runs => `<section class="sr-month">
    <h2>${srMonth(runs[0].date)} <span>${runs.length} run${runs.length === 1 ? '' : 's'}, ${runs.reduce((s, a) => s + a.distance_km, 0).toFixed(1)} km</span></h2>
    <div class="sr-runs">${runs.map(srCard).join('')}</div></section>`).join('') || '<p class="muted">No runs match.</p>';
  if (shown.length < all.length) document.getElementById('activityList').insertAdjacentHTML('beforeend', `<button class="sc-chip" style="margin-top:14px" onclick="SR_ALL = true; srRender()">Show all ${pool.length} runs</button>`);
}

function srCard(a) {
  const effort = a.load ?? a.relative_effort;
  const facts = [['Distance', a.distance_km, 'km'], ['Pace', grPace(a.avg_pace_sec_km), '/km'], ['Time', grDuration(a.duration_sec)],
    ['Heart rate', a.avg_hr, 'bpm'], ['Effort', effort], ['Climb', a.elevation_m == null ? null : Math.round(a.elevation_m), 'm']];
  return `<article class="run-card sr-run kind-${grEsc(a.run_kind || '')}">
    <h3><a href="/run/${a.id}">${grEsc(a.name)}</a></h3>
    <p class="sr-when">${grDate(a.date, {weekday: 'short', day: 'numeric', month: 'short'})}${a.start_time ? ', ' + grEsc(a.start_time) : ''}
      <span class="sr-kind" title="${grEsc(a.run_kind_why || '')}">${srKind(a)}</span></p>
    <dl>${facts.map(([l, v, u]) => `<div><dt>${l}</dt><dd>${v == null ? '<small>none</small>' : `${grEsc(v)}${u ? ` <small>${u}</small>` : ''}`}</dd></div>`).join('')}</dl>
    ${a.strava_id || a.garmin_id ? (GR_SHOES ? grShoePicker(a) : '<div class="run-shoe"></div>') : ''}
  </article>`;
}

async function srAdd(e) {
  e.preventDefault();
  const form = e.target, f = Object.fromEntries(new FormData(form)), msg = document.getElementById('srAddMsg');
  msg.textContent = '';
  try {
    await cSend('/api/activities/add', {...f, start_time: f.start_time || null, distance_km: +f.distance_km, elevation_m: +f.elevation_m || 0,
      duration_sec: f.duration.split(':').reduce((s, x) => s * 60 + +x, 0), type: 'Run'});
  } catch (err) { msg.textContent = err.message; return; }
  form.reset(); srToday();
  document.getElementById('srAdd').open = false;
  loadActivities();
}

const srToday = () => { document.querySelector('#srAdd [name=date]').value = cToday(); };
srToday();
cPage(['activityList', loadActivities]);
