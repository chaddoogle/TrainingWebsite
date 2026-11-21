// "Fighter" avatar for the Strength tab: an original Muay Thai fighter in an
// orthodox guard, front and back, each muscle cel-shaded in its rating colour.
// Unlike the other avatars (strength-figure.js) this body isn't mirrored: the
// pose is asymmetric, so every muscle has its own path for each side.
// The back view is the same stance seen from behind (drawn in front-view
// coordinates, then flipped), so the lead leg swaps sides as it should.

// ── Silhouette pieces (front-view coordinates, 200 × 400) ─────────────────────
const FF = {
  neck: 'M92 52 L108 52 L111 70 L89 70 Z',
  torso: `M89 66 C79 68 67 72 59 81 C54 92 57 104 64 113 L69 140 C71 158 75 170 76 180 L124 180
    C125 170 129 158 131 140 L136 113 C143 104 146 92 141 81 C133 72 121 68 111 66 Z`,
  upperArmL: 'M57 86 C50 102 52 126 60 145 C65 152 75 152 79 145 C79 124 75 104 70 89 Z',
  upperArmR: 'M143 86 C150 102 148 126 140 145 C135 152 125 152 121 145 C121 124 125 104 130 89 Z',
  forearmL: 'M61 145 C57 128 61 104 71 77 L88 79 C88 100 85 124 80 148 C74 154 65 153 61 145 Z',
  forearmR: 'M139 143 C143 126 139 104 129 83 L112 86 C112 106 115 127 120 148 C126 154 135 152 139 143 Z',
  // Rear-hand glove (viewer's left) at the cheek, lead glove a touch lower and bigger
  gloveL: 'M64 46 C63 33 71 26 80 27 C90 28 95 36 94 49 C93 62 87 71 79 71 C70 71 65 60 64 46 Z',
  thumbL: 'M92 44 C98 44 100 52 97 58 C95 61 91 59 91 55 Z',
  cuffL: 'M70 66 L89 68 L88 80 L69 78 Z',
  gloveR: 'M106 54 C105 41 113 33 123 34 C134 35 139 44 138 57 C137 71 130 80 121 80 C112 80 107 69 106 54 Z',
  thumbR: 'M108 52 C102 52 100 60 103 66 C105 69 109 67 109 63 Z',
  cuffR: 'M111 76 L131 77 L130 89 L110 88 Z',
  shortsBand: 'M75 177 L125 177 L126.5 191 L73.5 191 Z',
  shorts: `M73.5 191 L126.5 191 C130 204 134 216 140 229 C129 236 116 236 106 231 C104 224 102 219 100 216
    C98 219 96 224 94 231 C84 236 71 236 60 229 C66 216 70 204 73.5 191 Z`,
  legL: `M63 226 C59 248 59 270 64 290 L66 300 C62 320 60 340 62 360 L60 371 C53 375 48 380 51 385 L79 385
    C80 378 77 372 77 366 C79 346 81 326 82 305 L84 293 C89 271 93 249 96 229 Z`,
  legR: `M104 229 C108 250 114 270 121 289 L123 299 C126 319 128 340 130 360 L132 371 C139 375 147 380 145 386
    L116 386 C115 380 117 374 117 368 C115 347 113 327 111 307 L109 295 C107 273 105 251 104 229 Z`,
  head: 'M89 30 C89 21 94 16 100 16 C106 16 111 21 111 30 L111 44 C111 52 106 58 100 59 C94 58 89 52 89 44 Z',
  hair: 'M87 31 C86 17 93 9 101 9 C109 9 115 16 113 32 C108 24 93 24 87 31 Z',
  hairBack: 'M86 34 C85 18 92 9 100 9 C108 9 115 18 114 34 C114 46 109 56 100 58 C91 56 86 46 86 34 Z',
};

// [group, path]: front muscles, each side drawn separately
const FF_FRONT = [
  ['traps', 'M92 66 C84 68 74 72 66 78 C76 80 86 79 94 75 Z'],
  ['traps', 'M108 66 C116 68 126 72 134 78 C124 80 114 79 106 75 Z'],
  ['chest', 'M99 84 C90 82 80 84 74 92 C72 100 74 108 78 112 C86 116 94 116 99 114 Z'],
  ['chest', 'M101 84 C110 82 120 84 126 92 C128 100 126 108 122 112 C114 116 106 116 101 114 Z'],
  ['abs', 'M99 118 L90 118 C89 124 89 129 89.5 133 L99 133.5 Z'], ['abs', 'M101 118 L110 118 C111 124 111 129 110.5 133 L101 133.5 Z'],
  ['abs', 'M99 136 L89.5 136 C88.8 142 88.8 147 89.3 151 L99 151.5 Z'], ['abs', 'M101 136 L110.5 136 C111.2 142 111.2 147 110.7 151 L101 151.5 Z'],
  ['abs', 'M99 154 L89.3 154 C88.6 160 88.8 166 90 172 C93 176 97 177 99 177 Z'], ['abs', 'M101 154 L110.7 154 C111.4 160 111.2 166 110 172 C107 176 103 177 101 177 Z'],
  ['abs', 'M75 118 C74 134 76 150 79 164 C81 170 84 174 87 176 L87 124 C83 121 79 119 75 118 Z'],
  ['abs', 'M125 118 C126 134 124 150 121 164 C119 170 116 174 113 176 L113 124 C117 121 121 119 125 118 Z'],
  ['shoulders', 'M59 81 C52 86 50 98 53 108 C57 101 63 95 70 91 C71 86 66 81 59 81 Z'],
  ['shoulders', 'M141 81 C148 86 150 98 147 108 C143 101 137 95 130 91 C129 86 134 81 141 81 Z'],
  ['biceps', 'M56 104 C53 117 55 131 61 141 C66 138 71 129 73 118 C71 108 63 101 56 104 Z'],
  ['biceps', 'M144 104 C147 117 145 131 139 141 C134 138 129 129 127 118 C129 108 137 101 144 104 Z'],
  ['forearms', 'M63 141 C59 126 62 106 70 86 L86 88 C86 106 84 124 80 144 C75 149 67 148 63 141 Z'],
  ['forearms', 'M137 140 C141 125 138 106 130 89 L114 91 C114 109 116 127 120 145 C125 150 133 148 137 140 Z'],
  ['quads', 'M67 233 C63 253 65 274 71 290 C77 293 84 289 86 281 C90 263 92 247 93 233 C84 228 73 228 67 233 Z'],
  ['quads', 'M107 234 C108 249 110 265 114 281 C116 289 123 293 128 289 C131 273 129 253 125 236 C117 230 111 230 107 234 Z'],
  ['calves', 'M65 305 C61 321 63 340 67 352 C71 355 76 351 78 345 C80 331 80 317 78 305 C74 300 69 300 65 305 Z'],
  ['calves', 'M114 308 C114 322 116 338 120 351 C124 355 129 353 130 347 C130 331 128 317 126 305 C122 300 117 301 114 308 Z'],
];
// Back muscles, front-view coordinates (the whole back view is flipped)
const FF_BACK = [
  ['shoulders', 'M59 81 C52 86 50 98 53 108 C57 101 63 95 70 91 C71 86 66 81 59 81 Z'],
  ['shoulders', 'M141 81 C148 86 150 98 147 108 C143 101 137 95 130 91 C129 86 134 81 141 81 Z'],
  ['upper_back', 'M91 98 C83 91 75 90 68 94 C68 104 72 111 78 115 L96 118 Z'],
  ['upper_back', 'M109 98 C117 91 125 90 132 94 C132 104 128 111 122 115 L104 118 Z'],
  ['lats', 'M70 115 C68 133 71 151 78 166 C85 174 93 178 99 178 L99 140 L96 120 L76 117 Z'],
  ['lats', 'M130 115 C132 133 129 151 122 166 C115 174 107 178 101 178 L101 140 L104 120 L124 117 Z'],
  ['traps', `M100 58 C94 63 80 70 64 79 C76 83 86 91 92 103 L100 124 L108 103 C114 91 124 83 136 79 C120 70 106 63 100 58 Z`],
  ['lower_back', 'M93 152 L99 142 L99 182 L91 180 C89 168 90 160 93 152 Z'],
  ['lower_back', 'M107 152 L101 142 L101 182 L109 180 C111 168 110 160 107 152 Z'],
  ['triceps', 'M57 98 C52 112 54 129 60 142 C67 140 72 129 73 116 C71 106 64 98 57 98 Z'],
  ['triceps', 'M143 98 C148 112 146 129 140 142 C133 140 128 129 127 116 C129 106 136 98 143 98 Z'],
  ['forearms', 'M63 141 C59 126 62 106 70 86 L86 88 C86 106 84 124 80 144 C75 149 67 148 63 141 Z'],
  ['forearms', 'M137 140 C141 125 138 106 130 89 L114 91 C114 109 116 127 120 145 C125 150 133 148 137 140 Z'],
  ['glutes', 'M99 193 C88 189 79 193 76 203 C74 214 80 222 90 224 C96 224 99 220 99 214 Z'],
  ['glutes', 'M101 193 C112 189 121 193 124 203 C126 214 120 222 110 224 C104 224 101 220 101 214 Z'],
  ['hamstrings', 'M68 236 C64 252 66 271 71 287 C77 291 85 287 87 277 C90 261 92 248 92 236 C84 231 74 231 68 236 Z'],
  ['hamstrings', 'M108 236 C109 250 111 265 115 280 C117 288 124 292 129 287 C131 271 129 252 125 237 C117 231 112 232 108 236 Z'],
  ['calves', 'M64 304 C59 320 61 340 66 353 C71 357 77 352 79 345 C81 330 81 316 79 304 C75 299 68 299 64 304 Z'],
  ['calves', 'M113 306 C113 321 115 338 119 352 C124 357 130 354 131 347 C131 330 129 316 127 304 C122 299 116 300 113 306 Z'],
];
// Ink detail lines
const FF_FRONT_INK = ['M100 86 L100 115', 'M100 118 L100 177', 'M73 126 L77 129 M74 134 L78 137', 'M127 126 L123 129 M126 134 L122 137',
  'M78 252 C80 266 82 278 84 288', 'M118 254 C120 268 122 280 124 290', 'M70 296 C74 300 80 300 84 296', 'M114 298 C118 302 124 302 128 298',
  'M95 56 C97 58 103 58 105 56'];
const FF_BACK_INK = ['M100 128 L100 184', 'M78 166 C86 175 94 178 99 178', 'M122 166 C114 175 106 178 101 178',
  'M79 292 C80 304 79 320 77 336', 'M121 293 C121 306 123 321 125 337', 'M72 117 C74 112 71 105 66 101', 'M128 117 C126 112 129 105 134 101'];

function ffHex(h) {
  const m = (h || '').replace('#', '');
  return m.length === 6 ? [0, 2, 4].map(i => parseInt(m.slice(i, i + 2), 16)) : [138, 148, 166];
}
function ffMix(h, to, t) {
  const a = ffHex(h), b = ffHex(to);
  return '#' + a.map((v, i) => Math.round(v + (b[i] - v) * t).toString(16).padStart(2, '0')).join('');
}

// ── Styles ────────────────────────────────────────────────────────────────────
// Each style sets the materials; muscles always carry their rating colour.
const FF_STYLES = {
  marble: {
    skin: '#ece6dc', skinTex: 'url(#afMarble)', ink: '#5d554a', line: 0.9, outline: 2.4,
    muscle: base => ffMix(base, '#f3efe8', 0.4), shadeTo: '#4a4238', veins: 'url(#afMarbleVeins)',
    glove: '#c9a142', gloveLine: '#6b4f12', cuff: '#a8842f', shorts: '#ddd5c8', shortsTrim: '#c9a142', band: '#c9a142',
    hair: '#ddd5c8', mongkol: '#c9a142', braid: '#7a5a14', eye: '#f2ede6', pupil: null, feature: '#6b6256', aura: false,
  },
  mech: {
    skin: '#2c333f', skinTex: 'url(#afPanel)', ink: '#0a0c10', line: 1.2, outline: 2.6,
    muscle: base => ffMix(base, '#1b212c', 0.45), shadeTo: '#06080b', veins: 'url(#afPanel)', glowEdge: true,
    glove: '#3a4252', gloveLine: '#8a96aa', cuff: '#f2c200', shorts: '#232a35', shortsTrim: '#f2c200', band: '#f2c200',
    hair: '#3a4252', mongkol: '#d7263d', braid: '#ff8a96', eye: null, pupil: null, feature: '#8a96aa', aura: true,
  },
};

// Cel-shaded piece: clip to the shape, lay down shadow, then a highlight copy and a base copy shifted up-left.
function ffCel(id, d, base, st, hiT = 0.4, shT = 0.42, dx = -4, dy = -5.5) {
  const hi = ffMix(base, '#fff6e8', hiT), sh = ffMix(base, st.shadeTo, shT);
  return `<clipPath id="${id}"><path d="${d}"/></clipPath>
    <g clip-path="url(#${id})"><rect x="0" y="-20" width="200" height="440" fill="${sh}"/>
      <path d="${d}" transform="translate(${dx * 1.5},${dy * 1.5})" fill="${hi}"/>
      <path d="${d}" transform="translate(${dx},${dy})" fill="${base}"/></g>`;
}

function ffMuscle(key, d, i, groups, colors, view, st) {
  const g = groups[key];
  const rated = g && g.score != null;
  const tip = g ? `${g.name}: ${rated ? `${g.level} (${g.score})` : 'no data'}` : key;
  const base = rated ? st.muscle(colors[g.level]) : st.skin;
  const edge = st.glowEdge && rated ? colors[g.level] : st.ink;
  return `<g class="ff-m${rated ? '' : ' is-nodata'}" data-group="${key}">
    ${ffCel(`ffc-${view}-${i}`, d, base, st, 0.38, 0.4)}
    <path d="${d}" fill="${st.veins}" opacity="${st.glowEdge ? 1 : 0.45}" pointer-events="none"/>
    <path d="${d}" fill="transparent" stroke="${edge}" stroke-width="${st.glowEdge && rated ? 1.1 : st.line}"
      ${rated ? '' : 'stroke-dasharray="3 2"'} style="color:${edge}" class="ff-m-line${st.glowEdge && rated ? ' ff-glow-edge' : ''}"><title>${grEsc(tip)}</title></path></g>`;
}

function ffSkin(id, d, st) {
  return `${ffCel(id, d, st.skin, st, 0.35, 0.36, -5, -6)}<path d="${d}" fill="${st.skinTex}" opacity="0.55" pointer-events="none"/>
    <path d="${d}" fill="none" stroke="${st.ink}" stroke-width="${st.outline}" stroke-linejoin="round"/>`;
}

function ffGlove(id, glove, thumb, cuff, st, aura) {
  const knuckle = st.glowEdge ? `<path d="${glove}" fill="none" stroke="${aura}" stroke-width="1.2" stroke-dasharray="2 3" style="color:${aura}" class="ff-glow-edge" pointer-events="none"/>` : '';
  return `${ffCel(id + 't', thumb, st.glove, st, 0.45, 0.45, -2, -3)}<path d="${thumb}" fill="none" stroke="${st.ink}" stroke-width="1.6"/>
    ${ffCel(id, glove, st.glove, st, 0.5, 0.5, -5, -6)}<path d="${glove}" fill="none" stroke="${st.ink}" stroke-width="1.8"/>
    <path d="${glove}" fill="url(#ffGloss)" pointer-events="none"/>${knuckle}
    <path d="${cuff}" fill="${st.cuff}" stroke="${st.ink}" stroke-width="1.3"/>
    <path d="${cuff}" fill="url(#ffLace)" opacity="0.5" pointer-events="none"/>`;
}

function ffHeadFront(st, aura) {
  const face = st.eye
    ? `<path d="M91.5 35 L98 37.5 M108.5 35 L102 37.5" stroke="${st.feature}" stroke-width="1.4" stroke-linecap="round"/>
       <path d="M92 40 C94 39 97 39 98.4 40.4 C96.6 41.6 93.6 41.6 92 40 Z M108 40 C106 39 103 39 101.6 40.4 C103.4 41.6 106.4 41.6 108 40 Z" fill="${st.eye}" stroke="${st.feature}" stroke-width="0.7"/>
       <path d="M100.4 43 L101.2 47.6 L99.6 48 M97.4 52.4 C99 51.8 101 51.8 102.6 52.4" fill="none" stroke="${st.feature}" stroke-width="0.9" stroke-linecap="round"/>`
    // Mech: visor slit with a glowing eye
    : `<path d="M90 36 L110 36 L109 43 L91 43 Z" fill="#07090d" stroke="${st.ink}" stroke-width="1"/>
       <rect x="94" y="37.6" width="12" height="3.8" rx="1.4" fill="${aura}" style="color:${aura}" class="ff-glow-edge"/>
       <path d="M93 50 L107 50 M94 53 L106 53" stroke="${st.feature}" stroke-width="0.8" opacity="0.8"/>`;
  return `${ffSkin('ffhead', FF.head, st)}
    <path d="${FF.hair}" fill="${st.hair}" stroke="${st.ink}" stroke-width="1.2"/>
    <path d="M88.5 23.5 C96 27 104 27 111.5 23.5 L111.6 29.5 C104 33 96 33 88.4 29.5 Z" fill="${st.mongkol}" stroke="${st.ink}" stroke-width="1.1"/>
    <path d="M90.5 26 l1.5 4 M94 27 l1.5 4 M97.5 27.5 l1.5 4 M101 27.5 l1.5 4 M104.5 27 l1.5 4 M108 26 l1.5 4" stroke="${st.braid}" stroke-width="1"/>
    ${face}`;
}

function ffHeadBack(st) {
  return `<path d="M98 26 C96 12 98.5 -1 100.5 -6 C102.5 -1 105 12 103 26 Z" fill="${st.mongkol}" stroke="${st.ink}" stroke-width="1.1"/>
    <path d="M100.5 -4 L100.5 25" stroke="${st.braid}" stroke-width="1"/>
    <path d="${FF.hairBack}" fill="${st.hair}" stroke="${st.ink}" stroke-width="1.2"/>
    <path d="${FF.hairBack}" fill="${st.skinTex}" opacity="0.4"/>
    <path d="M86.5 26.5 C95 30.5 105 30.5 113.5 26.5 L113.6 32.5 C105 36.5 95 36.5 86.4 32.5 Z" fill="${st.mongkol}" stroke="${st.ink}" stroke-width="1.1"/>
    <path d="M89 29 l1.5 4 M93 30 l1.5 4 M97 30.5 l1.5 4 M101 30.5 l1.5 4 M105 30 l1.5 4 M109 29 l1.5 4" stroke="${st.braid}" stroke-width="1"/>`;
}

function ffShorts(view, st) {
  return `${ffCel(`ffsh-${view}`, FF.shorts, st.shorts, st, 0.38, 0.4, -4, -5)}
    <path d="${FF.shorts}" fill="${st.skinTex}" opacity="0.45" pointer-events="none"/>
    <path d="${FF.shorts}" fill="none" stroke="${st.ink}" stroke-width="1.8" stroke-linejoin="round"/>
    <path d="M78 196 C76 210 72 222 66 230 M88 198 C88 212 89 222 92 230 M112 198 C112 212 111 222 108 230 M122 196 C124 210 128 222 134 230"
      fill="none" stroke="${st.ink}" stroke-width="0.8" opacity="0.5"/>
    <path d="M60 229 C66 216 70 204 73.5 191 M140 229 C134 216 130 204 126.5 191" fill="none" stroke="${st.shortsTrim}" stroke-width="2"/>
    <path d="${FF.shortsBand}" fill="${st.band}" stroke="${st.ink}" stroke-width="1.2"/>
    <path d="M76 184 L124 184" stroke="${st.ink}" stroke-width="0.8" opacity="0.6"/>`;
}

function ffBackdrop(style, id, aura) {
  if (style === 'mech') {
    let floor = '';
    for (let i = 0; i < 10; i++) floor += `<path d="M${12 + i * 19.5} 330 L${-40 + i * 31} 394"/>`;
    return `<rect x="12" y="-12" width="176" height="406" fill="url(#${id}steel)"/>
      <rect x="26" y="-12" width="3" height="330" fill="#8fd3ff" opacity="0.22"/><rect x="171" y="-12" width="3" height="330" fill="#8fd3ff" opacity="0.22"/>
      <path d="M12 330 L188 330" stroke="#3c4658" stroke-width="1"/><g stroke="#3c4658" stroke-width="0.8">${floor}</g>
      <rect x="12" y="372" width="176" height="22" fill="url(#afHazard)"/>
      <path d="M60 -12 L140 -12 L190 330 L10 330 Z" fill="url(#${id}spot)" opacity="0.5"/>`;
  }
  return `<rect x="12" y="-12" width="176" height="406" fill="url(#${id}museum)"/>
    <path d="M72 -12 L128 -12 L196 394 L4 394 Z" fill="url(#${id}spot)"/>
    <path d="M40 372 L160 372 L168 394 L32 394 Z" fill="#cfc7bb" stroke="#5d554a" stroke-width="1.4"/>
    <rect x="34" y="364" width="132" height="10" rx="1.5" fill="#e3ddd3" stroke="#5d554a" stroke-width="1.2"/>
    <rect x="34" y="364" width="132" height="10" fill="url(#afMarbleVeins)" opacity="0.5"/>`;
}

function stFighterFigure(groups, label, aura, colors, levelText, style = 'marble') {
  const st = FF_STYLES[style] || FF_STYLES.marble;
  const back = label === 'Back';
  const v = `${style}${back ? 'b' : 'f'}`;
  const muscles = (back ? FF_BACK : FF_FRONT).map(([k, d], i) => ffMuscle(k, d, i, groups, colors, v, st)).join('');
  const ink = (back ? FF_BACK_INK : FF_FRONT_INK).map(d => `<path d="${d}"/>`).join('');
  const legs = `${ffSkin(`fflegL${v}`, FF.legL, st)}${ffSkin(`fflegR${v}`, FF.legR, st)}`;
  const arms = `${ffSkin(`ffuaL${v}`, FF.upperArmL, st)}${ffSkin(`ffuaR${v}`, FF.upperArmR, st)}`;
  const forearms = `${ffSkin(`fffaL${v}`, FF.forearmL, st)}${ffSkin(`fffaR${v}`, FF.forearmR, st)}`;
  const gloves = `${ffGlove(`ffgL${v}`, FF.gloveL, FF.thumbL, FF.cuffL, st, aura)}${ffGlove(`ffgR${v}`, FF.gloveR, FF.thumbR, FF.cuffR, st, aura)}`;
  const silhouette = ['neck', 'torso', 'upperArmL', 'upperArmR', 'forearmL', 'forearmR', 'legL', 'legR', 'gloveL', 'gloveR', 'head', 'shorts']
    .map(k => `<path d="${FF[k]}"/>`).join('');
  const inkG = `<g fill="none" stroke="${st.ink}" stroke-width="0.9" stroke-linecap="round" opacity="0.75" pointer-events="none">${ink}</g>`;
  const figure = back
    // From behind: the gloves (in front of the face) and head first, then the body over them
    ? `${gloves}${ffHeadBack(st)}${legs}${ffSkin(`ffneck${v}`, FF.neck, st)}${ffSkin(`fftorso${v}`, FF.torso, st)}${ffShorts(v, st)}
       ${arms}${forearms}<g class="ff-muscles">${muscles}</g>${inkG}`
    : `${legs}${ffSkin(`ffneck${v}`, FF.neck, st)}${ffSkin(`fftorso${v}`, FF.torso, st)}${ffShorts(v, st)}${arms}
       <g class="ff-muscles">${muscles}</g>${inkG}${ffHeadFront(st, aura)}${gloves}`;
  const flip = back ? ' transform="translate(200,0) scale(-1,1)"' : '';
  const id = `ff${v}`;
  return `<figure class="st-figure af-figure ff-figure ff-${style}"><svg viewBox="10 -14 180 410" role="img" aria-label="${label} muscle ratings">
    <defs>
      <radialGradient id="${id}spot" cx="50%" cy="8%" r="85%"><stop offset="0" stop-color="#fff1d2" stop-opacity="0.4"/>
        <stop offset="0.5" stop-color="#fff1d2" stop-opacity="0.08"/><stop offset="1" stop-color="#fff1d2" stop-opacity="0"/></radialGradient>
      <linearGradient id="${id}museum" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2b2722"/><stop offset="1" stop-color="#110e0b"/></linearGradient>
      <linearGradient id="${id}steel" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1e2531"/><stop offset="1" stop-color="#0b0e14"/></linearGradient>
      <filter id="${id}glow" filterUnits="userSpaceOnUse" x="-20" y="-40" width="240" height="480"><feGaussianBlur stdDeviation="5"/></filter>
      <clipPath id="${id}clip"><rect x="12" y="-12" width="176" height="406" rx="12"/></clipPath>
    </defs>
    <g clip-path="url(#${id}clip)">${ffBackdrop(style, id, aura)}
      <g${flip}>${st.aura ? `<g filter="url(#${id}glow)" fill="none" stroke="${aura}" stroke-width="6" opacity="0.45">${silhouette}</g>` : ''}
        ${figure}</g>
    </g>
    <rect x="12" y="-12" width="176" height="406" rx="12" fill="none" stroke="${style === 'mech' ? '#f2c200' : '#6b5a3e'}" stroke-width="2.2"/>
  </svg><figcaption><span class="af-tag" style="--tag:${aura}">${label}${levelText ? ` · ${levelText}` : ''}</span></figcaption></figure>`;
}

// Shared textures for the fighter (once per page; also needs AF_MARBLE_DEFS)
const FF_DEFS = `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
  <radialGradient id="ffGloss" cx="35%" cy="28%" r="40%"><stop offset="0" stop-color="#fff" stop-opacity="0.5"/>
    <stop offset="0.5" stop-color="#fff" stop-opacity="0.1"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
  <pattern id="ffLace" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
    <path d="M0 2.5 L5 2.5" stroke="#000" stroke-width="0.8" opacity="0.5"/></pattern>
</defs></svg>`;
