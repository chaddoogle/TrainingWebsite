// Events → Exams & revision: term period, your exams (calendar + added), topic checklist from your notes
async function loadUni() {
  const r = await (await fetch('/api/uni')).json();
  const per = document.getElementById('uniPeriod');
  per.innerHTML = r.university
    ? [r.period ? `Now: <strong>${grEsc(r.period.label)}</strong> (to ${grDate(r.period.end, {day: 'numeric', month: 'short'})})` : '',
       r.next_diet ? `Next exams: <strong>${grEsc(r.next_diet.label)}</strong> ${grDate(r.next_diet.start, {day: 'numeric', month: 'short'})}–${grDate(r.next_diet.end, {day: 'numeric', month: 'short'})}` : '']
        .filter(Boolean).join(' · ') + (r.repo ? '' : ' · <a href="/settings">add your notes repo</a> for topic plans')
    : 'Pick your university in <a href="/settings">Settings → University</a> for term dates and exam diets.';
  const el = document.getElementById('examList');
  if (!r.exams.length) { el.innerHTML = '<p class="muted">No exams yet — they appear when your exam timetable is in your calendar, or add them above.</p>'; return; }
  el.innerHTML = r.exams.map(e => {
    const pct = e.topics.length ? Math.round(100 * e.done_n / e.topics.length) : null;
    return `<details class="exam-row" ${e.days_left <= 21 ? 'open' : ''}>
      <summary><span class="exam-date">${grDate(e.date, {weekday: 'short', day: 'numeric', month: 'short'})}${e.time ? ' ' + grEsc(e.time) : ''}</span>
        <strong>${grEsc(e.course)}</strong>${e.code ? ` <span class="muted">${grEsc(e.code)}</span>` : ''}
        <span class="muted"> · in ${e.days_left} day${e.days_left === 1 ? '' : 's'}${e.place ? ' · ' + grEsc(e.place) : ''}${e.source === 'manual' ? ' · added by you' : ''}</span>
        ${pct != null ? `<span class="exam-pct">${e.done_n}/${e.topics.length} topics</span>` : ''}
        ${e.source === 'manual' && e.id ? `<button class="btn btn-ghost btn-sm" onclick="event.preventDefault(); removeExam('${e.id}')">&#128465;</button>` : ''}</summary>
      ${e.topics.length ? `<div class="topic-list">${e.topics.map(t => `<label class="topic${t.done ? ' done' : ''}"><input type="checkbox" ${t.done ? 'checked' : ''}
          onchange="tickTopic(${JSON.stringify(e.folder).replace(/"/g, '&quot;')}, ${JSON.stringify(t.topic).replace(/"/g, '&quot;')}, this.checked)"> ${grEsc(t.topic)}
          <span class="muted">${grEsc(t.file.split('/').slice(-1)[0])}</span></label>`).join('')}</div>`
        : `<p class="muted" style="font-size:0.85rem;">${e.folder ? 'No topics found in that folder.' : 'No notes folder matched this course — name a folder after the course or its code.'}</p>`}
    </details>`; }).join('');
}

async function addExam() {
  const v = id => document.getElementById(id).value;
  if (!v('exDate') || !v('exCourse')) return alert('Add the course and the date');
  await fetch('/api/uni/exams', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({course: v('exCourse'), code: v('exCode'), date: v('exDate'), time: v('exTime'), place: v('exPlace')})});
  ['exCourse', 'exCode', 'exDate', 'exTime', 'exPlace'].forEach(id => document.getElementById(id).value = '');
  loadUni();
}
async function removeExam(id) { await fetch(`/api/uni/exams/${id}`, {method: 'DELETE'}); loadUni(); }
async function tickTopic(course, topic, done) {
  await fetch('/api/uni/topic', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({course, topic, done})});
  loadUni();
}
document.addEventListener('DOMContentLoaded', () => { if (document.getElementById('uniCard')) loadUni(); });
