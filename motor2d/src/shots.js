// Automatic line: builds the shot list from script.json. Every line has a "scene" picked by Gemini from a fixed menu
// (SCENES below), so no per-video code is written. Scene fields: type, prop, prop2, on (the word the key moment lands
// on), label, label2, action, effect, labels, exit, crack, big, small, mood.
import { ctx, C, W, H, clamp, lerp, seg, eo, eio, eob, rnd, bigText, rr, circle, ell, line } from './core/lib.js';
import { L, Le, Wd, T, lineWords } from './core/timing.js';
import * as K from './core/kit.js';

export const SCENE_TYPES = ['hook', 'react', 'xray_swallow', 'xray_heart', 'stomach', 'gut', 'timer', 'myth', 'danger',
  'number', 'versus', 'crunch', 'travel', 'outro', 'chart', 'stack', 'map', 'phone', 'think', 'building', 'clue'];

export function buildShots(script) {
  const S = [], CUES = [];
  const add = (o) => (S.push(o), o);
  const cue = (t, type, o = {}) => CUES.push({ t: +Math.max(0, t).toFixed(3), type, ...o });
  const cut = (i) => (i === 0 ? 0 : L(i) - 0.08);
  const bg = () => { ctx.fillStyle = C.bg; ctx.fillRect(-300, -300, W + 600, H + 600); };
  const up = (s) => String(s || '').toUpperCase().slice(0, 22);
  const n = script.lines.length;

  script.lines.forEach((ln, i) => {
    const sc = ln.scene || { type: 'react' }, st = cut(i), end = i < n - 1 ? cut(i + 1) : T.dur, d0 = end - st;
    let key; try { key = sc.on ? Wd(sc.on, i) - st : null; } catch { key = null; }
    if (key == null) { const ws = lineWords(i); key = (ws.length ? ws[Math.floor(ws.length * 0.6)].s : (L(i) + Le(i)) / 2) - st; }
    key = clamp(key, 0.15, Math.max(0.2, d0 - 0.25));
    const P = sc.prop || 'shape', P2 = sc.prop2 || 'shape';
    const pin = (x, y, r) => K.prop(P, x, y, 0.8, r);
    const base = { id: 'S' + String(i + 1).padStart(2, '0'), at: st, note: sc.type };
    if (i > 0) cue(st, 'whoosh');

    switch (sc.type) {
      case 'hook': {           // room, hero with the prop: eat (to mouth, chew, GULP) or show (holds it up), shock on key
        const eat = sc.action !== 'show';
        add({ ...base, cam: [540, 820], draw(lt) {
          K.room();
          const a = eat ? K.armPose(K.armPose(K.armPose(K.ARM.down, K.ARM.mouth, 0.5), K.ARM.mouth, eio(seg(lt, 0, 0.35))), K.ARM.down, eio(seg(lt, 0.5, 0.9)))
                        : K.armPose(K.ARM.down, K.ARM.wave, eio(seg(lt, 0, 0.4)));
          const shocked = lt > key, gone = eat && lt > 0.38;
          const shake = shocked ? Math.sin(lt * 70) * 6 * Math.max(0, 1 - (lt - key) * 2) : 0;
          K.man({ x: 540 + shake, y: 1180, s: 1.6, arm: a, holding: !gone ? (x, y) => K.prop(P, x, y + 6, 0.6, 0.2) : null,
            mouth: shocked ? 'o' : gone ? 'chew' : 'smile', chew: Math.abs(Math.sin(lt * 14)), eyes: shocked ? 'wide' : 'n', brow: shocked ? 1 : 0 });
          if (eat && lt > key - 0.3 && lt < key + 0.5) bigText('GULP!', 830, 560, 92, C.white, -0.18, eob(seg(lt, key - 0.3, key - 0.15)));
          K.shockLines(540, 625, 300, shocked ? clamp((lt - key) * 5) : 0);
        } });
        if (eat) { cue(st + 0.36, 'pop', { gain: 0.6 }); cue(st + key - 0.3, 'gulp'); }
        cue(st + key, 'boing', { gain: 0.5 });
        break;
      }
      case 'react': {          // room, hero reacts; optional big word (label) pops on key
        const mood = sc.mood || 'shock';
        add({ ...base, cam: [540, 760], zoom: 0.12, draw(lt) {
          K.room();
          const on = lt > key;
          K.man({ x: 540, y: 1260, s: 1.9, arm: mood === 'think' ? K.ARM.mouth : K.armPose(K.ARM.down, K.ARM.hip, eio(seg(lt, 0, 0.4))),
            mouth: mood === 'smirk' ? 'smirk' : mood === 'think' ? 'flat' : on ? 'o' : 'flat', smirk: mood === 'smirk', eyes: mood === 'shock' && on ? 'wide' : 'n',
            brow: on ? 1 : 0.3, look: mood === 'think' ? Math.sin(lt * 2) : 0, holding: sc.prop && mood !== 'think' ? (x, y) => K.prop(P, x, y, 0.6) : null });
          if (sc.label && on) bigText(up(sc.label), 540, 300, 110, C.yellow, -0.06, eob(seg(lt, key, key + 0.15)));
          if (mood === 'shock') K.shockLines(540, 560, 360, on ? clamp((lt - key) * 5) : 0);
        } });
        cue(st + key, sc.label ? 'pop' : 'boing', { gain: 0.6 });
        break;
      }
      case 'xray_swallow': {   // x-ray body, prop travels mouth -> stomach, arriving on key
        const arrive = Math.max(0.5, key + 0.1);
        add({ ...base, cam: [540, 1050], zoom: 0.3, draw(lt, d, t) {
          K.xray(t);
          const [gx, gy] = K.foodAt(eio(seg(lt, 0.1, arrive)));
          const pulse = lt > arrive ? Math.max(0, Math.sin((lt - arrive) * 8)) * Math.exp(-(lt - arrive) * 1.5) : 0;
          K.man({ x: 540, y: 1120, s: 1.5, xray: true, mouth: 'o', eyes: 'wide', brow: 1, inside: [gx, gy, lt * 2], insideDraw: pin, pulse });
        } });
        cue(st + 0.15, 'slide', { dur: arrive - 0.15 }); cue(st + arrive, 'plop');
        break;
      }
      case 'xray_heart': {     // x-ray body, big beating heart, label pill on key
        add({ ...base, cam: [540, 800], zoom: 0.15, draw(lt, d, t) {
          K.xray(t);
          const rate = sc.effect === 'fast' ? 9 : sc.effect === 'slow' ? 3 : 5.5, beat = Math.pow(Math.max(0, Math.sin(lt * rate)), 6);
          K.man({ x: 540, y: 1180, s: 1.5, xray: true, mouth: 'flat', eyes: 'n', brow: 0.4 });
          K.heart(560, 880, 1.2, beat);
          if (sc.label) K.pill(up(sc.label), 540, 360, 64, sc.effect === 'fast' ? C.red : C.ink, C.white, lt > key ? eob(seg(lt, key, key + 0.3)) : 0);
        } });
        cue(st + key, 'pop');
        break;
      }
      case 'stomach': {        // inside the stomach: prop bobs; effect acid|dissolve|none; red X (crack) or tag on key
        add({ ...base, cam: [540, 880], draw(lt, d, t) {
          K.insideStomach(t);
          const bob = Math.sin(lt * 2.4) * 16;
          let sc2 = 3.4;
          if (sc.effect === 'dissolve') sc2 *= lerp(1, 0.35, eio(seg(lt, key, d)));
          K.prop(P, 540, 840 + bob, sc2, Math.sin(lt * 1.7) * 0.1);
          if (sc.effect === 'acid' || sc.effect === 'dissolve') { ctx.save(); ctx.globalAlpha = clamp(lt * 3);
            for (let k = 0; k < 10; k++) { const an = k / 10 * Math.PI * 2 + lt, r1 = 200 + Math.sin(lt * 12 + k) * 12;
              ctx.strokeStyle = C.yellow; ctx.lineWidth = 10; ctx.lineCap = 'round'; ctx.beginPath();
              ctx.moveTo(540 + Math.cos(an) * r1, 840 + bob + Math.sin(an) * r1 * 1.1); ctx.lineTo(540 + Math.cos(an) * (r1 + 45), 840 + bob + Math.sin(an) * (r1 + 45) * 1.1); ctx.stroke(); }
            ctx.restore(); }
          if (sc.crack) K.redX(540, 840 + bob, 0.55, clamp((lt - key) * 5) * clamp((d - 0.1 - lt) * 5));
          else if (sc.label) K.tag(up(sc.label), 540, 400, 540, 680 + bob, 64, lt > key ? eob(seg(lt, key, key + 0.3)) : 0);
        } });
        cue(st, 'bubbles', { dur: d0 }); if (sc.effect === 'acid' || sc.effect === 'dissolve') cue(st + 0.2, 'sizzle', { dur: 0.9 });
        cue(st + key, sc.crack ? 'slam' : 'pop', { gain: sc.crack ? 0.5 : 0.8 });
        break;
      }
      case 'gut': {            // prop travels the whole x-ray intestine
        const gut = K.makeGut();
        add({ ...base, cam: [540, 760], draw(lt, d, t) {
          K.xray(t); gut.draw();
          const u = eio(seg(lt, 0.05, d)), [x, y, a] = gut.at(u);
          ctx.save(); ctx.globalAlpha = 0.35; for (let k = 1; k < 6; k++) { const q = gut.at(Math.max(0, u - k * 0.012)); ctx.beginPath(); ctx.arc(q[0], q[1], 10 - k, 0, 7); ctx.fillStyle = C.cyan; ctx.fill(); } ctx.restore();
          K.prop(P, x, y, 1.3, a);
        } });
        cue(st + 0.1, 'slide', { dur: d0 - 0.2, gain: 0.6 });
        break;
      }
      case 'timer': {          // stopwatch spins through labels (e.g. DAY 1, DAY 2); optional prop zips out on key
        const labs = (sc.labels && sc.labels.length ? sc.labels : ['DAY 1', 'DAY 2', 'DAY 3']).slice(0, 4).map(up);
        const shrink = sc.exit ? Math.max(0.5, key - 0.35) : d0;
        add({ ...base, cam: [540, 760], draw(lt) {
          bg();
          const k = sc.exit ? eio(seg(lt, shrink, shrink + 0.3)) : 0;
          K.stopwatch(lerp(540, 250, k), lerp(720, 560, k), lerp(1, 0.55, k), lt * 14);
          const j = Math.min(labs.length - 1, Math.floor(lt / (shrink / labs.length)));
          K.pill(labs[j], lerp(540, 250, k), lerp(1130, 820, k), lerp(70, 48, k), C.ink, C.white, lt < 0.25 ? eob(seg(lt, 0, 0.25)) : 1);
          if (sc.exit && lt > key) { const p = seg(lt, key, key + 0.6), gx = lerp(380, 1300, eio(p)); K.prop(P, gx, 1010, 1.6); K.speedLines(gx - 60, 1010, 1 - p * 0.6); }
        } });
        for (let j = 1; j < labs.length; j++) cue(st + j * shrink / labs.length, 'tock');
        if (sc.exit) cue(st + key, 'zip');
        break;
      }
      case 'myth': {           // calendar card (big + small) drops, red X slams on key
        add({ ...base, cam: [540, 800], draw(lt) {
          bg();
          const shake = lt > key ? Math.sin(lt * 90) * 18 * Math.max(0, 1 - (lt - key) * 4) : 0;
          ctx.save(); ctx.translate(shake, 0);
          const drop = eob(seg(lt, 0, 0.45));
          K.calendar(540, lerp(-400, 780, drop), 1, up(sc.big || '?').slice(0, 4), up(sc.small || 'MYTH').slice(0, 9), lerp(-0.25, -0.04, drop));
          if (lt > key) { const p = seg(lt, key, key + 0.2); K.redX(540, 780, lerp(1.9, 1, eo(p)), clamp(p * 3)); }
          ctx.restore();
        } });
        cue(st + 0.4, 'thud'); cue(st + key + 0.05, 'slam');
        break;
      }
      case 'danger': {         // prop (cracked if crack) in a red pulsing ring, warning sign, red label on key
        add({ ...base, cam: [540, 820], draw(lt) {
          bg();
          const pr = Math.sin(lt * 7) * 0.5 + 0.5;
          ctx.save(); ctx.beginPath(); ctx.arc(540, 860, 260 + pr * 30, 0, 7); ctx.strokeStyle = C.red; ctx.globalAlpha = (0.3 + 0.5 * pr) * clamp(lt * 4); ctx.lineWidth = 18; ctx.stroke(); ctx.restore();
          K.prop(P, 540, 860, 3.0, 0, { cracked: sc.crack ? 1 : 0 });
          K.warning(540, 420, eob(seg(lt, 0.1, 0.4)) * 0.9);
          if (sc.label) K.pill(up(sc.label), 540, 1150, 70, C.red, C.white, lt > key ? eob(seg(lt, key, key + 0.3)) : 0);
        } });
        cue(st + 0.15, 'alarm', { dur: d0 - 0.2 }); cue(st + key, 'pop');
        break;
      }
      case 'number': {         // one huge number/value (big) pops on key, pill (label) under it, small prop above
        add({ ...base, cam: [540, 780], zoom: 0.1, draw(lt) {
          bg();
          if (sc.prop) K.prop(P, 540, 420, 2.2, Math.sin(lt * 2) * 0.1);
          if (lt > key) bigText(up(sc.big || '?').slice(0, 9), 540, 800, 250, C.yellow, -0.04, eob(seg(lt, key, key + 0.2)));
          if (sc.label) K.pill(up(sc.label), 540, 1060, 60, C.ink, C.white, lt > key + 0.15 ? eob(seg(lt, key + 0.15, key + 0.45)) : 0);
        } });
        cue(st + key, 'pop'); cue(st + key + 0.15, 'thud', { gain: 0.5 });
        break;
      }
      case 'versus': {         // two props side by side with labels; on key, red X on the left, check on the right
        add({ ...base, cam: [540, 820], draw(lt) {
          bg();
          const inL = eob(seg(lt, 0, 0.35)), inR = eob(seg(lt, 0.15, 0.5));
          K.prop(P, lerp(-200, 290, inL), 780, 3); K.prop(P2, lerp(1280, 790, inR), 780, 3);
          bigText('VS', 540, 780, 90, C.white, 0, inR);
          K.pill(up(sc.label || 'MYTH'), 290, 1060, 48, C.ink, C.white, inL); K.pill(up(sc.label2 || 'TRUTH'), 790, 1060, 48, C.ink, C.white, inR);
          if (lt > key) { const p = seg(lt, key, key + 0.2); K.redX(290, 780, lerp(0.9, 0.5, eo(p)), clamp(p * 3)); K.check(790, 560, 0.4, clamp(p * 3)); }
        } });
        cue(st + 0.3, 'thud', { gain: 0.6 }); cue(st + key, 'slam', { gain: 0.6 });
        break;
      }
      case 'crunch': {         // teeth bite 3 props; they crack (pits) / squash on the bites
        const hits = [key - 0.55, key, key + 0.45].map((h) => clamp(h, 0.2, d0 - 0.2));
        add({ ...base, cam: [540, 780], draw(lt) {
          bg();
          let gap = 1; for (const h of hits) { const p = seg(lt, h - 0.18, h + 0.22); if (p > 0 && p < 1) gap = Math.min(gap, Math.abs(p * 2 - 1)); }
          const g = eio(gap);
          ctx.fillStyle = C.pink; ctx.fillRect(-300, -300, W + 600, lerp(470, 300, g) + 300); ctx.fillRect(-300, lerp(1090, 1260, g), W + 600, 900);
          hits.forEach((h, k) => { const c = eob(seg(lt, h, h + 0.25)); K.prop(P, 260 + k * 280, 780, 1.9, (k - 1) * 0.3, { cracked: c }); });
          K.teethRow(lerp(620, 470, g), -1); K.teethRow(lerp(940, 1090, g), 1);
          for (const h of hits) if (lt > h && lt < h + 0.45) bigText(up(sc.label || 'CRUNCH!'), 540, 260, 110, C.yellow, -0.08, eob(seg(lt, h, h + 0.12)));
        } });
        for (const h of hits) cue(st + h, 'thud', { gain: 0.8 });
        break;
      }
      case 'travel': {         // prop flies across on an arrow with speed lines; pill label on key
        add({ ...base, cam: [540, 800], draw(lt, d) {
          bg();
          const p = eio(seg(lt, 0.05, d)), x = lerp(180, 900, p), y = 800 + Math.sin(p * Math.PI) * -160;
          K.arrow(540, 1000, 700, 0, 0.9 * clamp(lt * 4));
          K.prop(P, x, y, 2.0, p * 3); K.speedLines(x - 90, y, 0.8);
          if (sc.label) K.pill(up(sc.label), 540, 380, 64, C.ink, C.white, lt > key ? eob(seg(lt, key, key + 0.3)) : 0);
        } });
        cue(st + 0.1, 'slide', { dur: d0 - 0.2, gain: 0.6 }); if (sc.label) cue(st + key, 'pop');
        break;
      }
      case 'chart': {          // bars grow (values); effect 'down' = the last bar crashes red; big value + label on key
        const vals = (Array.isArray(sc.values) && sc.values.length >= 2 ? sc.values : [30, 55, 80, sc.effect === 'down' ? 15 : 100]).slice(0, 5).map((v) => Math.max(1, +v || 1));
        const mx = Math.max(...vals), nb = vals.length, bw = 600 / nb;
        add({ ...base, cam: [540, 820], draw(lt) {
          bg();
          line([[180, 1150], [900, 1150]], C.ink, 10); line([[200, 360], [200, 1150]], C.ink, 10);
          vals.forEach((v, k) => {
            const last = k === nb - 1, grow = eob(seg(lt, 0.1 + k * 0.15, 0.45 + k * 0.15));
            let h = v / mx * 700 * grow; const crash = last && sc.effect === 'down' && lt > key;
            const col = last ? (sc.effect === 'down' ? C.red : C.yellow) : C.cyan;
            rr(240 + k * bw + 14, 1150 - h, bw - 28, h, [12, 12, 0, 0]); ctx.fillStyle = col; ctx.fill(); ctx.lineWidth = 6; ctx.strokeStyle = C.ink; ctx.stroke();
            if (crash) K.arrow(240 + k * bw + bw / 2, 1150 - h - 140, 220, Math.PI / 2, clamp((lt - key) * 5));
          });
          if (sc.big && lt > key) bigText(up(sc.big).slice(0, 9), 540, 260, 150, C.yellow, -0.05, eob(seg(lt, key, key + 0.2)));
          if (sc.label) K.pill(up(sc.label), 540, 420, 52, C.ink, C.white, lt > key ? eob(seg(lt, key, key + 0.3)) : 0);
        } });
        cue(st + 0.1, 'slide', { dur: 0.6, gain: 0.5 }); cue(st + key, sc.effect === 'down' ? 'slam' : 'pop', { gain: 0.7 });
        break;
      }
      case 'stack': {          // copies of the prop pile up; big number + label on key
        const N = 14;
        add({ ...base, cam: [540, 900], zoom: 0.12, draw(lt, d) {
          bg();
          const step = Math.max(0.05, Math.min(0.12, (key - 0.1) / N));
          for (let k = 0; k < N; k++) { const p = seg(lt, k * step, k * step + 0.35); if (p <= 0) continue;
            const tx = 540 + (rnd(k) - 0.5) * 360, ty = 1120 - Math.floor(k / 4) * 70 - rnd(k + 3) * 20;
            K.prop(P, lerp(tx, tx, p), lerp(-120, ty, eob(p)), 1.5, (rnd(k + 7) - 0.5) * 0.8); }
          if (sc.big && lt > key) bigText(up(sc.big).slice(0, 9), 540, 420, 190, C.yellow, -0.05, eob(seg(lt, key, key + 0.2)));
          if (sc.label) K.pill(up(sc.label), 540, 600, 56, C.ink, C.white, lt > key + 0.1 ? eob(seg(lt, key + 0.1, key + 0.4)) : 0);
        } });
        for (let k = 0; k < 6; k++) cue(st + k * 0.12 + 0.3, 'thud', { gain: 0.35 }); cue(st + key, 'pop');
        break;
      }
      case 'map': {            // paper map: pin drops (where), route to a second point, gold date ribbon (big) / label
        const spots = { north: [380, 520], south: [400, 1050], east: [820, 720], west: [250, 700], center: [560, 760], island: [820, 1110] };
        const A = spots[sc.where] || spots.center, B = spots[sc.to] || null;
        add({ ...base, cam: A, zoom: 0.25, draw(lt, d, t) {
          K.paperMap(t);
          if (B) K.route(A[0], A[1], B[0], B[1], eio(seg(lt, 0.2, Math.max(0.5, key))));
          K.pin(A[0], A[1], 1.2, eob(seg(lt, 0.05, 0.4)));
          if (B && lt > key) K.pin(B[0], B[1], 1.2, eob(seg(lt, key, key + 0.3)));
          if (sc.prop) K.prop(P, A[0] + 150, A[1] - 120, 1.4, Math.sin(lt * 2) * 0.1);
          if (sc.big) K.ribbon(up(sc.big).slice(0, 10), 540, 300, lt > key ? eob(seg(lt, key, key + 0.3)) : 0);
          if (sc.label) K.pill(up(sc.label), 540, 430, 56, '#A3202F', C.white, lt > key ? eob(seg(lt, key, key + 0.3)) : 0);
        } });
        cue(st + 0.35, 'thud', { gain: 0.6 }); if (B) cue(st + 0.2, 'slide', { dur: Math.max(0.3, key - 0.2), gain: 0.5 }); cue(st + key, 'pop');
        break;
      }
      case 'phone': {          // a phone with chat messages (labels); the last one turns red with a warning on key
        const msgs = (sc.labels && sc.labels.length ? sc.labels : ['HEY!', 'URGENT', 'SEND IT NOW']).slice(0, 3).map((m) => String(m).slice(0, 18));
        add({ ...base, cam: [540, 820], zoom: 0.1, draw(lt) {
          bg();
          rr(250, 300, 580, 980, 60); ctx.fillStyle = '#1E2A44'; ctx.fill(); rr(280, 360, 520, 860, 30); ctx.fillStyle = '#DDE7F0'; ctx.fill();
          msgs.forEach((m, k) => { const t0 = 0.15 + k * Math.max(0.3, (key - 0.15) / msgs.length); K.bubble(m, k % 2 ? 780 : 300, 470 + k * 150, k % 2 === 1, eob(seg(lt, t0, t0 + 0.25)), k === msgs.length - 1 && lt > key); });
          K.warning(540, 1060, lt > key ? eob(seg(lt, key, key + 0.3)) * 0.7 : 0);
          if (sc.label) K.pill(up(sc.label), 540, 220, 56, C.red, C.white, lt > key ? eob(seg(lt, key, key + 0.3)) : 0);
        } });
        msgs.forEach((m, k) => cue(st + 0.15 + k * Math.max(0.3, (key - 0.15) / msgs.length), 'pop', { gain: 0.5 })); cue(st + key, 'alarm', { dur: 0.8 });
        break;
      }
      case 'think': {          // room, hero thinking, thought cloud with the prop and/or a short label
        add({ ...base, cam: [540, 700], zoom: 0.12, draw(lt) {
          K.room();
          K.man({ x: 420, y: 1350, s: 1.6, arm: K.ARM.mouth, mouth: lt > key ? (sc.mood === 'smirk' ? 'smirk' : 'o') : 'flat', smirk: sc.mood === 'smirk', eyes: 'n', brow: lt > key ? 1 : 0.4, look: 0.6 });
          const a = eob(seg(lt, 0.1, 0.45));
          for (const [x, y, r] of [[600, 720, 18], [650, 650, 28]]) { circle(x, y, (r + 6) * a, C.ink); circle(x, y, r * a, C.white); }
          K.cloud(720, 430, 1.2, a);
          if (sc.prop) K.prop(P, 720, sc.label ? 380 : 430, 1.5, Math.sin(lt * 3) * 0.15);
          if (sc.label && lt > key) bigText(up(sc.label).slice(0, 12), 720, sc.prop ? 520 : 430, 64, C.yellow, -0.04, eob(seg(lt, key, key + 0.2)));
        } });
        cue(st + 0.2, 'sparkle', { dur: 0.6 }); cue(st + key, 'pop');
        break;
      }
      case 'building': {       // a tower (company / structure) rises floor by floor; effect 'fall' = it cracks and tips over on key
        const floors = 9, fall = sc.effect === 'fall';
        add({ ...base, cam: [540, 800], draw(lt, d) {
          bg(); ctx.fillStyle = C.floor; ctx.fillRect(-300, 1250, W + 600, 900);
          const shown = Math.min(floors, Math.floor(eio(seg(lt, 0, Math.max(0.4, key - 0.1))) * floors) + 1);
          const tip = fall && lt > key ? eio(seg(lt, key, key + 0.8)) : 0;
          ctx.save(); ctx.translate(540, 1250); ctx.rotate(tip * 0.5); ctx.translate(-540, -1250);
          for (let k = 0; k < shown; k++) { const y = 1250 - (k + 1) * 90; rr(370, y, 340, 88, 4); ctx.fillStyle = k % 2 ? '#5C6B82' : '#6A7A92'; ctx.fill(); for (let w = 0; w < 4; w++) { rr(392 + w * 80, y + 22, 50, 44, 4); ctx.fillStyle = tip > 0 ? '#F29AA7' : C.yellow; ctx.fill(); } }
          if (sc.label) K.pill(up(sc.label), 540, 1250 - shown * 90 - 60, 50, C.ink, C.white, eob(seg(lt, 0.2, 0.5)));
          ctx.restore();
          if (tip > 0) { line([[540, 700], [500, 820], [570, 900], [520, 1020]], C.red, 12); K.burst(540, 1000, 2, 1 - tip); }
          else if (!fall && lt > key) K.arrow(860, 700, 360, -Math.PI / 2, clamp((lt - key) * 5));
        } });
        cue(st + 0.1, 'slide', { dur: Math.max(0.3, key - 0.2), gain: 0.4 }); cue(st + key, fall ? 'slam' : 'pop');
        break;
      }
      case 'clue': {           // mystery: dark room, spotlight on the prop (the clue), magnifier slides in, tag label on key
        add({ ...base, cam: [540, 820], zoom: 0.2, draw(lt) {
          ctx.fillStyle = '#1E2230'; ctx.fillRect(-300, -300, W + 600, H + 600);
          ctx.save(); ctx.globalAlpha = 0.9; ell(540, 860, 330, 300, '#3A4058'); ctx.restore(); ell(540, 860, 260, 230, '#4A5170');
          K.prop(P, 540, 860, 2.6, Math.sin(lt * 1.5) * 0.06);
          const m = eio(seg(lt, 0.2, Math.max(0.5, key)));
          K.prop('magnifier', lerp(1250, 640, m), lerp(400, 760, m), 2.4);
          if (sc.label) K.tag(up(sc.label), 540, 380, 540, 700, 60, lt > key ? eob(seg(lt, key, key + 0.3)) : 0);
          if (!sc.label && lt > key) K.prop('question', 820, 420, 2, 0.1);
        } });
        cue(st + 0.2, 'slide', { dur: Math.max(0.3, key - 0.2), gain: 0.5 }); cue(st + key, 'pop');
        break;
      }
      default: {               // 'outro: hero wags a finger at camera, grin on key, optional prop flies out
        add({ ...base, cam: [540, 760], draw(lt) {
          K.room();
          const p = eio(seg(lt, 0, 0.5));
          K.man({ x: 540, y: 1290, s: 2.0, arm: K.armPose(K.ARM.down, K.ARM.point, p), finger: lt > 0.35 ? Math.sin(lt * 11) * 0.35 : 0, mouth: lt > key ? 'grin' : 'smirk', brow: 0.3, smirk: true });
          if (sc.exit && lt > key) { const q = seg(lt, key + 0.1, key + 1.3); K.prop(P, lerp(560, 1150, eo(q)), lerp(800, 560, eo(q)) + q * q * 250, 1.2, q * 9); }
        } });
        cue(st + key, sc.exit ? 'zip' : 'pop', { gain: 0.6 });
      }
    }
  });
  return { shots: S, cues: CUES };
}
