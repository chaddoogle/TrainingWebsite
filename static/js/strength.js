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

// Anatomical front/back figures. Muscles are drawn for the figure's right side
// (viewer's left) and mirrored across x=100; each path is keyed by muscle group.
const ST_MIRROR = 'translate(200,0) scale(-1,1)';

// Body outline, left half (mirrored for the right half)
const ST_BODY_HALF = `M100 56 L93 57 Q92 63 90 66 Q74 66 62 72 Q50 79 50 96 L47 118 Q42 142 43 160 L41 182
  Q40 194 46 198 Q54 199 55 188 L58 160 Q64 138 67 118 L72 104 Q71 128 75 148 Q73 164 75 180
  Q68 214 71 248 L74 274 Q69 300 72 330 L75 352 Q68 362 74 366 L93 366 Q96 360 92 352 L91 300
  L93 276 Q98 242 98 212 L100 204 Z`;

const ST_FRONT_MUSCLES = [
  // [group, path, mirrored?]
  ['traps', 'M90 66 Q80 68 70 72 Q80 75 92 74 Z', true],
  ['shoulders', 'M70 72 Q56 74 52 90 Q51 102 56 108 Q60 96 68 90 Q75 84 74 76 Z', true],
  ['chest', 'M99 76 Q86 74 76 78 Q70 88 72 98 Q80 108 99 104 Z', true],
  ['biceps', 'M56 110 Q50 124 51 138 Q56 144 61 138 Q67 122 67 104 Q62 104 56 110 Z', true],
  ['forearms', 'M51 143 Q45 160 44 180 Q48 184 52 182 Q60 164 63 140 Q57 146 51 143 Z', true],
  ['abs', 'M88 108 Q93 106 99 107 L99 121 L88 121 Z', true],
  ['abs', 'M88 124 L99 124 L99 138 L88 138 Z', true],
  ['abs', 'M88 141 L99 141 L99 155 L88 155 Z', true],
  ['abs', 'M88 158 L99 158 L99 180 Q93 178 89 172 Z', true],
  ['abs', 'M75 104 Q72 124 76 150 Q78 166 84 174 L86 160 L86 108 Z', true],          // obliques
  ['quads', 'M78 186 Q70 212 72 242 Q75 262 86 270 Q91 252 93 226 Q95 202 92 186 Q85 182 78 186 Z', true],
  ['calves', 'M75 288 Q70 310 74 336 Q78 348 84 348 Q90 322 89 290 Q82 284 75 288 Z', true],
];

const ST_BACK_MUSCLES = [
  ['traps', 'M100 56 Q92 62 70 72 Q84 78 90 90 L100 118 L110 90 Q116 78 130 72 Q108 62 100 56 Z', false],
  ['shoulders', 'M70 72 Q56 74 52 90 Q51 102 56 108 Q60 96 68 90 Q75 84 74 76 Z', true],
  ['upper_back', 'M89 92 Q80 86 72 88 Q72 98 78 106 L96 110 Z', true],
  ['lats', 'M74 104 Q70 124 77 146 Q85 154 91 150 L99 138 L99 122 L96 112 L78 108 Z', true],
  ['triceps', 'M56 110 Q50 124 51 138 Q56 144 61 138 Q67 122 67 104 Q62 104 56 110 Z', true],
  ['forearms', 'M51 143 Q45 160 44 180 Q48 184 52 182 Q60 164 63 140 Q57 146 51 143 Z', true],
  ['lower_back', 'M92 151 L99 141 L99 186 L91 184 Q89 166 92 151 Z', true],
  ['glutes', 'M99 188 Q86 182 79 192 Q74 208 81 218 Q92 224 99 218 Z', true],
  ['hamstrings', 'M80 224 Q74 248 78 272 Q84 278 90 272 Q97 248 96 226 Q88 220 80 224 Z', true],
  ['calves', 'M77 286 Q69 304 75 328 Q81 336 86 328 Q92 306 89 286 Q83 282 77 286 Z', true],
];

function stRegion(key, d, groups) {
  const g = groups[key];
  const tip = g ? `${g.name}: ${g.score == null ? 'no data' : `${g.level} (${g.score})`}` : key;
  return `<path d="${d}" fill="${stColor(g)}" class="st-region${g && g.score == null ? ' is-nodata' : ''}" data-group="${key}"><title>${grEsc(tip)}</title></path>`;
}

// ── Figure styles: 'anime' (cel-shaded fighter) or 'classic' ─────────────────
const ST_SKINS = ['anime', 'chibi', 'pixel', 'comic', 'samurai', 'sumi', 'mech', 'neon', 'marble'];
let stFigureStyle = 'anime';
try { stFigureStyle = localStorage.getItem('stFigureStyle') || 'anime'; } catch (e) { /* storage unavailable */ }

function setFigureStyle(style) {
  stFigureStyle = style;
  try { localStorage.setItem('stFigureStyle', style); } catch (e) { /* storage unavailable */ }
  if (stData) stRenderBodies(stData);
}

// Anime head pieces (original character): spiky hair, fight headband, face
const ST_ANIME_HAIR_FRONT = `M81 33 L74 22 L84 21 L78 8 L90 14 L91 1 L100 10 L107 0 L110 13 L121 6 L117 20 L127 21
  L119 33 Q118 15 100 13 Q82 15 81 33 Z`;
const ST_ANIME_BANGS = `M84 24 Q100 12 116 24 L113 33 L109 24 L105 34 L100 24 L95 34 L91 24 L87 33 Z`;
const ST_ANIME_HAIR_BACK = `M82 36 L73 24 L83 22 L77 9 L90 14 L91 1 L100 10 L107 0 L110 13 L122 6 L118 21 L128 23
  L119 36 Q120 50 108 54 L100 50 L92 54 Q80 50 82 36 Z`;
const ST_ANIME_FACE = `M85 28 Q85 46 100 55 Q115 46 115 28 Q115 16 100 15 Q85 16 85 28 Z`;

function stSpeedLines(cx, cy) {
  let out = '';
  for (let i = 0; i < 44; i++) {
    const a = (i / 44) * Math.PI * 2 + (i % 3) * 0.03;
    const r1 = 120 + (i % 4) * 14, r2 = 260;
    out += `<line x1="${(cx + Math.cos(a) * r1).toFixed(1)}" y1="${(cy + Math.sin(a) * r1).toFixed(1)}"
      x2="${(cx + Math.cos(a) * r2).toFixed(1)}" y2="${(cy + Math.sin(a) * r2).toFixed(1)}" stroke-width="${1 + (i % 3) * 0.8}"/>`;
  }
  return `<g class="st-speed">${out}</g>`;
}

function stHead(label, anime) {
  if (!anime) return `<ellipse cx="100" cy="34" rx="15" ry="19" class="st-head-plain"/>`;
  if (label === 'Back') {
    return `<g class="st-anime-head">
      <path d="M104 25 Q122 26 138 14 L141 21 Q126 34 106 31 Z" class="st-band-tail"/>
      <path d="M104 28 Q118 34 132 36 L131 42 Q116 40 103 32 Z" class="st-band-tail"/>
      <path d="${ST_ANIME_HAIR_BACK}" class="st-hair"/>
      <path d="M83 25 Q100 30 117 25 L117 31 Q100 36 83 31 Z" class="st-band"/>
      <circle cx="104" cy="29" r="3.2" class="st-band"/>
    </g>`;
  }
  return `<g class="st-anime-head">
    <path d="${ST_ANIME_HAIR_FRONT}" class="st-hair"/>
    <path d="${ST_ANIME_FACE}" class="st-skin"/>
    <path d="M100 55 Q108 50 112 42 Q110 50 100 55 Z" class="st-skin-shadow"/>
    <path d="${ST_ANIME_BANGS}" class="st-hair"/>
    <path d="M85 25 Q100 21 115 25 L115 30 Q100 26 85 30 Z" class="st-band"/>
    <path d="M88 33 L97 35.5" class="st-ink-line"/><path d="M112 33 L103 35.5" class="st-ink-line"/>
    <path d="M89 37 L97 37.5 L96 41.5 Q91 42 89 39 Z" class="st-eye"/><path d="M111 37 L103 37.5 L104 41.5 Q109 42 111 39 Z" class="st-eye"/>
    <circle cx="94.2" cy="39.2" r="1.7" class="st-pupil"/><circle cx="105.8" cy="39.2" r="1.7" class="st-pupil"/>
    <circle cx="94.8" cy="38.5" r="0.55" fill="#fff"/><circle cx="106.4" cy="38.5" r="0.55" fill="#fff"/>
    <path d="M99 44 L100 46 L101 44" class="st-ink-thin"/>
    <path d="M96 49.5 Q100 48.5 104 49.5" class="st-ink-thin"/>
  </g>`;
}

function stFigure(muscles, groups, label, aura) {
  const anime = false;
  const one = muscles.filter(m => !m[2]).map(m => stRegion(m[0], m[1], groups)).join('');
  const half = muscles.filter(m => m[2]).map(m => stRegion(m[0], m[1], groups)).join('');
  // Shading laid over every muscle, ignoring the mouse
  const shadeOne = muscles.filter(m => !m[2]).map(m => `<path d="${m[1]}"/>`).join('');
  const shadeHalf = muscles.filter(m => m[2]).map(m => `<path d="${m[1]}"/>`).join('');
  const id = `${label}${anime ? 'A' : 'C'}`;
  const shade = anime
    // Cel shading: hard-edged highlight top-left, hard shadow bottom-right
    ? `<linearGradient id="stShade${id}" x1="0" y1="0" x2="0.7" y2="1">
        <stop offset="0" stop-color="#fff" stop-opacity="0.38"/><stop offset="0.22" stop-color="#fff" stop-opacity="0.38"/>
        <stop offset="0.22" stop-color="#fff" stop-opacity="0"/><stop offset="0.62" stop-color="#000" stop-opacity="0"/>
        <stop offset="0.62" stop-color="#1a0b2e" stop-opacity="0.32"/><stop offset="1" stop-color="#1a0b2e" stop-opacity="0.32"/></linearGradient>`
    : `<linearGradient id="stShade${id}" x1="0" y1="0" x2="0.35" y2="1">
        <stop offset="0" stop-color="#fff" stop-opacity="0.28"/><stop offset="0.55" stop-color="#fff" stop-opacity="0"/>
        <stop offset="1" stop-color="#000" stop-opacity="0.22"/></linearGradient>`;
  const body = `<path d="${ST_BODY_HALF}"/><path d="${ST_BODY_HALF}" transform="${ST_MIRROR}"/>`;
  return `<figure class="st-figure ${anime ? 'is-anime' : ''}"><svg viewBox="34 -4 132 378" role="img" aria-label="${label} muscle ratings">
    <defs>${shade}
      <filter id="stAura${id}" filterUnits="userSpaceOnUse" x="0" y="-40" width="200" height="460"><feGaussianBlur stdDeviation="5"/></filter>
      <clipPath id="stClip${id}"><rect x="34" y="-4" width="132" height="378" rx="10"/></clipPath></defs>
    ${anime ? `<g clip-path="url(#stClip${id})">${stSpeedLines(100, 170)}</g>
      <g filter="url(#stAura${id})" class="st-aura" style="stroke:${aura}">${body}</g>` : ''}
    <g class="st-body st-body-outline">${body}</g>
    <g class="st-body st-body-fill">${body}</g>
    ${stHead(label, anime)}
    <g class="st-muscles">${one}${half}<g transform="${ST_MIRROR}">${half}</g></g>
    <g class="st-shade" fill="url(#stShade${id})">${shadeOne}${shadeHalf}<g transform="${ST_MIRROR}">${shadeHalf}</g></g>
    <line x1="100" y1="${label === 'Back' ? 118 : 74}" x2="100" y2="${label === 'Back' ? 186 : 182}" class="st-midline"/>
  </svg><figcaption>${label}</figcaption></figure>`;
}

function stRenderBodies(d) {
  const aura = (d.overall_level && ST_LEVEL_COLORS[d.overall_level]) || '#8a94a6';
  const level = d.overall_level ? `${d.overall_level} ${d.overall}` : '';
  const skin = ST_SKINS.includes(stFigureStyle) ? stFigureStyle : null;
  document.getElementById('stBodies').innerHTML = skin && typeof stAnimeFigure === 'function'
    ? AF_MARBLE_DEFS
      + stAnimeFigure(d.groups, 'Front', aura, ST_LEVEL_COLORS, level, skin) + stAnimeFigure(d.groups, 'Back', aura, ST_LEVEL_COLORS, '', skin)
    : stFigure(ST_FRONT_MUSCLES, d.groups, 'Front', aura) + stFigure(ST_BACK_MUSCLES, d.groups, 'Back', aura);
  const sel = document.getElementById('stStyleSelect');
  if (sel) sel.value = skin || 'classic';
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
