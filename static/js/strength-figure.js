// Anime-style muscle map for the Strength tab: an original cel-shaded fighter,
// front and back, each muscle coloured by its rating. Loaded before strength.js.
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

// Swept-up spikes (silhouette behind the face) and long bangs in front
const AF_HAIR_BACK = `M79 38 C74 34 68 30 62 30 C68 26 72 22 73 16 C66 14 60 8 58 0 C66 4 74 6 80 4
  C78 -4 80 -12 86 -18 C88 -10 92 -6 98 -4 C100 -12 106 -18 114 -20 C112 -12 113 -6 116 -2
  C122 -6 130 -6 138 -2 C132 2 128 8 126 14 C132 16 138 22 140 30 C134 28 128 30 124 34
  C124 42 122 50 118 54 L82 54 C78 50 77 44 79 38 Z`;
const AF_HAIR_FRONT = `M79 31 C78 18 86 8 100 7 C114 8 122 18 121 31 L117 24 L116 35 L110 22 L108 31
  L102 20 L99 34 L94 21 L90 33 L87 23 L83 35 L82 25 Z`;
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
  if (skin === 'neon') {
    const c = base || '#5a6178';
    return `<g class="af-m${base ? '' : ' is-nodata'}" data-group="${key}">
      <path d="${d}" fill="${c}" fill-opacity="${base ? 0.3 : 0.08}" stroke="${c}" class="af-neon-m"><title>${grEsc(tip)}</title></path>
    </g>`;
  }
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
  if (skin === 'samurai') fill = base ? afMix(base, '#3a0e14', 0.22) : '#3b3438';
  if (skin === 'mech') fill = base ? afMix(base, '#1b212c', 0.5) : '#2b313d';
  const darkTo = {marble: '#5b5348', samurai: '#0e0608', mech: '#07090d'}[skin] || '#2a1240';
  const hi = afMix(fill, '#ffffff', base ? 0.45 : 0.5), sh = afMix(fill, darkTo, base ? 0.38 : 0.25);
  const overlay = {marble: `<path d="${d}" fill="url(#afMarbleVeins)" opacity="0.5" pointer-events="none"/>`,
                   samurai: `<path d="${d}" fill="url(#afLace)" pointer-events="none"/>`,
                   mech: `<path d="${d}" fill="url(#afPanel)" pointer-events="none"/>`,
                   comic: `<path d="${d}" fill="url(#afBenDay)" opacity="0.35" pointer-events="none"/>`}[skin] || '';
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

function afHeadNeon(label, aura) {
  const visor = label === 'Back' ? '' : `<path d="M82 34 C92 31 108 31 118 34 L117 43 C108 46 92 46 83 43 Z" class="af-neon-visor" style="fill:${aura};stroke:${aura}"/>
    <path d="M86 38 L114 38" class="af-neon-scan"/>`;
  return `<g class="af-head af-neon-head">
    <path d="M78 30 C77 14 88 4 100 4 C112 4 123 14 122 30 L121 46 C118 54 110 61 100 63 C90 61 82 54 79 46 Z" class="af-neon-helmet"/>
    <path d="M100 4 L100 ${label === 'Back' ? 62 : 30}" class="af-neon-line"/>
    ${label === 'Back' ? '<path d="M84 42 C92 46 108 46 116 42" class="af-neon-line"/>' : ''}
    ${visor}
  </g>`;
}

function afHeadSamurai(label) {
  const horns = `<path d="M100 10 C86 4 74 -8 66 -24 C80 -14 92 -8 100 -2 C108 -8 120 -14 134 -24 C126 -8 114 4 100 10 Z" class="af-sam-gold"/>`;
  const helmet = `<path d="M70 30 C66 40 62 48 58 56 L142 56 C138 48 134 40 130 30 Z" class="af-sam-plate"/>
    <path d="M62 46 L138 46 M66 38 L134 38" class="af-sam-lace-line"/>
    <path d="M78 31 C77 12 88 2 100 2 C112 2 123 12 122 31 Z" class="af-sam-plate"/>
    <path d="M78 31 L122 31 L124 26 L76 26 Z" class="af-sam-gold"/>
    <path d="M100 2 L100 26 M89 4 L86 26 M111 4 L114 26" class="af-sam-lace-line"/>`;
  if (label === 'Back') return `<g class="af-head">${helmet}</g>`;
  return `<g class="af-head">
    <path d="${AF_FACE}" class="af-skin"/>
    ${helmet}${horns}
    <path d="M85 36 L97 38.5 M115 36 L103 38.5" class="af-brow"/>
    <path d="M87 40.5 L96 41 M113 40.5 L104 41" class="af-lash"/>
    <path d="M83 44 C86 56 94 62 100 63 C106 62 114 56 117 44 C110 47 90 47 83 44 Z" class="af-sam-mask"/>
    <path d="M93 52 L107 52 M95 52 L95 55 M100 52 L100 56 M105 52 L105 55" class="af-sam-teeth"/>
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

function afHeadComic(label, eye) {
  // The anime head with a domino mask (headband hidden by CSS for this skin)
  if (label === 'Back') return afHead(label, eye);
  return afHead(label, eye) + `<g class="af-head">
    <path d="M81 35 C90 32 110 32 119 35 L117 46 C108 48 92 48 83 46 Z" class="af-comic-mask"/>
    <path d="M86 40 C89 38 94 38 96.5 40.5 C94 43 89 43 86 40 Z M114 40 C111 38 106 38 103.5 40.5 C106 43 111 43 114 40 Z" fill="#fff"/>
  </g>`;
}

function afHead(label, eye) {
  if (label === 'Back') {
    return `<g class="af-head">
      <path d="M106 22 C122 20 136 10 146 2 C146 10 142 16 136 20 C144 20 150 18 156 14 C150 26 132 32 110 30 Z" class="af-band"/>
      <path d="${AF_FACE}" class="af-skin"/>
      <path d="M78 34 C74 32 72 38 75 44 C77 48 80 47 81 44 Z M122 34 C126 32 128 38 125 44 C123 48 120 47 119 44 Z" class="af-skin"/>
      <path d="${AF_HAIR_BACK}" class="af-hair"/>
      <path d="M86 -10 C90 0 94 16 96 36 M112 -14 C108 0 106 18 106 36 M66 4 C74 12 80 20 84 30 M134 2 C126 10 120 20 116 30" class="af-hair-hl"/>
      <path d="M80 21 C92 25 108 25 120 21 L120 28 C108 32 92 32 80 28 Z" class="af-band"/>
      <path d="M104 22 C108 22 111 25 110 28 C107 31 103 30 102 27 Z" class="af-band"/>
    </g>`;
  }
  return `<g class="af-head">
    <path d="${AF_HAIR_BACK}" class="af-hair"/>
    <path d="M78 33 C74 31 72 37 75 43 C77 47 80 46 81 43 Z M122 33 C126 31 128 37 125 43 C123 47 120 46 119 43 Z" class="af-skin"/>
    <path d="${AF_FACE}" class="af-skin"/>
    <path d="M108 58 C114 52 118 44 119 36 C118 46 115 54 108 58 Z" class="af-skin-sh"/>
    <path d="${AF_HAIR_FRONT}" class="af-hair"/>
    <path d="M96 10 C93 14 91 18 90 24 M107 10 C110 14 112 18 113 23 M86 -10 C88 -4 92 0 97 2 M112 -14 C110 -8 110 -3 112 1" class="af-hair-hl"/>
    <path d="M80.5 22 C92 26 108 26 119.5 22 L119.6 28.5 C108 32.5 92 32.5 80.4 28.5 Z" class="af-band"/>
    <path d="M84 33.5 L96 36.5" class="af-brow"/><path d="M116 33.5 L104 36.5" class="af-brow"/>
    <path d="M85 39.5 C88 38 93 38 97 39.5 L96 44 C92 45.5 88 45 86 42.5 Z" class="af-eye"/>
    <path d="M115 39.5 C112 38 107 38 103 39.5 L104 44 C108 45.5 112 45 114 42.5 Z" class="af-eye"/>
    <ellipse cx="92.5" cy="41.6" rx="2.6" ry="3" fill="${eye}"/><ellipse cx="107.5" cy="41.6" rx="2.6" ry="3" fill="${eye}"/>
    <circle cx="92.5" cy="42" r="1.3" class="af-pupil"/><circle cx="107.5" cy="42" r="1.3" class="af-pupil"/>
    <circle cx="93.6" cy="40.4" r="0.9" fill="#fff"/><circle cx="108.6" cy="40.4" r="0.9" fill="#fff"/>
    <path d="M84.6 39.6 C88 37 93 36.8 97.6 39" class="af-lash"/><path d="M115.4 39.6 C112 37 107 36.8 102.4 39" class="af-lash"/>
    <path d="M100.6 46 L101.6 50.2 L99.8 50.6" class="af-ink-thin"/>
    <path d="M96.2 55 C98.6 54.2 101.4 54.2 103.8 55" class="af-ink-thin"/>
    <path d="M91 66 C93 62 96 63 98 64 M109 66 C107 62 104 63 102 64" class="af-ink-thin"/>
  </g>`;
}

function afSpeedLines() {
  let out = '';
  for (let i = 0; i < 64; i++) {
    const a = (i / 64) * Math.PI * 2 + ((i * 37) % 7) * 0.012;
    const r1 = 118 + ((i * 53) % 5) * 10, r2 = 330, w = 0.012 + ((i * 29) % 3) * 0.006;
    out += `<path d="M${(100 + Math.cos(a) * r1).toFixed(1)} ${(195 + Math.sin(a) * r1 * 1.25).toFixed(1)}
      L${(100 + Math.cos(a - w) * r2).toFixed(1)} ${(195 + Math.sin(a - w) * r2 * 1.25).toFixed(1)}
      L${(100 + Math.cos(a + w) * r2).toFixed(1)} ${(195 + Math.sin(a + w) * r2 * 1.25).toFixed(1)} Z"/>`;
  }
  return `<g class="af-speed">${out}</g>`;
}

function afBackdrop(skin, pid, aura, body) {
  if (skin === 'marble') {
    return `<rect x="16" y="-26" width="168" height="430" rx="12" fill="url(#${pid}museum)"/>
      <ellipse cx="100" cy="60" rx="90" ry="150" fill="url(#${pid}spot)"/>
      <path d="M58 392 L142 392 L150 404 L50 404 Z" class="af-pedestal"/>
      <rect x="44" y="388" width="112" height="6" rx="1" class="af-pedestal-top"/>`;
  }
  if (skin === 'neon') {
    let grid = '';
    for (let i = -8; i <= 8; i++) grid += `<path d="M${100 + i * 6} 300 L${100 + i * 34} 410"/>`;
    for (let j = 0; j < 7; j++) { const y = 300 + Math.pow(j / 6, 1.8) * 110; grid += `<path d="M16 ${y.toFixed(1)} L184 ${y.toFixed(1)}"/>`; }
    return `<rect x="16" y="-26" width="168" height="430" rx="12" fill="url(#${pid}night)"/>
      <circle cx="100" cy="300" r="70" fill="url(#${pid}sun)"/>
      <g class="af-neon-grid" style="stroke:${aura}">${grid}</g>
      <g filter="url(#${pid}a)" class="af-aura" style="stroke:${aura}">${body}</g>`;
  }
  if (skin === 'pixel') {
    const clouds = [[40, 30], [130, 70], [60, 150]].map(([x, y]) =>
      `<path d="M${x} ${y} h24 v-6 h8 v-6 h-12 v-4 h-12 v4 h-6 v6 h-2 Z" class="af-px-cloud"/>`).join('');
    return `<rect x="16" y="-26" width="168" height="430" fill="#5c94fc"/>
      <rect x="16" y="200" width="168" height="120" fill="#6ea4fc"/><rect x="16" y="300" width="168" height="80" fill="#80b0fc"/>
      ${clouds}
      <path d="M16 330 h20 v-14 h12 v14 h40 v-24 h16 v24 h76 v60 H16 Z" class="af-px-hill"/>
      <rect x="16" y="388" width="168" height="18" class="af-px-ground"/><rect x="16" y="388" width="168" height="4" class="af-px-grass"/>`;
  }
  if (skin === 'samurai') {
    return `<rect x="16" y="-26" width="168" height="430" class="af-paper"/>
      <circle cx="100" cy="110" r="62" class="af-sam-sun"/>
      <circle cx="100" cy="190" r="118" class="af-enso" filter="url(#afRough)"/>
      <path d="M16 404 L16 350 L46 318 L70 344 L104 300 L140 346 L160 330 L184 352 L184 404 Z" class="af-ink-mtn" filter="url(#afRough)"/>`;
  }
  if (skin === 'comic') {
    let burst = '';
    for (let i = 0; i < 28; i++) {
      const a = i / 28 * Math.PI * 2, r = i % 2 ? 120 : 230;
      burst += `${i ? 'L' : 'M'}${(100 + Math.cos(a) * r).toFixed(1)} ${(170 + Math.sin(a) * r * 1.2).toFixed(1)} `;
    }
    return `<rect x="16" y="-26" width="168" height="430" class="af-comic-bg"/>
      <path d="${burst}Z" class="af-comic-burst"/>
      <rect x="16" y="-26" width="168" height="430" fill="url(#afBenDay)" opacity="0.28"/>`;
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
  if (skin === 'chibi') {
    const sparkles = [[38, 30], [160, 60], [48, 220], [166, 250], [130, 10], [30, 330], [170, 360]].map(([x, y], i) => {
      const r = 4 + (i % 3) * 2;
      return `<path d="M${x} ${y - r} Q${x} ${y} ${x + r} ${y} Q${x} ${y} ${x} ${y + r} Q${x} ${y} ${x - r} ${y} Q${x} ${y} ${x} ${y - r} Z" class="af-sparkle"/>`;
    }).join('');
    return `<rect x="16" y="-26" width="168" height="430" fill="url(#${pid}pastel)"/>${sparkles}
      <g filter="url(#${pid}a)" class="af-aura" style="stroke:${aura}">${body}</g>`;
  }
  return `<rect x="16" y="-26" width="168" height="430" rx="12" class="af-panel"/>
      <rect x="16" y="-26" width="168" height="430" fill="url(#${pid})" mask="url(#${pid}m)" class="af-dots"/>
      ${afSpeedLines()}
      <g filter="url(#${pid}a)" class="af-aura" style="stroke:${aura}">${body}<path d="${AF_FACE}"/><path d="${AF_HAIR_BACK}"/></g>`;
}

function stAnimeFigure(groups, label, aura, colors, levelText, skin = 'anime') {
  const muscles = label === 'Back' ? AF_BACK : AF_FRONT;
  const ink = label === 'Back' ? AF_BACK_INK : AF_FRONT_INK;
  const left = muscles.map(([k, d], i) => afMuscle(k, d, i, groups, label, colors, skin)).join('');
  const traps = label === 'Back' ? afMuscle('traps', AF_BACK_TRAPS, 99, groups, label, colors, skin) : '';
  const inkPaths = ink.map(d => `<path d="${d}"/>`).join('');
  const wraps = AF_WRAPS.map(d => `<path d="${d}"/>`).join('');
  const body = `<path d="${AF_BODY}"/><path d="${AF_BODY}" transform="${AF_MIRROR}"/>`;
  const fist = `<path d="${AF_FIST}" class="af-wrap"/><g class="af-wrap-lines">${wraps}</g>`;
  const pid = `afp${skin}${label}`;
  const heads = {marble: () => afHeadMarble(label), neon: () => afHeadNeon(label, aura), samurai: () => afHeadSamurai(label),
                 mech: () => afHeadMech(label, aura), sumi: () => afHeadSumi(label), comic: () => afHeadComic(label, aura)};
  let head = (heads[skin] || (() => afHead(label, aura)))();
  const bodyStyle = skin === 'marble' ? ` style="fill:url(#afMarble)"` : '';
  // Chibi: squash the body, blow up the head
  const chibi = skin === 'chibi';
  const bodyT = chibi ? 'translate(10,124.8) scale(0.9,0.68)' : '';
  if (chibi) head = `<g transform="translate(100,165) scale(1.75) translate(-100,-58)">${head}</g>`;
  const wrapT = inner => bodyT ? `<g transform="${bodyT}">${inner}</g>` : inner;
  const headBehind = label === 'Back' && (skin === 'anime' || skin === 'chibi' || skin === 'comic');
  const cape = skin === 'comic' && label === 'Front'
    ? `<path d="M60 76 C40 150 30 270 40 386 L160 386 C170 270 160 150 140 76 C126 70 74 70 60 76 Z" class="af-comic-cape"/>` : '';
  const core = skin === 'mech' && label === 'Front'
    ? `<circle cx="100" cy="98" r="6" class="af-mech-core" style="fill:${aura};stroke:${aura}"/><circle cx="100" cy="98" r="2.4" fill="#fff"/>` : '';
  return `<figure class="st-figure af-figure af-skin-${skin}"><svg viewBox="14 -28 172 434" role="img" aria-label="${label} muscle ratings">
    <defs>
      <pattern id="${pid}" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(30)">
        <circle cx="2.5" cy="2.5" r="1.05"/></pattern>
      <radialGradient id="${pid}g" cx="50%" cy="45%" r="60%"><stop offset="0" stop-color="#fff" stop-opacity="0"/>
        <stop offset="0.55" stop-color="#fff" stop-opacity="0.15"/><stop offset="1" stop-color="#fff" stop-opacity="1"/></radialGradient>
      <mask id="${pid}m"><rect x="14" y="-28" width="172" height="434" fill="url(#${pid}g)"/></mask>
      <filter id="${pid}a" filterUnits="userSpaceOnUse" x="-20" y="-40" width="240" height="470"><feGaussianBlur stdDeviation="6"/></filter>
      <clipPath id="${pid}c"><rect x="16" y="-26" width="168" height="430" rx="12"/></clipPath>
      <linearGradient id="${pid}museum" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2b2722"/><stop offset="1" stop-color="#14110e"/></linearGradient>
      <radialGradient id="${pid}spot" cx="50%" cy="20%" r="70%"><stop offset="0" stop-color="#fff6df" stop-opacity="0.35"/><stop offset="1" stop-color="#fff6df" stop-opacity="0"/></radialGradient>
      <linearGradient id="${pid}night" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0a0418"/><stop offset="0.7" stop-color="#1c0838"/><stop offset="1" stop-color="#2a0b3d"/></linearGradient>
      <radialGradient id="${pid}sun" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="${aura}" stop-opacity="0.55"/><stop offset="1" stop-color="${aura}" stop-opacity="0"/></radialGradient>
      <linearGradient id="${pid}steel" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1e2531"/><stop offset="1" stop-color="#0c0f15"/></linearGradient>
      <linearGradient id="${pid}pastel" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffd6ec"/><stop offset="1" stop-color="#d9d2ff"/></linearGradient>
    </defs>
    <g clip-path="url(#${pid}c)">${afBackdrop(skin, pid, aura, wrapT(body))}</g>
    <g${skin === 'pixel' ? ' filter="url(#afPixelate)"' : ''}>
    ${headBehind ? head : ''}
    ${wrapT(`${cape}<g class="af-body af-body-outline">${body}</g>
    <g class="af-body af-body-fill"${bodyStyle}>${body}</g>
    <g class="af-muscles">${traps}${left}<g transform="${AF_MIRROR}">${left}</g></g>
    <g class="af-ink">${inkPaths}<g transform="${AF_MIRROR}">${inkPaths}</g>
      ${label === 'Back' ? '' : '<path d="M100 80 L100 117"/><path d="M100 121 L100 206"/>'}</g>
    ${core}<g class="af-fists">${fist}<g transform="${AF_MIRROR}">${fist}</g></g>`)}
    ${headBehind ? '' : head}
    </g>
    <rect x="16" y="-26" width="168" height="430" rx="12" class="af-panel-border"/>
  </svg><figcaption><span class="af-tag" style="--tag:${aura}">${skin === 'comic' && levelText ? 'POW! ' : ''}${label}${levelText ? ` · ${levelText}` : ''}</span></figcaption></figure>`;
}

// Textures and filters shared by both figures: marble veins, samurai lacing,
// mech panel lines, comic Ben-Day dots, hazard stripes, a rough brush edge,
// paper grain, and an 8-bit pixelate filter.
const AF_MARBLE_DEFS = `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
  <pattern id="afLace" width="200" height="7" patternUnits="userSpaceOnUse">
    <path d="M0 6.2 L200 6.2" stroke="#d8b35a" stroke-width="0.8" opacity="0.9"/>
    <path d="M0 3 L200 3" stroke="#000" stroke-width="0.5" opacity="0.25"/></pattern>
  <pattern id="afPanel" width="14" height="14" patternUnits="userSpaceOnUse">
    <path d="M0 0.4 L14 0.4 M0.4 0 L0.4 14" stroke="#000" stroke-width="0.7" opacity="0.45"/>
    <circle cx="3" cy="3" r="0.8" fill="#c9d2df" opacity="0.6"/></pattern>
  <pattern id="afBenDay" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <circle cx="2" cy="2" r="1.1" fill="#000"/></pattern>
  <pattern id="afHazard" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <rect width="12" height="12" fill="#f2c200"/><rect width="6" height="12" fill="#111"/></pattern>
  <filter id="afRough" x="-10%" y="-10%" width="120%" height="120%">
    <feTurbulence type="fractalNoise" baseFrequency="0.09" numOctaves="2" seed="3" result="n"/>
    <feDisplacementMap in="SourceGraphic" in2="n" scale="3.2"/></filter>
  <filter id="afPaperGrain" x="0" y="0" width="100%" height="100%">
    <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="11"/>
    <feColorMatrix type="matrix" values="0 0 0 0 0.5  0 0 0 0 0.42  0 0 0 0 0.3  0 0 0 0.25 0"/></filter>
  <filter id="afPixelate" filterUnits="userSpaceOnUse" primitiveUnits="userSpaceOnUse" x="14" y="-28" width="172" height="434">
    <feFlood x="16" y="-26" width="1.2" height="1.2" flood-color="#000" result="dot"/>
    <feComposite in="dot" x="14" y="-28" width="4" height="4" result="cell"/>
    <feTile in="cell" result="grid"/>
    <feComposite in="SourceGraphic" in2="grid" operator="in" result="sampled"/>
    <feMorphology in="sampled" operator="dilate" radius="1.9"/></filter>
  <filter id="afMarbleNoise" x="0" y="0" width="100%" height="100%">
    <feTurbulence type="fractalNoise" baseFrequency="0.012 0.035" numOctaves="4" seed="7"/>
    <feColorMatrix type="matrix" values="0 0 0 0 0.42  0 0 0 0 0.39  0 0 0 0 0.36  0 0 0 -2.6 1.55"/>
  </filter>
  <pattern id="afMarble" width="200" height="420" patternUnits="userSpaceOnUse" y="-20">
    <rect width="200" height="420" fill="#efebe4"/><rect width="200" height="420" filter="url(#afMarbleNoise)" opacity="0.55"/></pattern>
  <pattern id="afMarbleVeins" width="200" height="420" patternUnits="userSpaceOnUse" y="-20">
    <rect width="200" height="420" filter="url(#afMarbleNoise)"/></pattern>
</defs></svg>`;
