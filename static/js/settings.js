// Extracted from templates/settings.html — page script for /settings.
function setGoal(value) {
  fetch('/api/settings/goal', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({goal_type: value})
  }).then(r => r.json()).then(data => {
    if (data.ok) {
      document.querySelectorAll('.goal-btn').forEach(b => b.classList.remove('active'));
      event.currentTarget.classList.add('active');
    }
  });
}

// ── Outlook account management ────────────────────────────────────────────────
async function setPrimary(accountId, btn) {
  btn.disabled = true;
  btn.textContent = '...';
  const res = await fetch(`/api/calendar/accounts/${accountId}/set-primary`, {method: 'POST'});
  if ((await res.json()).ok) grReload();
  else { btn.disabled = false; btn.textContent = 'Set Primary'; }
}

async function syncCalendars(accountId, btn) {
  btn.disabled = true;
  btn.textContent = 'Refreshing...';
  const res = await fetch(`/api/calendar/accounts/${accountId}/sync-calendars`, {method: 'POST'});
  const data = await res.json();
  if (data.ok) grReload();
  else { btn.disabled = false; btn.textContent = '⟳ Refresh'; alert('Error: ' + data.error); }
}

async function toggleCalendar(accountId, calendarId, fields) {
  await fetch(`/api/calendar/accounts/${accountId}/calendars/${encodeURIComponent(calendarId)}`, {
    method: 'PATCH',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(fields),
  });
}

async function syncGarminActivities() {
  const btn = document.getElementById('garminSyncActivitiesBtn');
  btn.disabled = true; btn.textContent = 'Syncing runs...';
  try {
    const res = await fetch('/api/garmin/sync/activities', {method: 'POST'});
    const data = await res.json();
    if (data.ok) { btn.textContent = `Added ${data.added} new runs`; btn.style.background = 'var(--success)'; }
    else { btn.textContent = 'Error: ' + data.error; btn.style.background = 'var(--danger)'; }
  } catch(e) { btn.textContent = 'Sync failed'; btn.style.background = 'var(--danger)'; }
  setTimeout(() => { btn.disabled = false; btn.textContent = '⟳ Sync Runs'; btn.style.background = ''; }, 5000);
}

async function syncGarminWellness() {
  const btn = document.getElementById('garminSyncWellnessBtn');
  btn.disabled = true; btn.textContent = 'Syncing wellness...';
  try {
    const res = await fetch('/api/garmin/sync/wellness', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({days: 30})});
    const data = await res.json();
    if (data.ok) { btn.textContent = `Synced ${data.added} days`; btn.style.background = 'var(--success)'; }
    else { btn.textContent = 'Error: ' + data.error; btn.style.background = 'var(--danger)'; }
  } catch(e) { btn.textContent = 'Sync failed'; btn.style.background = 'var(--danger)'; }
  setTimeout(() => { btn.disabled = false; btn.textContent = 'Sync Wellness'; btn.style.background = ''; }, 5000);
}

async function syncStrava() {
  const btn = document.getElementById('syncBtn2');
  if (!btn) return;
  btn.disabled = true;
  btn.textContent = 'Syncing...';
  try {
    const res = await fetch('/api/sync', {method: 'POST'});
    const data = await res.json();
    if (data.ok) {
      btn.textContent = `Added ${data.added} new activities`;
      btn.style.background = 'var(--success)';
    } else {
      btn.textContent = 'Error: ' + data.error;
      btn.style.background = 'var(--danger)';
    }
  } catch(e) {
    btn.textContent = 'Sync failed';
    btn.style.background = 'var(--danger)';
  }
  setTimeout(() => { btn.disabled = false; btn.textContent = '⟳ Sync Activities Now'; btn.style.background = ''; }, 5000);
}

function setStyle(key, btn) {
  fetch('/api/settings/style', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({style: key})}).then(r => r.json()).then(data => {
    if (!data.ok) { alert(data.error || 'Could not save'); return; }
    document.querySelectorAll('.style-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
  });
}

async function setAppName() {
  const r = await (await fetch('/api/settings/app-name', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name: document.getElementById('appName').value})})).json();
  if (r.ok) grReload();
}

async function setProfile() {
  const msg = document.getElementById('profileMsg');
  const r = await (await fetch('/api/settings/profile', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({sex: document.getElementById('profileSex').value, birth_date: document.getElementById('profileBorn').value})})).json();
  msg.textContent = r.ok ? `Saved${r.age ? ' · age ' + r.age : ''}` : (r.error || 'Could not save');
}

async function setWeatherLocation() {
  const msg = document.getElementById('wxMsg');
  msg.textContent = 'Looking it up…';
  const r = await (await fetch('/api/settings/location', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name: document.getElementById('wxLocation').value})})).json();
  if (!r.ok) { msg.textContent = r.error; return; }
  document.getElementById('wxLocation').value = r.location.name;
  msg.textContent = 'Saved';
}

async function saveKit() {
  const kit = [...document.querySelectorAll('#kitGrid input:checked')].map(i => i.value);
  const r = await (await fetch('/api/settings/kit', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({kit})})).json();
  document.getElementById('kitMsg').textContent = r.ok ? 'Saved' : (r.error || 'Could not save');
}

async function saveGymOutlook() {
  const on = document.getElementById('gymOutlook').checked;
  const r = await (await fetch('/api/settings/gym-outlook', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({enabled: on})})).json();
  document.getElementById('gymOutlookMsg').textContent = r.ok ? (on ? 'On — added at the next sync.' : 'Off — existing events stay.') : (r.error || 'Could not save');
}



async function hevyConnect() {
  const btn = document.getElementById('hevyConnectBtn'), msg = document.getElementById('hevyMsg');
  btn.disabled = true; msg.textContent = 'Checking the key and reading your workouts…';
  try {
    const r = await (await fetch('/api/hevy/key', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({key: document.getElementById('hevyKey').value})})).json();
    if (!r.ok) { msg.textContent = r.error || 'Could not connect'; btn.disabled = false; return; }
    msg.textContent = `Connected: ${r.workouts} workouts, ${r.sets_added} sets imported.`;
    setTimeout(() => grReload(), 1200);
  } catch (e) { msg.textContent = 'Could not connect'; btn.disabled = false; }
}

async function hevyDisconnect() {
  if (!confirm('Disconnect Hevy? Workouts already imported stay.')) return;
  await fetch('/api/hevy/key', {method: 'DELETE'});
  grReload();
}

async function saveHevyPush() {
  const on = document.getElementById('hevyPush').checked;
  const r = await (await fetch('/api/hevy/push-plan', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({on})})).json();
  document.getElementById('hevyPushMsg').textContent = r.ok ? (on ? 'On — sent at the next sync.' : 'Off — routines already in Hevy stay.') : (r.error || 'Could not save');
}

function hevyDrag(e, on) {
  e.preventDefault();
  document.getElementById('hevyDrop').classList.toggle('drag', on);
}

function hevyDropFile(e) {
  hevyDrag(e, false);
  const f = e.dataTransfer.files[0];
  if (f) hevyCsv(f);
}

async function hevyCsv(f) {
  if (!f) return;
  const msg = document.getElementById('hevyMsg');
  msg.textContent = 'Importing…';
  const fd = new FormData(); fd.append('file', f);
  try {
    const r = await (await fetch('/api/strength/import-csv', {method: 'POST', body: fd})).json();
    if (!r.ok) { msg.textContent = r.error || 'Could not import that file'; return; }
    msg.innerHTML = `Imported ${r.added} new sets${r.duplicates ? ` (${r.duplicates} already there)` : ''}.`
      + (r.unknown.length ? ` Not rated: ${grEsc(r.unknown.slice(0, 6).join(', '))}${r.unknown.length > 6 ? '…' : ''}.` : '')
      + (r.outlook && (r.outlook.added || r.outlook.replaced_planned) ? ` Added ${r.outlook.added + r.outlook.replaced_planned} workout(s) to Outlook.` : '')
      + ' <a href="/strength">See Strength</a>';
  } catch (e) { msg.textContent = 'Could not import that file'; }
}

let GR_GYMS = [], GR_EQUIP = [];

async function gymLoad() {
  if (!document.getElementById('gymList')) return;
  const r = await (await fetch('/api/settings/gyms')).json();
  GR_GYMS = r.gyms; GR_EQUIP = r.equipment;
  gymRender();
}

function gymCollect() {
  GR_GYMS = [...document.querySelectorAll('.gym-edit')].map(el => ({
    name: el.querySelector('.gym-name').value,
    equipment: [...el.querySelectorAll('input[type=checkbox]:checked')].map(c => c.value)}));
}

function gymRender() {
  document.getElementById('gymList').innerHTML = !GR_GYMS.length ? '<p class="muted" style="font-size:0.85rem;">No gyms yet.</p>'
    : GR_GYMS.map((g, i) => `<div class="gym-edit">
      <div style="display:flex; gap:0.5rem; align-items:center; flex-wrap:wrap;">
        <input class="gym-name" value="${grEsc(g.name)}" placeholder="Gym name" style="flex:1; min-width:10rem;">
        ${i === 0 ? '<span class="chip">default</span>' : `<button class="btn btn-ghost btn-sm" onclick="gymMove(${i})">Make default</button>`}
        <button class="btn btn-ghost btn-sm" onclick="gymDelete(${i})" >Remove</button>
      </div>
      <div class="gym-equip">${GR_EQUIP.map(([k, l]) => `<label class="kit-item"><input type="checkbox" value="${k}" ${g.equipment.includes(k) ? 'checked' : ''}> ${grEsc(l)}</label>`).join('')}</div>
    </div>`).join('');
}

function gymAdd() {
  gymCollect();
  GR_GYMS.push({name: GR_GYMS.length ? '' : 'My gym', equipment: GR_GYMS.length ? [] : GR_EQUIP.map(([k]) => k)});
  gymRender();
}

function gymDelete(i) { gymCollect(); GR_GYMS.splice(i, 1); gymRender(); }

function gymMove(i) { gymCollect(); GR_GYMS.unshift(GR_GYMS.splice(i, 1)[0]); gymRender(); }

async function gymSave() {
  gymCollect();
  const msg = document.getElementById('gymMsg');
  const r = await (await fetch('/api/settings/gyms', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({gyms: GR_GYMS})})).json();
  if (!r.ok) { msg.textContent = r.error || 'Could not save'; return; }
  GR_GYMS = r.gyms; gymRender();
  msg.textContent = 'Saved — the plan uses it from now on.';
}

gymLoad();

async function savePlanOutlook() {
  const on = document.getElementById('planOutlook').checked;
  const r = await (await fetch('/api/settings/plan-outlook', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({enabled: on})})).json();
  document.getElementById('planOutlookMsg').textContent = r.ok ? (on ? 'On — updated at the next sync.' : 'Off — existing events stay.') : (r.error || 'Could not save');
}

async function saveFinishBy() {
  const finish_by = {};
  document.querySelectorAll('.finish-by').forEach(i => { if (i.value) finish_by[i.dataset.wd] = i.value; });
  const r = await (await fetch('/api/settings/run-finish-by', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({finish_by})})).json();
  const c = r.calendar || {};
  document.getElementById('finishByMsg').textContent = r.ok ? 'Saved' + (c.updated ? ` — ${c.updated} run event(s) moved in Outlook.` : '.') : (r.error || 'Could not save');
}

async function awayLoad() {
  const el = document.getElementById('awayList');
  if (!el) return;
  const r = await (await fetch('/api/away')).json();
  document.getElementById('readMail').checked = !!r.read_mail;
  document.getElementById('trainsRow').style.display = r.read_mail ? 'flex' : 'none';
  const hs = document.getElementById('homeStation');
  if (hs && !hs.value) hs.value = r.home_station || 'Edinburgh';
  const gymPick = (on, attrs) => `<select ${attrs}>${r.gyms.map(g => `<option${g.toLowerCase() === on.toLowerCase() ? ' selected' : ''}>${grEsc(g)}</option>`).join('')}</select>`;
  document.getElementById('awayGym').innerHTML = gymPick('', 'aria-label="Gym while away"');
  el.innerHTML = r.periods.length ? r.periods.map(p => `<div class="kit-item" style="display:flex; gap:0.6rem; align-items:center; flex-wrap:wrap; margin:0.2rem 0;">
      <strong>${grEsc(p.place)}</strong> <span>${grDate(p.start)} → ${grDate(p.end)}</span>
      <span class="muted" style="font-size:0.78rem;">${p.source === 'train' ? 'from your trains' : 'added by you'}</span>
      ${gymPick(p.gym || p.place, `aria-label="Gym in ${grEsc(p.place)}" onchange="awaySetGym('${p.id}', this.value)"`)}
      <span style="font-size:0.8rem;">· classes there: ${(r.class_calendars || []).map(c => `<label style="margin-left:0.3rem;"><input type="checkbox" ${(p.calendars || []).includes(c) ? 'checked' : ''} onchange="awayCalendars('${p.id}')" data-away-cal="${p.id}" value="${grEsc(c)}"> ${grEsc(c)}</label>`).join('')}</span>
      <button class="btn btn-ghost btn-sm" onclick="awayRemove('${p.id}')" >Remove</button></div>`).join('')
    : '<p class="muted" style="font-size:0.85rem; margin:0;">No away dates.</p>';
}

async function awayAdd() {
  const body = {start: document.getElementById('awayStart').value, end: document.getElementById('awayEnd').value,
                place: document.getElementById('awayPlace').value, gym: document.querySelector('#awayGym select').value};
  const msg = document.getElementById('awayMsg');
  if (!body.start || !body.end) { msg.textContent = 'Pick both dates'; return; }
  const r = await (await fetch('/api/away', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})).json();
  msg.textContent = r.ok ? 'Added — classes those days are declined in Outlook.' : (r.error || 'Could not add');
  awayLoad();
}

async function awayCalendars(id) {
  const calendars = [...document.querySelectorAll(`[data-away-cal="${id}"]:checked`)].map(i => i.value);
  await fetch(`/api/away/${id}/calendars`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({calendars})});
}

async function awaySetGym(id, gym) {
  const r = await (await fetch(`/api/away/${id}/gym`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({gym})})).json();
  document.getElementById('awayMsg').textContent = r.ok ? `Saved: ${gym}.` : (r.error || 'Could not save');
}

async function awayRemove(id) {
  await fetch(`/api/away/${id}`, {method: 'DELETE'});
  awayLoad();
}

async function trainsSync() {
  const msg = document.getElementById('trainsMsg');
  msg.textContent = 'Reading your Trainline emails…';
  const r = await (await fetch('/api/trains/sync', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({home_station: document.getElementById('homeStation').value})})).json();
  msg.textContent = r.ok ? `${r.journeys} train journeys found · ${r.added} added to Outlook · ${r.away} trip(s) as away dates`
    + (r.errors && r.errors.length ? ` · problems: ${r.errors.join('; ')}` : '') : (r.error || 'Could not read your emails');
  awayLoad();
}

async function saveReadMail() {
  const on = document.getElementById('readMail').checked;
  const r = await (await fetch('/api/settings/read-mail', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({enabled: on})})).json();
  const msg = document.getElementById('readMailMsg');
  if (on && r.reconnect_url) {
    msg.innerHTML = `Now <a href="${r.reconnect_url}">reconnect Outlook</a> and approve reading your mail.`;
  } else {
    msg.textContent = 'Off.';
  }
}

awayLoad();


async function saveLongRun() {
  const km = document.getElementById('longRunKm').value;
  const msg = document.getElementById('longRunMsg');
  const r = await (await fetch('/api/settings/long-run', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({km: km ? Number(km) : null})})).json();
  msg.textContent = r.ok ? (r.km ? `Saved — ${r.km} km this week, then +1.5 km a week. Planned runs in Outlook updated.` : 'Back to automatic (from your recent runs).')
    : (r.error || 'Could not save');
}

async function saveLiftDays() {
  const pick = k => [...document.querySelectorAll(`[data-lift="${k}"]:checked`)].map(i => Number(i.value));
  const r = await (await fetch('/api/settings/lift-days', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({main: pick('main'), backup: pick('backup')})})).json();
  document.getElementById('liftMsg').textContent = r.ok ? 'Saved — gym sessions in Outlook moved to match.' : (r.error || 'Could not save');
}

// Places (bike leave-by times)
let PLACES = [];
async function placeLoad() {
  if (!document.getElementById('placeList')) return;
  PLACES = (await (await fetch('/api/places')).json()).places || [];
  if (!PLACES.length) PLACES = [{name: 'Home', address: '', words: []}];
  placeRender();
}
function placeRender() {
  document.getElementById('placeList').innerHTML = PLACES.map((p, i) => `<div style="display:flex; gap:0.4rem; flex-wrap:wrap; margin:0.25rem 0;">
    <input data-pl="name" data-i="${i}" value="${grEsc(p.name)}" placeholder="Name (Home, Gym…)" style="width:9rem;">
    <input data-pl="address" data-i="${i}" value="${grEsc(p.address)}" placeholder="Address or postcode" style="flex:1; min-width:14rem;">
    <input data-pl="words" data-i="${i}" value="${grEsc((p.words || []).join(', '))}" placeholder="Means this place (calendars, words)" style="flex:1; min-width:12rem;">
    <button class="btn btn-ghost btn-sm" onclick="PLACES.splice(${i},1); placeRender()" >Remove</button></div>`).join('');
}
function placeAdd() { placeCollect(); PLACES.push({name: '', address: '', words: []}); placeRender(); }
function placeCollect() {
  document.querySelectorAll('[data-pl]').forEach(el => { const p = PLACES[+el.dataset.i]; p[el.dataset.pl] = el.value; });
}
async function placeSave() {
  placeCollect();
  const msg = document.getElementById('placeMsg'); msg.textContent = 'Finding them on the map…';
  const r = await (await fetch('/api/places', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({places: PLACES})})).json();
  if (r.ok) { PLACES = r.places; placeRender(); msg.textContent = `Saved ${r.places.length} place${r.places.length === 1 ? '' : 's'}.`; }
  else msg.textContent = r.error || 'Could not save';
}
placeLoad();

async function uniSave(body) {
  const msg = document.getElementById('uniMsg');
  msg.textContent = body.repo !== undefined ? 'Reading your notes…' : 'Saving…';
  const r = await (await fetch('/api/uni/settings', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})).json();
  if (!r.ok) { msg.textContent = r.error || 'Could not save'; return; }
  document.getElementById('githubToken').value = '';
  msg.textContent = r.courses ? `Read ${Object.keys(r.courses).length} courses: ` + Object.entries(r.courses).map(([c, n]) => `${c} (${n} topics)`).join(', ') : 'Saved.';
}
