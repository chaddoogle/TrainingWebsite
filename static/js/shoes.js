// Shoes: the Shoes card on Training → Runs, and the shoe picker on each run card
// (grRunCard in common.js calls grShoePicker when this script is loaded).

let GR_SHOES = null;           // [{id, name, km, photo_url, color1, color2, ...}]
let GR_SHOES_INFO = {};
let GR_SHOE_FILTER = false;    // Runs list: only runs with no shoe / a Strava–Garmin mismatch
let GR_SHOE_ONLY = null;       // Runs list: only runs in this shoe (click a shoe)
const GR_SHOE_STYLES = {cutout: 'A · Cut-out', white: 'B · White card', glow: 'C · Cut-out + glow', banner: 'D · Photo banner'};

function grShoeIcon(s, size = 44) {
  if (s && s.photo_url) return `<img loading="lazy" decoding="async" class="shoe-photo${s.keep_bg ? ' keep-bg' : ''}" src="${grEsc(s.photo_url)}" data-src="${grEsc(s.photo_url)}" alt="" style="width:${size}px;height:${size}px;"${s.keep_bg ? '' : ' onload="grCutout(this)"'}
    data-c1="${grEsc(s.color1 || '')}" data-c2="${grEsc(s.color2 || '')}" data-size="${size}" onerror="grShoeImgFail(this)">`;
  const c1 = (s && s.color1) || '#64748b', c2 = (s && s.color2) || '#e2e8f0';
  return `<svg class="shoe-icon" viewBox="0 0 64 40" width="${size}" height="${Math.round(size * 0.62)}" aria-hidden="true">
    <path d="M4 30 C4 22 8 18 14 16 L24 8 C27 6 30 7 31 10 L33 15 C40 16 50 19 56 23 C60 25 61 28 60 31 Z" fill="${c1}"/>
    <path d="M24 9 L29 17 M20 12 L25 19 M16 15 L21 21" stroke="${c2}" stroke-width="2" stroke-linecap="round"/>
    <path d="M3 30 H61 C61 34 59 36 55 36 H7 C4 36 3 34 3 30 Z" fill="${c2}"/>
  </svg>`;
}

// A photo that won't load (e.g. its file is gone) → the coloured shoe icon instead
function grShoeImgFail(img) {
  const tmp = document.createElement('span');
  tmp.innerHTML = grShoeIcon({color1: img.dataset.c1, color2: img.dataset.c2}, +img.dataset.size || 44);
  img.replaceWith(tmp.firstElementChild);
}

// ── Tidy product photos: remove the background and trim to the shoe ───────────
// 1. Read the background colour from the photo's border (median), so grey studio
//    backgrounds work as well as white ones.
// 2. Flood-fill from the border: a pixel is background if it's close to that colour,
//    or a smooth step (gradient / soft shadow) from background next to it — the fill
//    stops where the colour jumps, i.e. at the shoe's edge.
// 3. Feather the edge: border pixels of the shoe get partial alpha with the
//    background colour taken back out, so there's no light halo on the dark card.
// 4. Trim to the shoe and centre it on a square, so every pair shows at the same size.
const GR_CUTOUTS = {};
function grCutout(img) {
  if (img.dataset.cut) return;
  const style = (GR_SHOES_INFO && GR_SHOES_INFO.style) || 'glow';
  const clear = ['cutout', 'glow'].includes(style);
  const key = `${img.dataset.src}|${clear}`;
  if (GR_CUTOUTS[key]) { grApplyCut(img, GR_CUTOUTS[key]); return; }
  try {
    const w = Math.min(img.naturalWidth, 600), h = Math.round(img.naturalHeight * w / img.naturalWidth);
    if (!w || !h) return;
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    const ctx = c.getContext('2d', {willReadFrequently: true}); ctx.drawImage(img, 0, 0, w, h);
    const d = ctx.getImageData(0, 0, w, h), px = d.data, N = w * h;

    // 1. background colour = median of the border
    const border = [];
    for (let x = 0; x < w; x++) border.push(x, (h - 1) * w + x);
    for (let y = 1; y < h - 1; y++) border.push(y * w, y * w + w - 1);
    const med = ch => { const v = border.map(p => px[p * 4 + ch]).sort((a, b) => a - b); return v[v.length >> 1]; };
    const bg = [med(0), med(1), med(2)];
    const dBg = p => Math.hypot(px[p * 4] - bg[0], px[p * 4 + 1] - bg[1], px[p * 4 + 2] - bg[2]);
    const step = (p, q) => Math.hypot(px[p * 4] - px[q * 4], px[p * 4 + 1] - px[q * 4 + 1], px[p * 4 + 2] - px[q * 4 + 2]);
    const grey = p => Math.max(px[p * 4], px[p * 4 + 1], px[p * 4 + 2]) - Math.min(px[p * 4], px[p * 4 + 1], px[p * 4 + 2]) < 22;

    // a pale sole can be as light as the background, but is tinted where studio paper and its shadows are neutral
    const tinted = p => Math.max(Math.abs(px[p * 4 + 2] - px[p * 4] - bg[2] + bg[0]), Math.abs(px[p * 4 + 1] - px[p * 4] - bg[1] + bg[0])) > 6;

    // 2. flood fill
    const isBg = new Uint8Array(N), stack = [];
    for (const p of border) if (dBg(p) < 45) { isBg[p] = 1; stack.push(p); }
    while (stack.length) {
      const p = stack.pop(), x = p % w, y = (p / w) | 0;
      const nb = [x > 0 ? p - 1 : -1, x < w - 1 ? p + 1 : -1, y > 0 ? p - w : -1, y < h - 1 ? p + w : -1];
      for (const q of nb) {
        if (q < 0 || isBg[q] || tinted(q)) continue;
        const db = dBg(q), s = step(p, q);
        // close to the background colour, or a gentle step from background
        // (gradients; soft grey shadows up to quite dark)
        // ...but never into something clearly brighter than the background (white soles, highlights)
        const brighter = (px[q * 4] + px[q * 4 + 1] + px[q * 4 + 2]) / 3 - (bg[0] + bg[1] + bg[2]) / 3 > 14
                         && (px[q * 4] + px[q * 4 + 1] + px[q * 4 + 2]) > (px[p * 4] + px[p * 4 + 1] + px[p * 4 + 2]) + 12;
        if (brighter) continue;
        if (db < 30 || (s < 9 && (db < 70 || (grey(q) && db < 120)))) { isBg[q] = 1; stack.push(q); }
      }
    }
    // the photo had no real background (e.g. a close-up): leave it alone
    let bgCount = 0; for (let p = 0; p < N; p++) bgCount += isBg[p];
    if (bgCount < N * 0.08) return;

    // 2b. the shadow under the shoe: greyish, darker than the background (but not as dark
    // as a black sole), in the lower half of the shoe, reached through smooth steps only
    let sy0 = h, sy1 = -1;
    for (let p = 0; p < N; p++) if (!isBg[p]) { const y = (p / w) | 0; if (y < sy0) sy0 = y; if (y > sy1) sy1 = y; }
    const midY = (sy0 + sy1) / 2, bgLum = (bg[0] + bg[1] + bg[2]) / 3;
    const lum = p => (px[p * 4] + px[p * 4 + 1] + px[p * 4 + 2]) / 3;
    const isShadow = p => ((p / w) | 0) >= midY && Math.max(px[p * 4], px[p * 4 + 1], px[p * 4 + 2])
      - Math.min(px[p * 4], px[p * 4 + 1], px[p * 4 + 2]) < 30 && lum(p) >= 60 && lum(p) < bgLum + 3;
    for (let p = 0; p < N; p++) if (isBg[p]) stack.push(p);
    while (stack.length) {
      const p = stack.pop(), x = p % w, y = (p / w) | 0;
      for (const q of [x > 0 ? p - 1 : -1, x < w - 1 ? p + 1 : -1, y > 0 ? p - w : -1, y < h - 1 ? p + w : -1]) {
        if (q < 0 || isBg[q] || tinted(q) || !isShadow(q) || step(p, q) > 26) continue;
        isBg[q] = 1; stack.push(q);
      }
    }

    // 2b'. peel background-coloured pixels off the outline (JPEG fringe), two layers deep
    for (let pass = 0; pass < 2; pass++) {
      const peel = [];
      for (let p = 0; p < N; p++) {
        if (isBg[p] || dBg(p) >= 40) continue;
        const x = p % w, y = (p / w) | 0;
        if ((x > 0 && isBg[p - 1]) || (x < w - 1 && isBg[p + 1]) || (y > 0 && isBg[p - w]) || (y < h - 1 && isBg[p + w])) peel.push(p);
      }
      peel.forEach(p => { isBg[p] = 1; });
    }

    // 2c. keep only the shoe: drop specks and scraps not joined to the main shape
    const comp = new Int32Array(N).fill(-1), sizes = [];
    for (let s0 = 0; s0 < N; s0++) {
      if (isBg[s0] || comp[s0] >= 0) continue;
      const id = sizes.length; let n = 0; comp[s0] = id; stack.push(s0);
      while (stack.length) {
        const p = stack.pop(), x = p % w, y = (p / w) | 0; n++;
        for (const q of [x > 0 ? p - 1 : -1, x < w - 1 ? p + 1 : -1, y > 0 ? p - w : -1, y < h - 1 ? p + w : -1])
          if (q >= 0 && !isBg[q] && comp[q] < 0) { comp[q] = id; stack.push(q); }
      }
      sizes.push(n);
    }
    const biggest = Math.max(0, ...sizes);
    for (let p = 0; p < N; p++) if (!isBg[p] && sizes[comp[p]] < biggest * 0.02) isBg[p] = 1;

    // 3. alpha + feathered, de-haloed edge
    const alpha = new Uint8ClampedArray(N);
    for (let p = 0; p < N; p++) alpha[p] = isBg[p] ? 0 : 255;
    for (let p = 0; p < N; p++) {
      if (isBg[p]) continue;
      const x = p % w, y = (p / w) | 0;
      const edge = (x > 0 && isBg[p - 1]) || (x < w - 1 && isBg[p + 1]) || (y > 0 && isBg[p - w]) || (y < h - 1 && isBg[p + w]);
      if (!edge) continue;
      const a = Math.min(1, Math.max(0.2, dBg(p) / 90));
      alpha[p] = Math.round(a * 255);
      // colour from the solid shoe pixels around it (no background tint, no amplified noise)
      let n = 0, r = 0, g = 0, b = 0;
      for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) {
        const xx = x + dx, yy = y + dy, q = yy * w + xx;
        if (xx < 0 || yy < 0 || xx >= w || yy >= h || isBg[q]) continue;
        const qe = (xx > 0 && isBg[q - 1]) || (xx < w - 1 && isBg[q + 1]) || (yy > 0 && isBg[q - w]) || (yy < h - 1 && isBg[q + w]);
        if (qe) continue;
        n++; r += px[q * 4]; g += px[q * 4 + 1]; b += px[q * 4 + 2];
      }
      if (n) { px[p * 4] = r / n; px[p * 4 + 1] = g / n; px[p * 4 + 2] = b / n; }
    }
    // bounding box of the shoe
    let x0 = w, y0 = h, x1 = -1, y1 = -1;
    for (let p = 0; p < N; p++) if (alpha[p] > 40) {
      const x = p % w, y = (p / w) | 0;
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    if (x1 < 0) return;
    for (let p = 0; p < N; p++) px[p * 4 + 3] = alpha[p];
    // glow colour: the most common vivid colour on the shoe (hue buckets of saturated, bright pixels)
    const buckets = {};
    for (let p = 0; p < N; p += 2) {
      if (alpha[p] < 250) continue;
      const r = px[p * 4], g = px[p * 4 + 1], b = px[p * 4 + 2], mx = Math.max(r, g, b), mn = Math.min(r, g, b);
      if (mx < 110 || mx - mn < 70) continue;
      let hue = mx === r ? (g - b) / (mx - mn) : mx === g ? 2 + (b - r) / (mx - mn) : 4 + (r - g) / (mx - mn);
      const k = Math.round(((hue * 60 + 360) % 360) / 30) % 12;
      const bk = buckets[k] ||= {n: 0, r: 0, g: 0, b: 0};
      bk.n++; bk.r += r; bk.g += g; bk.b += b;
    }
    const top = Object.values(buckets).sort((a, b) => b.n - a.n)[0];
    const glow = top && top.n > 30 ? `rgb(${Math.round(top.r / top.n)}, ${Math.round(top.g / top.n)}, ${Math.round(top.b / top.n)})` : '';
    ctx.putImageData(d, 0, 0);

    // 4. trim + centre on a square (white behind it for looks B and D)
    const bw = x1 - x0 + 1, bh = y1 - y0 + 1, side = Math.round(Math.max(bw, bh) / 0.92);
    const out = document.createElement('canvas'); out.width = out.height = side;
    const o = out.getContext('2d');
    if (!clear) { o.fillStyle = '#fff'; o.fillRect(0, 0, side, side); }
    o.drawImage(c, x0, y0, bw, bh, Math.round((side - bw) / 2), Math.round((side - bh) / 2), bw, bh);
    GR_CUTOUTS[key] = {src: out.toDataURL('image/png'), glow};
    grApplyCut(img, GR_CUTOUTS[key]);
  } catch (e) { /* leave the original photo */ }
}

function grApplyCut(img, cut) {
  img.dataset.cut = 1;
  img.src = cut.src;
  if (cut.glow) img.style.setProperty('--glow', cut.glow);
}

async function setShoeStyle(style) {
  GR_SHOES_INFO.style = style;
  renderShoes();
  if (typeof loadActivities === 'function' && document.getElementById('activityList')) loadActivities(currentPage || 0);
  await fetch('/api/shoes/style', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({style})});
}

function showShoeRuns(id) {
  GR_SHOE_ONLY = GR_SHOE_ONLY === id ? null : id;
  GR_SHOE_FILTER = false;
  renderShoes();
  if (typeof loadActivities === 'function') loadActivities(0);
  if (GR_SHOE_ONLY) document.getElementById('activityList').scrollIntoView({behavior: 'smooth', block: 'start'});
}

// ── Picker on a run card ──────────────────────────────────────────────────────
function grShoePicker(a) {
  if (!GR_SHOES || !GR_SHOES.length) return '';     // no shoes at all: no picker on runs
  const cur = GR_SHOES.find(s => s.id === a.shoe_id);
  const opts = GR_SHOES.filter(s => !s.retired || s.id === a.shoe_id)
    .map(s => `<option value="${s.id}"${s.id === a.shoe_id ? ' selected' : ''}>${grEsc(s.name)}${s.retired ? ' (retired)' : ''}</option>`).join('');
  return `<div class="run-shoe" id="runShoe${a.id}">
    <span class="run-shoe-icon">${grShoeIcon(cur, 28)}</span>
    <select class="run-shoe-select" onchange="grSetRunShoe(${a.id}, this)" title="Change the shoe on Strava and Garmin">
      <option value=""${cur || a.shoe_other ? '' : ' selected'}>${cur ? 'No shoe' : 'No shoe set'}</option>${opts}
      <option value="other"${!cur && a.shoe_other ? ' selected' : ''}>Other (not one of my shoes)</option>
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
      body: JSON.stringify({shoe_id: sel.value === 'other' ? 'other' : sel.value ? +sel.value : null})})).json();
  } catch (e) { r = {ok: false, error: e.message}; }
  sel.disabled = false;
  const parts = Object.entries(r.results || {}).map(([k, v]) => `${k === 'strava' ? 'Strava' : k === 'garmin' ? 'Garmin' : k === 'app' ? 'Marked as Other' : ''} ${v === 'ok' ? '✓' : v}`.trim());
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
  renderShoeAdvice(d.advice);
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
  // Look C (cut-out + glow) was picked; the others stay available via setShoeStyle('cutout'|'white'|'banner')
  const style = info.style || 'glow';
  el.className = `shoe-grid style-${style}`;
  const only = GR_SHOE_ONLY && GR_SHOES.find(s => s.id === GR_SHOE_ONLY);
  if (only) document.getElementById('shoesNotice').insertAdjacentHTML('beforeend',
    `<p class="why-line shoe-issues">Showing the ${only.runs} run${only.runs === 1 ? '' : 's'} in <strong>${grEsc(only.name)}</strong>
     <button class="btn btn-secondary btn-sm" onclick="showShoeRuns(${only.id})">Show all runs</button></p>`);
  const showRetired = document.getElementById('shoesShowRetired').checked;
  const list = GR_SHOES.filter(s => showRetired || !s.retired);
  // No shoes at all (none in Strava or Garmin): hide the card; it comes back once a sync finds some
  document.getElementById('shoesCard').style.display = GR_SHOES.length ? '' : 'none';
  if (!GR_SHOES.length) return;
  el.innerHTML = list.map(shoeTile).join('') || '<p class="muted">All your shoes are retired.</p>';
}

// How fast a pair is wearing out (shoes.advice)
function shoeWear(s) {
  if (s.worn_out) return '<div class="shoe-wear soon">Worn out. Time for a new pair?</div>';
  const w = ((GR_SHOES_INFO.advice || {}).shoes || []).find(x => x.id === s.id);
  if (!w || !w.per_week) return '<div class="shoe-wear">Not used in the last 6 weeks</div>';
  return `<div class="shoe-wear${w.weeks_left != null && w.weeks_left <= 4 ? ' soon' : ''}">${w.per_week} km a week, ${w.share}% of your running${
    w.wears_out && w.weeks_left < 52 ? `. Worn out around ${grDate(w.wears_out, {month: 'long', year: 'numeric'})}` : ''}</div>`;
}

function shoeTile(s) {
  const pct = s.retire_km ? Math.min(100, Math.round(s.km / s.retire_km * 100)) : 0;
  const where = [s.strava_gear_id ? 'Strava' : null, s.garmin_uuid ? 'Garmin' : null].filter(Boolean).join(' + ');
  const others = GR_SHOES.filter(o => o.id !== s.id && ((s.strava_gear_id && !o.strava_gear_id && o.garmin_uuid) || (s.garmin_uuid && !o.garmin_uuid && o.strava_gear_id)));
  const pair = !(s.strava_gear_id && s.garmin_uuid) && others.length
    ? `<label class="shoe-field">Same pair as
         <select onchange="shoePatch(${s.id}, {pair_with: +this.value})"><option value="">— pick ${s.strava_gear_id ? 'Garmin' : 'Strava'} shoe —</option>
         ${others.map(o => `<option value="${o.id}">${grEsc(o.name)}</option>`).join('')}</select></label>` : '';
  return `<div class="shoe-tile${s.retired ? ' is-retired' : ''}${s.worn_out ? ' is-worn' : ''}${GR_SHOE_ONLY === s.id ? ' is-picked' : ''}" style="--shoe-c1:${grEsc(s.color1 || '#3b82f6')}">
    <div class="shoe-top">
      <div class="shoe-pic" onclick="showShoeRuns(${s.id})" title="Show the runs in this shoe">${grShoeIcon(s, 72)}</div>
      <div class="shoe-main">
        ${s.model ? `<div class="shoe-model">${grEsc(s.model)}</div>` : ''}
        <div class="shoe-nick">${grEsc(s.nick || s.name)}</div>
        <div class="shoe-km"><strong>${Math.round(s.km)}</strong> / ${s.retire_km} km · <a href="#" onclick="showShoeRuns(${s.id}); return false;" title="Show these runs">${s.runs} run${s.runs === 1 ? '' : 's'}</a>${s.last_used ? ` · last ${grDate(s.last_used, {day: 'numeric', month: 'short'})}` : ''}</div>
        <div class="shoe-bar"><div style="width:${pct}%"></div></div>
        ${s.retired ? '' : shoeWear(s)}
      </div>
    </div>
    <details class="shoe-edit">
      <summary>Edit</summary>
      <div class="shoe-fields">
        <label class="shoe-field">Name <input class="shoe-name-input" value="${grEsc(s.name)}" onchange="shoePatch(${s.id}, {name: this.value})" title="Only here, not on Strava/Garmin"></label>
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
        <div class="shoe-field-row"><span class="shoe-field">Use for</span>
          ${Object.entries({easy: 'Easy', long: 'Long', speed: 'Speed', race: 'Race', trail: 'Trail / grip'}).map(([k, l]) =>
            `<label class="shoe-field inline"><input type="checkbox" ${s.roles_list.includes(k) ? 'checked' : ''} onchange="shoeRoles(${s.id}, this)" data-role="${k}"> ${l}</label>`).join('')}
        </div>
        <div class="shoe-field-row">
          ${s.photo_url ? `<label class="shoe-field inline" title="Untick if the cut-out looks wrong for this photo"><input type="checkbox" ${s.keep_bg ? '' : 'checked'} onchange="shoePatch(${s.id}, {keep_bg: !this.checked})"> Remove background</label>` : ''}
        </div>
        <div class="muted shoe-where">${where ? `Linked to ${where}` : 'Not linked'}${s.strava_gear_id && s.garmin_uuid && s.strava_name !== s.garmin_name ? ` · <a href="#" onclick="shoePatch(${s.id}, {unpair: true}); return false;">unpair</a>` : ''}</div>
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

function shoeRoles(id, box) {
  const roles = [...box.closest('.shoe-field-row').querySelectorAll('input[data-role]')].filter(i => i.checked).map(i => i.dataset.role);
  return shoePatch(id, {roles});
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

document.addEventListener('DOMContentLoaded', () => { if (document.getElementById('shoesCard')) loadShoes().catch(() => {
  document.getElementById('shoesList').innerHTML = '<p class="muted">Couldn\'t load your shoes. Reload the page to try again.</p>';
}); });

// Rotation advice (shoes.advice): when to buy the next pair, missing roles
function renderShoeAdvice(a) {
  const el = document.getElementById('shoesAdvice');
  if (el) el.innerHTML = a && a.notes.length ? `<ul class="shoe-notes">${a.notes.map(n => `<li>${grEsc(n.replace(/\s+—\s+/g, '. '))}</li>`).join('')}</ul>` : '';
}
