// Dashboard — charts + recent runs + PRs

const ACCENT = '#f4d58d';
const ACCENT_DIM = 'rgba(244,213,141,0.12)';

function isLight() {
  return document.documentElement.getAttribute('data-theme') === 'light';
}

function applyChartTheme() {
  Chart.defaults.color = isLight() ? '#656d76' : '#8b949e';
  Chart.defaults.borderColor = isLight() ? 'rgba(208,215,222,0.8)' : 'rgba(48,54,61,0.8)';
  Chart.defaults.font.family = "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
}

applyChartTheme();

function fmtPace(secPerKm) {
  if (!secPerKm || secPerKm <= 0) return '—';
  const m = Math.floor(secPerKm / 60);
  const s = secPerKm % 60;
  return `${m}:${String(s).padStart(2, '0')} /km`;
}

function fmtDuration(sec) {
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m ${String(s).padStart(2, '0')}s`;
}

function fmtDate(iso) {
  return new Date(iso).toLocaleDateString(undefined, {month: 'short', day: 'numeric', year: 'numeric'});
}

// ── Charts ────────────────────────────────────────────────────────────────────

let weeklyChart, paceChart, fiveKChart;

function buildWeeklyChart(weeklyData, chartType) {
  const ctx = document.getElementById('weeklyChart');
  if (!ctx) return;

  const labels = weeklyData.map(w => {
    if (chartType === 'monthly') {
      // w.month is "YYYY-MM"
      const m = w.month || w.week || '';
      if (m.length >= 7) {
        const d = new Date(m + '-01');
        return d.toLocaleDateString(undefined, {month: 'short', year: '2-digit'});
      }
      return m;
    }
    // w.week is "YYYY-WWW" — convert to a readable label
    const parts = (w.week || '').split('-W');
    if (parts.length === 2) {
      const d = new Date(parseInt(parts[0]), 0, 1 + (parseInt(parts[1]) - 1) * 7);
      return d.toLocaleDateString(undefined, {month: 'short', day: 'numeric'});
    }
    return w.week || '';
  });
  const values = weeklyData.map(w => w.total_km);

  if (weeklyChart) weeklyChart.destroy();
  weeklyChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        label: 'km',
        data: values,
        backgroundColor: ACCENT_DIM,
        borderColor: ACCENT,
        borderWidth: 2,
        borderRadius: 5,
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false } },
        y: { beginAtZero: true, ticks: { callback: v => v + ' km' } }
      }
    }
  });
}

function buildPaceChart(paceData) {
  const ctx = document.getElementById('paceChart');
  if (!ctx) return;

  const labels = paceData.map(p => fmtDate(p.date));
  const values = paceData.map(p => p.avg_pace ? (p.avg_pace / 60).toFixed(2) : null);

  if (paceChart) paceChart.destroy();
  paceChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        label: 'Avg pace (min/km)',
        data: values,
        borderColor: ACCENT,
        backgroundColor: ACCENT_DIM,
        fill: true,
        tension: 0.35,
        pointRadius: 3,
        pointBackgroundColor: ACCENT,
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } },
        y: {
          reverse: true,
          ticks: {
            callback: v => {
              const m = Math.floor(v);
              const s = Math.round((v - m) * 60);
              return `${m}:${String(s).padStart(2,'0')}`;
            }
          }
        }
      }
    }
  });
}

function buildFiveKChart(data) {
  const ctx = document.getElementById('fiveKChart');
  if (!ctx || !data.length) return;

  const labels = data.map(d => fmtDate(d.date));
  const values = data.map(d => d.time_5k_sec / 60);  // minutes as decimal

  if (fiveKChart) fiveKChart.destroy();
  fiveKChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        label: '5K time',
        data: values,
        borderColor: ACCENT,
        backgroundColor: ACCENT_DIM,
        fill: true,
        tension: 0.35,
        pointRadius: 4,
        pointBackgroundColor: ACCENT,
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: item => {
              const total = Math.round(item.raw * 60);
              const m = Math.floor(total / 60);
              const s = total % 60;
              return `${m}:${String(s).padStart(2, '0')}`;
            }
          }
        }
      },
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } },
        y: {
          reverse: true,
          ticks: {
            callback: v => {
              const m = Math.floor(v);
              const s = Math.round((v - m) * 60);
              return `${m}:${String(s).padStart(2, '0')}`;
            }
          }
        }
      }
    }
  });
}

// ── PRs ───────────────────────────────────────────────────────────────────────

function renderPRs(prs) {
  const el = document.getElementById('prSection');
  if (!el) return;

  const items = [];

  if (prs.fastest_5k_plus) {
    const r = prs.fastest_5k_plus;
    items.push(`
      <div class="pr-item">
        <div class="pr-item-label">Best Pace (5km+)</div>
        <div class="pr-item-value">${fmtPace(r.avg_pace_sec_km)}</div>
        <div class="pr-item-detail">${r.name} · ${fmtDate(r.date)} · ${r.distance_km} km</div>
      </div>`);
  }

  if (prs.longest_run) {
    const r = prs.longest_run;
    items.push(`
      <div class="pr-item">
        <div class="pr-item-label">Longest Run</div>
        <div class="pr-item-value">${r.distance_km} km</div>
        <div class="pr-item-detail">${r.name} · ${fmtDate(r.date)}</div>
      </div>`);
  }

  if (prs.most_elevation) {
    const r = prs.most_elevation;
    items.push(`
      <div class="pr-item">
        <div class="pr-item-label">Most Elevation</div>
        <div class="pr-item-value">${r.elevation_m} m</div>
        <div class="pr-item-detail">${r.name} · ${fmtDate(r.date)}</div>
      </div>`);
  }

  if (items.length === 0) {
    el.innerHTML = '<p style="color:var(--text-muted); font-size:0.88rem;">No activities yet — add some runs to see your personal records.</p>';
    return;
  }
  el.innerHTML = `<div class="pr-grid">${items.join('')}</div>`;
}

// ── Recent Runs ───────────────────────────────────────────────────────────────

function renderRecentRuns(activities) {
  const el = document.getElementById('recentRuns');
  if (!el) return;

  if (!activities.length) {
    el.innerHTML = '<p style="color:var(--text-muted); font-size:0.88rem;">No runs yet. Log a run manually or connect Strava!</p>';
    return;
  }

  const rows = activities.slice(0, 8).map(a => `
    <tr>
      <td>${fmtDate(a.date)}</td>
      <td>${a.name}</td>
      <td>${a.distance_km} km</td>
      <td>${fmtDuration(a.duration_sec)}</td>
      <td>${fmtPace(a.avg_pace_sec_km)}</td>
      <td>${a.elevation_m ? a.elevation_m + ' m' : '—'}</td>
      <td><span class="badge badge-${a.source}">${a.source}</span></td>
    </tr>`).join('');

  el.innerHTML = `
    <div class="table-wrap">
      <table>
        <thead><tr><th>Date</th><th>Name</th><th>Distance</th><th>Duration</th><th>Pace</th><th>Elev.</th><th>Source</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

// ── Strava Sync ───────────────────────────────────────────────────────────────

async function syncAll() {
  const btn = document.getElementById('syncBtn');
  if (!btn) return;
  btn.disabled = true;
  btn.textContent = '⟳ Syncing...';

  try {
    const res = await fetch('/api/sync/all', {method: 'POST'});
    const data = await res.json();
    if (data.ok) {
      const parts = [];
      if (data.strava?.added != null) parts.push(`+${data.strava.added} Strava`);
      if (data.garmin?.added != null) parts.push(`+${data.garmin.added} Garmin`);
      btn.textContent = parts.length ? `✓ ${parts.join(', ')}` : '✓ Synced';
      setTimeout(() => window.location.reload(), 1500);
    } else {
      btn.textContent = 'Error — check settings';
      btn.style.background = 'var(--danger)';
    }
  } catch (e) {
    btn.textContent = 'Sync failed';
    btn.style.background = 'var(--danger)';
  }
  setTimeout(() => { btn.disabled = false; btn.textContent = '⟳ Sync All'; btn.style.background = ''; }, 5000);
}

// ── Init ──────────────────────────────────────────────────────────────────────

async function loadRecentRunsForDashboard() {
  try {
    const res = await fetch('/api/activities?limit=8');
    const data = await res.json();
    renderRecentRuns(data.activities || []);
  } catch(e) {}
}

// Called by dashboard.html with dynamic days param
async function loadDashboardData(days) {
  try {
    const [statsRes, activitiesRes] = await Promise.all([
      fetch(`/api/stats?days=${days||30}`),
      fetch('/api/activities?limit=8')
    ]);
    const stats = await statsRes.json();
    const actData = await activitiesRes.json();

    buildWeeklyChart(stats.weekly || [], stats.chart_type);
    buildPaceChart(stats.pace_trend || []);
    buildFiveKChart(stats.fiveK_trend || []);
    renderPRs(stats.prs || {});
    renderRecentRuns(actData.activities || []);
  } catch (e) {
    console.error('Dashboard init error:', e);
  }
}

// CSS spin animation
const style = document.createElement('style');
style.textContent = '@keyframes spin { to { transform: rotate(360deg); } }';
document.head.appendChild(style);

// Re-render charts when theme changes
document.getElementById('themeToggle')?.addEventListener('click', () => {
  setTimeout(() => { applyChartTheme(); }, 50);
});
