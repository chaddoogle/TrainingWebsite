// Martial arts plugin: the weekly attendance card (Martial arts page) and the
// "classes vs runs" slider (Settings). training.js calls loadAttendance() when it exists.

// ── Weekly attendance (Muay Thai & kickboxing) ────────────────────────────────
let ATT_RANGE = null;
async function loadAttendance(range) {
  const el = document.getElementById('attBody');
  if (!el) return;
  if (range) ATT_RANGE = range;
  let d;
  try { d = await (await fetch(`/api/sessions/attendance${ATT_RANGE ? `?range=${ATT_RANGE}` : ''}`)).json(); }
  catch (e) { el.innerHTML = '<p class="muted">Couldn\'t load attendance.</p>'; return; }
  ATT_RANGE = d.range.key;
  const fmt = iso => grDate(iso, {day: 'numeric', month: 'short'});
  document.getElementById('attSub').innerHTML =
    `<select class="att-range" onchange="loadAttendance(this.value)">${d.ranges.map(r =>
      `<option value="${r.key}"${r.key === d.range.key ? ' selected' : ''}>${grEsc(r.label)}</option>`).join('')}</select>
     <span>${fmt(d.range.start)} – ${fmt(d.range.end)}</span>
     <a href="#" onclick="toggleSemesterEdit(); return false;">semester dates</a>`;
  el.innerHTML = ['muaythai', 'kickboxing'].map(key => d.kinds[key]).filter(Boolean).map(k => {
    const max = Math.max(3, ...k.per_week);
    const bars = k.per_week.map((n, i) => `<div class="att-bar${i === k.per_week.length - 1 && k.this_week != null ? ' is-now' : ''}" title="w/c ${fmt(d.weeks[i])}: ${n} class${n === 1 ? '' : 'es'}">
        <div style="height:${Math.round(n / max * 100)}%"></div><span>${n || ''}</span></div>`).join('');
    return `<div class="att-kind">
      <div class="att-head">${k.icon} <strong>${grEsc(k.label)}</strong></div>
      <div class="att-big">${k.avg ?? '—'}<small> / week</small></div>
      <div class="muted att-sub">last 4 weeks ${k.last4 ?? '—'}${k.this_week != null ? ` · this week ${k.this_week}` : ''} · ${k.total} class${k.total === 1 ? '' : 'es'} (${k.confirmed} confirmed)</div>
      <div class="att-bars">${bars}</div>
    </div>`;
  }).join('') + `<div id="semEdit" class="att-sem" style="display:none;">${d.semesters.map((s, i) => `
      <div class="att-sem-row"><input class="form-input" value="${grEsc(s.name)}" data-k="name" data-i="${i}">
        <input class="form-input" type="date" value="${s.start}" data-k="start" data-i="${i}">
        <input class="form-input" type="date" value="${s.end}" data-k="end" data-i="${i}"></div>`).join('')}
      <button class="btn btn-primary btn-sm" onclick="saveSemesters()">Save dates</button> <span class="muted" id="semMsg"></span></div>`;
}

function toggleSemesterEdit() {
  const e = document.getElementById('semEdit');
  if (e) e.style.display = e.style.display === 'none' ? '' : 'none';
}

async function saveSemesters() {
  const rows = {};
  document.querySelectorAll('#semEdit [data-i]').forEach(inp => { (rows[inp.dataset.i] ||= {})[inp.dataset.k] = inp.value; });
  const r = await (await fetch('/api/settings/semesters', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({semesters: Object.values(rows)})})).json();
  if (!r.ok) { document.getElementById('semMsg').textContent = r.error || 'Could not save'; return; }
  loadAttendance();
}

// ── Settings: classes vs runs ───────────────────────────────────────────────
function showClassLoad() {
  const pct = +document.getElementById('classLoad').value;
  document.getElementById('classLoadPct').textContent = pct + '%';
  const load = Math.round(7 / 10 * 1.5 * 100 * pct / 100);
  document.getElementById('classLoadEx').textContent =
    `A 90-minute class you rate 7/10 counts as ${load} load` + (pct === 100 ? ' (same scale as a run\'s Relative Effort).' : ` instead of 105.`)
    + (7 / (pct / 100) > 10 ? ' On Balanced style, a class no longer counts as a hard day from its rating alone.'
       : ` On Balanced style, a class is a hard day when rated ${(7 / (pct / 100)).toFixed(1).replace('.0', '')}/10 or more.`);
}
async function saveClassLoad() {
  const r = await (await fetch('/api/settings/class-load', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({pct: +document.getElementById('classLoad').value})})).json();
  document.getElementById('classLoadMsg').textContent = r.ok ? 'Saved' : (r.error || 'Could not save');
}
document.addEventListener('DOMContentLoaded', () => { if (document.getElementById('classLoad')) showClassLoad(); });
