// Inside Out engine: the COMPONENT ZOO. Every reusable thing on screen lives here.
// All functions draw immediately with the shared ctx, in 1080x1920 canvas pixels unless a scale is given.
import { ctx, C, W, H, TAU, lerp, clamp, rnd, rr, circle, ell, line, fillAll } from './lib.js';

/** channel host look: hair 'short'|'long'|'bald'|'cap'|'curly'|'bun', glasses, room 'window'|'shelf'|'board'|'plain' */
export const HOST = { hair: 'short', glasses: false, room: 'window' };

// ═════════════════════════ PROPS ═════════════════════════
/** a piece of gum (pill shape). s = scale (1 = 80x52 px) */
export function gum(x, y, s, rot = 0, sx = 1, sy = 1) {
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(s * sx, s * sy);
  rr(-40, -26, 80, 52, 24); ctx.fillStyle = C.gum; ctx.fill(); ctx.lineWidth = 5; ctx.strokeStyle = C.gumEdge; ctx.stroke();
  ell(-14, -11, 14, 6, C.white, -0.3);
  circle(14, 8, 4, '#E2DCD0'); circle(24, -4, 3, '#E2DCD0'); circle(-4, 10, 3, '#E2DCD0');
  ctx.restore();
}

/** the J-shaped stomach (flat, pink, highlight). s = scale; pulse 0..1 swells it */
function stomachPath() {
  ctx.beginPath(); ctx.moveTo(-30, -110);
  ctx.bezierCurveTo(-30, -40, -120, -20, -100, 50);
  ctx.bezierCurveTo(-80, 120, 40, 120, 90, 60);
  ctx.bezierCurveTo(120, 25, 110, -10, 95, -20);
}
export function stomach(x, y, s, pulse = 0) {
  ctx.save(); ctx.translate(x, y); ctx.scale(s, s); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  stomachPath(); ctx.strokeStyle = C.pinkDark; ctx.lineWidth = 92 + pulse * 14; ctx.stroke();
  stomachPath(); ctx.strokeStyle = C.pink; ctx.lineWidth = 80 + pulse * 14; ctx.stroke();
  ctx.save(); ctx.translate(-8, -8); stomachPath(); ctx.strokeStyle = C.pinkLight; ctx.globalAlpha = 0.7; ctx.lineWidth = 22; ctx.stroke(); ctx.restore();
  ctx.restore();
}
/** the stomach's top opening in local units (where the esophagus joins), for a stomach drawn at (x, y, s) */
export const stomachTop = (x, y, s) => [x - 30 * s, y - 110 * s];

/** flat heart icon. beat 0..1 scales it up */
export function heart(x, y, s, beat = 0) {
  ctx.save(); ctx.translate(x, y); ctx.scale(s * (1 + beat * 0.12), s * (1 + beat * 0.12));
  const p = () => { ctx.beginPath(); ctx.moveTo(0, 70); ctx.bezierCurveTo(-150, -20, -90, -130, 0, -60); ctx.bezierCurveTo(90, -130, 150, -20, 0, 70); };
  p(); ctx.fillStyle = C.pinkDark; ctx.fill(); ctx.save(); ctx.translate(-6, -6); ctx.scale(0.92, 0.92); p(); ctx.fillStyle = C.red; ctx.fill(); ctx.restore();
  ell(-48, -52, 22, 12, C.pinkLight, -0.6);
  ctx.restore();
}

/** stopwatch. ang = hand angle in radians */
export function stopwatch(x, y, s, ang) {
  ctx.save(); ctx.translate(x, y); ctx.scale(s, s);
  rr(-40, -330, 80, 60, 14); ctx.fillStyle = C.watch; ctx.fill();
  ctx.save(); ctx.rotate(0.75); rr(-22, -300, 44, 46, 10); ctx.fill(); ctx.restore();
  circle(0, 0, 280, C.watch); circle(0, 0, 240, C.white);
  for (let i = 0; i < 12; i++) { ctx.save(); ctx.rotate(i * Math.PI / 6); rr(-6, -226, 12, i % 3 === 0 ? 44 : 26, 6); ctx.fillStyle = C.watch; ctx.fill(); ctx.restore(); }
  ctx.save(); ctx.rotate(ang); rr(-9, -200, 18, 220, 9); ctx.fillStyle = C.red; ctx.fill(); ctx.restore();
  circle(0, 0, 24, C.watch);
  ctx.restore();
}

/** tear-off calendar card: big number + word under it. Card is 600x680 at s = 1 */
export function calendar(x, y, s, big, small, rot = 0) {
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(s, s);
  rr(-300, -340, 600, 680, 46); ctx.fillStyle = C.white; ctx.fill(); ctx.lineWidth = 10; ctx.strokeStyle = C.ink; ctx.stroke();
  rr(-300, -340, 600, 170, [46, 46, 0, 0]); ctx.fillStyle = C.red; ctx.fill(); ctx.lineWidth = 10; ctx.stroke();
  for (const bx of [-150, 150]) { rr(bx - 18, -390, 36, 100, 18); ctx.fillStyle = C.ink; ctx.fill(); }
  ctx.fillStyle = C.ink; ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
  ctx.font = '900 330px Inter'; ctx.fillText(big, 0, 170);
  ctx.font = '900 92px Inter'; ctx.letterSpacing = '4px'; ctx.fillText(small, 0, 285); ctx.letterSpacing = '0px';
  ctx.restore();
}

// ═════════════════════════ GRAPHICS ═════════════════════════
/** dark rounded label ("GUM BASE"). sc animates the pop */
export function pill(text, x, y, size, bg = C.ink, fg = C.white, sc = 1) {
  if (sc <= 0) return;
  ctx.save(); ctx.translate(x, y); ctx.scale(sc, sc);
  ctx.font = `900 ${size}px Inter`; ctx.letterSpacing = '2px';
  const w = ctx.measureText(text).width + size * 1.1, h = size * 1.6;
  rr(-w / 2, -h / 2, w, h, h / 2); ctx.fillStyle = bg; ctx.fill();
  ctx.fillStyle = fg; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(text, 0, size * 0.05);
  ctx.letterSpacing = '0px'; ctx.restore();
}
/** label with a pointer line down to a target point */
export function tag(text, x, y, tx, ty, size = 60, sc = 1) {
  if (sc <= 0) return;
  ctx.save(); ctx.globalAlpha = clamp(sc); line([[x, y], [tx, ty]], C.ink, 8); ctx.restore();
  pill(text, x, y, size, C.ink, C.white, sc);
}
/** the danger X (red, ink outline). a = alpha */
export function redX(x, y, s, a = 1) {
  if (a <= 0) return;
  ctx.save(); ctx.translate(x, y); ctx.scale(s, s); ctx.globalAlpha = a; ctx.lineCap = 'round';
  for (const [w, c] of [[96, C.ink], [72, C.red]]) { ctx.strokeStyle = c; ctx.lineWidth = w; ctx.beginPath(); ctx.moveTo(-230, -230); ctx.lineTo(230, 230); ctx.moveTo(230, -230); ctx.lineTo(-230, 230); ctx.stroke(); }
  ctx.restore();
}
/** flat red arrow pointing along ang (radians). len in px */
export function arrow(x, y, len, ang = 0, a = 1) {
  if (a <= 0) return;
  ctx.save(); ctx.translate(x, y); ctx.rotate(ang); ctx.globalAlpha = a;
  ctx.beginPath(); ctx.moveTo(-len / 2, -28); ctx.lineTo(len / 2 - 110, -28); ctx.lineTo(len / 2 - 110, -80); ctx.lineTo(len / 2, 0);
  ctx.lineTo(len / 2 - 110, 80); ctx.lineTo(len / 2 - 110, 28); ctx.lineTo(-len / 2, 28); ctx.closePath(); ctx.fillStyle = C.red; ctx.fill();
  ctx.restore();
}
/** red warning triangle with "!" */
export function warning(x, y, s) {
  if (s <= 0) return;
  ctx.save(); ctx.translate(x, y); ctx.scale(s, s);
  ctx.beginPath(); ctx.moveTo(0, -130); ctx.lineTo(140, 110); ctx.lineTo(-140, 110); ctx.closePath();
  ctx.lineJoin = 'round'; ctx.lineWidth = 40; ctx.strokeStyle = C.red; ctx.stroke(); ctx.fillStyle = C.red; ctx.fill();
  rr(-14, -60, 28, 110, 14); ctx.fillStyle = C.white; ctx.fill(); circle(0, 82, 17, C.white);
  ctx.restore();
}
/** "enzyme" chomper: pink pac-man. open = mouth angle (rad), flip = face left */
export function chomper(x, y, r, open, flip) {
  ctx.save(); ctx.translate(x, y); if (flip) ctx.scale(-1, 1);
  ctx.beginPath(); ctx.moveTo(0, 0); ctx.arc(0, 0, r, open, TAU - open); ctx.closePath(); ctx.fillStyle = C.pink; ctx.fill();
  ctx.lineWidth = 6; ctx.strokeStyle = C.pinkDark; ctx.stroke(); circle(r * 0.15, -r * 0.5, r * 0.13, C.ink);
  ctx.restore();
}
/** impact burst (yellow rays) */
export function burst(x, y, s, a) {
  if (a <= 0) return;
  ctx.save(); ctx.translate(x, y); ctx.globalAlpha = a; ctx.strokeStyle = C.yellow; ctx.lineCap = 'round'; ctx.lineWidth = 12;
  for (let i = 0; i < 8; i++) { const an = i * Math.PI / 4; ctx.beginPath(); ctx.moveTo(Math.cos(an) * 30 * s, Math.sin(an) * 30 * s); ctx.lineTo(Math.cos(an) * 80 * s, Math.sin(an) * 80 * s); ctx.stroke(); }
  ctx.restore();
}
/** horizontal speed lines trailing left of (x, y) */
export function speedLines(x, y, a) {
  if (a <= 0) return;
  ctx.save(); ctx.globalAlpha = a; for (let i = 0; i < 5; i++) line([[x - 80 - i * 20, y - 60 + i * 30], [x - 260 - i * 40, y - 60 + i * 30]], C.ink, 10); ctx.restore();
}
/** three "shock" strokes around a point (head reaction) */
export function shockLines(x, y, r, a) {
  if (a <= 0) return;
  ctx.save(); ctx.globalAlpha = a;
  for (const an of [-2.4, -Math.PI / 2, -0.75]) line([[x + Math.cos(an) * r, y + Math.sin(an) * r], [x + Math.cos(an) * (r + 70), y + Math.sin(an) * (r + 70)]], C.ink, 14);
  ctx.restore();
}

// ═════════════════════════ BACKGROUNDS ═════════════════════════
/** (A) real world: a simple room with a window, framed picture, plant and floor */
export function room() {
  fillAll(C.wall || C.bg);
  ctx.fillStyle = C.floor; ctx.fillRect(-300, 1560, W + 600, 700);
  if (HOST.room === 'shelf') {
    rr(590, 220, 400, 470, 12); ctx.fillStyle = C.shelf || '#8A5A3A'; ctx.fill();
    for (let r = 0; r < 3; r++) { rr(610, 245 + r * 150, 360, 120, 6); ctx.fillStyle = C.shelfIn || '#6E4630'; ctx.fill();
      for (let b = 0; b < 7; b++) { const h = 80 + rnd(b + r * 9) * 30; rr(625 + b * 48, 360 + r * 150 - h, 38, h, 4); ctx.fillStyle = [C.red, C.cyan, C.yellow, C.leaf, C.pink, '#7A4FD1', C.white][(b + r * 2) % 7]; ctx.fill(); } }
  } else if (HOST.room === 'board') {
    rr(560, 240, 440, 330, 16); ctx.fillStyle = '#8A5A3A'; ctx.fill(); rr(578, 258, 404, 294, 8); ctx.fillStyle = C.board || '#2F4A3A'; ctx.fill();
    ctx.save(); ctx.strokeStyle = 'rgba(255,255,255,0.75)'; ctx.lineWidth = 7; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(610, 480); ctx.lineTo(700, 400); ctx.lineTo(780, 440); ctx.lineTo(900, 310); ctx.stroke();
    ctx.beginPath(); ctx.arc(660, 320, 34, 0, 7); ctx.stroke(); ctx.restore();
  }
  if (HOST.room === 'window' || !HOST.room) {
  rr(600, 230, 360, 440, 22); ctx.fillStyle = C.white; ctx.fill();
  rr(622, 252, 316, 396, 12); ctx.fillStyle = C.sky; ctx.fill();
  ell(720, 360, 70, 30, C.white); ell(770, 345, 50, 34, C.white);
  ctx.fillStyle = C.white; ctx.fillRect(772, 252, 14, 396); ctx.fillRect(622, 442, 316, 14);
  }
  rr(110, 330, 200, 150, 10); ctx.fillStyle = C.ink; ctx.fill(); rr(124, 344, 172, 122, 4); ctx.fillStyle = '#F7D88A'; ctx.fill();
  ctx.beginPath(); ctx.moveTo(124, 466); ctx.lineTo(190, 390); ctx.lineTo(240, 440); ctx.lineTo(270, 410); ctx.lineTo(296, 466); ctx.fillStyle = '#E0956B'; ctx.fill();
  for (const [x, y, r] of [[130, 1170, -0.5], [170, 1140, 0], [210, 1170, 0.5], [150, 1110, -0.2], [195, 1105, 0.25]]) ell(x, y, 26, 62, C.leaf, r);
  rr(110, 1200, 120, 130, 14); ctx.fillStyle = C.pot; ctx.fill();
}
/** (B) x-ray: navy film with a cyan grid and a sweeping scan line */
export function xray(t) {
  fillAll(C.navy);
  ctx.strokeStyle = C.cyan; ctx.globalAlpha = 0.07; ctx.lineWidth = 2;
  for (let x = 0; x <= W; x += 90) { ctx.beginPath(); ctx.moveTo(x, -300); ctx.lineTo(x, H + 300); ctx.stroke(); }
  for (let y = 0; y <= H; y += 90) { ctx.beginPath(); ctx.moveTo(-300, y); ctx.lineTo(W + 300, y); ctx.stroke(); }
  const sy = ((t * 700) % (H + 400)) - 200;
  ctx.globalAlpha = 0.1; ctx.fillStyle = C.cyan; ctx.fillRect(-300, sy, W + 600, 70);
  ctx.globalAlpha = 0.25; ctx.fillRect(-300, sy + 66, W + 600, 6); ctx.globalAlpha = 1;
}
/** (C) inside the stomach: wobbling pink wall, folds, acid pool (acid = 0..1 strength), rising bubbles */
export function insideStomach(t, acid = 1) {
  fillAll(C.stomachBg);
  for (let i = 0; i < 7; i++) circle(rnd(i) * W + Math.sin(t + i) * 20, rnd(i + 9) * H + Math.cos(t * 0.8 + i) * 20, 120 + rnd(i + 3) * 140, C.stomachBgDark);
  ctx.beginPath();
  for (let a = 0; a <= TAU + 0.01; a += 0.05) {
    const r = 1 + 0.035 * Math.sin(3 * a + t * 2) + 0.02 * Math.sin(5 * a - t * 3);
    const x = 540 + 480 * r * Math.cos(a), y = 880 + 660 * r * Math.sin(a); a === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  }
  ctx.closePath(); ctx.fillStyle = C.pink; ctx.fill();
  ctx.save(); ctx.clip();
  ctx.strokeStyle = C.stomachFold; ctx.lineWidth = 20; ctx.lineCap = 'round';
  for (let i = 0; i < 5; i++) { const y0 = 360 + i * 120; ctx.beginPath(); for (let x = 80; x <= 1000; x += 20) { const y = y0 + Math.sin(x * 0.012 + t * 1.5 + i) * 26; x === 80 ? ctx.moveTo(x, y) : ctx.lineTo(x, y); } ctx.stroke(); }
  if (acid > 0) {
    ctx.beginPath(); ctx.moveTo(0, H); for (let x = 0; x <= W; x += 20) ctx.lineTo(x, 1180 + Math.sin(x * 0.015 + t * 3) * 18); ctx.lineTo(W, H); ctx.closePath();
    ctx.fillStyle = C.yellow; ctx.globalAlpha = 0.55 * acid; ctx.fill(); ctx.globalAlpha = 1;
    for (let i = 0; i < 16; i++) {
      const ph = (t * 0.6 + rnd(i)) % 1; ctx.globalAlpha = 0.85 * (1 - ph) * acid;
      ctx.beginPath(); ctx.arc(120 + rnd(i + 20) * 840 + Math.sin(t * 3 + i) * 12, 1400 - ph * 700, 10 + rnd(i + 5) * 18, 0, TAU);
      ctx.strokeStyle = C.yellow; ctx.lineWidth = 6; ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }
  ctx.restore();
}

// ═════════════════════════ INTESTINE ═════════════════════════
/** serpentine gut path (5 rows) filling the upper screen; returns { pts, at(u) -> [x, y, angle], draw() } */
export function makeGut({ L = 210, R = 870, r = 100, y0 = 320, rows = 5 } = {}) {
  const pts = [];
  for (let y = y0 - 260; y < y0; y += 8) pts.push([L, y]);
  for (let row = 0; row < rows; row++) {
    const y = y0 + row * 2 * r, ltr = row % 2 === 0;
    for (let i = 0; i <= 60; i++) pts.push([ltr ? lerp(L, R, i / 60) : lerp(R, L, i / 60), y]);
    if (row < rows - 1) { const cy = y + r; for (let i = 1; i <= 24; i++) { const k = i / 24, a = ltr ? -Math.PI / 2 + k * Math.PI : -Math.PI / 2 - k * Math.PI; pts.push([(ltr ? R : L) + r * Math.cos(a), cy + r * Math.sin(a)]); } }
  }
  const last = pts[pts.length - 1]; for (let x = last[0]; x < 1250; x += 10) pts.push([x, last[1]]);
  const cum = [0]; for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
  const len = cum[cum.length - 1];
  const at = (u) => { const d = clamp(u) * len; let i = 1; while (i < cum.length - 1 && cum[i] < d) i++; const a = pts[i - 1], b = pts[i], k = (d - cum[i - 1]) / ((cum[i] - cum[i - 1]) || 1); return [lerp(a[0], b[0], k), lerp(a[1], b[1], k), Math.atan2(b[1] - a[1], b[0] - a[0])]; };
  const draw = () => {
    const path = () => { ctx.beginPath(); ctx.moveTo(pts[0][0], pts[0][1]); for (const q of pts) ctx.lineTo(q[0], q[1]); };
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    path(); ctx.strokeStyle = C.cyan; ctx.globalAlpha = 0.25; ctx.lineWidth = 112; ctx.stroke(); ctx.globalAlpha = 1;
    path(); ctx.strokeStyle = C.pinkDark; ctx.lineWidth = 92; ctx.stroke();
    path(); ctx.strokeStyle = C.pink; ctx.lineWidth = 76; ctx.stroke();
    path(); ctx.strokeStyle = C.pinkLight; ctx.globalAlpha = 0.6; ctx.lineWidth = 22; ctx.stroke(); ctx.globalAlpha = 1;
  };
  return { pts, at, draw };
}
/** a straight gut segment across the screen at y (close-up). Returns nothing; draw blockages on top */
export function gutTube(y, t = 0, width = 300) {
  const tube = () => { ctx.beginPath(); for (let x = -150; x <= 1230; x += 20) { const yy = y + Math.sin(x * 0.006 + t * 0.5) * 20; x === -150 ? ctx.moveTo(x, yy) : ctx.lineTo(x, yy); } };
  ctx.lineCap = 'round';
  tube(); ctx.strokeStyle = C.pinkDark; ctx.lineWidth = width + 30; ctx.stroke();
  tube(); ctx.strokeStyle = C.pink; ctx.lineWidth = width; ctx.stroke();
  tube(); ctx.strokeStyle = C.pinkLight; ctx.globalAlpha = 0.5; ctx.lineWidth = width * 0.2; ctx.stroke(); ctx.globalAlpha = 1;
}

// ═════════════════════════ CHARACTER ═════════════════════════
// One hero: flat man, blue tee, navy pants. Origin = chest centre; at s = 1 he is ~950 px tall (head top -480, feet +620).
// Arm poses are elbow/hand points for the RIGHT arm (the left mirrors). Blend them with armPose(a, b, t).
export const ARM = {
  down: { e: [172, 0], h: [176, 138] },
  mouth: { e: [220, -50], h: [58, -262] },     // hand at the mouth (eating, gasp)
  point: { e: [240, -90], h: [205, -300] },    // index finger up (pass finger: angle)
  wave: { e: [250, -120], h: [300, -330] },
  hip: { e: [250, 20], h: [150, 110] },
};
export const armPose = (a, b, t) => ({ e: [lerp(a.e[0], b.e[0], t), lerp(a.e[1], b.e[1], t)], h: [lerp(a.h[0], b.h[0], t), lerp(a.h[1], b.h[1], t)] });
/** mouth position in the man's local coords (for things going in / out of the mouth) */
export const MOUTH = [0, -272];
/** points along the food path in local coords: mouth -> throat -> stomach top -> inside stomach */
export const FOOD_PATH = [[0, -262], [0, -200], [-4, -80], [-12, 58]];

function arm(side, pose, finger, xr) {
  const sx = side, sh = [140 * sx, -170], e = [pose.e[0] * sx, pose.e[1]], h = [pose.h[0] * sx, pose.h[1]];
  const ang = Math.atan2(h[1] - e[1], h[0] - e[0]);
  if (xr) {
    line([sh, e], C.cyan, 58); line([e, h], C.cyan, 52);
    ctx.save(); ctx.translate(h[0], h[1]); ctx.rotate(ang); ell(6, 0, 38, 32, C.cyan); ctx.restore();
    if (finger != null) { ctx.save(); ctx.translate(h[0], h[1]); ctx.rotate(finger); rr(-15, -90, 30, 88, 15); ctx.fillStyle = C.cyan; ctx.fill(); rr(-10, -85, 20, 78, 10); ctx.fillStyle = C.xnavy; ctx.fill(); line([[0, -76], [0, -10]], C.cyan, 6); ctx.restore(); }
    line([sh, e], C.xnavy, 48); line([e, h], C.xnavy, 42);
    ctx.save(); ctx.translate(h[0], h[1]); ctx.rotate(ang); ell(6, 0, 33, 27, C.xnavy); for (const k of [-12, 0, 12]) line([[-10, k * 0.8], [28, k]], C.cyan, 6); ctx.restore();
    line([sh, e], C.cyan, 13); circle(e[0], e[1], 11, C.cyan);
    const nx = -(h[1] - e[1]), ny = h[0] - e[0], nl = Math.hypot(nx, ny) || 1, ox = nx / nl * 7, oy = ny / nl * 7;
    line([[e[0] + ox, e[1] + oy], [h[0] + ox, h[1] + oy]], C.cyan, 7); line([[e[0] - ox, e[1] - oy], [h[0] - ox, h[1] - oy]], C.cyan, 7);
    return;
  }
  line([sh, e], C.skin, 50); line([e, h], C.skin, 44);
  line([sh, [lerp(sh[0], e[0], 0.55), lerp(sh[1], e[1], 0.55)]], C.shirt, 72);       // short sleeve
  if (finger != null) { ctx.save(); ctx.translate(h[0], h[1]); ctx.rotate(finger); rr(-11, -86, 22, 80, 11); ctx.fillStyle = C.skin; ctx.fill(); ctx.restore(); }
  ctx.save(); ctx.translate(h[0], h[1]); ctx.rotate(ang); ell(6, 0, 34, 28, C.skin); ell(-2, -sx * 22, 15, 10, C.skin, -0.5 * sx); ctx.restore();
}
function torsoPath() {
  ctx.beginPath(); ctx.moveTo(-50, -214);
  ctx.bezierCurveTo(-130, -214, -162, -196, -164, -120); ctx.lineTo(-140, 192); ctx.quadraticCurveTo(-138, 210, -120, 210);
  ctx.lineTo(120, 210); ctx.quadraticCurveTo(138, 210, 140, 192); ctx.lineTo(164, -120); ctx.bezierCurveTo(162, -196, 130, -214, 50, -214); ctx.closePath();
}
function skeletonTorso(pulse) {
  ctx.save(); torsoPath(); ctx.clip();
  ctx.fillStyle = C.xnavy; ctx.fillRect(-170, -220, 340, 440);
  for (let y = -192; y < 200; y += 32) { rr(-14, y, 28, 24, 7); ctx.fillStyle = C.cyan; ctx.globalAlpha = 0.9; ctx.fill(); }
  ctx.globalAlpha = 1; ctx.strokeStyle = C.cyan; ctx.lineCap = 'round';
  for (const sd of [-1, 1]) {
    ctx.lineWidth = 13; ctx.beginPath(); ctx.moveTo(sd * 22, -186); ctx.quadraticCurveTo(sd * 80, -202, sd * 146, -180); ctx.stroke();
    for (let i = 0; i < 6; i++) { const y = -150 + i * 37; ctx.lineWidth = 11; ctx.beginPath(); ctx.moveTo(sd * 18, y); ctx.quadraticCurveTo(sd * 152, y - 26, sd * 116, y + 56); ctx.stroke(); }
    ctx.lineWidth = 12; ctx.beginPath(); ctx.ellipse(sd * 72, 232, 74, 46, 0, Math.PI, TAU); ctx.stroke();
  }
  line([[0, -205], [-4, -80]], C.pink, 22);
  stomach(20, 10, 0.8, pulse);
  ctx.restore();
  ctx.save(); ctx.globalAlpha = 0.8; torsoPath(); ctx.strokeStyle = C.cyan; ctx.lineWidth = 7; ctx.stroke(); ctx.restore();
}
function head(o) {
  ctx.save(); ctx.translate(0, -350);
  const hs = HOST.hair || 'short';
  if (hs === 'long') { rr(-128, -90, 256, 300, 90); ctx.fillStyle = C.hair; ctx.fill(); }
  if (hs === 'bun') circle(0, -150, 52, C.hair);
  if (hs !== 'bald') ell(0, -34, 116, 94, C.hair);
  for (const sd of [-1, 1]) { ell(sd * 104, 14, 22, 28, C.skin); ell(sd * 106, 14, 10, 15, C.skinShade); }
  ell(0, 12, 102, 112, C.skin);
  // fringe with side part
  if (hs === 'curly') { for (let k = 0; k < 11; k++) { const a = Math.PI + k / 10 * Math.PI; circle(Math.cos(a) * 100, -20 + Math.sin(a) * 100, 34, C.hair); } }
  else if (hs !== 'bald') {
  ctx.beginPath(); ctx.moveTo(-104, -6); ctx.quadraticCurveTo(-118, -112, -14, -124); ctx.quadraticCurveTo(96, -132, 112, -26);
  ctx.quadraticCurveTo(92, -70, 40, -74); ctx.quadraticCurveTo(-20, -76, -58, -50); ctx.quadraticCurveTo(-86, -34, -104, -6); ctx.closePath();
  ctx.fillStyle = C.hair; ctx.fill(); rr(-106, -40, 18, 46, 8); ctx.fill(); rr(88, -40, 18, 46, 8); ctx.fill();
  ctx.beginPath(); ctx.moveTo(-60, -98); ctx.quadraticCurveTo(0, -118, 62, -96); ctx.strokeStyle = C.hairHi; ctx.lineWidth = 9; ctx.lineCap = 'round'; ctx.stroke();
  }
  if (hs === 'cap') {                                   // cap / hard hat in C.cap
    ctx.beginPath(); ctx.ellipse(0, -60, 118, 92, 0, Math.PI, 0); ctx.fillStyle = C.cap || C.red; ctx.fill();
    rr(-130, -66, 260, 26, 12); ctx.fill(); rr(-14, -150, 28, 84, 10); ctx.fillStyle = 'rgba(255,255,255,0.25)'; ctx.fill();
  }
  // brows: brow 0..1 raises them; smirk tilts
  const br = (o.brow || 0) * 16, tl = o.smirk ? 1 : 0, fr = o.frown ? 1 : 0;
  ctx.strokeStyle = C.hair; ctx.lineWidth = 12;
  ctx.beginPath(); ctx.moveTo(-66, -26 - br - fr * 6); ctx.quadraticCurveTo(-44, -40 - br - tl * 4, -20, -32 - br + tl * 6 + fr * 12); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(20, -32 - br - tl * 8 + fr * 12); ctx.quadraticCurveTo(44, -42 - br - tl * 10, 66, -28 - br - tl * 6 - fr * 6); ctx.stroke();
  // eyes: 'n' | 'wide' | 'closed'
  if (o.eyes === 'wide') {
    for (const sd of [-1, 1]) { ctx.beginPath(); ctx.ellipse(sd * 40, 6, 24, 27, 0, 0, TAU); ctx.fillStyle = C.white; ctx.fill(); ctx.lineWidth = 4; ctx.strokeStyle = C.ink; ctx.stroke(); circle(sd * 40, 8, 12, C.ink); circle(sd * 40 + 4, 3, 4, C.white); }
  } else if (o.eyes === 'closed') {
    for (const sd of [-1, 1]) { ctx.beginPath(); ctx.arc(sd * 40, 2, 13, 0.15 * Math.PI, 0.85 * Math.PI); ctx.strokeStyle = C.ink; ctx.lineWidth = 7; ctx.stroke(); }
  } else {
    const look = o.look || 0;
    for (const sd of [-1, 1]) { ell(sd * 40 + look * 6, 6, 11, 14, C.ink); circle(sd * 40 + 4 + look * 6, 1, 4, C.white); }
  }
  if (HOST.glasses) { ctx.save(); ctx.strokeStyle = C.ink; ctx.lineWidth = 7; for (const sd of [-1, 1]) { ctx.beginPath(); ctx.arc(sd * 40, 6, 32, 0, 7); ctx.stroke(); } ctx.beginPath(); ctx.moveTo(-8, 4); ctx.lineTo(8, 4); ctx.stroke(); ctx.restore(); }
  ctx.beginPath(); ctx.moveTo(4, 26); ctx.quadraticCurveTo(16, 44, 0, 48); ctx.strokeStyle = C.skinShade; ctx.lineWidth = 7; ctx.lineCap = 'round'; ctx.stroke();
  ctx.globalAlpha = 0.3; for (const sd of [-1, 1]) ell(sd * 62, 46, 20, 12, C.pink); ctx.globalAlpha = 1;
  // mouth: 'smile' | 'smirk' | 'chew' | 'o' | 'flat' | 'grin'
  const m = o.mouth || 'smile'; ctx.lineCap = 'round'; ctx.strokeStyle = C.mouth; ctx.lineWidth = 8;
  if (m === 'smile') { ctx.beginPath(); ctx.moveTo(-24, 70); ctx.quadraticCurveTo(0, 90, 24, 70); ctx.stroke(); }
  if (m === 'smirk') { ctx.beginPath(); ctx.moveTo(-22, 74); ctx.quadraticCurveTo(8, 88, 32, 64); ctx.stroke(); }
  if (m === 'flat') { ctx.beginPath(); ctx.moveTo(-20, 76); ctx.lineTo(20, 76); ctx.stroke(); }
  if (m === 'chew') ell(0, 76, 18, 4 + 8 * (o.chew || 0), C.mouth);
  if (m === 'o') { ell(0, 80, 20, 27, C.mouth); ell(0, 96, 13, 8, C.pink); }
  if (m === 'grin') { ctx.beginPath(); ctx.moveTo(-34, 66); ctx.quadraticCurveTo(0, 112, 34, 66); ctx.closePath(); ctx.fillStyle = C.mouth; ctx.fill(); rr(-26, 66, 52, 12, 4); ctx.fillStyle = C.white; ctx.fill(); }
  ctx.restore();
}
/**
 * The hero. o = { x, y, s, arm (pose), finger (rad or null), eyes, mouth, chew, brow, smirk, frown, look (-1..1),
 *   xray (bool: whole body becomes x-ray, head stays normal), pulse (stomach swell 0..1),
 *   holding: [drawFn(x, y)] drawn at the right hand, inside: [x, y, rot] a gum drawn inside the body (local coords) }
 */
export function man(o) {
  const s = o.s || 1, XR = !!o.xray;
  ctx.save(); ctx.translate(o.x, o.y); ctx.scale(s, s);
  if (XR) {
    for (const x of [-128, 6]) {
      rr(x, 180, 122, 440, 40); ctx.fillStyle = C.xnavy; ctx.fill(); ctx.lineWidth = 7; ctx.strokeStyle = C.cyan; ctx.stroke();
      const cx = x + 61; line([[cx, 200], [cx, 380]], C.cyan, 16); circle(cx, 400, 20, C.cyan); line([[cx - 9, 420], [cx - 9, 600]], C.cyan, 8); line([[cx + 9, 420], [cx + 9, 600]], C.cyan, 8);
    }
    rr(-36, -250, 72, 60, 20); ctx.fillStyle = C.xnavy; ctx.fill();
    for (let y = -246; y < -200; y += 22) { rr(-13, y, 26, 16, 6); ctx.fillStyle = C.cyan; ctx.fill(); }
  } else {
    rr(-128, 180, 122, 440, 40); ctx.fillStyle = C.pants; ctx.fill(); rr(6, 180, 122, 440, 40); ctx.fill();
    rr(6, 180, 40, 440, [0, 0, 0, 30]); ctx.fillStyle = C.pantsShade; ctx.fill();
    rr(-36, -250, 72, 60, 20); ctx.fillStyle = C.skin; ctx.fill();
  }
  arm(-1, o.armL || ARM.down, null, XR);
  if (XR) skeletonTorso(o.pulse || 0);
  else {
    torsoPath(); ctx.fillStyle = C.shirt; ctx.fill();
    ctx.save(); torsoPath(); ctx.clip(); ctx.beginPath(); ctx.moveTo(95, -220); ctx.quadraticCurveTo(70, 0, 100, 220); ctx.lineTo(200, 220); ctx.lineTo(200, -220); ctx.closePath(); ctx.fillStyle = C.shirtShade; ctx.fill(); ctx.restore();
    ctx.beginPath(); ctx.ellipse(0, -214, 46, 26, 0, 0, Math.PI); ctx.fillStyle = C.skin; ctx.fill(); ctx.strokeStyle = C.shirtShade; ctx.lineWidth = 12; ctx.stroke();
  }
  head(o);
  const ra = o.arm || ARM.down;
  arm(1, ra, o.finger ?? null, XR);
  if (o.holding) o.holding(ra.h[0] - 34, ra.h[1] - 14);
  if (o.inside) (o.insideDraw || ((x, y, r) => gum(x, y, 0.5, r)))(o.inside[0], o.inside[1], o.inside[2] || 0);
  ctx.restore();
}
/** follow FOOD_PATH: u 0..1 → [x, y] in the man's local coords */
export function foodAt(u) {
  const P = FOOD_PATH, n = P.length - 1, k = clamp(u) * n, i = Math.min(n - 1, Math.floor(k)), f = k - i;
  return [lerp(P[i][0], P[i + 1][0], f), lerp(P[i][1], P[i + 1][1], f)];
}

// ═════════════════════════ CHERRY PIT (added for cherry-pit) ═════════════════════════
/** cherry pit: beige oval stone with a ridge seam. s 1 = 70x90 px. cracked 0..1 splits it open showing the seed */
export function pit(x, y, s, rot = 0, cracked = 0) {
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(s, s);
  const half = (sd) => {
    ctx.save(); ctx.translate(sd * cracked * 34, cracked * 6); ctx.rotate(sd * cracked * 0.35);
    ctx.beginPath(); ctx.ellipse(0, 0, 35, 45, 0, sd < 0 ? Math.PI / 2 : -Math.PI / 2, sd < 0 ? Math.PI * 1.5 : Math.PI / 2); ctx.closePath();
    ctx.fillStyle = '#E9D3A8'; ctx.fill(); ctx.lineWidth = 5; ctx.strokeStyle = '#B8956A'; ctx.stroke();
    if (sd > 0) { ctx.beginPath(); ctx.ellipse(6, 0, 20, 38, 0, -Math.PI / 2, Math.PI / 2); ctx.fillStyle = '#D9BC8A'; ctx.fill(); }
    else ell(-14, -16, 9, 14, '#F7EBD2', 0.3);
    ctx.restore();
  };
  if (cracked > 0) { ell(0, 4, 16 * cracked + 4, 24 * cracked + 4, '#C98A4B'); ell(-4, -4, 5 * cracked, 8 * cracked, '#E6B27A'); }
  half(-1); half(1);
  if (cracked <= 0) line([[0, -45], [0, 45]], '#B8956A', 5);
  ctx.restore();
}
/** a red cherry with stem and leaf. s 1 = ~120 px wide */
export function cherry(x, y, s, rot = 0, bite = 0) {
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(s, s);
  ctx.beginPath(); ctx.moveTo(0, -40); ctx.quadraticCurveTo(10, -110, 50, -140); ctx.strokeStyle = '#5A7A3A'; ctx.lineWidth = 9; ctx.lineCap = 'round'; ctx.stroke();
  ell(62, -136, 30, 14, C.leaf, -0.5);
  circle(0, 0, 58, C.red); ell(18, 8, 34, 44, '#B01F2F');
  ell(-22, -22, 16, 11, C.pinkLight, -0.6);
  if (bite > 0) { ctx.save(); ctx.globalCompositeOperation = 'destination-out'; circle(48, -10, 34 * bite, '#000'); ctx.restore(); }
  ctx.restore();
}

// ═════════════════════════ PROP LIBRARY (automatic line) ═════════════════════════
// Every prop is drawn centred at (x, y), about 100 px across at s = 1, flat fills + one shade + one highlight.
const shade = (hex, k) => { const n = parseInt(hex.slice(1), 16); const f = (v) => Math.max(0, Math.min(255, Math.round(v * k))); return '#' + [n >> 16, (n >> 8) & 255, n & 255].map((v) => f(v).toString(16).padStart(2, '0')).join(''); };
const PROPS = {
  gum: (s) => { ctx.scale(1.2, 1.2); gum(0, 0, 1); },
  pit: (s, st) => pit(0, 0, 1.15, 0, st.cracked || 0),
  cherry: () => cherry(0, 20, 0.8),
  coin: () => { circle(0, 0, 52, '#B8892A'); circle(-3, -3, 48, '#F2C14E'); circle(-3, -3, 34, '#E0AC3A'); ell(-20, -22, 12, 7, '#FFF1C2', -0.6); },
  ice: () => { rr(-50, -50, 100, 100, 18); ctx.fillStyle = '#9FDCEB'; ctx.fill(); rr(-50, -50, 100, 100, 18); ctx.lineWidth = 5; ctx.strokeStyle = '#6FB9CF'; ctx.stroke(); rr(-34, -36, 30, 14, 7); ctx.fillStyle = C.white; ctx.fill(); },
  drop: () => { ctx.beginPath(); ctx.moveTo(0, -62); ctx.bezierCurveTo(30, -20, 46, 6, 46, 24); ctx.arc(0, 24, 46, 0, Math.PI); ctx.bezierCurveTo(-46, 6, -30, -20, 0, -62); ctx.fillStyle = '#4FA3E8'; ctx.fill(); ell(-16, 20, 9, 16, '#BFE3F2', 0.3); },
  tablet: () => { ctx.rotate(-0.5); rr(-58, -26, 116, 52, 26); ctx.fillStyle = C.white; ctx.fill(); ctx.save(); ctx.beginPath(); ctx.rect(0, -30, 70, 60); ctx.clip(); rr(-58, -26, 116, 52, 26); ctx.fillStyle = C.red; ctx.fill(); ctx.restore(); rr(-58, -26, 116, 52, 26); ctx.lineWidth = 5; ctx.strokeStyle = '#B5AFA5'; ctx.stroke(); },
  battery: () => { rr(-30, -60, 60, 120, 10); ctx.fillStyle = '#2A2A30'; ctx.fill(); rr(-30, -60, 60, 46, [10, 10, 0, 0]); ctx.fillStyle = '#F2C14E'; ctx.fill(); rr(-12, -72, 24, 14, 4); ctx.fillStyle = '#9A9AA2'; ctx.fill(); },
  magnet: () => { ctx.lineCap = 'butt'; ctx.beginPath(); ctx.arc(0, -6, 40, Math.PI, 0); ctx.strokeStyle = C.red; ctx.lineWidth = 34; ctx.stroke(); ctx.fillStyle = C.red; ctx.fillRect(-57, -8, 34, 40); ctx.fillRect(23, -8, 34, 40); ctx.fillStyle = '#C9CCD3'; ctx.fillRect(-57, 32, 34, 26); ctx.fillRect(23, 32, 34, 26); },
  bulb: () => { circle(0, -18, 46, C.yellow); ell(-16, -36, 12, 8, C.white, -0.6); rr(-22, 24, 44, 34, 8); ctx.fillStyle = '#9A9AA2'; ctx.fill(); },
  phone: () => { rr(-36, -64, 72, 128, 14); ctx.fillStyle = '#1E2A44'; ctx.fill(); rr(-29, -54, 58, 102, 6); ctx.fillStyle = '#4FD1E8'; ctx.fill(); circle(0, 56, 5, '#9A9AA2'); },
  seed: () => { ell(0, 0, 34, 50, '#4A3020'); ell(-3, -3, 30, 46, '#6B4A2A'); ell(-10, -16, 8, 14, '#9C7046', 0.3); },
  bean: () => { ctx.rotate(0.5); ell(0, 0, 50, 32, '#8A4B2A'); ell(4, 4, 40, 22, '#6E3A20'); ell(-18, -12, 12, 6, '#B46D44', -0.3); },
  bone: () => { line([[-40, 0], [40, 0]], '#F4EBDA', 30); for (const sx of [-1, 1]) for (const sy of [-1, 1]) circle(sx * 46, sy * 14, 18, '#F4EBDA'); },
  apple: () => { circle(-18, 8, 46, C.red); circle(18, 8, 46, C.red); ell(22, 14, 30, 40, '#B01F2F'); line([[0, -36], [6, -66]], '#5A3A20', 9); ell(26, -58, 22, 10, C.leaf, -0.4); ell(-26, -12, 12, 8, C.pinkLight, -0.6); },
  egg: () => { ell(0, 6, 42, 54, '#F7F1E3'); ell(12, 16, 26, 38, '#E8DCC2'); ell(-14, -16, 10, 14, C.white, 0.3); },
  coffee: () => { rr(-40, -40, 80, 90, [6, 6, 20, 20]); ctx.fillStyle = C.white; ctx.fill(); ctx.beginPath(); ctx.arc(46, 4, 20, -1.3, 1.3); ctx.strokeStyle = C.white; ctx.lineWidth = 12; ctx.stroke(); ell(0, -40, 40, 10, '#5A3A20'); },
  candy: () => { circle(0, 0, 34, '#E57AC8'); for (const sd of [-1, 1]) { ctx.beginPath(); ctx.moveTo(sd * 30, 0); ctx.lineTo(sd * 66, -26); ctx.lineTo(sd * 66, 26); ctx.closePath(); ctx.fillStyle = '#C95AA8'; ctx.fill(); } ell(-10, -12, 10, 6, C.white, -0.5); },
  bubble: () => { ctx.beginPath(); ctx.arc(0, 0, 50, 0, Math.PI * 2); ctx.strokeStyle = C.cyan; ctx.lineWidth = 7; ctx.stroke(); ell(-18, -20, 12, 7, C.white, -0.6); },
  brain: () => { for (const [x, y, r] of [[-26, -10, 34], [10, -22, 34], [32, 6, 30], [-6, 18, 32], [-34, 18, 24]]) circle(x, y, r, C.pinkLight); ctx.strokeStyle = C.pinkDark; ctx.lineWidth = 5; ctx.beginPath(); ctx.moveTo(0, -50); ctx.quadraticCurveTo(-10, 0, 4, 46); ctx.stroke(); },
  lungs: () => { for (const sd of [-1, 1]) { ell(sd * 30, 8, 26, 50, C.pink); ell(sd * 34, 0, 10, 26, C.pinkLight); } line([[0, -60], [0, -20]], C.pinkDark, 12); },
  bacteria: () => { rr(-50, -22, 100, 44, 22); ctx.fillStyle = C.leaf; ctx.fill(); for (let i = 0; i < 6; i++) line([[-40 + i * 16, 22], [-44 + i * 16, 40]], '#3E8A4E', 5); circle(-20, -4, 6, '#3E8A4E'); circle(14, 6, 5, '#3E8A4E'); },
  sun: () => { for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4; line([[Math.cos(a) * 48, Math.sin(a) * 48], [Math.cos(a) * 66, Math.sin(a) * 66]], '#F2A93B', 10); } circle(0, 0, 40, C.yellow); },
};
export const PROP_NAMES = Object.keys(PROPS).concat(['shape']);
/** p = 'coin' or { name: 'shape', shape: 'circle|oval|square|blob', color: '#hex' } */
export function prop(p, x, y, s = 1, rot = 0, st = {}) {
  const name = typeof p === 'string' ? p : (p && p.name) || 'shape';
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(s, s); ctx.lineCap = 'round';
  if (st.cracked && name !== 'pit') ctx.scale(1 + 0.3 * st.cracked, 1 - 0.45 * st.cracked);
  if (PROPS[name]) PROPS[name](s, st);
  else {
    const col = /^#[0-9a-fA-F]{6}$/.test(p && p.color || '') ? p.color : '#9C7046', sh = (p && p.shape) || 'oval';
    if (sh === 'circle') { circle(0, 0, 50, shade(col, 0.75)); circle(-4, -4, 46, col); }
    else if (sh === 'square') { rr(-48, -48, 96, 96, 16); ctx.fillStyle = shade(col, 0.75); ctx.fill(); rr(-48, -48, 90, 90, 14); ctx.fillStyle = col; ctx.fill(); }
    else if (sh === 'blob') { ctx.beginPath(); for (let i = 0; i <= 12; i++) { const a = i / 12 * Math.PI * 2, r = 46 + Math.sin(i * 2.3) * 8; ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r); } ctx.closePath(); ctx.fillStyle = col; ctx.fill(); }
    else { ell(0, 0, 40, 54, shade(col, 0.75)); ell(-4, -4, 36, 50, col); }
    ell(-16, -20, 10, 6, 'rgba(255,255,255,0.7)', -0.6);
  }
  ctx.restore();
}
/** upper / lower tooth rows for "crunch" shots. dir -1 = upper */
export function teethRow(y, dir) { for (let i = 0; i < 6; i++) { const x = 190 + i * 140; rr(x - 60, y - (dir < 0 ? 150 : 0), 120, 150, 36); ctx.fillStyle = C.white; ctx.fill(); ctx.lineWidth = 7; ctx.strokeStyle = C.ink; ctx.stroke(); } }
/** green check mark (the "true" answer) */
export function check(x, y, s, a = 1) {
  if (a <= 0) return;
  ctx.save(); ctx.translate(x, y); ctx.scale(s, s); ctx.globalAlpha = a; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  for (const [w, c] of [[96, C.ink], [72, C.leaf]]) { ctx.strokeStyle = c; ctx.lineWidth = w; ctx.beginPath(); ctx.moveTo(-200, 0); ctx.lineTo(-60, 150); ctx.lineTo(220, -170); ctx.stroke(); }
  ctx.restore();
}

// ═════════════════════════ MORE PROPS (all niches) ═════════════════════════
Object.assign(PROPS, {
  bill: () => { ctx.rotate(-0.15); rr(-62, -32, 124, 64, 8); ctx.fillStyle = '#5BAE6A'; ctx.fill(); rr(-54, -24, 108, 48, 6); ctx.fillStyle = '#8ACB8F'; ctx.fill(); circle(0, 0, 16, '#5BAE6A'); ctx.fillStyle = '#2F6B3A'; ctx.font = '900 26px Inter'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText('$', 0, 1); },
  moneybag: () => { ell(0, 18, 50, 44, '#C8A25A'); ell(10, 24, 36, 32, '#B08A45'); rr(-18, -40, 36, 24, 8); ctx.fillStyle = '#C8A25A'; ctx.fill(); line([[-20, -18], [20, -18]], '#7A5A2A', 7); ctx.fillStyle = '#7A5A2A'; ctx.font = '900 44px Inter'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText('$', 0, 22); },
  card: () => { rr(-62, -40, 124, 80, 10); ctx.fillStyle = '#3A7BD5'; ctx.fill(); rr(-62, -22, 124, 16, 0); ctx.fillStyle = '#1F2A44'; ctx.fill(); rr(-48, 6, 26, 18, 4); ctx.fillStyle = '#F2C14E'; ctx.fill(); },
  house: () => { rr(-46, -6, 92, 62, 4); ctx.fillStyle = '#F4D9B0'; ctx.fill(); ctx.beginPath(); ctx.moveTo(-60, -2); ctx.lineTo(0, -56); ctx.lineTo(60, -2); ctx.closePath(); ctx.fillStyle = C.red; ctx.fill(); rr(-12, 20, 24, 36, 3); ctx.fillStyle = '#8A4B2A'; ctx.fill(); rr(18, 8, 18, 16, 2); ctx.fillStyle = C.sky; ctx.fill(); },
  car: () => { rr(-62, -6, 124, 36, 14); ctx.fillStyle = C.red; ctx.fill(); rr(-36, -34, 70, 34, 14); ctx.fill(); rr(-28, -28, 26, 22, 5); ctx.fillStyle = C.sky; ctx.fill(); rr(4, -28, 24, 22, 5); ctx.fill(); circle(-34, 30, 15, C.ink); circle(34, 30, 15, C.ink); circle(-34, 30, 6, '#9A9AA2'); circle(34, 30, 6, '#9A9AA2'); },
  rocket: () => { ctx.rotate(0.5); ctx.beginPath(); ctx.moveTo(0, -66); ctx.quadraticCurveTo(30, -30, 24, 36); ctx.lineTo(-24, 36); ctx.quadraticCurveTo(-30, -30, 0, -66); ctx.fillStyle = '#E4E6EA'; ctx.fill(); circle(0, -14, 12, C.cyan); for (const sd of [-1, 1]) { ctx.beginPath(); ctx.moveTo(sd * 22, 10); ctx.lineTo(sd * 42, 44); ctx.lineTo(sd * 20, 36); ctx.closePath(); ctx.fillStyle = C.red; ctx.fill(); } ell(0, 50, 12, 18, C.yellow); },
  globe: () => { circle(0, 0, 54, '#4FA3E8'); ctx.save(); ctx.beginPath(); ctx.arc(0, 0, 54, 0, 7); ctx.clip(); ell(-18, -14, 24, 18, C.leaf, 0.4); ell(22, 16, 20, 26, C.leaf, -0.3); ell(-8, 34, 14, 8, C.leaf); ctx.restore(); ell(-22, -26, 12, 7, 'rgba(255,255,255,0.6)', -0.6); },
  gear: () => { ctx.fillStyle = '#9AA3B2'; for (let i = 0; i < 8; i++) { ctx.save(); ctx.rotate(i * Math.PI / 4); rr(-11, -60, 22, 22, 4); ctx.fill(); ctx.restore(); } circle(0, 0, 44, '#9AA3B2'); circle(0, 0, 16, C.bg); },
  lock: () => { ctx.beginPath(); ctx.arc(0, -16, 28, Math.PI, 0); ctx.strokeStyle = '#9AA3B2'; ctx.lineWidth = 14; ctx.stroke(); rr(-44, -16, 88, 70, 12); ctx.fillStyle = '#F2C14E'; ctx.fill(); circle(0, 12, 10, C.ink); rr(-4, 14, 8, 22, 3); ctx.fillStyle = C.ink; ctx.fill(); },
  key: () => { ctx.rotate(-0.6); circle(-34, 0, 26, '#F2C14E'); circle(-34, 0, 10, C.bg); rr(-12, -8, 76, 16, 4); ctx.fillStyle = '#F2C14E'; ctx.fill(); rr(42, 4, 10, 18, 2); ctx.fill(); rr(56, 4, 8, 14, 2); ctx.fill(); },
  letter: () => { rr(-62, -40, 124, 80, 8); ctx.fillStyle = C.white; ctx.fill(); ctx.lineWidth = 5; ctx.strokeStyle = '#B5AFA5'; ctx.stroke(); ctx.beginPath(); ctx.moveTo(-60, -38); ctx.lineTo(0, 6); ctx.lineTo(60, -38); ctx.stroke(); },
  crown: () => { ctx.beginPath(); ctx.moveTo(-56, 30); ctx.lineTo(-56, -26); ctx.lineTo(-28, 0); ctx.lineTo(0, -40); ctx.lineTo(28, 0); ctx.lineTo(56, -26); ctx.lineTo(56, 30); ctx.closePath(); ctx.fillStyle = '#F2C14E'; ctx.fill(); circle(0, 10, 9, C.red); circle(-30, 14, 7, C.cyan); circle(30, 14, 7, C.cyan); },
  flag: (s, st) => { line([[-40, -60], [-40, 64]], '#7A5A2A', 9); rr(-38, -58, 90, 58, 4); ctx.fillStyle = st.color || C.red; ctx.fill(); },
  bridge: () => { rr(-70, 0, 140, 16, 3); ctx.fillStyle = '#9AA3B2'; ctx.fill(); for (const x of [-46, 46]) { rr(x - 7, -50, 14, 90, 3); ctx.fill(); } ctx.beginPath(); ctx.moveTo(-70, 0); ctx.quadraticCurveTo(-46, -50, 0, -4); ctx.quadraticCurveTo(46, -50, 70, 0); ctx.strokeStyle = '#6A7382'; ctx.lineWidth = 5; ctx.stroke(); },
  plane: () => { ctx.rotate(-0.3); rr(-64, -10, 128, 20, 10); ctx.fillStyle = '#E4E6EA'; ctx.fill(); ctx.beginPath(); ctx.moveTo(-10, 0); ctx.lineTo(16, -52); ctx.lineTo(30, -52); ctx.lineTo(20, 0); ctx.lineTo(30, 52); ctx.lineTo(16, 52); ctx.closePath(); ctx.fillStyle = '#9AA3B2'; ctx.fill(); ctx.beginPath(); ctx.moveTo(-50, 0); ctx.lineTo(-64, -28); ctx.lineTo(-54, -28); ctx.lineTo(-40, 0); ctx.closePath(); ctx.fill(); },
  ship: () => { ctx.beginPath(); ctx.moveTo(-66, 0); ctx.lineTo(66, 0); ctx.lineTo(46, 30); ctx.lineTo(-46, 30); ctx.closePath(); ctx.fillStyle = '#1F2A44'; ctx.fill(); rr(-30, -30, 56, 30, 4); ctx.fillStyle = C.white; ctx.fill(); rr(4, -54, 16, 26, 3); ctx.fillStyle = C.red; ctx.fill(); },
  magnifier: () => { ctx.beginPath(); ctx.arc(-10, -10, 38, 0, 7); ctx.fillStyle = 'rgba(191,227,242,0.8)'; ctx.fill(); ctx.strokeStyle = '#1F2A44'; ctx.lineWidth = 12; ctx.stroke(); line([[18, 18], [56, 56]], '#1F2A44', 16); },
  footprint: () => { ell(0, 12, 22, 34, '#5A4030'); for (let i = 0; i < 5; i++) circle(-16 + i * 8, -30 - Math.sin(i / 4 * Math.PI) * 6, 6, '#5A4030'); },
  clock: () => { circle(0, 0, 54, '#1E2A44'); circle(0, 0, 46, C.white); line([[0, 0], [0, -32]], C.ink, 7); line([[0, 0], [22, 8]], C.red, 6); },
  question: () => { ctx.fillStyle = C.yellow; ctx.font = '900 130px Inter'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.lineWidth = 14; ctx.strokeStyle = C.ink; ctx.strokeText('?', 0, 4); ctx.fillText('?', 0, 4); },
  mask: () => { ell(0, 0, 56, 30, C.ink); ell(-22, 0, 14, 10, C.bg); ell(22, 0, 14, 10, C.bg); },
  trophy: () => { ctx.beginPath(); ctx.moveTo(-40, -50); ctx.lineTo(40, -50); ctx.quadraticCurveTo(40, 10, 0, 14); ctx.quadraticCurveTo(-40, 10, -40, -50); ctx.fillStyle = '#F2C14E'; ctx.fill(); rr(-8, 12, 16, 26, 3); ctx.fill(); rr(-30, 36, 60, 16, 4); ctx.fillStyle = '#B8892A'; ctx.fill(); },
  heartprop: () => heart(0, 6, 0.42, 0),
  shield: () => { ctx.beginPath(); ctx.moveTo(0, -60); ctx.lineTo(50, -40); ctx.quadraticCurveTo(50, 30, 0, 60); ctx.quadraticCurveTo(-50, 30, -50, -40); ctx.closePath(); ctx.fillStyle = '#3A7BD5'; ctx.fill(); ctx.beginPath(); ctx.moveTo(0, -60); ctx.lineTo(0, 60); ctx.quadraticCurveTo(50, 30, 50, -40); ctx.closePath(); ctx.fillStyle = '#2F67BE'; ctx.fill(); },
  mountain: () => { ctx.beginPath(); ctx.moveTo(-70, 50); ctx.lineTo(-10, -50); ctx.lineTo(70, 50); ctx.closePath(); ctx.fillStyle = '#8A93A3'; ctx.fill(); ctx.beginPath(); ctx.moveTo(-28, -20); ctx.lineTo(-10, -50); ctx.lineTo(8, -20); ctx.closePath(); ctx.fillStyle = C.white; ctx.fill(); },
  island: () => { ell(0, 30, 70, 20, '#4FA3E8'); ell(0, 20, 50, 16, '#F2D79B'); line([[4, 18], [10, -40]], '#7A5A2A', 8); for (const a of [-2.4, -1.6, -0.8]) ell(10 + Math.cos(a) * 24, -40 + Math.sin(a) * 10, 26, 9, C.leaf, a + 1.6); },
});
PROP_NAMES.length = 0; PROP_NAMES.push(...Object.keys(PROPS), 'shape');

// ═════════════════════════ BACKGROUNDS & BIG PIECES (all niches) ═════════════════════════
/** parchment map with flat continents (paper look). seed picks the coastline */
export function paperMap(t) {
  fillAll('#EBDDBF');
  ctx.save(); ctx.globalAlpha = 0.25; for (let i = 0; i < 40; i++) circle(rnd(i) * W, rnd(i + 50) * H, 3 + rnd(i + 9) * 5, '#C9B48A'); ctx.restore();
  const lands = [[300, 560, 230, 170], [760, 700, 220, 260], [380, 1000, 170, 210], [820, 1120, 150, 120], [180, 1240, 120, 90]];
  lands.forEach(([x, y, rx, ry], k) => {
    ctx.beginPath(); for (let i = 0; i <= 24; i++) { const a = i / 24 * Math.PI * 2, r = 1 + Math.sin(i * 1.7 + k) * 0.12 + Math.sin(i * 3.1 + k * 2) * 0.08; ctx.lineTo(x + Math.cos(a) * rx * r, y + Math.sin(a) * ry * r); }
    ctx.closePath(); ctx.fillStyle = '#C8B07A'; ctx.fill(); ctx.lineWidth = 5; ctx.strokeStyle = '#9C8450'; ctx.stroke();
  });
  ctx.save(); ctx.strokeStyle = '#B9A274'; ctx.globalAlpha = 0.5; ctx.lineWidth = 2; ctx.setLineDash([10, 12]);
  for (let x = 120; x < W; x += 210) { ctx.beginPath(); ctx.moveTo(x, -300); ctx.lineTo(x, H + 300); ctx.stroke(); }
  for (let y = 300; y < H; y += 260) { ctx.beginPath(); ctx.moveTo(-300, y); ctx.lineTo(W + 300, y); ctx.stroke(); }
  ctx.restore();
}
/** red map pin. s scale, a 0..1 drop-in */
export function pin(x, y, s = 1, a = 1) {
  if (a <= 0) return;
  ctx.save(); ctx.translate(x, y - (1 - a) * 200); ctx.scale(s, s); ctx.globalAlpha = clamp(a * 2);
  ell(0, 4, 26, 9, 'rgba(0,0,0,0.2)');
  ctx.beginPath(); ctx.moveTo(0, 0); ctx.bezierCurveTo(-40, -50, -40, -100, 0, -100); ctx.bezierCurveTo(40, -100, 40, -50, 0, 0); ctx.fillStyle = C.red; ctx.fill();
  circle(0, -66, 14, C.white); ctx.restore();
}
/** dashed crimson route from a to b, drawn up to p (0..1) */
export function route(ax, ay, bx, by, p) {
  if (p <= 0) return;
  const mx = (ax + bx) / 2, my = Math.min(ay, by) - 220;
  ctx.save(); ctx.setLineDash([26, 18]); ctx.lineWidth = 14; ctx.strokeStyle = '#A3202F'; ctx.lineCap = 'round'; ctx.beginPath();
  for (let i = 0; i <= 40 * p; i++) { const u = i / 40, x = (1 - u) * (1 - u) * ax + 2 * (1 - u) * u * mx + u * u * bx, y = (1 - u) * (1 - u) * ay + 2 * (1 - u) * u * my + u * u * by; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }
  ctx.stroke(); ctx.restore();
}
/** gold date ribbon (paper look) */
export function ribbon(text, x, y, sc = 1) {
  if (sc <= 0) return;
  ctx.save(); ctx.translate(x, y); ctx.scale(sc, sc); ctx.font = '900 76px Inter'; const w = ctx.measureText(text).width + 90;
  for (const sd of [-1, 1]) { ctx.beginPath(); ctx.moveTo(sd * w / 2, -40); ctx.lineTo(sd * (w / 2 + 50), -40); ctx.lineTo(sd * (w / 2 + 30), 0); ctx.lineTo(sd * (w / 2 + 50), 40); ctx.lineTo(sd * w / 2, 40); ctx.fillStyle = '#B8892A'; ctx.fill(); }
  rr(-w / 2, -50, w, 100, 6); ctx.fillStyle = '#F2C14E'; ctx.fill();
  ctx.fillStyle = C.ink; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(text, 0, 4); ctx.restore();
}
/** thought cloud */
export function cloud(x, y, s, a = 1) {
  if (a <= 0) return;
  ctx.save(); ctx.translate(x, y); ctx.scale(s * a, s * a);
  for (const [cx, cy, r] of [[-120, 10, 90], [-40, -50, 110], [70, -40, 100], [140, 20, 80], [20, 50, 100], [-90, 60, 70]]) circle(cx, cy, r + 8, C.ink);
  for (const [cx, cy, r] of [[-120, 10, 90], [-40, -50, 110], [70, -40, 100], [140, 20, 80], [20, 50, 100], [-90, 60, 70]]) circle(cx, cy, r, C.white);
  ctx.restore();
}
/** a chat bubble on a phone screen */
export function bubble(text, x, y, mine, a, danger) {
  if (a <= 0) return;
  ctx.save(); ctx.globalAlpha = clamp(a * 2); ctx.translate(x, y); ctx.scale(lerp(0.6, 1, a), lerp(0.6, 1, a));
  ctx.font = '900 50px Inter'; const w = Math.min(500, ctx.measureText(text).width + 60);
  rr(mine ? -w : 0, -48, w, 96, 34); ctx.fillStyle = danger ? C.red : mine ? '#3A7BD5' : C.white; ctx.fill();
  ctx.fillStyle = danger || mine ? C.white : C.ink; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(text, mine ? -w / 2 : w / 2, 3, w - 40);
  ctx.restore();
}
