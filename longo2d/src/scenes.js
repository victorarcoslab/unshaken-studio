// Long 16:9 videos: builds the shot list from script.json. Every line has a "scene" chosen by Gemini from the fixed menu
// below (no per-video code). Same flat 2D "Inside Out" look as the Shorts: cartoon hero, x-ray views, bold captions.
// Scene fields: type, prop, prop2, on (word the key moment lands on), label, label2, big, small, mood, effect, labels,
// values, items, mark, who, exit, crack.  Captions sit in the lower band (y > 860): keep the art above it.
import { ctx, C, W, H, clamp, lerp, seg, eo, eio, eob, rnd, bigText, rr, circle, ell, line, fillAll } from './core/lib.js';
import { L, Le, Wd, T, lineWords } from './core/timing.js';
import * as K from './core/kit.js';

export const SCENE_TYPES = ['hook', 'talk', 'two', 'prop', 'number', 'versus', 'chart', 'money', 'timer', 'calendar', 'myth',
  'danger', 'travel', 'list', 'map', 'quote', 'xray_heart', 'xray_brain', 'xray_swallow', 'stomach', 'chapter', 'outro'];

// soft wall colours, one per chapter, so the long video keeps changing tone
const WALLS = ['#F4F1EA', '#EAF2F8', '#F6ECE4', '#EEF5EA', '#F3EAF4', '#FBF3DC', '#E9EEF6', '#F5E9E9'];
const PLAIN = ['#1E2A44', '#2B2140', '#1F3A34', '#3A2A20', '#203040', '#33243A', '#24303F', '#2F2A1E'];
const SHIRTS = ['#D62839', '#5BAE6A', '#8E5BD6', '#F2A93B', '#2FA3A0'];

function room16(ch, t = 0) {
  fillAll(ch % 2 === 0 && C.wall ? C.wall : WALLS[ch % WALLS.length]);
  ctx.fillStyle = C.floor; ctx.fillRect(-300, 820, W + 600, 600);
  ctx.fillStyle = 'rgba(0,0,0,0.05)'; ctx.fillRect(-300, 812, W + 600, 10);
  // window with drifting clouds (right)
  rr(1380, 120, 380, 420, 22); ctx.fillStyle = C.white; ctx.fill();
  rr(1400, 140, 340, 380, 12); ctx.fillStyle = C.sky; ctx.fill();
  ctx.save(); rr(1400, 140, 340, 380, 12); ctx.clip();
  const cx = 1400 + ((t * 18) % 460) - 60; ell(cx, 230, 70, 28, C.white); ell(cx + 50, 216, 48, 32, C.white);
  ctx.restore();
  ctx.fillStyle = C.white; ctx.fillRect(1563, 140, 14, 380); ctx.fillRect(1400, 323, 340, 14);
  // framed picture (left) + plant + shelf
  rr(150, 170, 220, 160, 10); ctx.fillStyle = C.ink; ctx.fill(); rr(164, 184, 192, 132, 4); ctx.fillStyle = '#F7D88A'; ctx.fill();
  ctx.beginPath(); ctx.moveTo(164, 316); ctx.lineTo(236, 236); ctx.lineTo(290, 290); ctx.lineTo(320, 262); ctx.lineTo(356, 316); ctx.fillStyle = '#E0956B'; ctx.fill();
  for (const [x, y, r] of [[1230, 700, -0.5], [1270, 670, 0], [1310, 700, 0.5], [1250, 640, -0.2], [1295, 635, 0.25]]) ell(x, y, 24, 58, C.leaf, r);
  rr(1210, 730, 120, 110, 14); ctx.fillStyle = C.pot; ctx.fill();
}
function plain(ch, t = 0) {
  fillAll(PLAIN[ch % PLAIN.length]);
  ctx.save(); ctx.globalAlpha = 0.07; ctx.fillStyle = C.white;
  for (let x = 40; x < W; x += 80) for (let y = 40; y < H; y += 80) { ctx.beginPath(); ctx.arc(x + Math.sin(t * 0.4 + y) * 2, y, 4, 0, 7); ctx.fill(); }
  ctx.restore();
}
function card(x, y, w, h, fill = C.white) {
  rr(x - w / 2 + 10, y - h / 2 + 14, w, h, 36); ctx.fillStyle = 'rgba(0,0,0,0.18)'; ctx.fill();
  rr(x - w / 2, y - h / 2, w, h, 36); ctx.fillStyle = fill; ctx.fill(); ctx.lineWidth = 8; ctx.strokeStyle = C.ink; ctx.stroke();
}
function wrapText(text, maxW, size) {
  ctx.font = `900 ${size}px Inter`; const ws = String(text).split(/\s+/), out = []; let cur = '';
  for (const w of ws) { const t = cur ? cur + ' ' + w : w; if (ctx.measureText(t).width > maxW && cur) { out.push(cur); cur = w; } else cur = t; }
  if (cur) out.push(cur); return out;
}
function bubble(x, y, text, a = 1, tailX = null) {
  if (a <= 0 || !text) return;
  ctx.save(); ctx.globalAlpha = clamp(a); ctx.translate(x, y); ctx.scale(lerp(0.7, 1, eob(clamp(a))), lerp(0.7, 1, eob(clamp(a))));
  const lines = wrapText(text, 520, 64), w = Math.max(...lines.map((l) => ctx.measureText(l).width)) + 90, h = lines.length * 76 + 60;
  rr(-w / 2, -h / 2, w, h, 40); ctx.fillStyle = C.white; ctx.fill(); ctx.lineWidth = 8; ctx.strokeStyle = C.ink; ctx.stroke();
  if (tailX != null) { ctx.beginPath(); ctx.moveTo(tailX - 30, h / 2 - 4); ctx.lineTo(tailX + 10, h / 2 + 60); ctx.lineTo(tailX + 30, h / 2 - 4); ctx.closePath(); ctx.fillStyle = C.white; ctx.fill(); ctx.stroke(); ctx.fillRect(tailX - 26, h / 2 - 12, 52, 10); }
  ctx.fillStyle = C.ink; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.font = '900 64px Inter';
  lines.forEach((l, i) => ctx.fillText(l, 0, -((lines.length - 1) * 76) / 2 + i * 76));
  ctx.restore();
}
function globe(x, y, r, t, pins = []) {
  circle(x, y, r + 14, '#2F6FB0'); circle(x, y, r, '#4FA3E8');
  ctx.save(); ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.clip();
  const off = (t * 30) % (r * 4);
  for (let k = -1; k < 3; k++) for (const [dx, dy, rx, ry] of [[0.1, -0.35, 0.45, 0.28], [0.75, 0.15, 0.32, 0.45], [-0.3, 0.45, 0.28, 0.18], [1.4, -0.2, 0.4, 0.3]]) ell(x - r * 1.6 + off * 0.5 + k * r * 2 + dx * r, y + dy * r, rx * r, ry * r, C.leaf);
  ell(x - r * 0.4, y - r * 0.45, r * 0.35, r * 0.18, 'rgba(255,255,255,0.25)', -0.5);
  ctx.restore();
  for (const p of pins) {
    if (p.a <= 0) continue;
    ctx.save(); ctx.translate(p.x, p.y - (1 - eob(clamp(p.a))) * 60);
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.bezierCurveTo(-34, -44, -34, -84, 0, -84); ctx.bezierCurveTo(34, -84, 34, -44, 0, 0); ctx.fillStyle = C.red; ctx.fill(); circle(0, -60, 12, C.white);
    ctx.restore();
  }
}
const MOODS = {
  neutral: { mouth: 'smile', eyes: 'n', brow: 0.2 }, happy: { mouth: 'grin', eyes: 'n', brow: 0.4 },
  shock: { mouth: 'o', eyes: 'wide', brow: 1 }, smirk: { mouth: 'smirk', eyes: 'n', brow: 0.3, smirk: true },
  think: { mouth: 'flat', eyes: 'n', brow: 0.5 }, sad: { mouth: 'flat', eyes: 'closed', brow: 0, frown: true },
  worried: { mouth: 'flat', eyes: 'wide', brow: 0.2, frown: true },
};

export function buildShots(script) {
  const S = [], CUES = [];
  const add = (o) => (S.push(o), o);
  const cue = (t, type, o = {}) => CUES.push({ t: +Math.max(0, t).toFixed(3), type, ...o });
  const cut = (i) => (i === 0 ? 0 : L(i) - 0.08);
  const up = (s, n = 22) => String(s ?? '').toUpperCase().slice(0, n);
  const n = script.lines.length;

  script.lines.forEach((ln, i) => {
    const sc = ln.scene || { type: 'talk' }, st = cut(i), end = i < n - 1 ? cut(i + 1) : T.dur, d0 = end - st;
    const ch = ln.chapter || 0;
    let key; try { key = sc.on ? Wd(sc.on, i) - st : null; } catch { key = null; }
    if (key == null) { const ws = lineWords(i); key = (ws.length ? ws[Math.floor(ws.length * 0.5)].s : (L(i) + Le(i)) / 2) - st; }
    key = clamp(key, 0.2, Math.max(0.25, d0 - 0.4));
    if (!sc.big && (sc.figure || sc.value)) sc.big = String(sc.figure || sc.value);
    const P = sc.prop || 'shape', P2 = sc.prop2 || 'shape';
    const base = { id: 'S' + String(i + 1).padStart(3, '0'), at: st, note: sc.type, cam: [960, 470], zoom: 0.05 };
    const pop = (lt, k = key, d = 0.3) => (lt > k ? eob(seg(lt, k, k + d)) : 0);
    if (i > 0) cue(st, 'whoosh', { gain: 0.45 });

    switch (sc.type) {
      case 'chapter': {        // chapter card: number + title on a dark board
        add({ ...base, zoom: 0.04, draw(lt, d, t) {
          plain(ch, t);
          const a = eob(seg(lt, 0, 0.45));
          ctx.save(); ctx.translate(960, 420); ctx.scale(a, a);
          K.pill(up(sc.small || `PART ${ch}`, 12), 0, -170, 52, C.yellow, C.ink, 1);
          const ls = wrapText(up(sc.label || '', 40), 1500, 150);
          ls.slice(0, 2).forEach((l, k) => bigText(l, 0, (k - (Math.min(2, ls.length) - 1) / 2) * 160 + 30, 150, C.white));
          ctx.restore();
        } });
        cue(st + 0.1, 'thud', { gain: 0.6 });
        break;
      }
      case 'hook':
      case 'talk': {           // room, hero on the left, reacts; label pops on the right (or a prop floats there)
        const m = MOODS[sc.mood] || (sc.type === 'hook' ? MOODS.shock : MOODS.neutral);
        const flip = rnd(i) > 0.5, hx = flip ? 1300 : 640, ox = flip ? 560 : 1360;
        add({ ...base, cam: [960, 520], zoom: 0.08, draw(lt, d, t) {
          room16(ch, t);
          const on = lt > key;
          const arm = sc.mood === 'think' ? K.ARM.mouth : sc.prop ? K.armPose(K.ARM.down, K.ARM.wave, eio(seg(lt, 0, 0.4))) : K.armPose(K.ARM.down, K.ARM.hip, eio(seg(lt, 0, 0.4)));
          const shake = on && (sc.mood === 'shock' || sc.type === 'hook') ? Math.sin(lt * 70) * 5 * Math.max(0, 1 - (lt - key) * 2) : 0;
          K.man({ x: hx + shake, y: 790, s: 0.74, arm, ...m, mouth: on ? m.mouth : (m.mouth === 'grin' ? 'smile' : m.mouth),
            look: Math.sin(lt * 1.3) * 0.5, holding: sc.prop ? (x, y) => K.prop(P, x, y, 0.75) : null });
          if (sc.mood === 'shock' || sc.type === 'hook') K.shockLines(hx, 320, 190, on ? clamp((lt - key) * 5) : 0);
          if (sc.label) { const a = pop(lt); if (a > 0) card(ox, 400, 620, 260, C.yellow), bigText(up(sc.label, 16), ox, 400, 92, C.white, -0.04, a); }
          else if (sc.prop2) K.prop(P2, ox, 420 + Math.sin(lt * 2) * 14, 3.0 * eob(seg(lt, 0.1, 0.5)), Math.sin(lt * 1.5) * 0.1);
        } });
        cue(st + key, sc.label ? 'pop' : 'boing', { gain: 0.5 });
        break;
      }
      case 'two': {            // two people talk; speech bubble over whoever speaks
        const right = sc.who === 'right', shirt = SHIRTS[(i + ch) % SHIRTS.length];
        add({ ...base, cam: [960, 520], zoom: 0.06, draw(lt, d, t) {
          room16(ch + 3, t);
          const talkL = !right, ta = Math.abs(Math.sin(lt * 9));
          K.man({ x: 560, y: 740, s: 0.58, arm: talkL ? K.armPose(K.ARM.down, K.ARM.point, eio(seg(lt, 0, 0.4))) : K.ARM.down, finger: talkL ? 0.2 : null,
            ...(talkL ? MOODS[sc.mood] || MOODS.neutral : MOODS.neutral), mouth: talkL ? (ta > 0.5 ? 'o' : 'smile') : 'flat', look: 1 });
          K.man({ x: 1360, y: 740, s: 0.58, shirt, hair: '#7A4A2A', arm: !talkL ? K.armPose(K.ARM.down, K.ARM.point, eio(seg(lt, 0, 0.4))) : K.ARM.down, finger: !talkL ? -0.2 : null,
            ...(!talkL ? MOODS[sc.mood] || MOODS.neutral : MOODS.neutral), mouth: !talkL ? (ta > 0.5 ? 'o' : 'smile') : 'flat', look: -1 });
          bubble(talkL ? 820 : 1100, 170, up(sc.label || '...', 40), seg(lt, 0.15, 0.45), talkL ? -150 : 150);
        } });
        cue(st + 0.2, 'pop', { gain: 0.5 });
        break;
      }
      case 'prop': {           // one big object spotlighted, tag label pops on key
        add({ ...base, zoom: 0.1, draw(lt, d, t) {
          plain(ch, t);
          ctx.save(); ctx.globalAlpha = 0.09; circle(960, 440, 330 + Math.sin(lt * 3) * 10, C.white); ctx.restore();
          K.prop(P, 960, 440 + Math.sin(lt * 2.2) * 16, 3.6 * eob(seg(lt, 0, 0.45)), Math.sin(lt * 1.4) * 0.08, { cracked: sc.crack && lt > key ? clamp((lt - key) * 4) : 0 });
          if (sc.label) K.tag(up(sc.label, 18), 1480, 200, 1150, 380, 54, pop(lt));
        } });
        cue(st + 0.1, 'pop', { gain: 0.5 }); if (sc.label) cue(st + key, 'pop');
        break;
      }
      case 'number': {         // one huge value pops on key, label pill under it, prop on the side
        add({ ...base, zoom: 0.1, draw(lt, d, t) {
          plain(ch, t);
          if (sc.prop) K.prop(P, 360, 440 + Math.sin(lt * 2) * 12, 2.6 * eob(seg(lt, 0, 0.4)), Math.sin(lt * 2) * 0.1);
          const cx = sc.prop ? 1100 : 960;
          if (lt > key) bigText(up(sc.big || '?', 10), cx, 400, 260, C.yellow, -0.03, eob(seg(lt, key, key + 0.22)));
          if (sc.label) K.pill(up(sc.label, 24), cx, 640, 54, C.white, C.ink, pop(lt, key + 0.15));
        } });
        cue(st + key, 'pop'); cue(st + key + 0.15, 'thud', { gain: 0.4 });
        break;
      }
      case 'versus': {         // two sides; on key the left gets a red X, the right a check
        add({ ...base, draw(lt, d, t) {
          room16(ch, t); ctx.save(); ctx.globalAlpha = 0.55; fillAll(C.white); ctx.restore();
          const inL = eob(seg(lt, 0, 0.35)), inR = eob(seg(lt, 0.15, 0.5));
          card(lerp(-400, 560, inL), 400, 600, 520); card(lerp(2300, 1360, inR), 400, 600, 520);
          K.prop(P, lerp(-400, 560, inL), 360, 2.6); K.prop(P2, lerp(2300, 1360, inR), 360, 2.6);
          bigText('VS', 960, 400, 110, C.red, 0, inR);
          K.pill(up(sc.label || 'BEFORE', 16), lerp(-400, 560, inL), 580, 48, C.ink, C.white, inL); K.pill(up(sc.label2 || 'AFTER', 16), lerp(2300, 1360, inR), 580, 48, C.ink, C.white, inR);
          if (lt > key) { const p = seg(lt, key, key + 0.2); K.redX(560, 380, lerp(0.8, 0.45, eo(p)), clamp(p * 3)); K.check(1360, 200, 0.35, clamp(p * 3)); }
        } });
        cue(st + 0.3, 'thud', { gain: 0.5 }); cue(st + key, 'slam', { gain: 0.5 });
        break;
      }
      case 'chart': {          // bar chart grows; effect 'down' = last bar crashes red; label on top
        const vals = (Array.isArray(sc.values) && sc.values.length >= 2 ? sc.values : [3, 5, 8]).slice(0, 6).map((v) => Math.max(0, +v || 0));
        const mx = Math.max(...vals, 1), down = sc.effect === 'down';
        add({ ...base, draw(lt, d, t) {
          plain(ch, t);
          card(960, 440, 1300, 640);
          const nb = vals.length, bw = Math.min(170, 900 / nb), gap = (1100 - bw * nb) / (nb + 1);
          line([[330, 700], [1600, 700]], C.ink, 8);
          vals.forEach((v, k) => {
            const g = eio(seg(lt, 0.1 + k * 0.25, 0.45 + k * 0.25 + (k === nb - 1 ? key * 0.4 : 0)));
            const h = 440 * v / mx * g, x = 410 + gap + k * (bw + gap);
            rr(x, 700 - h, bw, h, [16, 16, 0, 0]); ctx.fillStyle = k === nb - 1 ? (down ? C.red : C.leaf) : '#4FA3E8'; ctx.fill();
          });
          const lx = 410 + gap + (nb - 1) * (bw + gap) + bw / 2;
          K.arrow(lx + 40, down ? 330 : 250, 260, down ? 0.9 : -0.9, pop(lt) * 0.9);
          if (sc.label) K.pill(up(sc.label, 24), 960, 190, 52, C.ink, C.white, pop(lt, 0.15));
        } });
        vals.forEach((v, k) => cue(st + 0.2 + k * 0.25, 'tock', { gain: 0.4 })); cue(st + key, down ? 'slam' : 'pop', { gain: 0.5 });
        break;
      }
      case 'money': {          // stack of coins grows (effect up) or melts away (effect down); label = amount
        const downM = sc.effect === 'down';
        add({ ...base, draw(lt, d, t) {
          room16(ch, t);
          const g = eio(seg(lt, 0.1, Math.max(0.5, key + 0.3))), nC = Math.round(downM ? lerp(14, 2, g) : lerp(2, 14, g));
          for (let k = 0; k < nC; k++) for (const sx of [760, 960, 1160]) { if (sx !== 960 && k > nC - 4) continue; ell(sx, 760 - k * 34, 110, 30, '#B8892A'); ell(sx, 752 - k * 34, 110, 30, '#F2C14E'); }
          if (downM) K.arrow(1500, 420, 300, Math.PI / 2, 0.85 * pop(lt)); else K.arrow(1500, 420, 300, -Math.PI / 2, 0.85 * pop(lt));
          if (sc.label && pop(lt) > 0) { card(960, 190, 760, 190, downM ? '#FBD5D9' : C.white); bigText(up(sc.label, 14), 960, 190, 110, downM ? C.red : C.leaf, -0.02, pop(lt)); }
        } });
        cue(st + 0.15, 'sparkle', { gain: 0.4 }); cue(st + key, 'pop');
        break;
      }
      case 'timer': {          // stopwatch spinning through labels (time passing); optional prop zips out on key
        const labs = (sc.labels && sc.labels.length ? sc.labels : ['DAY 1', 'DAY 30', 'DAY 90']).slice(0, 4).map((x) => up(x, 14));
        add({ ...base, draw(lt, d, t) {
          plain(ch, t);
          K.stopwatch(620, 470, 1.05, lt * 10);
          const j = Math.min(labs.length - 1, Math.floor(lt / (Math.max(0.6, d) / labs.length)));
          K.pill(labs[j], 1340, 420, 84, C.yellow, C.ink, lt < 0.25 ? eob(seg(lt, 0, 0.25)) : 1);
          if (sc.prop) K.prop(P, 1340, 640, 1.6, Math.sin(lt * 3) * 0.1);
        } });
        for (let j = 1; j < labs.length; j++) cue(st + j * d0 / labs.length, 'tock');
        break;
      }
      case 'calendar':         // a date / year card drops in
      case 'myth': {           // the same card, then a red X slams on it (a popular belief that is FALSE)
        const myth = sc.type === 'myth';
        add({ ...base, draw(lt, d, t) {
          room16(ch, t);
          const shake = myth && lt > key ? Math.sin(lt * 90) * 18 * Math.max(0, 1 - (lt - key) * 4) : 0;
          ctx.save(); ctx.translate(shake, 0);
          const drop = eob(seg(lt, 0, 0.45));
          K.calendar(960, lerp(-500, 450, drop), 0.82, up(sc.big || '?', 5), up(sc.small || '', 10), lerp(-0.25, -0.04, drop));
          if (myth && lt > key) { const p = seg(lt, key, key + 0.2); K.redX(960, 450, lerp(1.5, 0.85, eo(p)), clamp(p * 3)); }
          if (sc.label && !myth) K.pill(up(sc.label, 20), 1500, 300, 50, C.ink, C.white, pop(lt));
          ctx.restore();
        } });
        cue(st + 0.4, 'thud'); if (myth) cue(st + key + 0.05, 'slam');
        break;
      }
      case 'danger': {         // prop in a pulsing red ring, warning sign, red label on key
        add({ ...base, draw(lt, d, t) {
          plain(ch, t);
          const pr = Math.sin(lt * 7) * 0.5 + 0.5;
          ctx.save(); ctx.beginPath(); ctx.arc(1000, 440, 280 + pr * 26, 0, 7); ctx.strokeStyle = C.red; ctx.globalAlpha = (0.3 + 0.5 * pr) * clamp(lt * 4); ctx.lineWidth = 18; ctx.stroke(); ctx.restore();
          K.prop(P, 1000, 440, 3.0, 0, { cracked: sc.crack ? 1 : 0 });
          K.warning(420, 400, eob(seg(lt, 0.1, 0.4)) * 1.1);
          if (sc.label) K.pill(up(sc.label, 18), 1000, 790, 58, C.red, C.white, pop(lt));
        } });
        cue(st + 0.15, 'alarm', { dur: Math.min(1.5, d0 - 0.2) }); cue(st + key, 'pop');
        break;
      }
      case 'travel': {         // prop flies across the screen along a dotted path; pill label on key
        add({ ...base, draw(lt, d, t) {
          room16(ch, t); ctx.save(); ctx.globalAlpha = 0.5; fillAll(C.white); ctx.restore();
          ctx.save(); ctx.setLineDash([24, 26]); ctx.beginPath(); ctx.moveTo(220, 620); ctx.quadraticCurveTo(960, 120, 1700, 560); ctx.strokeStyle = C.ink; ctx.lineWidth = 8; ctx.globalAlpha = 0.5; ctx.stroke(); ctx.restore();
          const p = eio(seg(lt, 0.05, d)), x = lerp(220, 1700, p), y = (1 - p) * (1 - p) * 620 + 2 * (1 - p) * p * 120 + p * p * 560;
          K.prop(P, x, y - 30, 2.0, (p - 0.5) * 0.8); K.speedLines(x - 110, y - 30, 0.7);
          if (sc.prop2) K.prop(P2, 1700, 600, 1.8);
          if (sc.label) K.pill(up(sc.label, 20), 960, 760, 56, C.ink, C.white, pop(lt));
        } });
        cue(st + 0.1, 'slide', { dur: Math.max(0.3, d0 - 0.2), gain: 0.5 }); if (sc.label) cue(st + key, 'pop');
        break;
      }
      case 'list': {           // up to 3 short items appear one by one with a check (mark 'check') or a red X ('x')
        const items = (Array.isArray(sc.items) && sc.items.length ? sc.items : [sc.label || 'STEP ONE']).slice(0, 3).map((x) => up(x, 20));
        const bad = sc.mark === 'x', step = Math.max(0.35, Math.min(1.2, (d0 - 0.4) / items.length));
        add({ ...base, draw(lt, d, t) {
          plain(ch, t);
          card(960, 430, 1240, 640);
          items.forEach((it, k) => {
            const a = eob(seg(lt, 0.15 + k * step, 0.45 + k * step)); if (a <= 0) return;
            const y = 260 + k * 170 - (items.length - 1) * 0 ; ctx.save(); ctx.translate(lerp(200, 0, clamp(a)), 0); ctx.globalAlpha = clamp(a);
            rr(430, y - 50, 100, 100, 22); ctx.fillStyle = bad ? C.red : C.leaf; ctx.fill();
            if (bad) { line([[455, y - 25], [505, y + 25]], C.white, 14); line([[505, y - 25], [455, y + 25]], C.white, 14); } else line([[452, y], [474, y + 24], [510, y - 22]], C.white, 14);
            ctx.fillStyle = C.ink; ctx.font = '900 78px Inter'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle'; ctx.fillText(it, 580, y + 4);
            ctx.restore();
          });
        } });
        items.forEach((x, k) => cue(st + 0.2 + k * step, 'pop', { gain: 0.5 }));
        break;
      }
      case 'map': {            // spinning globe, pin(s) drop; label = place name
        const two = !!sc.label2;
        add({ ...base, zoom: 0.12, draw(lt, d, t) {
          plain(ch, t);
          const pins = [{ x: 900, y: 360, a: seg(lt, 0.3, 0.6) }]; if (two) pins.push({ x: 1060, y: 520, a: seg(lt, key, key + 0.3) });
          globe(960, 440, 330, lt, pins);
          if (two && lt > key) { ctx.save(); ctx.setLineDash([18, 18]); line([[900, 300], [1060, 460]], C.yellow, 8); ctx.restore(); }
          if (sc.label) K.pill(up(sc.label, 20), 480, 230, 54, C.white, C.ink, pop(lt, 0.35));
          if (two) K.pill(up(sc.label2, 20), 1480, 640, 54, C.yellow, C.ink, pop(lt));
        } });
        cue(st + 0.4, 'plop'); if (two) cue(st + key, 'plop');
        break;
      }
      case 'quote': {          // a short line of wisdom on a paper card (label = the words, small = who said it)
        add({ ...base, zoom: 0.06, draw(lt, d, t) {
          room16(ch, t); ctx.save(); ctx.globalAlpha = 0.6; fillAll(C.ink); ctx.restore();
          const a = eob(seg(lt, 0, 0.45)); ctx.save(); ctx.translate(960, 430); ctx.scale(a, a); ctx.rotate(-0.02);
          card(0, 0, 1300, 560, '#FBF3DC');
          ctx.fillStyle = C.red; ctx.font = '900 220px Inter'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText('“', -560, -170);
          const ls = wrapText(up(sc.label || '', 60), 1100, 92).slice(0, 3);
          ctx.fillStyle = C.ink; ls.forEach((l, k) => ctx.fillText(l, 0, (k - (ls.length - 1) / 2) * 108 - 20));
          if (sc.small) { ctx.font = '900 48px Inter'; ctx.fillStyle = '#8A6A3A'; ctx.fillText('— ' + up(sc.small, 24), 0, 210); }
          ctx.restore();
        } });
        cue(st + 0.1, 'sparkle', { gain: 0.4 });
        break;
      }
      case 'xray_heart': {     // x-ray body with a beating heart; effect fast|slow; label pill
        add({ ...base, cam: [960, 480], zoom: 0.1, draw(lt, d, t) {
          K.xray(t);
          const rate = sc.effect === 'fast' ? 9 : sc.effect === 'slow' ? 3 : 5.5, beat = Math.pow(Math.max(0, Math.sin(lt * rate)), 6);
          K.man({ x: 760, y: 700, s: 0.6, xray: true, mouth: 'flat', eyes: sc.effect === 'fast' ? 'wide' : 'n', brow: 0.4 });
          K.heart(770, 610, 0.6, beat);
          if (sc.label) K.pill(up(sc.label, 16), 1420, 380, 64, sc.effect === 'fast' ? C.red : C.cyan, sc.effect === 'fast' ? C.white : C.ink, pop(lt));
        } });
        cue(st + key, 'pop');
        break;
      }
      case 'xray_brain': {     // x-ray head, glowing brain; effect 'alarm' = red flashing (stress), else calm cyan glow
        const alarm = sc.effect === 'alarm';
        add({ ...base, cam: [960, 420], zoom: 0.12, draw(lt, d, t) {
          K.xray(t);
          K.man({ x: 760, y: 820, s: 0.75, xray: true, mouth: alarm ? 'o' : 'flat', eyes: alarm ? 'wide' : 'n', brow: alarm ? 1 : 0.3 });
          const g = 0.5 + 0.5 * Math.sin(lt * (alarm ? 12 : 3));
          ctx.save(); ctx.globalAlpha = 0.35 + 0.35 * g; circle(760, 545, 120, alarm ? C.red : C.cyan); ctx.restore();
          K.prop('brain', 760, 545, 1.5 + 0.06 * g);
          if (sc.label) K.tag(up(sc.label, 16), 1400, 300, 880, 520, 60, pop(lt));
        } });
        cue(st + key, alarm ? 'alarm' : 'sparkle', { gain: 0.4, dur: 0.8 });
        break;
      }
      case 'xray_swallow': {   // x-ray body; the prop travels from the mouth down to the stomach, arriving on key
        const arrive = Math.max(0.5, key + 0.1);
        add({ ...base, cam: [960, 520], zoom: 0.12, draw(lt, d, t) {
          K.xray(t);
          const [gx, gy] = K.foodAt(eio(seg(lt, 0.1, arrive)));
          const pulse = lt > arrive ? Math.max(0, Math.sin((lt - arrive) * 8)) * Math.exp(-(lt - arrive) * 1.5) : 0;
          K.man({ x: 960, y: 720, s: 0.62, xray: true, mouth: 'o', eyes: 'wide', brow: 1, inside: [gx, gy, lt * 2], insideDraw: (x, y, r) => K.prop(P, x, y, 0.8, r), pulse });
          if (sc.label) K.pill(up(sc.label, 16), 1500, 380, 56, C.cyan, C.ink, pop(lt, arrive));
        } });
        cue(st + 0.15, 'slide', { dur: arrive - 0.15 }); cue(st + arrive, 'plop');
        break;
      }
      case 'stomach': {        // inside the stomach: the prop floats in acid; crack = red X on key, else tag label
        add({ ...base, draw(lt, d, t) {
          K.insideStomach(t);
          const bob = Math.sin(lt * 2.4) * 16;
          K.prop(P, 960, 450 + bob, 3.0, Math.sin(lt * 1.7) * 0.1);
          if (sc.crack) K.redX(960, 450 + bob, 0.5, clamp((lt - key) * 5));
          else if (sc.label) K.tag(up(sc.label, 18), 1500, 200, 1100, 380 + bob, 58, pop(lt));
        } });
        cue(st, 'bubbles', { dur: d0 }); cue(st + key, sc.crack ? 'slam' : 'pop', { gain: 0.6 });
        break;
      }
      default: {               // 'outro': hero points at camera, grins on key
        add({ ...base, cam: [960, 520], zoom: 0.1, draw(lt, d, t) {
          room16(ch, t);
          const p = eio(seg(lt, 0, 0.5));
          K.man({ x: 960, y: 760, s: 0.66, arm: K.armPose(K.ARM.down, K.ARM.point, p), finger: lt > 0.35 ? Math.sin(lt * 11) * 0.35 : 0, mouth: lt > key ? 'grin' : 'smirk', brow: 0.3, smirk: true });
          if (sc.label) K.pill(up(sc.label, 22), 960, 120, 56, C.red, C.white, pop(lt));
        } });
        cue(st + key, 'pop', { gain: 0.5 });
      }
    }
  });
  return { shots: S, cues: CUES };
}

// thumbnail: hero shocked on the left, the main object huge on the right, 2-4 words in giant type
export function drawThumb(o) {
  fillAll(o.bg || '#1E2A44');
  ctx.save(); ctx.globalAlpha = 0.18;
  for (let k = 0; k < 16; k++) { ctx.beginPath(); ctx.moveTo(1250, 600); ctx.arc(1250, 600, 1600, k * Math.PI / 8, k * Math.PI / 8 + Math.PI / 16); ctx.closePath(); ctx.fillStyle = C.white; ctx.fill(); }
  ctx.restore();
  K.prop(o.prop || 'shape', 1350, 640, 4.4, -0.08);
  K.arrow(900, 700, 300, -0.25, 1);
  K.man({ x: 430, y: 900, s: 0.85, arm: K.ARM.down, mouth: 'o', eyes: 'wide', brow: 1 });
  K.shockLines(430, 600, 230, 1);
  const ls = wrapText(String(o.text || '').toUpperCase(), 1700, 190).slice(0, 2);
  ls.forEach((l, k) => bigText(l, 960, 150 + k * 200, 190, k === ls.length - 1 ? C.yellow : C.white, -0.02));
}
