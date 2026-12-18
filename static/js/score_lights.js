// On every page: lights running along the paper's lines in the colours of runs, classes and gym.
// They keep to the [data-lights] block if the page has one, stay behind everything, and stop with "Pause the replay" or reduced motion.

const SQ = {box: document.querySelector('.sq-lights'), step: 48, colours: ['var(--run)', 'var(--class)', 'var(--gym)'], n: 0};
const sqStill = () => document.hidden || (localStorage.getItem('scStill') ?? String(+matchMedia('(prefers-reduced-motion: reduce)').matches)) === '1';

function sqLight() {
  const area = (document.querySelector('[data-lights]') || SQ.box).getBoundingClientRect(), W = innerWidth, H = innerHeight;
  const x0 = Math.max(0, area.left), x1 = Math.min(W, area.right), y0 = Math.max(0, area.top), y1 = Math.min(H, area.bottom);
  if (x1 - x0 < SQ.step || y1 - y0 < SQ.step) return;
  const inset = parseFloat(getComputedStyle(document.body).backgroundPositionX) || 0, across = y1 - y0 < 300 || Math.random() < .5;
  const line = (a, b, off) => { const i = Math.ceil((a - off) / SQ.step), j = Math.floor((b - off) / SQ.step); return (i + Math.floor(Math.random() * (j - i + 1))) * SQ.step + off; };
  const at = across ? line(y0 + scrollY, y1 + scrollY, 24) : line(x0, x1, inset), from = across ? x0 - 144 : y0 + scrollY - 144, to = across ? x1 : y1 + scrollY;
  const d = devicePixelRatio || 1, thick = Math.max(1, Math.round(d)) / d;   // whole screen pixels, or it blinks at zooms under 100 %
  const pos = v => across ? `translate(${v}px, ${Math.round(at * d) / d}px)` : `translate(${Math.round(at * d) / d + thick}px, ${v}px) rotate(90deg)`, el = document.createElement('i');
  el.style.cssText = `--c:${SQ.colours[SQ.n++ % 3]};height:${thick}px;transform-origin:0 0`;
  SQ.box.append(el);
  el.animate([{transform: pos(from), opacity: 0}, {opacity: .9, offset: .15}, {opacity: .9, offset: .8}, {transform: pos(to), opacity: 0}], {duration: (to - from) / .17, easing: 'linear'}).onfinish = () => el.remove();
}
function sqLights() {
  clearInterval(SQ.timer); SQ.box.replaceChildren();
  if (sqStill()) return;
  sqLight(); SQ.timer = setInterval(sqLight, 2600);
}
document.addEventListener('visibilitychange', sqLights);
matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', sqLights);
sqLights();
