// Strength tab on /training: muscle-group ratings, lifts, import from Notes / Hevy / Strong.

const ST_LEVEL_COLORS = {
  'Untrained': '#8a94a6', 'Beginner': '#e5484d', 'Novice': '#f08c00',
  'Intermediate': '#d4a514', 'Advanced': '#30a46c', 'Elite': '#3e8ef7', 'No data': null,
};
let stData = null;

function stColor(g) {
  if (!g || g.score == null) return 'var(--st-nodata)';
  return ST_LEVEL_COLORS[g.level] || '#8a94a6';
}

// ── Avatar: guard-stance fighter in marble or mech (fighter-figure.js), or the
// standing marble / mech figures (strength-figure.js). Default: marble fighter.
const ST_SKINS = ['fighter-marble', 'fighter-mech', 'marble', 'mech'];
let stFigureStyle = 'fighter-marble';
try { stFigureStyle = localStorage.getItem('stFigureStyle') || 'fighter-marble'; } catch (e) { /* storage unavailable */ }
if (!ST_SKINS.includes(stFigureStyle)) stFigureStyle = 'fighter-marble';

function setFigureStyle(style) {
  stFigureStyle = ST_SKINS.includes(style) ? style : 'fighter-marble';
  try { localStorage.setItem('stFigureStyle', stFigureStyle); } catch (e) { /* storage unavailable */ }
  if (stData) stRenderBodies(stData);
}

function stRenderBodies(d) {
  const aura = (d.overall_level && ST_LEVEL_COLORS[d.overall_level]) || '#8a94a6';
  const level = d.overall_level ? `${d.overall_level} ${d.overall}` : '';
  const fighter = stFigureStyle.startsWith('fighter-');
  const style = fighter ? stFigureStyle.slice(8) : stFigureStyle;
  document.getElementById('stBodies').innerHTML = AF_MARBLE_DEFS + (fighter
    ? FF_DEFS + stFighterFigure(d.groups, 'Front', aura, ST_LEVEL_COLORS, level, style)
              + stFighterFigure(d.groups, 'Back', aura, ST_LEVEL_COLORS, '', style)
    : stAvatarFigure(d.groups, 'Front', aura, ST_LEVEL_COLORS, level, style)
      + stAvatarFigure(d.groups, 'Back', aura, ST_LEVEL_COLORS, '', style));
  const sel = document.getElementById('stStyleSelect');
  if (sel) sel.value = stFigureStyle;
}

async function loadStrength() {
  const d = await (await fetch('/api/strength')).json();
  stData = d;
  const sel = document.getElementById('stAddLift');
  if (sel && !sel.options.length) {
    sel.innerHTML = d.catalog.map(l => `<option value="${l.key}">${grEsc(l.name)}${l.bodyweight ? ' (added kg)' : ''}</option>`).join('');
  }
  const dateEl = document.getElementById('stDate');
  if (dateEl && !dateEl.value) dateEl.value = new Date().toISOString().slice(0, 10);
  if (d.lifter_name) document.getElementById('stPerson').value = d.lifter_name;

  const any = d.lifts.length > 0;
  document.getElementById('stEmpty').style.display = any ? 'none' : '';
  document.getElementById('stMain').style.display = any ? '' : 'none';
  document.getElementById('stSummary').innerHTML = !any ? '' :
    (d.overall != null ? `Overall <strong style="color:${ST_LEVEL_COLORS[d.overall_level]}">${d.overall_level}</strong> (${d.overall})` : '')
    + (d.bodyweight ? ` · bodyweight ${d.bodyweight} kg` : ' · <span style="color:var(--warning)">no bodyweight yet — sync your Garmin scale</span>');

  stRenderBodies(d);
  const groups = Object.values(d.groups).sort((a, b) => (b.score ?? -1) - (a.score ?? -1));
  document.getElementById('stGroups').innerHTML = groups.map(g => `
    <div class="st-group${d.weakest.includes(g.key) ? ' is-weak' : ''}" title="${grEsc(g.lifts.join(', ') || 'No lifts logged for this group')}">
      <span class="st-group-name">${grEsc(g.name)}${d.weakest.includes(g.key) ? ' <span class="chip st-weak-chip">weakest</span>' : ''}</span>
      <div class="st-bar"><div style="width:${g.score ?? 0}%;background:${stColor(g)}"></div></div>
      <span class="st-group-level" style="color:${g.score == null ? 'var(--text-muted)' : stColor(g)}">${g.score == null ? 'no data' : `${g.level} ${g.score}`}</span>
    </div>`).join('');
  document.getElementById('stLegend').innerHTML = Object.entries(ST_LEVEL_COLORS).filter(([, c]) => c)
    .map(([l, c]) => `<span><i style="background:${c}"></i>${l}</span>`).join('');

  const rated = d.lifts.filter(l => l.standard), other = d.lifts.filter(l => !l.standard);
  document.getElementById('stLifts').innerHTML = !any ? '<p class="muted">No lifts yet.</p>' : (!rated.length
    ? '<p class="muted">None of your logged lifts has a standard yet. Ratings use squat, front squat, deadlift, bench, incline bench, overhead press, push press, barbell row, pull-ups, dips and power clean.</p>'
    : `<table class="st-table">
    <thead><tr><th>Rated lift</th><th>Best set</th><th>Est. 1RM</th><th>× BW</th><th>Level</th><th>Next level</th></tr></thead><tbody>
    ${rated.map(l => `<tr><td>${grEsc(l.name)}</td><td>${grEsc(l.best_set)}<div class="muted" style="font-size:0.72rem;">${grDate(l.date)}</div></td>
      <td>${l.e1rm} kg</td><td>${l.ratio ?? '—'}</td>
      <td>${l.level ? `<span style="color:${ST_LEVEL_COLORS[l.level]};font-weight:600;">${l.level}</span>` : '<span class="muted">not rated</span>'}</td>
      <td>${l.next ? `${l.next.level} at ${l.next.e1rm} kg <span class="muted">(+${l.next.gap})</span>` : (l.level === 'Elite' ? 'Top level' : '—')}</td></tr>`).join('')}
    </tbody></table>`)
    + (other.length ? `<details class="st-other"><summary>${other.length} other lifts — logged, not rated (no reliable standard)</summary>
      <table class="st-table"><thead><tr><th>Lift</th><th>Best set</th><th>Est. 1RM</th></tr></thead><tbody>
      ${other.map(l => `<tr><td>${grEsc(l.name)}</td><td>${grEsc(l.best_set)} <span class="muted" style="font-size:0.72rem;">${grDate(l.date)}</span></td><td>${l.bodyweight_lift ? '—' : l.e1rm + ' kg'}</td></tr>`).join('')}
      </tbody></table></details>` : '');

  document.getElementById('stLog').innerHTML = !d.log.length ? '<p class="muted">Nothing logged yet.</p>' : d.log.map(day => `
    <div class="st-log-day"><div class="eyebrow">${grDate(day.date, {weekday: 'short', day: 'numeric', month: 'short', year: 'numeric'})}</div>
      ${day.sets.map(s => `<div class="st-log-set"><span>${grEsc(s.name)}</span>
        <span>${s.weight_kg ? `${s.weight_kg} kg` : 'BW'} × ${s.reps}${s.sets > 1 ? ` × ${s.sets} sets` : ''}</span>
        <span class="muted" style="font-size:0.72rem;">${grEsc(s.source || '')}</span>
        <button class="btn btn-ghost btn-sm" title="Delete" onclick="stDeleteSet(${s.id})">&#128465;</button></div>`).join('')}
    </div>`).join('');
}

async function stImport(preview) {
  const msg = document.getElementById('stImportMsg');
  msg.textContent = preview ? 'Reading…' : 'Importing…';
  const r = await (await fetch('/api/strength/import', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({text: document.getElementById('stPaste').value, date: document.getElementById('stDate').value,
                          person: document.getElementById('stPerson').value, preview})})).json();
  if (!r.ok) { msg.textContent = r.error || 'Could not read that'; return; }
  const skipped = (r.skipped || []).length
    ? `<div class="why-line"><strong>Not understood (${r.skipped.length}):</strong> ${r.skipped.map(grEsc).join(' · ')}</div>` : '';
  if (preview) {
    msg.textContent = `Found ${r.rows.length} sets.`;
    document.getElementById('stPreview').innerHTML = `<table class="st-table st-preview"><thead><tr><th>Date</th><th>Lift</th><th>Weight</th><th>Reps</th><th>Sets</th></tr></thead><tbody>
      ${r.rows.map(x => `<tr><td>${x.date}</td><td>${grEsc(x.name)}</td><td>${x.weight_kg ? x.weight_kg + ' kg' : 'BW'}</td><td>${x.reps}</td><td>${x.sets}</td></tr>`).join('')}
      </tbody></table>${skipped}`;
  } else {
    msg.textContent = `Imported ${r.added} sets${r.duplicates ? ` (${r.duplicates} already there)` : ''}.`;
    document.getElementById('stPreview').innerHTML = skipped;
    loadStrength();
  }
}

async function stUploadCsv(input) {
  const f = input.files[0]; if (!f) return;
  const fd = new FormData(); fd.append('file', f);
  const msg = document.getElementById('stImportMsg');
  msg.textContent = 'Uploading…';
  const r = await (await fetch('/api/strength/import-csv', {method: 'POST', body: fd})).json();
  input.value = '';
  if (!r.ok) { msg.textContent = r.error; return; }
  msg.textContent = `${r.format === 'hevy' ? 'Hevy' : 'Strong'}: imported ${r.added} sets${r.duplicates ? ` (${r.duplicates} already there)` : ''}.`
    + (r.unknown.length ? ` Not rated: ${r.unknown.slice(0, 8).join(', ')}${r.unknown.length > 8 ? '…' : ''}` : '');
  loadStrength();
}

async function stAddSet() {
  const body = {lift: document.getElementById('stAddLift').value, weight_kg: document.getElementById('stAddW').value || 0,
                reps: document.getElementById('stAddR').value, sets: document.getElementById('stAddS').value || 1,
                date: document.getElementById('stDate').value};
  const r = await (await fetch('/api/strength/sets', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})).json();
  if (!r.ok) { alert(r.error); return; }
  document.getElementById('stAddW').value = ''; document.getElementById('stAddR').value = '';
  loadStrength();
}

async function stDeleteSet(id) {
  await fetch(`/api/strength/sets/${id}`, {method: 'DELETE'});
  loadStrength();
}
