// Placeholders: each part of a page that's filled in by a script keeps the space it took last time, with its boxes drawn
// empty, so nothing jumps as the data arrives. Sizes are remembered in this browser, per page; a first visit has none yet.
// Runs straight after the page's markup, before the loaders; drawing a part replaces its placeholder.
(() => {
  const KEY = 'hold:' + location.pathname, BOXES = '.su-tile, .su-charts figure, .pn, .sr-run, .shoe-tile, .ss-card, .ss-box, .cal-grid, .wk-bar, .nt-draw, .sc-item, h1, tr';
  let was = {}; try { was = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { /* none */ }
  const waiting = el => !el.querySelector('.hold') && (!el.children.length ? !el.textContent.trim() : el.children.length === 1 && /^Loading/.test(el.textContent));
  const parts = [...document.querySelectorAll('main :is(div, section, ol)[id]')].filter(el => !el.hidden && waiting(el));
  parts.forEach(el => {
    const [h, boxes, w] = was[el.id] || [];
    if (h) el.innerHTML = `<div class="hold" style="height:${h}px${w ? `;width:${w}px;max-width:100%` : ''}"><span>Loading…</span>${boxes.map(([x, y, w, t]) => `<i style="left:${x}%;top:${y}px;width:${w}%;height:${t}px"></i>`).join('')}</div>`;
  });
  function measure() {
    parts.forEach(el => {
      if (!el.getClientRects().length || el.querySelector('.hold') || waiting(el)) return;   // in a closed fold or tab, or not drawn yet
      const s = getComputedStyle(el), r = el.getBoundingClientRect(), n = k => parseFloat(s[k]) || 0;
      const left = r.left + n('borderLeftWidth') + n('paddingLeft'), top = r.top + n('borderTopWidth') + n('paddingTop');
      const w = r.right - n('borderRightWidth') - n('paddingRight') - left, h = r.bottom - n('borderBottomWidth') - n('paddingBottom') - top;
      was[el.id] = [Math.round(h), [...el.querySelectorAll(BOXES)].slice(0, 60).map(b => b.getBoundingClientRect()).filter(b => b.width && b.height)
        .map(b => [+((b.left - left) / w * 100).toFixed(2), Math.round(b.top - top), +(b.width / w * 100).toFixed(2), Math.round(b.height)]), !el.closest('.sr-head') ? 0 : el.children.length && el.lastElementChild.offsetTop > el.firstElementChild.offsetTop ? 9999 : Math.ceil(w)];   // beside a heading, its width decides what wraps
    });
    try { localStorage.setItem(KEY, JSON.stringify(was)); } catch (e) { /* full or blocked: no placeholders */ }
  }
  // Once it has settled, until you press something: what you open or pick isn't how the page starts
  let timer; const seen = new ResizeObserver(() => { clearTimeout(timer); timer = setTimeout(measure, 1000); });
  parts.forEach(el => seen.observe(el));
  ['pointerdown', 'keydown'].forEach(k => addEventListener(k, () => { seen.disconnect(); clearTimeout(timer); }, {once: true}));
})();
