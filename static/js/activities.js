// Activities page — list, pagination, add form

let currentPage = 0;
const PAGE_SIZE = 20;
let totalActivities = 0;
let searchTerm = '';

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

async function loadActivities(page = 0) {
  currentPage = page;
  const offset = page * PAGE_SIZE;
  const url = `/api/activities?limit=${PAGE_SIZE}&offset=${offset}`;

  const res = await fetch(url);
  const data = await res.json();
  totalActivities = data.total;

  renderTable(data.activities);
  renderPagination();
}

function renderTable(activities) {
  const el = document.getElementById('activityList');
  if (!el) return;

  // Client-side search filter
  const filtered = searchTerm
    ? activities.filter(a => a.name.toLowerCase().includes(searchTerm))
    : activities;

  if (!filtered.length) {
    el.innerHTML = '<p style="color:var(--text-muted); padding: 1.5rem 0;">No activities found.</p>';
    return;
  }

  const rows = filtered.map(a => `
    <tr>
      <td>${fmtDate(a.date)}</td>
      <td><strong>${a.name}</strong></td>
      <td>${a.distance_km} km</td>
      <td>${fmtDuration(a.duration_sec)}</td>
      <td>${fmtPace(a.avg_pace_sec_km)}</td>
      <td>${a.elevation_m ? a.elevation_m + ' m' : '—'}</td>
      <td><span class="badge badge-${a.source}">${a.source}</span></td>
    </tr>`).join('');

  el.innerHTML = `
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Date</th><th>Name</th><th>Distance</th>
            <th>Duration</th><th>Pace</th><th>Elevation</th><th>Source</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

function renderPagination() {
  const el = document.getElementById('pagination');
  if (!el) return;

  const totalPages = Math.ceil(totalActivities / PAGE_SIZE);
  if (totalPages <= 1) { el.innerHTML = ''; return; }

  let html = '';
  if (currentPage > 0) html += `<button onclick="loadActivities(${currentPage - 1})">← Prev</button>`;

  const start = Math.max(0, currentPage - 2);
  const end = Math.min(totalPages - 1, currentPage + 2);
  for (let i = start; i <= end; i++) {
    html += `<button class="${i === currentPage ? 'active' : ''}" onclick="loadActivities(${i})">${i + 1}</button>`;
  }

  if (currentPage < totalPages - 1) html += `<button onclick="loadActivities(${currentPage + 1})">Next →</button>`;
  el.innerHTML = html;
}

function filterActivities() {
  searchTerm = document.getElementById('searchInput').value.toLowerCase();
  loadActivities(0);
}

function toggleAddForm() {
  const form = document.getElementById('addForm');
  if (!form) return;
  const visible = form.style.display !== 'none';
  form.style.display = visible ? 'none' : 'block';
  if (!visible) {
    // Set default date to today
    const dateInput = document.getElementById('actDate');
    if (dateInput) dateInput.value = new Date().toISOString().split('T')[0];
  }
}

async function submitActivity(event) {
  event.preventDefault();
  const form = event.target;
  const fd = new FormData(form);

  // Parse duration mm:ss
  const durationStr = fd.get('duration');
  const parts = durationStr.split(':');
  let durationSec = 0;
  if (parts.length === 2) durationSec = parseInt(parts[0]) * 60 + parseInt(parts[1]);
  else if (parts.length === 3) durationSec = parseInt(parts[0]) * 3600 + parseInt(parts[1]) * 60 + parseInt(parts[2]);

  const payload = {
    name: fd.get('name'),
    date: fd.get('date'),
    start_time: fd.get('start_time') || null,
    distance_km: parseFloat(fd.get('distance_km')),
    duration_sec: durationSec,
    elevation_m: parseFloat(fd.get('elevation_m') || 0),
    type: 'Run',
  };

  const res = await fetch('/api/activities/add', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
  });
  const data = await res.json();

  if (data.ok) {
    form.reset();
    toggleAddForm();
    loadActivities(0);
  } else {
    alert('Error: ' + (data.error || 'Unknown error'));
  }
}

// Init
loadActivities(0);
