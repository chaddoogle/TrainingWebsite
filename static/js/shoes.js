// Shoes: the Shoes card on Training → Runs, and the shoe picker on each run card
// (grRunCard in common.js calls grShoePicker when this script is loaded).

let GR_SHOES = null;           // [{id, name, km, photo_url, color1, color2, ...}]
let GR_SHOES_INFO = {};
let GR_SHOE_FILTER = false;    // Runs list: only runs with no shoe / a Strava–Garmin mismatch

function grShoeIcon(s, size = 44) {
  if (s && s.photo_url) return `<img class="shoe-photo" src="${grEsc(s.photo_url)}" alt="" style="width:${size}px;height:${size}px;">`;
  const c1 = (s && s.color1) || '#64748b', c2 = (s && s.color2) || '#e2e8f0';
  return `<svg class="shoe-icon" viewBox="0 0 64 40" width="${size}" height="${Math.round(size * 0.62)}" aria-hidden="true">
    <path d="M4 30 C4 22 8 18 14 16 L24 8 C27 6 30 7 31 10 L33 15 C40 16 50 19 56 23 C60 25 61 28 60 31 Z" fill="${c1}"/>
    <path d="M24 9 L29 17 M20 12 L25 19 M16 15 L21 21" stroke="${c2}" stroke-width="2" stroke-linecap="round"/>
    <path d="M3 30 H61 C61 34 59 36 55 36 H7 C4 36 3 34 3 30 Z" fill="${c2}"/>
  </svg>`;
}

// ── Picker on a run card ──────────────────────────────────────────────────────
function grShoePicker(a) {
  if (!GR_SHOES) return '';
  const cur = GR_SHOES.find(s => s.id === a.shoe_id);
  const opts = GR_SHOES.filter(s => !s.retired || s.id === a.shoe_id)
    .map(s => `<option value="${s.id}"${s.id === a.shoe_id ? ' selected' : ''}>${grEsc(s.name)}${s.retired ? ' (retired)' : ''}</option>`).join('');
  return `<div class="run-shoe" id="runShoe${a.id}">
    <span class="run-shoe-icon">${grShoeIcon(cur, 28)}</span>
    <select class="run-shoe-select" onchange="grSetRunShoe(${a.id}, this)" title="Change the shoe on Strava and Garmin">
      <option value=""${cur ? '' : ' selected'}>${cur ? 'No shoe' : 'No shoe set'}</option>${opts}
    </select>
    <span class="run-shoe-msg muted">${grShoeIssueText(a)}</span>
  </div>`;
}

function grShoeIssueText(a) {
  if (a.shoe_issue === 'none') return '<span class="shoe-flag">⚠ No shoe on Strava or Garmin</span>';
  if (a.shoe_issue === 'conflict') return `<span class="shoe-flag">⚠ Strava: ${grEsc(a.shoe_strava)} · Garmin: ${grEsc(a.shoe_garmin)} — pick one to fix both</span>`;
  if (a.shoe_issue === 'partial') return `<span class="shoe-flag">⚠ Only on ${a.shoe_strava ? 'Strava' : 'Garmin'}</span>
    <button class="btn btn-secondary btn-sm" onclick="grSetRunShoe(${a.id}, document.querySelector('#runShoe${a.id} select'))">Set on both</button>`;
  return '';
}

async function grSetRunShoe(activityId, sel) {
  const box = document.getElementById(`runShoe${activityId}`);
  const msg = box.querySelector('.run-shoe-msg');
  const prev = sel.dataset.prev ?? [...sel.options].find(o => o.defaultSelected)?.value ?? '';
  sel.disabled = true; msg.textContent = 'Changing on Strava & Garmin…';
  let r;
  try {
    r = await (await fetch(`/api/activities/${activityId}/shoe`, {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({shoe_id: sel.value ? +sel.value : null})})).json();
  } catch (e) { r = {ok: false, error: e.message}; }
  sel.disabled = false;
  const parts = Object.entries(r.results || {}).map(([k, v]) => `${k === 'strava' ? 'Strava' : k === 'garmin' ? 'Garmin' : ''} ${v === 'ok' ? '✓' : v}`.trim());
  msg.textContent = parts.join(' · ') || r.error || '';
  msg.classList.toggle('is-bad', !r.ok);
  if (r.ok) {
    sel.dataset.prev = sel.value;
    const card = box.closest('.run-card');
    if (card && Object.values(r.results || {}).every(v => v === 'ok')) card.classList.remove('shoe-missing', 'shoe-conflict');
    const s = GR_SHOES.find(x => x.id === +sel.value);
    box.querySelector('.run-shoe-icon').innerHTML = grShoeIcon(s, 28);
    loadShoes(false);   // mileage changed
  } else {
    sel.value = prev;
  }
}

// ── Shoes card ────────────────────────────────────────────────────────────────
async function loadShoes(rerenderRuns = true) {
  const d = await (await fetch('/api/shoes')).json();
  GR_SHOES = d.shoes || [];
  GR_SHOES_INFO = d;
  renderShoes();
  if (rerenderRuns && typeof loadActivities === 'function' && document.getElementById('activityList')) loadActivities(currentPage || 0);
}

async function syncShoes(full) {
  const btns = document.querySelectorAll('.shoes-sync-btn');
  const labels = [...btns].map(b => b.innerHTML);
  btns.forEach(b => b.disabled = true);
  btns[full ? 1 : 0].textContent = full ? 'Going through your whole history…' : 'Refreshing…';
  const note = document.getElementById('shoesNotice');
  try {
    const r = await (await fetch('/api/shoes/sync', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({full})})).json();
    if (!r.ok) throw new Error(r.error || 'failed');
    await loadShoes();
    const bits = [r.strava_runs_with_shoe != null ? `${r.strava_runs_with_shoe} Strava run${r.strava_runs_with_shoe === 1 ? '' : 's'} with a shoe` : '',
                  r.paired ? `${r.paired} duplicate${r.paired === 1 ? '' : 's'} merged` : '',
                  r.garmin_fixed ? `${r.garmin_fixed} run${r.garmin_fixed === 1 ? '' : 's'} fixed on Garmin to match Strava` : ''].filter(Boolean);
    note.insertAdjacentHTML('beforeend', `<p class="why-line">✓ ${full ? 'Whole history refreshed' : `Runs since ${grEsc(r.since || 'your last refresh')} refreshed`}${bits.length ? ': ' + bits.join(' · ') : ''}.`
      + (full && r.garmin_fixed >= 500 ? ' More to fix — press Refresh history again.' : '') + '</p>');
  } catch (e) {
    note.insertAdjacentHTML('beforeend', `<p class="why-line is-bad">Couldn't refresh shoes: ${grEsc(e.message)}</p>`);
  }
  btns.forEach((b, i) => { b.disabled = false; b.innerHTML = labels[i]; });
}

function renderShoes() {
  const el = document.getElementById('shoesList');
  if (!el || !GR_SHOES) return;
  const info = GR_SHOES_INFO;
  const iss = info.issues || {};
  const nIss = (iss.none || 0) + (iss.conflict || 0) + (iss.partial || 0);
  document.getElementById('shoesNotice').innerHTML =
    (info.strava && !info.strava_can_write
      ? `<p class="why-line">To change shoes on Strava from here, <a href="/auth/strava">reconnect Strava</a> and allow editing activities (Garmin works already).</p>`
      : '')
    + (nIss || GR_SHOE_FILTER
      ? `<p class="why-line shoe-issues">${nIss ? `<span class="shoe-flag">⚠ ${[iss.none ? `${iss.none} run${iss.none === 1 ? '' : 's'} with no shoe` : '',
            iss.conflict ? `${iss.conflict} where Strava and Garmin disagree` : '',
            iss.partial ? `${iss.partial} set on only one app` : ''].filter(Boolean).join(' · ')}</span>` : 'All runs have a shoe ✓'}
         <button class="btn btn-secondary btn-sm" onclick="toggleShoeFilter()">${GR_SHOE_FILTER ? 'Show all runs' : 'Show only these'}</button></p>`
      : '');
  const showRetired = document.getElementById('shoesShowRetired').checked;
  const list = GR_SHOES.filter(s => showRetired || !s.retired);
  if (!GR_SHOES.length) {
    el.innerHTML = `<p class="muted">No shoes yet. Add them in Strava or Garmin Connect, then press <em>Refresh history</em>.</p>`;
    return;
  }
  el.innerHTML = list.map(shoeTile).join('') || '<p class="muted">All your shoes are retired.</p>';
}

function shoeTile(s) {
  const pct = s.retire_km ? Math.min(100, Math.round(s.km / s.retire_km * 100)) : 0;
  const where = [s.strava_gear_id ? 'Strava' : null, s.garmin_uuid ? 'Garmin' : null].filter(Boolean).join(' + ');
  const others = GR_SHOES.filter(o => o.id !== s.id && ((s.strava_gear_id && !o.strava_gear_id && o.garmin_uuid) || (s.garmin_uuid && !o.garmin_uuid && o.strava_gear_id)));
  const pair = !(s.strava_gear_id && s.garmin_uuid) && others.length
    ? `<label class="shoe-field">Same pair as
         <select onchange="shoePatch(${s.id}, {pair_with: +this.value})"><option value="">— pick ${s.strava_gear_id ? 'Garmin' : 'Strava'} shoe —</option>
         ${others.map(o => `<option value="${o.id}">${grEsc(o.name)}</option>`).join('')}</select></label>` : '';
  return `<div class="shoe-tile${s.retired ? ' is-retired' : ''}${s.worn_out ? ' is-worn' : ''}">
    <div class="shoe-top">
      <div class="shoe-pic">${grShoeIcon(s, 72)}</div>
      <div class="shoe-main">
        <input class="shoe-name" value="${grEsc(s.name)}" onchange="shoePatch(${s.id}, {name: this.value})" title="Rename (only here, not on Strava/Garmin)">
        <div class="shoe-km"><strong>${Math.round(s.km)}</strong> / ${s.retire_km} km · ${s.runs} run${s.runs === 1 ? '' : 's'}${s.last_used ? ` · last ${grDate(s.last_used, {day: 'numeric', month: 'short'})}` : ''}</div>
        <div class="shoe-bar"><div style="width:${pct}%"></div></div>
        <div class="muted shoe-where">${where || 'not linked'}${s.strava_gear_id && s.garmin_uuid && s.strava_name !== s.garmin_name ? ` · <a href="#" onclick="shoePatch(${s.id}, {unpair: true}); return false;">unpair</a>` : ''}
          ${s.worn_out && !s.retired ? ' · <span class="is-bad">time for a new pair?</span>' : ''}</div>
      </div>
    </div>
    <details class="shoe-edit">
      <summary>Edit</summary>
      <div class="shoe-fields">
        <label class="shoe-field">Photo link <input type="url" placeholder="Paste a product photo's image address" onchange="shoePhotoUrl(${s.id}, this)"></label>
        <div class="shoe-field-row">
          <label class="btn btn-secondary btn-sm">Upload photo<input type="file" accept="image/*" hidden onchange="shoePhotoFile(${s.id}, this)"></label>
          ${s.photo_url ? `<button class="btn btn-secondary btn-sm" onclick="shoePhotoRemove(${s.id})">Remove photo</button>` : ''}
          <label class="shoe-field inline">Colours <input type="color" value="${grEsc(s.color1 || '#3b82f6')}" onchange="shoePatch(${s.id}, {color1: this.value})">
            <input type="color" value="${grEsc(s.color2 || '#f8fafc')}" onchange="shoePatch(${s.id}, {color2: this.value})"></label>
        </div>
        <div class="shoe-field-row">
          <label class="shoe-field inline">Retire at <input type="number" min="100" max="3000" step="50" value="${s.retire_km}" onchange="shoePatch(${s.id}, {retire_km: +this.value})" style="width:5.5rem;"> km</label>
          <label class="shoe-field inline"><input type="checkbox" ${s.retired ? 'checked' : ''} onchange="shoePatch(${s.id}, {retired: this.checked})"> Retired</label>
        </div>
        ${pair}
        <div class="shoe-msg muted" id="shoeMsg${s.id}"></div>
      </div>
    </details>
  </div>`;
}

function toggleShoeFilter() {
  GR_SHOE_FILTER = !GR_SHOE_FILTER;
  renderShoes();
  if (typeof loadActivities === 'function') loadActivities(0);
}

async function shoeReq(id, url, opts) {
  const msg = document.getElementById(`shoeMsg${id}`);
  if (msg) { msg.textContent = 'Saving…'; msg.classList.remove('is-bad'); }
  let r;
  try { r = await (await fetch(url, opts)).json(); } catch (e) { r = {ok: false, error: e.message}; }
  if (!r.ok) { if (msg) { msg.textContent = r.error || 'Failed'; msg.classList.add('is-bad'); } return; }
  const open = [...document.querySelectorAll('.shoe-edit[open]')].map(d => d.closest('.shoe-tile') && [...document.querySelectorAll('.shoe-tile')].indexOf(d.closest('.shoe-tile')));
  GR_SHOES = r.shoes;
  renderShoes();
  open.forEach(i => { const t = document.querySelectorAll('.shoe-tile')[i]; if (t) t.querySelector('.shoe-edit').open = true; });
  if (typeof loadActivities === 'function' && document.getElementById('activityList')) loadActivities(currentPage || 0);
}

function shoePatch(id, body) {
  return shoeReq(id, `/api/shoes/${id}`, {method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
}
function shoePhotoUrl(id, input) {
  if (!input.value.trim() || input.dataset.sent === input.value.trim()) return;
  input.dataset.sent = input.value.trim();
  return shoeReq(id, `/api/shoes/${id}/photo`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({url: input.value.trim()})});
}
function shoePhotoFile(id, input) {
  if (!input.files[0]) return;
  const fd = new FormData(); fd.append('photo', input.files[0]);
  return shoeReq(id, `/api/shoes/${id}/photo`, {method: 'POST', body: fd});
}
function shoePhotoRemove(id) {
  return shoeReq(id, `/api/shoes/${id}/photo`, {method: 'DELETE'});
}

document.addEventListener('DOMContentLoaded', () => { if (document.getElementById('shoesCard')) loadShoes(); });
