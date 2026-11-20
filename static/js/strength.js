// Strength tab on /training: muscle-group ratings, lifts, import from Notes / Hevy / Strong.

const ST_LEVEL_COLORS = {
  'Untrained': '#8a94a6', 'Beginner': '#e5484d', 'Novice': '#f08c00',
  'Intermediate': '#d4a514', 'Advanced': '#30a46c', 'Elite': '#3e8ef7', 'No data': null,
};
let stData = null;

function stColor(g) {
  if (!g || g.score == null) return 'var(--surface-2)';
  return ST_LEVEL_COLORS[g.level] || '#8a94a6';
}

// Simple front/back figures: each muscle region is a shape keyed by group.
const ST_FRONT = [
  ['traps', 'path', 'M84 54 L116 54 L126 64 L74 64 Z'],
  ['shoulders', 'ellipse', 64, 74, 13, 12], ['shoulders', 'ellipse', 136, 74, 13, 12],
  ['chest', 'rect', 74, 66, 25, 34, 6], ['chest', 'rect', 101, 66, 25, 34, 6],
  ['biceps', 'ellipse', 56, 108, 9, 19], ['biceps', 'ellipse', 144, 108, 9, 19],
  ['forearms', 'ellipse', 50, 150, 8, 21], ['forearms', 'ellipse', 150, 150, 8, 21],
  ['abs', 'rect', 81, 104, 38, 66, 8],
  ['quads', 'ellipse', 86, 228, 15, 42], ['quads', 'ellipse', 114, 228, 15, 42],
  ['calves', 'ellipse', 86, 322, 10, 30], ['calves', 'ellipse', 114, 322, 10, 30],
];
const ST_BACK = [
  ['upper_back', 'rect', 76, 66, 48, 42, 8],
  ['traps', 'path', 'M100 48 L128 64 L100 98 L72 64 Z'],
  ['shoulders', 'ellipse', 64, 74, 13, 12], ['shoulders', 'ellipse', 136, 74, 13, 12],
  ['lats', 'path', 'M74 100 L90 106 L92 150 L78 136 Z'], ['lats', 'path', 'M126 100 L110 106 L108 150 L122 136 Z'],
  ['triceps', 'ellipse', 56, 108, 9, 19], ['triceps', 'ellipse', 144, 108, 9, 19],
  ['forearms', 'ellipse', 50, 150, 8, 21], ['forearms', 'ellipse', 150, 150, 8, 21],
  ['lower_back', 'rect', 87, 138, 26, 34, 6],
  ['glutes', 'ellipse', 88, 192, 14, 16], ['glutes', 'ellipse', 112, 192, 14, 16],
  ['hamstrings', 'ellipse', 86, 246, 14, 36], ['hamstrings', 'ellipse', 114, 246, 14, 36],
  ['calves', 'ellipse', 86, 322, 11, 28], ['calves', 'ellipse', 114, 322, 11, 28],
];

function stSilhouette() {
  // Neutral body underneath the muscle regions
  return `<g fill="var(--surface-2)" stroke="var(--border)" stroke-width="1">
    <circle cx="100" cy="30" r="17"/>
    <rect x="92" y="44" width="16" height="12" rx="3"/>
    <rect x="70" y="58" width="60" height="122" rx="18"/>
    <rect x="44" y="64" width="22" height="112" rx="11"/><rect x="134" y="64" width="22" height="112" rx="11"/>
    <circle cx="50" cy="182" r="8"/><circle cx="150" cy="182" r="8"/>
    <rect x="70" y="172" width="29" height="180" rx="13"/><rect x="101" y="172" width="29" height="180" rx="13"/>
    <ellipse cx="85" cy="360" rx="13" ry="7"/><ellipse cx="115" cy="360" rx="13" ry="7"/>
  </g>`;
}

function stShape(spec, groups) {
  const [key, kind, ...a] = spec, g = groups[key];
  const tip = g ? `${g.name}: ${g.score == null ? 'no data' : `${g.level} (${g.score})`}` : key;
  const attrs = `fill="${stColor(g)}" stroke="var(--bg, #000)" stroke-opacity="0.25" data-group="${key}" class="st-region"`;
  const shape = kind === 'ellipse' ? `<ellipse cx="${a[0]}" cy="${a[1]}" rx="${a[2]}" ry="${a[3]}" ${attrs}>`
    : kind === 'rect' ? `<rect x="${a[0]}" y="${a[1]}" width="${a[2]}" height="${a[3]}" rx="${a[4] || 0}" ${attrs}>`
    : `<path d="${a[0]}" ${attrs}>`;
  return shape + `<title>${grEsc(tip)}</title></${kind}>`;
}

function stFigure(specs, groups, label) {
  return `<figure class="st-figure"><svg viewBox="30 0 140 372" role="img" aria-label="${label} muscle ratings">
    ${stSilhouette()}${specs.map(s => stShape(s, groups)).join('')}</svg><figcaption>${label}</figcaption></figure>`;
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

  document.getElementById('stBodies').innerHTML = stFigure(ST_FRONT, d.groups, 'Front') + stFigure(ST_BACK, d.groups, 'Back');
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
