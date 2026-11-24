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
  if ((await res.json()).ok) location.reload();
  else { btn.disabled = false; btn.textContent = 'Set Primary'; }
}

async function syncCalendars(accountId, btn) {
  btn.disabled = true;
  btn.textContent = 'Refreshing...';
  const res = await fetch(`/api/calendar/accounts/${accountId}/sync-calendars`, {method: 'POST'});
  const data = await res.json();
  if (data.ok) location.reload();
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
    if (data.ok) { btn.textContent = `✓ Added ${data.added} new runs`; btn.style.background = 'var(--success)'; }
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
    if (data.ok) { btn.textContent = `✓ Synced ${data.added} days`; btn.style.background = 'var(--success)'; }
    else { btn.textContent = 'Error: ' + data.error; btn.style.background = 'var(--danger)'; }
  } catch(e) { btn.textContent = 'Sync failed'; btn.style.background = 'var(--danger)'; }
  setTimeout(() => { btn.disabled = false; btn.textContent = '♥ Sync Wellness'; btn.style.background = ''; }, 5000);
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
      btn.textContent = `✓ Added ${data.added} new activities`;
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
  if (r.ok) location.reload();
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
    setTimeout(() => location.reload(), 1200);
  } catch (e) { msg.textContent = 'Could not connect'; btn.disabled = false; }
}

async function hevyDisconnect() {
  if (!confirm('Disconnect Hevy? Workouts already imported stay.')) return;
  await fetch('/api/hevy/key', {method: 'DELETE'});
  location.reload();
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
      + ' <a href="/strength">See Strength</a>';
  } catch (e) { msg.textContent = 'Could not import that file'; }
}
