// Races & fights tab on /training: add / delete events (the list is rendered by Jinja).
// ── Events ────────────────────────────────────────────────────────────────────
function toggleEventForm() {
  const f = document.getElementById('eventForm');
  f.style.display = f.style.display === 'none' ? '' : 'none';
}

async function saveEvent() {
  const name = document.getElementById('evName').value.trim();
  const date = document.getElementById('evDate').value;
  const type = document.getElementById('evType').value;
  const priority = parseInt(document.getElementById('evPriority').value) || 5;
  let notes = document.getElementById('evNotes').value.trim();
  if (typeof grSportEventNotes === 'function') notes = grSportEventNotes(type, notes);   // the sport plugin's extra fields
  if (!name || !date) { alert('Name and date are required.'); return; }
  const res = await fetch('/api/events', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name, event_date: date, event_type: type, priority, notes})
  });
  if ((await res.json()).ok) {
    toggleEventForm();
    window.location.reload();
  }
}

async function deleteEvent(id) {
  if (!confirm('Delete this event?')) return;
  await fetch(`/api/events/${id}`, {method: 'DELETE'});
  document.getElementById(`ev_${id}`)?.remove();
  if (!document.querySelector('.event-row')) window.location.reload();
}

