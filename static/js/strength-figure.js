// Muscle-map avatars for the Strength tab, front and back, each muscle coloured
// by its rating. Three skins share one body and muscle map: 'sumi' (sumi-e ink,
// the default), 'mech' and 'marble' (statue). Loaded before strength.js.
//
// Drawing notes
// - Everything is drawn for the figure's right side (viewer's left, x < 100)
//   and mirrored across x = 100.
// - Cel shading: each muscle is clipped to its own shape; inside the clip a
//   shadow fill, then a copy shifted up-left in the highlight colour, then a
//   copy shifted less in the base colour. What's left shows as a crisp shadow
//   crescent (lower edge) and a thin highlight (upper edge).

const AF_MIRROR = 'translate(200,0) scale(-1,1)';

// Body outline, left half. Head drawn separately.
const AF_BODY = `M100 48 L91 50 C90 58 89 63 86 67 C76 69 62 72 54 78 C44 84 41 96 42 108
  C39 124 34 140 33 156 C31 172 28 192 27 210 L43 214 C46 196 51 178 53 160
  C54 146 58 132 61 118 C63 112 66 108 70 106 C70 124 72 142 76 160
  C77 168 77 176 76 184 C73 196 72 212 72 226 C72 250 74 272 78 290
  C79 300 77 312 76 324 C74 340 78 356 81 371 C79 378 72 384 74 389 L96 389
  C97 383 95 377 94 371 C92 352 95 334 95 318 C95 306 94 298 95 290
  C97 266 99 240 98 214 L100 210 Z`;

// Fist with hand wraps (left), drawn over the end of the forearm
const AF_FIST = `M27 210 C24 218 23 230 26 238 C29 246 39 248 43 242 C46 236 45 224 43 212 C38 208 31 207 27 210 Z`;
const AF_WRAPS = [
  'M27.5 213 C32 211 39 211 43.5 214', 'M26 221 C31 219 39 219 44.6 222', 'M25.4 229 C31 227 39 227 44.8 230',
];

// [group, path] — left half, mirrored
const AF_FRONT = [
  ['traps', 'M88 66 C80 68 68 70 58 76 C70 78 82 77 91 74 Z'],
  ['shoulders', 'M58 76 C46 80 41 94 42 108 C43 118 46 124 50 128 C54 116 60 104 68 96 C70 88 66 80 58 76 Z'],
  ['chest', 'M99 78 C90 76 78 77 69 84 C63 93 62 103 66 112 C75 122 91 121 99 117 Z'],
  ['biceps', 'M50 129 C46 138 44 150 46 160 C50 166 56 164 58 158 C61 144 62 129 61 116 C56 118 52 122 50 129 Z'],
  ['forearms', 'M45 166 C40 180 36 196 34 209 C37 211 40 211 42 210 C47 194 51 180 54 166 C51 170 47 170 45 166 Z'],
  ['abs', 'M99 122 L90.5 123 C89 128 89 133 89.5 137 L99 137.5 Z'],
  ['abs', 'M99 140 L89.5 140 C88.6 146 88.6 151 89.2 155.5 L99 156 Z'],
  ['abs', 'M99 158.5 L89.2 158.5 C88.4 164 88.4 169 89 173.5 L99 174 Z'],
  ['abs', 'M99 176.5 L89 176.5 C88.5 186 89.5 196 93 204 C95.5 207 98 208 99 208 Z'],
  ['abs', 'M73 114 C73 130 75 148 79 164 C81 174 84 184 87 192 L87.5 126 C83 121 78 117 73 114 Z'],
  ['quads', 'M76 214 C72 238 72 262 78 284 C82 292 88 294 92 288 C95 270 96 248 96 226 C92 216 84 210 76 214 Z'],
  ['calves', 'M78 300 C74 318 76 340 80 356 C84 360 88 358 89 352 C92 334 93 314 92 300 C88 296 82 296 78 300 Z'],
];
const AF_BACK = [
  ['shoulders', 'M58 76 C46 80 41 94 42 108 C43 118 46 124 50 128 C54 116 60 104 68 96 C70 88 66 80 58 76 Z'],
  ['upper_back', 'M90 98 C82 90 72 87 63 92 C62 102 66 110 72 115 L95 119 Z'],
  ['lats', 'M71 114 C67 132 70 152 78 171 C84 181 92 186 99 189 L99 144 L95 121 L73 117 Z'],
  ['triceps', 'M50 129 C46 138 44 150 46 160 C50 166 56 164 58 158 C61 144 62 129 61 116 C56 118 52 122 50 129 Z'],
  ['forearms', 'M45 166 C40 180 36 196 34 209 C37 211 40 211 42 210 C47 194 51 180 54 166 C51 170 47 170 45 166 Z'],
  ['lower_back', 'M93 158 L99 147 L99 210 L91 206 C88 190 89 172 93 158 Z'],
  ['glutes', 'M99 212 C88 206 78 210 74 222 C71 236 76 250 86 254 C94 256 99 250 99 244 Z'],
  ['hamstrings', 'M78 258 C74 270 75 284 80 292 C86 296 92 292 94 284 C96 272 96 262 94 256 C88 252 82 252 78 258 Z'],
  ['calves', 'M78 300 C72 314 74 332 80 344 C84 350 90 348 92 340 C94 326 94 310 92 300 C88 294 82 294 78 300 Z'],
];
// Traps on the back cross the midline, so they're drawn whole (not mirrored)
const AF_BACK_TRAPS = `M100 50 C96 58 88 64 58 76 C74 80 84 88 90 100 C94 112 98 124 100 134
  C102 124 106 112 110 100 C116 88 126 80 142 76 C112 64 104 58 100 50 Z`;

// Ink detail lines (anatomy), left half
const AF_FRONT_INK = [
  'M69 112 C78 120 90 121 99 117',                   // lower pec
  'M57 96 C55 104 52 112 50 122',                    // delt / biceps split
  'M71 112 L76 116 L71 120 L76.5 124 L71.5 128 L77 132', // serratus
  'M84 238 C86 256 88 270 90 284',                   // rectus femoris / vastus split
  'M88 280 C91 284 92 288 91 291',                   // teardrop
  'M80 292 C84 296 88 296 92 293',                   // knee
  'M86 318 C86 330 86 342 85 352',                   // shin
  'M92 66 C90 60 90 55 91 51',                       // neck
];
const AF_BACK_INK = [
  'M99 140 L99 206',                                 // spine
  'M72 116 C74 112 70 104 64 100',                   // teres
  'M78 171 C84 180 92 186 99 189',                   // lat lower edge
  'M76 250 C84 256 94 256 99 250',                   // glute fold
  'M86 300 C86 316 86 330 86 344',                   // calf split
  'M57 96 C55 104 52 112 50 122',
];

const AF_FACE = `M80 26 C80 40 82 50 90 57 C94 61 97 63 100 63 C103 63 106 61 110 57 C118 50 120 40 120 26
  C120 14 112 8 100 8 C88 8 80 14 80 26 Z`;

function afHex(h) {
  const m = (h || '').replace('#', '');
  return m.length === 6 ? [0, 2, 4].map(i => parseInt(m.slice(i, i + 2), 16)) : [138, 148, 166];
}
function afMix(h, to, t) {
  const a = afHex(h), b = afHex(to);
  return '#' + a.map((v, i) => Math.round(v + (b[i] - v) * t).toString(16).padStart(2, '0')).join('');
}

function afMuscle(key, d, idx, groups, side, colors, skin = 'anime') {
  const g = groups[key];
  const tip = g ? `${g.name}: ${g.score == null ? 'no data' : `${g.level} (${g.score})`}` : key;
  const base = g && g.score != null ? colors[g.level] : null;
  if (skin === 'sumi') {
    // Watercolour wash with a rough brush edge
    const c = base || '#b9b2a6';
    return `<g class="af-m${base ? '' : ' is-nodata'}" data-group="${key}">
      <path d="${d}" fill="${c}" fill-opacity="${base ? 0.62 : 0.25}" filter="url(#afRough)" class="af-sumi-wash"/>
      <path d="${d}" class="af-m-line af-sumi-line"><title>${grEsc(tip)}</title></path>
    </g>`;
  }
  let fill = base || '#cfc6d6';
  if (skin === 'marble') fill = base ? afMix(base, '#f3efe8', 0.38) : '#e9e4dc';
  if (skin === 'mech') fill = base ? afMix(base, '#1b212c', 0.5) : '#2b313d';
  const darkTo = {marble: '#5b5348', mech: '#07090d'}[skin] || '#2a1240';
  const hi = afMix(fill, '#ffffff', base ? 0.45 : 0.5), sh = afMix(fill, darkTo, base ? 0.38 : 0.25);
  const overlay = {marble: `<path d="${d}" fill="url(#afMarbleVeins)" opacity="0.5" pointer-events="none"/>`,
                   mech: `<path d="${d}" fill="url(#afPanel)" pointer-events="none"/>`}[skin] || '';
  const edge = skin === 'mech' && base ? ` style="stroke:${base}"` : '';
  const id = `afc-${skin}-${side}-${idx}`;
  return `<g class="af-m${base ? '' : ' is-nodata'}" data-group="${key}">
    <clipPath id="${id}"><path d="${d}"/></clipPath>
    <g clip-path="url(#${id})">
      <rect x="0" y="-10" width="200" height="420" fill="${sh}"/>
      <path d="${d}" transform="translate(-5.5,-7)" fill="${hi}"/>
      <path d="${d}" transform="translate(-3.6,-4.4)" fill="${fill}"/>
    </g>
    ${overlay}
    <path d="${d}" class="af-m-line"${edge}><title>${grEsc(tip)}</title></path>
  </g>`;
}

function afHeadMarble(label) {
  // Classical curls and a laurel wreath; blank statue eyes
  const curls = [[86, 10], [94, 6], [102, 5], [110, 7], [117, 12], [81, 17], [120, 19], [90, 13], [99, 11], [108, 12], [79, 25], [121, 26]]
    .map(([x, y]) => `<circle cx="${x}" cy="${y}" r="${label === 'Back' ? 6.2 : 5.4}"/>`).join('');
  const backCurls = label === 'Back' ? [[84, 30], [92, 34], [100, 36], [108, 34], [116, 30], [86, 42], [95, 45], [105, 45], [114, 42],
                                         [90, 52], [100, 55], [110, 52]]
    .map(([x, y]) => `<circle cx="${x}" cy="${y}" r="6"/>`).join('') : '';
  const leaves = [-1, 1].map(sd => [0, 1, 2, 3, 4].map(i => {
    const x = 100 + sd * (6 + i * 4.2), y = 21 - i * 0.6 + i * i * 0.35;
    return `<ellipse cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" rx="3.6" ry="1.7" transform="rotate(${sd * (-18 - i * 8)} ${x.toFixed(1)} ${y.toFixed(1)})"/>`;
  }).join('')).join('');
  if (label === 'Back') {
    return `<g class="af-head af-marble-head">
      <path d="${AF_FACE}" class="af-marble-skin"/>
      <g class="af-marble-curls">${curls}${backCurls}</g>
      <g class="af-laurel">${leaves}</g></g>`;
  }
  return `<g class="af-head af-marble-head">
    <path d="M78 33 C74 31 72 37 75 43 C77 47 80 46 81 43 Z M122 33 C126 31 128 37 125 43 C123 47 120 46 119 43 Z" class="af-marble-skin"/>
    <path d="${AF_FACE}" class="af-marble-skin"/>
    <path d="M108 58 C114 52 118 44 119 36 C118 46 115 54 108 58 Z" class="af-marble-shade"/>
    <g class="af-marble-curls">${curls}</g>
    <g class="af-laurel">${leaves}</g>
    <path d="M86 35 C89 33 94 33 97 35 M114 35 C111 33 106 33 103 35" class="af-marble-line"/>
    <path d="M87 40 C90 38.6 94 38.6 96.5 40 C94 41.6 90 41.6 87 40 Z M113 40 C110 38.6 106 38.6 103.5 40 C106 41.6 110 41.6 113 40 Z" class="af-marble-eye"/>
    <path d="M100.5 38 L101.8 48.5 L99 49.5" class="af-marble-line"/>
    <path d="M96 54.5 C98.6 55.6 101.4 55.6 104 54.5" class="af-marble-line"/>
  </g>`;
}

function afHeadMech(label, aura) {
  const shell = `<path d="M77 32 C76 12 88 2 100 2 C112 2 124 12 123 32 L121 48 C117 56 109 62 100 63 C91 62 83 56 79 48 Z" class="af-mech-shell"/>
    <path d="M100 -12 L100 4 M96 -12 L104 -12" class="af-mech-antenna"/>
    <path d="M78 28 L122 28 M84 54 L116 54" class="af-mech-seam"/>
    <circle cx="80.5" cy="38" r="3" class="af-mech-bolt"/><circle cx="119.5" cy="38" r="3" class="af-mech-bolt"/>`;
  if (label === 'Back') return `<g class="af-head">${shell}<path d="M88 40 L112 40 M90 46 L110 46" class="af-mech-seam"/></g>`;
  return `<g class="af-head">${shell}
    <path d="M84 36 L116 36 L114 43 L86 43 Z" class="af-mech-visor"/>
    <rect x="96" y="37" width="8" height="5" rx="1.5" style="fill:${aura}" class="af-mech-eye"/>
    <path d="M92 50 L108 50 M93 53 L107 53" class="af-mech-seam"/>
  </g>`;
}

function afHeadSumi(label) {
  const bun = `<circle cx="100" cy="2" r="7.5" class="af-sumi-hair"/><path d="M93 6 L107 6" class="af-sumi-tie"/>`;
  if (label === 'Back') {
    return `<g class="af-head"><path d="${AF_FACE}" class="af-sumi-hair"/>${bun}</g>`;
  }
  return `<g class="af-head">
    <path d="${AF_FACE}" class="af-sumi-face"/>
    <path d="M80 28 C84 12 116 12 120 28 C112 20 88 20 80 28 Z" class="af-sumi-hair"/>${bun}
    <path d="M86 35 L96 37.5 M114 35 L104 37.5" class="af-sumi-brush"/>
    <path d="M88 41 L95 41.5 M112 41 L105 41.5" class="af-sumi-brush"/>
    <path d="M100.5 44 L101.5 49" class="af-sumi-thin"/><path d="M96 55 L104 55" class="af-sumi-thin"/>
  </g>`;
}

function afBackdrop(skin, pid, aura, body) {
  if (skin === 'marble') {
    return `<rect x="16" y="-26" width="168" height="430" rx="12" fill="url(#${pid}museum)"/>
      <ellipse cx="100" cy="60" rx="90" ry="150" fill="url(#${pid}spot)"/>
      <path d="M58 392 L142 392 L150 404 L50 404 Z" class="af-pedestal"/>
      <rect x="44" y="388" width="112" height="6" rx="1" class="af-pedestal-top"/>`;
  }
  if (skin === 'mech') {
    let floor = '';
    for (let i = 0; i < 9; i++) floor += `<path d="M${16 + i * 21} 300 L${16 + i * 21} 404"/>`;
    return `<rect x="16" y="-26" width="168" height="430" fill="url(#${pid}steel)"/>
      <g class="af-mech-floor">${floor}<path d="M16 300 L184 300 M16 340 L184 340"/></g>
      <rect x="16" y="380" width="168" height="24" fill="url(#afHazard)"/>
      <rect x="28" y="-26" width="3" height="300" class="af-mech-light"/><rect x="169" y="-26" width="3" height="300" class="af-mech-light"/>
      <g filter="url(#${pid}a)" class="af-aura" style="stroke:${aura}">${body}</g>`;
  }
  if (skin === 'sumi') {
    return `<rect x="16" y="-26" width="168" height="430" class="af-paper"/>
      <rect x="16" y="-26" width="168" height="430" filter="url(#afPaperGrain)" opacity="0.5"/>
      <path d="M16 404 L16 330 C40 300 56 320 76 296 C96 280 120 310 140 290 C160 276 176 300 184 296 L184 404 Z" class="af-ink-mtn af-ink-wash" filter="url(#afRough)"/>
      <g transform="translate(150 368)"><rect x="-13" y="-13" width="26" height="26" rx="2" class="af-hanko"/>
        <text x="0" y="6.5" text-anchor="middle" class="af-hanko-text">力</text></g>`;
  }
  return '';
}

function stAvatarFigure(groups, label, aura, colors, levelText, skin = 'sumi') {
  const muscles = label === 'Back' ? AF_BACK : AF_FRONT;
  const ink = label === 'Back' ? AF_BACK_INK : AF_FRONT_INK;
  const left = muscles.map(([k, d], i) => afMuscle(k, d, i, groups, label, colors, skin)).join('');
  const traps = label === 'Back' ? afMuscle('traps', AF_BACK_TRAPS, 99, groups, label, colors, skin) : '';
  const inkPaths = ink.map(d => `<path d="${d}"/>`).join('');
  const wraps = AF_WRAPS.map(d => `<path d="${d}"/>`).join('');
  const body = `<path d="${AF_BODY}"/><path d="${AF_BODY}" transform="${AF_MIRROR}"/>`;
  const fist = `<path d="${AF_FIST}" class="af-wrap"/><g class="af-wrap-lines">${wraps}</g>`;
  const pid = `afp${skin}${label}`;
  const heads = {marble: () => afHeadMarble(label), mech: () => afHeadMech(label, aura), sumi: () => afHeadSumi(label)};
  const head = (heads[skin] || heads.sumi)();
  const bodyStyle = skin === 'marble' ? ` style="fill:url(#afMarble)"` : '';
  const core = skin === 'mech' && label === 'Front'
    ? `<circle cx="100" cy="98" r="6" class="af-mech-core" style="fill:${aura};stroke:${aura}"/><circle cx="100" cy="98" r="2.4" fill="#fff"/>` : '';
  return `<figure class="st-figure af-figure af-skin-${skin}"><svg viewBox="14 -28 172 434" role="img" aria-label="${label} muscle ratings">
    <defs>
      <filter id="${pid}a" filterUnits="userSpaceOnUse" x="-20" y="-40" width="240" height="470"><feGaussianBlur stdDeviation="6"/></filter>
      <clipPath id="${pid}c"><rect x="16" y="-26" width="168" height="430" rx="12"/></clipPath>
      <linearGradient id="${pid}museum" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2b2722"/><stop offset="1" stop-color="#14110e"/></linearGradient>
      <radialGradient id="${pid}spot" cx="50%" cy="20%" r="70%"><stop offset="0" stop-color="#fff6df" stop-opacity="0.35"/><stop offset="1" stop-color="#fff6df" stop-opacity="0"/></radialGradient>
      <linearGradient id="${pid}steel" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1e2531"/><stop offset="1" stop-color="#0c0f15"/></linearGradient>

    </defs>
    <g clip-path="url(#${pid}c)">${afBackdrop(skin, pid, aura, body)}</g>
    <g>
    <g class="af-body af-body-outline">${body}</g>
    <g class="af-body af-body-fill"${bodyStyle}>${body}</g>
    <g class="af-muscles">${traps}${left}<g transform="${AF_MIRROR}">${left}</g></g>
    <g class="af-ink">${inkPaths}<g transform="${AF_MIRROR}">${inkPaths}</g>
      ${label === 'Back' ? '' : '<path d="M100 80 L100 117"/><path d="M100 121 L100 206"/>'}</g>
    ${core}<g class="af-fists">${fist}<g transform="${AF_MIRROR}">${fist}</g></g>
    ${head}
    </g>
    <rect x="16" y="-26" width="168" height="430" rx="12" class="af-panel-border"/>
  </svg><figcaption><span class="af-tag" style="--tag:${aura}">${label}${levelText ? ` · ${levelText}` : ''}</span></figcaption></figure>`;
}

// Textures and filters shared by both figures: marble veins, mech panel lines,
// hazard stripes, a rough brush edge and paper grain.
const AF_MARBLE_DEFS = `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
  <pattern id="afPanel" width="14" height="14" patternUnits="userSpaceOnUse">
    <path d="M0 0.4 L14 0.4 M0.4 0 L0.4 14" stroke="#000" stroke-width="0.7" opacity="0.45"/>
    <circle cx="3" cy="3" r="0.8" fill="#c9d2df" opacity="0.6"/></pattern>
  <pattern id="afHazard" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <rect width="12" height="12" fill="#f2c200"/><rect width="6" height="12" fill="#111"/></pattern>
  <filter id="afRough" x="-10%" y="-10%" width="120%" height="120%">
    <feTurbulence type="fractalNoise" baseFrequency="0.09" numOctaves="2" seed="3" result="n"/>
    <feDisplacementMap in="SourceGraphic" in2="n" scale="3.2"/></filter>
  <filter id="afPaperGrain" x="0" y="0" width="100%" height="100%">
    <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="11"/>
    <feColorMatrix type="matrix" values="0 0 0 0 0.5  0 0 0 0 0.42  0 0 0 0 0.3  0 0 0 0.25 0"/></filter>

  <filter id="afMarbleNoise" x="0" y="0" width="100%" height="100%">
    <feTurbulence type="fractalNoise" baseFrequency="0.012 0.035" numOctaves="4" seed="7"/>
    <feColorMatrix type="matrix" values="0 0 0 0 0.42  0 0 0 0 0.39  0 0 0 0 0.36  0 0 0 -2.6 1.55"/>
  </filter>
  <pattern id="afMarble" width="200" height="420" patternUnits="userSpaceOnUse" y="-20">
    <rect width="200" height="420" fill="#efebe4"/><rect width="200" height="420" filter="url(#afMarbleNoise)" opacity="0.55"/></pattern>
  <pattern id="afMarbleVeins" width="200" height="420" patternUnits="userSpaceOnUse" y="-20">
    <rect width="200" height="420" filter="url(#afMarbleNoise)"/></pattern>
</defs></svg>`;
