// Score's numbers and small charts, used by every page but Today. The charts in a group share their steps along the bottom
// (days, weeks or km): point at one and all of them show that step.

const SU = {days: 30, groups: {}};
const suMean = a => a.length ? a.reduce((s, v) => s + v, 0) / a.length : null;
const suInt = v => Math.round(v).toLocaleString('en-GB');
const suHrs = h => cHours(h * 3600);
const suPace = s => `${Math.floor(Math.round(s) / 60)}:${String(Math.round(s) % 60).padStart(2, '0')}`;
const suDay = d => cFmt(d, {day: 'numeric', month: 'short'}), suDate = d => cFmt(d, {day: 'numeric', month: 'short', year: 'numeric'});
const suWeek = d => `Week of ${suDay(d)}`;
const suTile = ([label, value, note, href, warn]) => `<div class="su-tile"><h3>${label}</h3><p class="su-val${warn ? ' warn' : ''}">${value ?? 'None'}</p>
  <p class="su-note">${href ? `<a href="${href}">${grEsc(note)}</a>` : grEsc(note || '')}</p></div>`;
const suFail = what => `<p class="warn">Couldn't load ${what}. Reload the page to try again.</p>`;

// ── One small chart ──
// c: {name, kind: 'bar' | 'line', series: [{cls, values, label}], fmt, axis, ref, refs: [[value, label]], warn(i), key, when(step), tick(step),
//     units: 'hours' | 'time' (round steps on the side), flip: smaller is better, so it's at the top}. Bars stack, lines don't.
const SU_UNITS = {hours: [1, 2, 4, 5, 10, 20], time: [5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600]};
function suChart(el, c, steps, label) {
  const w = el.clientWidth, h = el.clientHeight || 170, L = 50, B = 22, T = 10, n = steps.length, step = (w - L) / n, X = i => L + step * (i + .5), bar = c.kind === 'bar';
  const total = i => c.series.some(s => s.values[i] != null) ? c.series.reduce((t, s) => t + (s.values[i] || 0), 0) : null;
  const all = (bar ? steps.map((_, i) => total(i)) : c.series.flatMap(s => s.values)).filter(v => v != null), refs = c.refs || (c.ref != null ? [[c.ref, '']] : []);
  if (!all.length) { el.innerHTML = '<p class="muted">No data yet</p>'; return; }
  const raw = [...all, ...refs.map(r => r[0])], lo0 = bar ? 0 : Math.min(...raw), hi0 = Math.max(...raw, lo0 + (c.tight || 1)), span = hi0 - lo0;
  const size = (SU_UNITS[c.units] || [1, 2, 2.5, 5, 10].map(m => m * 10 ** Math.floor(Math.log10(span / 3)))).find(s => span / s <= 4) || span;   // round steps, 2 to 4 of them
  const lo = Math.floor(lo0 / size) * size, hi = Math.ceil(hi0 / size - 1e-9) * size, Y = v => T + (h - T - B) * (c.flip ? v - lo : hi - v) / (hi - lo), o = [];
  for (let v = lo; v <= hi + size / 2; v += size) o.push(`<line class="su-grid" x1="${L}" x2="${w}" y1="${Y(v)}" y2="${Y(v)}"/><text class="su-ax" x="${L - 8}" y="${Y(v) + 4}" text-anchor="end">${(c.axis || suInt)(v)}</text>`);
  const every = Math.ceil(n / Math.max(2, Math.floor((w - L) / 72)));
  steps.forEach((d, i) => { if ((n - 1 - i) % every === 0) o.push(`<text class="su-ax" x="${Math.min(X(i), w - 20)}" y="${h - 4}" text-anchor="middle">${(c.tick || suDay)(d)}</text>`); });
  if (bar) steps.forEach((_, i) => { let base = 0; c.series.forEach(s => { const v = s.values[i]; if (!v) return;
    o.push(`<rect class="${s.cls}${c.warn && c.warn(i) ? ' is-warn' : ''}" x="${X(i) - step * .36}" width="${step * .72}" y="${Y(base + v)}" height="${Y(base) - Y(base + v)}"/>`); base += v; }); });
  else c.series.forEach(s => {
    const pts = s.values.map((v, i) => [i, v]).filter(p => p[1] != null);
    o.push(`<polyline class="su-line ${s.cls}" points="${pts.map(([i, v]) => `${X(i)},${Y(v)}`).join(' ')}"/>`);
    if (c.dots || pts.length === 1) pts.forEach(([i, v]) => o.push(`<circle class="su-pt" cx="${X(i)}" cy="${Y(v)}" r="2.5"/>`));
    pts.forEach(([i, v]) => { if (c.warn && c.warn(i)) o.push(`<circle class="low" cx="${X(i)}" cy="${Y(v)}" r="3.5"/>`); });
  });
  refs.forEach(([v, t]) => o.push(`<line class="ref" x1="${L}" x2="${w}" y1="${Y(v)}" y2="${Y(v)}"/>${t ? `<text class="su-ax su-ref" x="${w - 4}" y="${Y(v) - 5}" text-anchor="end">${grEsc(t)}</text>` : ''}`));
  el.innerHTML = `<svg width="${w}" height="${h}" role="img" aria-label="${grEsc(`${c.name}, ${label}. Latest ${c.fmt(all[all.length - 1])}.`)}">${o.join('')}<line class="su-hair" visibility="hidden" y1="${T}" y2="${h - B}"/></svg>`;
  el.onpointermove = ev => suPoint(el, Math.max(0, Math.min(n - 1, Math.floor((ev.clientX - el.getBoundingClientRect().left - L) / step))));
  el.onpointerdown = el.onpointermove;
  const says = i => bar || c.series.length === 1 ? (total(i) == null ? 'none' : c.fmt(total(i))) : c.series.filter(s => s.values[i] != null).map(s => `${s.label} ${c.fmt(s.values[i])}`).join(', ') || 'none';
  el.suShow = i => {
    const hair = el.querySelector('.su-hair'), out = el.parentElement.querySelector('output');
    hair.setAttribute('visibility', i == null ? 'hidden' : 'visible');
    if (i != null) { hair.setAttribute('x1', X(i)); hair.setAttribute('x2', X(i)); }
    out.textContent = i == null ? '' : `${c.when ? c.when(steps[i]) : cFmt(steps[i])}: ${says(i)}`;
  };
}
function suPoint(el, i) {
  const box = el.closest('.su-charts'), g = SU.groups[box.id];
  box.querySelectorAll('.su-plot').forEach(p => p.suShow && p.suShow(i));
  if (g && g[3]) g[3](i);
}

function suGroup(id, charts, steps, label, onPoint) {
  SU.groups[id] = [charts, steps, label, onPoint];
  const box = document.getElementById(id);
  box.innerHTML = charts.map(c => `<figure><figcaption><h3>${c.name}</h3><output></output></figcaption><div class="su-plot"></div>
    ${c.series.length > 1 || c.key ? `<p class="su-key">${c.series.length > 1 ? c.series.map(s => `<span><i class="${s.cls}"></i>${s.label}</span>`).join('') : ''}${c.key ? `<span>${c.key}</span>` : ''}</p>` : ''}</figure>`).join('');
  box.onpointerleave = () => { box.querySelectorAll('.su-plot').forEach(p => p.suShow && p.suShow(null)); if (onPoint) onPoint(null); };
  box.querySelectorAll('.su-plot').forEach((el, i) => suChart(el, charts[i], steps, label));
}
let suTimer;
addEventListener('resize', () => { clearTimeout(suTimer); suTimer = setTimeout(() => Object.entries(SU.groups).forEach(([id, g]) => suGroup(id, ...g)), 120); });

// Save, then draw again; says why if it didn't work. b is the button pressed, msg the line that answers.
async function suSave(b, msg, fn, after) {
  b.disabled = true; if (msg) msg.textContent = '';
  try { await fn(); await after(); } catch (err) { if (msg) { msg.textContent = `Not saved: ${err.message}`; msg.classList.add('warn'); } else alert(`Not saved: ${err.message}`); }
  b.disabled = false;
}
// Deleting asks once more on the same button
const suSure = (b, word) => b.dataset.sure ? true : (b.dataset.sure = 1, b.textContent = word, setTimeout(() => { delete b.dataset.sure; b.textContent = b.dataset.was; }, 4000), b.dataset.was ||= 'Delete', false);
