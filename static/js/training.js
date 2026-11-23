// Extracted from templates/training.html — page script for /training.
// ════════════════════════════════════════════════════════════════
// TAB SWITCHING
// ════════════════════════════════════════════════════════════════

// Panels on this page (Calendar, Martial arts and Strength are now separate pages)
const TAB_PANELS = ['calendar','activities','martial','strength','events'].filter(t => document.getElementById(`tab-${t}`));
let activeTab = 'calendar';

// Single-section pages: load whatever's on the page
document.addEventListener('DOMContentLoaded', () => {
  if (document.getElementById('mainTabSwitcher')) return;
  if (document.getElementById('sessionsCard')) { loadSessions(); loadAttendance(); }
  if (document.getElementById('tab-strength') && typeof loadStrength === 'function') loadStrength();
});

function switchMainTab(tab) {
  TAB_PANELS.forEach(t => {
    document.getElementById(`tab-${t}`).style.display = t === tab ? '' : 'none';
  });
  document.querySelectorAll('#mainTabSwitcher .tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
  activeTab = tab;
  history.replaceState(null,'',`?tab=${tab}`);
  if (tab === 'calendar' && typeof loadWeekView === 'function') loadWeekView();  // only defined when Outlook is connected
  if (tab === 'martial') { loadSessions(); loadAttendance(); }
  if (tab === 'strength' && typeof loadStrength === 'function') loadStrength();
}

document.querySelectorAll('#mainTabSwitcher .tab-btn').forEach(btn => {
  btn.addEventListener('click', () => switchMainTab(btn.dataset.tab));
});

// Read tab from URL
(function() {
  const params = new URLSearchParams(window.location.search);
  const tab = params.get('tab');
  // Wait until training-calendar.js (loaded after this file) has run
  if (tab && TAB_PANELS.includes(tab)) document.addEventListener('DOMContentLoaded', () => switchMainTab(tab));
})();

// ════════════════════════════════════════════════════════════════
// UTILS
// ════════════════════════════════════════════════════════════════

function escHtml(str) {
  return String(str||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
function fmtPaceC(sec) { if(!sec) return ''; const m=Math.floor(sec/60),s=sec%60; return `${m}:${String(s).padStart(2,'0')}/km`; }
function fmtDurationC(sec) { if(!sec) return ''; const h=Math.floor(sec/3600),m=Math.floor((sec%3600)/60); if(h) return `${h}h ${m}m`; return `${m}m`; }
function fmtShortDate(str) { const [y,mo,d]=str.split('-').map(Number); return new Date(y,mo-1,d).toLocaleDateString('en-GB',{weekday:'short',day:'numeric',month:'short'}); }

// ════════════════════════════════════════════════════════════════
// SYNC ALL
// ════════════════════════════════════════════════════════════════


// ════════════════════════════════════════════════════════════════
// WEEK-VIEW CALENDAR
// ════════════════════════════════════════════════════════════════

// ════════════════════════════════════════════════════════════════
// SESSIONS TRACKER
// ════════════════════════════════════════════════════════════════

let sessionData=[];

async function loadSessions(){
  const days=document.getElementById('sessionDaysSelect').value;
  document.getElementById('sessionsContainer').innerHTML='<div style="color:var(--text-muted);">Loading...</div>';
  const res=await fetch(`/api/sessions?days=${days}`);
  const data=await res.json();
  sessionData=data.sessions||[];
  const stats=data.stats||{};
  const statsBar=document.getElementById('sessionStatsBar');
  if(Object.keys(stats).length){
    statsBar.innerHTML=Object.entries(stats).map(([cal,s])=>{
      const pct=s.attendance_rate!==null?Math.round(s.attendance_rate*100)+'%':'—';
      const rating=s.avg_rating!==null?(+s.avg_rating).toFixed(1)+'/10':'—';
      return `<div><div style="font-size:0.78rem;color:var(--text-muted);font-weight:600;text-transform:uppercase;letter-spacing:0.04em;">${escHtml(cal)}</div>
        <div style="font-size:0.95rem;font-weight:500;">${pct} · ${rating} avg</div>
        <div style="font-size:0.75rem;color:var(--text-muted);">${s.manually_set} confirmed</div></div>`;
    }).join('<div style="width:1px;background:var(--border);"></div>');
    statsBar.style.display='flex';
  }else{statsBar.style.display='none';}
  if(!sessionData.length){
    document.getElementById('sessionsNoCalendars').style.display='';
    document.getElementById('sessionsContainer').innerHTML='';return;
  }
  document.getElementById('sessionsNoCalendars').style.display='none';
  renderSessions();
}

function renderSessions(){
  const container=document.getElementById('sessionsContainer');
  const today=new Date().toISOString().slice(0,10);
  const grouped={};
  for(const s of sessionData){if(!grouped[s.calendar_name])grouped[s.calendar_name]=[];grouped[s.calendar_name].push(s);}
  let html='';
  for(const [calName,sessions] of Object.entries(grouped)){
    const calColor=typeof getCalColor!=='undefined'?getCalColor(calName):'var(--accent)';
    html+=`<div style="margin-bottom:1.5rem;">
      <div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.6rem;padding-bottom:0.3rem;border-bottom:1px solid var(--border);">
        <div style="width:10px;height:10px;border-radius:2px;background:${calColor};"></div>
        <span style="font-size:0.8rem;font-weight:600;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.06em;">${escHtml(calName)}</span>
      </div>`;
    for(const s of sessions){
      const isPast=s.session_date<=today;
      const attendedVal=s.attended!==null?s.attended:(isPast?s.assumed_attended:null);
      const ratingVal=s.rating!==null?s.rating:(isPast?s.assumed_rating:null);
      const isAssumedAtt=s.attended===null&&isPast;
      const isAssumedRat=s.rating===null&&isPast&&ratingVal!==null;
      const idx=sessionData.indexOf(s);
      const borderColor=attendedVal===1?'var(--success,#22c55e)':attendedVal===0?'var(--danger,#ef4444)':'var(--border)';
      const reInfo=s.re_score!=null?`<span style="font-size:0.72rem;color:var(--text-muted);margin-left:0.5rem;" title="Relative Effort">RE ${s.re_score}</span>`:'';
      const recovInfo=s.recovery_label?`<span style="font-size:0.72rem;color:var(--text-muted);margin-left:0.5rem;">· ${escHtml(s.recovery_label)}</span>`:'';
      html+=`<div style="display:flex;align-items:center;gap:0.75rem;padding:0.55rem 0.75rem;background:var(--surface-2);border-radius:8px;margin-bottom:0.4rem;border-left:3px solid ${borderColor};flex-wrap:wrap;">
        <div style="flex:1;min-width:160px;">
          <div style="font-weight:500;">${escHtml(s.title||calName)}${reInfo}${recovInfo}</div>
          <div style="font-size:0.8rem;color:var(--text-muted);">${fmtShortDate(s.session_date)}${s.session_time?' · '+s.session_time:''}${s.duration_min?' · '+s.duration_min+'min':''}</div>
        </div>
        ${isPast?`
        <div style="display:flex;align-items:center;gap:0.4rem;white-space:nowrap;">
          <label style="display:flex;align-items:center;gap:0.3rem;cursor:pointer;font-size:0.85rem;" title="${isAssumedAtt?'Auto-assumed — click to confirm':'Manually set'}">
            <input type="checkbox" id="att_${idx}" ${attendedVal?'checked':''} onchange="setAttendance(${idx},this.checked)" style="width:1rem;height:1rem;cursor:pointer;" />
            <span style="${isAssumedAtt?'color:var(--text-muted);font-style:italic;':''}">Attended${isAssumedAtt?' (assumed)':''}</span>
          </label>
          ${s.attended!==null?`<button onclick="clearAttendance(${idx})" style="background:none;border:none;color:var(--text-muted);cursor:pointer;font-size:0.75rem;padding:0;">✕</button>`:''}
        </div>
        <div style="display:flex;align-items:center;gap:0.3rem;white-space:nowrap;">
          <input type="number" id="rating_${idx}" min="1" max="10" step="0.5"
            value="${ratingVal!==null?ratingVal:''}" placeholder="${isAssumedRat&&ratingVal!==null?ratingVal:'—'}"
            onchange="setRating(${idx},this.value)"
            style="width:4rem;background:var(--surface-2);border:1px solid var(--border);border-radius:6px;padding:0.25rem 0.4rem;color:var(--text);font-size:0.85rem;${isAssumedRat&&s.rating===null?'color:var(--text-muted);font-style:italic;':''}" />
          <span style="font-size:0.8rem;color:var(--text-muted);">/10${isAssumedRat&&s.rating===null?' est.':''}</span>
          ${s.rating!==null?`<button onclick="clearRating(${idx})" style="background:none;border:none;color:var(--text-muted);cursor:pointer;font-size:0.75rem;padding:0;">✕</button>`:''}
        </div>`:`<span style="font-size:0.8rem;color:var(--text-muted);font-style:italic;">Upcoming</span>`}
      </div>`;
    }
    html+='</div>';
  }
  container.innerHTML=html;
}

async function setAttendance(idx,checked){
  const s=sessionData[idx];s.attended=checked?1:0;s.assumed_attended=null;
  await fetch(`/api/sessions/${encodeURIComponent(s.event_id)}/attendance`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({attended:checked})});
  renderSessions();
}
async function clearAttendance(idx){
  const s=sessionData[idx];s.attended=null;
  await fetch(`/api/sessions/${encodeURIComponent(s.event_id)}/attendance`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({attended:null})});
  loadSessions();
}
async function setRating(idx,value){
  const s=sessionData[idx];const rating=value?Math.min(10,Math.max(1,parseFloat(value))):null;s.rating=rating;
  await fetch(`/api/sessions/${encodeURIComponent(s.event_id)}/rating`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({rating})});
  renderSessions();
}
async function clearRating(idx){
  const s=sessionData[idx];s.rating=null;
  await fetch(`/api/sessions/${encodeURIComponent(s.event_id)}/rating`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({rating:null})});
  loadSessions();
}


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
