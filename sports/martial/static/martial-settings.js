// Martial arts plugin: the "classes vs runs" slider in Settings.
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
