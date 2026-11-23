// Triathlon plugin: the distance picker on the Events form (tri_event_fields.html).
// events.js calls grSportEventNotes when saving; the distance goes in the notes,
// which tri.distance_key reads.

function grSportEventNotes(type, notes) {
  if (type !== 'triathlon') return notes;
  return `${document.getElementById('evTriDist').value} triathlon${notes ? ' · ' + notes : ''}`;
}

document.getElementById('evType')?.addEventListener('change', e => {
  document.getElementById('evTriGroup').style.display = e.target.value === 'triathlon' ? '' : 'none';
});
