// Daily health (Health) as a row of numbers over small charts.
// The charts in a group share their dates: point at one and all of them show that day (or week).

// ── Health ──
async function suHealth() {
  document.getElementById('suSpan').innerHTML = [30, 90].map(d => `<button aria-pressed="${SU.days === d}" onclick="SU.days = ${d}; suHealth()">${d} days</button>`).join('');
  const days = SU.days, rows = (await cGet('/api/garmin/wellness?days=' + (days + 28))).wellness;
  if (days !== SU.days) return;   // the other button was pressed meanwhile
  if (!rows || !rows.length) { document.getElementById('suHealth').innerHTML = rows ? '<p class="muted">Nothing from Garmin yet. It arrives when you sync.</p>'
    : '<p class="warn">Couldn\'t load your health. Reload the page to try again.</p>'; return; }
  const by = Object.fromEntries(rows.map(r => [r.date, r])), today = cToday(), start = cAdd(today, 1 - days);
  const first = rows.map(r => r.date).sort()[0], from = first > start ? first : start;
  const dates = Array.from({length: cDays(from, today) + 1}, (_, i) => cAdd(from, i));
  const get = {steps: r => r.steps, stress: r => r.avg_stress, hr: r => r.resting_hr, battery: r => r.body_battery_high, hrv: r => r.hrv_last_night,
    sleep: r => scSum(r) / 3600 || null, deep: r => r.deep_sleep_sec / 3600, rem: r => r.rem_sleep_sec / 3600, light: r => r.light_sleep_sec / 3600};
  const at = (k, d) => by[d] ? get[k](by[d]) : null, col = k => dates.map(d => at(k, d));
  const before = (k, d) => Array.from({length: 28}, (_, i) => at(k, cAdd(d, -1 - i))).filter(v => v != null);   // the 4 weeks before a day
  const high = d => { const b = before('hr', d); return b.length >= 7 && at('hr', d) >= suMean(b) + 5; };
  const low = d => { const b = before('hrv', d), m = suMean(b), v = at('hrv', d); return b.length >= 7 && v != null && v < m - Math.sqrt(suMean(b.map(x => (x - m) ** 2))); };
  const tile = (name, k, fmt, warn, whole) => {   // whole: today isn't over, so use the last full day
    const d = [...dates].reverse().find(x => at(k, x) != null && !(whole && x === today)); if (!d) return [name, null, ''];
    const avg = suMean(before(k, d)), when = d === today ? (k === 'hr' || k === 'battery' ? 'Today' : 'Last night') : d === cAdd(today, -1) ? 'Yesterday' : cFmt(d);
    return [name, fmt(at(k, d)), `${when}${avg != null ? `, usually ${fmt(avg)}` : ''}`, null, warn && warn(d)];
  };
  const bpm = v => `${Math.round(v)} bpm`, ms = v => `${Math.round(v)} ms`, pct = v => `${Math.round(v)}%`;
  document.getElementById('suHealth').innerHTML = [tile('Steps', 'steps', suInt, null, true), tile('Resting heart rate', 'hr', bpm, high), tile('Sleep', 'sleep', suHrs, d => at('sleep', d) < 6),
    tile('Body battery', 'battery', pct), tile('HRV', 'hrv', ms, low), tile('Stress', 'stress', suInt, null, true)].map(suTile).join('');
  const one = (cls, k) => [{cls, values: col(k)}], mid = k => suMean(col(k).filter(v => v != null));
  suGroup('suHealthCharts', [
    {name: 'Steps', kind: 'bar', series: one('su-plain', 'steps'), fmt: suInt, axis: v => v >= 1000 ? `${v / 1000}k` : v},
    {name: 'Resting heart rate', kind: 'line', series: one('', 'hr'), fmt: bpm, ref: mid('hr'), warn: i => high(dates[i]), key: 'Dotted is your average. Amber is 5 or more above usual.'},
    {name: 'Sleep', kind: 'bar', series: [{cls: 'su-deep', label: 'Deep', values: col('deep')}, {cls: 'su-rem', label: 'REM', values: col('rem')}, {cls: 'su-light', label: 'Light', values: col('light')}], fmt: suHrs, axis: v => v + 'h', units: 'hours', ref: 8, key: 'Dotted is 8 hours'},
    {name: 'Body battery', kind: 'line', series: one('', 'battery'), fmt: pct, axis: pct, ref: mid('battery'), key: 'The day\'s highest. Dotted is your average.'},
    {name: 'HRV', kind: 'line', series: one('', 'hrv'), fmt: ms, ref: mid('hrv'), warn: i => low(dates[i]), key: 'Each night. Amber is below your usual range.'},
    {name: 'Stress', kind: 'line', series: one('', 'stress'), fmt: suInt, ref: mid('stress'), key: 'Daily average. Dotted is your average.'}], dates, `${days} days`);
}
const scSum = r => (r.deep_sleep_sec || 0) + (r.light_sleep_sec || 0) + (r.rem_sleep_sec || 0);

cPage(['suHealth', suHealth]);
