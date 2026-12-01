"""Motor "toon" v2 (channel 1): marionete 2D vetorial no estilo "stickman cartoon" (cabeca grande,
contorno grosso, olhos com brilho, bone com volume) sobre fundo ilustrado, com:
 - mundo com linha de chao: bonecos em pe no chao, com sombra, camera aproxima cenario + bonecos juntos
 - cortes rapidos automaticos (1-1,5 s): aberto / close de quem fala / close de quem reage
 - voz edge-tts, boca pela amplitude, piscadas, bracos com transicao suave
 - objetos na mao (tigela, dinheiro), contador de dinheiro, legenda amarela, whoosh/pop nos cortes
So CPU (PIL + PyAV + numpy + edge-tts). uso: toon.py roteiro.json saida.mp4
"""
import asyncio, io, json, math, os, random, sys
import av
try:
    import edge_tts
except ImportError:
    edge_tts = None
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS, SR = 1080, 1920, 30, 48000
SS = 2
FEET = 5.0  # pes abaixo do centro da cabeca, em R
_HERE = os.path.dirname(os.path.abspath(__file__))
FONT_CAP = os.environ.get("TOON_FONT", os.path.join(_HERE, "fonts", "Anton-Regular.ttf"))
FONT_HAT = os.environ.get("TOON_FONT_HAT", os.path.join(_HERE, "fonts", "Montserrat.ttf"))
LIP_SYNC = False  # the owner (2026-11-30): boca mexendo ficou estranha; boca so muda com a expressao
K = (22, 22, 26)
_fc = {}


def font(path, size):
    key = (path, int(size))
    if key not in _fc:
        f = ImageFont.truetype(path, int(size))
        if "Montserrat" in path:
            try:
                f.set_variation_by_name("ExtraBold")
            except Exception:
                pass
        _fc[key] = f
    return _fc[key]


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c[:3])


EXPR = {
    "normal": dict(eyes="dot", brow=(0, 0), mouth="smile_s"),
    "smile": dict(eyes="dot", brow=(-.03, -.03), mouth="smile"),
    "happy": dict(eyes="happy", brow=(-.05, -.03), mouth="grin"),
    "angry": dict(eyes="dot", brow=(.13, -.06), mouth="frown"),
    "shout": dict(eyes="dot", brow=(.15, -.07), mouth="shout"),
    "shock": dict(eyes="wide", brow=(-.12, -.12), mouth="o"),
    "sad": dict(eyes="dot", brow=(-.1, .07), mouth="frown", gaze=(0, .4)),
    "smug": dict(eyes="lid", brow=(.04, -.06), mouth="smirk", gaze=(.5, 0)),
    "think": dict(eyes="dot", brow=(-.08, .03), mouth="flat", gaze=(.5, -.6)),
    "doubt": dict(eyes="lid", brow=(.08, -.1), mouth="flat", gaze=(.5, 0)),
    "love": dict(eyes="sparkle", brow=(-.05, -.04), mouth="smile"),
}
# (cotovelo, mao) do braco da FRENTE (F, lado +x) e de TRAS (B), em R; ombro em (0, 1.3)
POSES = {
    "down": {"F": [(.42, 2.0), (.62, 2.75)], "B": [(-.42, 2.0), (-.62, 2.75)]},
    "open": {"F": [(.9, .95), (1.75, .55)], "B": [(-.9, .95), (-1.75, .55)]},
    "hips": {"F": [(.85, 2.05), (.18, 2.8)], "B": [(-.85, 2.05), (-.18, 2.8)]},
    "wave": {"F": [(.95, .95), (1.25, .1)], "B": [(-.42, 2.0), (-.62, 2.75)]},
    "point": {"F": [(.9, 1.25), (1.8, 1.1)], "B": [(-.42, 2.0), (-.62, 2.75)]},
    "think": {"F": [(.95, 1.9), (.72, .88)], "B": [(-.5, 2.1), (.05, 2.2)]},
    "cheer": {"F": [(.8, .55), (1.1, -.35)], "B": [(-.8, .55), (-1.1, -.35)]},
    "shrug": {"F": [(.85, 1.75), (1.35, 1.05)], "B": [(-.85, 1.75), (-1.35, 1.05)]},
    "facepalm": {"F": [(.8, 1.55), (.2, .15)], "B": [(-.42, 2.0), (-.62, 2.75)]},
    "hold": {"F": [(.65, 1.9), (.28, 1.85)], "B": [(-.65, 1.9), (-.28, 1.85)]},
    "count": {"F": [(.65, 1.95), (.35, 1.6)], "B": [(-.6, 2.0), (-.25, 1.9)]},
}


class Char:
    """Stickman classico: cabeca redonda branca com contorno grosso, corpo de traco unico,
    maozinhas brancas de luva, pes ovais escuros. Diferencas: cabelo, bigode, gravata colorida."""

    def __init__(self, spec):
        self.s = spec
        self.cache = {}

    def sprite(self, R, expr, mouth, arms, blink, facing, prop):
        key = (R, expr, mouth, tuple(tuple((round(p[0], 2), round(p[1], 2)) for p in v) for v in arms),
               blink, facing, prop)
        if key not in self.cache:
            if len(self.cache) > 400:
                self.cache.clear()
            self.cache[key] = self._draw(R, expr, mouth, arms, blink, facing, prop)
        return self.cache[key]

    def _draw(self, R, expr, mouth, arms, blink, facing, prop):
        r = R * SS
        w, h = int(r * 4.6), int(r * (1.35 + FEET + .25))
        ox, oy = w / 2, r * 1.35
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        P = lambda x, y: (ox + x * r * facing, oy + y * r)  # noqa: E731
        lw = max(2, int(.07 * r))
        # pernas e pes
        hip = (0, 3.0)
        for sx in (-1, 1):
            fx = sx * .7
            d.line([P(*hip), P(fx, FEET - .05)], fill=K, width=lw, joint="curve")
            cx, cy = P(fx + sx * .14, FEET)
            d.ellipse((cx - .27 * r, cy - .1 * r, cx + .27 * r, cy + .08 * r), fill=(40, 40, 46))
        # braco de tras, tronco, gravata, objeto, braco da frente
        self._arm(d, P, r, lw, arms[1])
        d.line([P(0, .98), P(*hip)], fill=K, width=lw)
        tie = self.s.get("tie")
        if tie:
            tie = tuple(tie)
            knot = [P(-.09, 1.06), P(.09, 1.06), P(.06, 1.2), P(-.06, 1.2)]
            blade = [P(-.06, 1.2), P(.06, 1.2), P(.13, 1.85), P(0, 2.0), P(-.13, 1.85)]
            for poly in (blade, knot):
                d.polygon(poly, fill=tie)
                d.line(poly + [poly[0]], fill=K, width=max(1, int(lw * .55)))
        if prop:
            self._prop(d, P, r, lw, prop, arms[0][-1])
        self._arm(d, P, r, lw, arms[0])
        # cabeca
        hw = max(2, int(.065 * r))
        d.ellipse((ox - r, oy - r, ox + r, oy + r), fill=(255, 255, 255), outline=K, width=hw)
        self._hair(d, P, r, lw)
        self._face(d, P, r, lw, expr, mouth, blink)
        if self.s.get("mustache"):
            for sx in (-1, 1):
                cx, cy = P(sx * .13, .2)
                d.ellipse((cx - .15 * r, cy - .06 * r, cx + .15 * r, cy + .07 * r), fill=K)
        if self.s.get("glasses"):
            for sx in (-1, 1):
                cx, cy = P(sx * .25, -.12)
                d.ellipse((cx - .17 * r, cy - .15 * r, cx + .17 * r, cy + .15 * r), outline=K, width=max(1, int(lw * .7)))
            d.line([P(-.08, -.14), P(.08, -.14)], fill=K, width=max(1, int(lw * .7)))
        return im.reduce(SS)

    def _hair(self, d, P, r, lw):
        st = self.s.get("hair", "strokes")
        if st == "strokes":
            for x0, x1, y1 in ((-.32, -.38, -1.28), (-.12, -.04, -1.36), (.06, .2, -1.3)):
                d.line([P(x0, -.95), P((x0 + x1) / 2 - .02, -1.15), P(x1, y1)], fill=K, width=max(1, int(lw * .8)), joint="curve")
        elif st == "spiky":
            for ang in (-.55, -.28, 0, .28, .55):
                bx, by = math.sin(ang) * .97, -math.cos(ang) * .97
                tx, ty = math.sin(ang * 1.25) * 1.3, -math.cos(ang * 1.25) * 1.3
                d.line([P(bx - .07, by + .01), P(tx, ty), P(bx + .07, by + .01)], fill=K,
                       width=max(1, int(lw * .75)), joint="curve")
        elif st == "curl":
            cx, cy = P(0, -1.12)
            d.arc((cx - .14 * r, cy - .14 * r, cx + .14 * r, cy + .14 * r), 120, 420, fill=K, width=max(1, int(lw * .8)))

    def _arm(self, d, P, r, lw, pts):
        path = [P(0, 1.3)] + [P(*p) for p in pts]
        d.line(path, fill=K, width=lw, joint="curve")
        # maozinha branca (luva) com 3 dedos apontando na direcao do antebraco
        (x1, y1), (x2, y2) = path[-2], path[-1]
        a = math.atan2(y2 - y1, x2 - x1)
        hr = .13 * r
        for da in (-.65, 0, .65):
            fx, fy = x2 + math.cos(a + da) * hr * 1.35, y2 + math.sin(a + da) * hr * 1.35
            d.line([(x2, y2), (fx, fy)], fill=K, width=int(hr * .95))
        tx, ty = x2 + math.cos(a - 1.5) * hr * 1.0, y2 + math.sin(a - 1.5) * hr * 1.0
        d.line([(x2, y2), (tx, ty)], fill=K, width=int(hr * .95))
        d.ellipse((x2 - hr - lw * .5, y2 - hr - lw * .5, x2 + hr + lw * .5, y2 + hr + lw * .5), fill=K)
        for da in (-.65, 0, .65):
            fx, fy = x2 + math.cos(a + da) * hr * 1.35, y2 + math.sin(a + da) * hr * 1.35
            d.line([(x2, y2), (fx, fy)], fill=(255, 255, 255), width=max(1, int(hr * .95 - lw * 1.1)))
        d.line([(x2, y2), (tx, ty)], fill=(255, 255, 255), width=max(1, int(hr * .95 - lw * 1.1)))
        d.ellipse((x2 - hr + lw * .3, y2 - hr + lw * .3, x2 + hr - lw * .3, y2 + hr - lw * .3), fill=(255, 255, 255))

    def _prop(self, d, P, r, lw, prop, hand):
        x, y = P(hand[0], hand[1])
        if prop == "bowl":
            bx, by = P(0, 1.78)
            d.chord((bx - .5 * r, by - .28 * r, bx + .5 * r, by + .38 * r), 0, 180, fill=(235, 80, 60), outline=K, width=lw)
            d.ellipse((bx - .5 * r, by - .11 * r, bx + .5 * r, by + .11 * r), fill=(250, 215, 120), outline=K, width=lw)
            for i in range(-3, 4):
                d.arc((bx + i * .09 * r - .07 * r, by - .09 * r, bx + i * .09 * r + .07 * r, by + .05 * r), 180, 360,
                      fill=(200, 150, 50), width=max(1, lw // 2))
            d.line([(bx + .08 * r, by - .04 * r), (bx + .6 * r, by - .7 * r)], fill=(150, 100, 60), width=lw)
            d.line([(bx + .18 * r, by - .02 * r), (bx + .75 * r, by - .58 * r)], fill=(150, 100, 60), width=lw)
        elif prop == "cash":
            for i in range(3):
                d.rounded_rectangle((x - .36 * r, y - .3 * r - i * .1 * r, x + .36 * r, y - .06 * r - i * .1 * r),
                                    radius=int(.04 * r), fill=(110, 190, 100), outline=K, width=max(1, int(lw * .7)))
        elif prop == "phone":
            d.rounded_rectangle((x - .13 * r, y - .42 * r, x + .13 * r, y + .02 * r), radius=int(.05 * r),
                                fill=(40, 40, 50), outline=K, width=lw)

    def _face(self, d, P, r, lw, expr, mouth, blink):
        ex = EXPR.get(expr, EXPR["normal"])
        fs = 1 if P(1, 0)[0] > P(0, 0)[0] else -1
        gx, gy = ex.get("gaze", (0, 0))
        kind = "closed" if blink and ex["eyes"] not in ("happy",) else ex["eyes"]
        for sx in (-1, 1):
            cx, cy = P(sx * .25 + gx * .06, -.13 + gy * .05)
            if kind == "dot" or kind == "sparkle":
                rx, ry = (.085, .12) if kind == "dot" else (.12, .15)
                d.ellipse((cx - rx * r, cy - ry * r, cx + rx * r, cy + ry * r), fill=K)
                hl = .035 * r if kind == "dot" else .05 * r
                d.ellipse((cx - rx * r * .45 - hl, cy - ry * r * .45 - hl, cx - rx * r * .45 + hl, cy - ry * r * .45 + hl), fill=(255, 255, 255))
            elif kind == "wide":
                d.ellipse((cx - .17 * r, cy - .2 * r, cx + .17 * r, cy + .2 * r), fill=(255, 255, 255), outline=K, width=max(1, int(lw * .8)))
                d.ellipse((cx - .05 * r, cy - .05 * r, cx + .05 * r, cy + .05 * r), fill=K)
            elif kind == "happy":
                d.arc((cx - .12 * r, cy - .08 * r, cx + .12 * r, cy + .14 * r), 200, 340, fill=K, width=int(lw * 1.1))
            elif kind == "lid":
                d.chord((cx - .1 * r, cy - .13 * r, cx + .1 * r, cy + .13 * r), 0, 180, fill=K)
                d.line([(cx - .14 * r, cy - .005 * r), (cx + .14 * r, cy - .005 * r)], fill=K, width=int(lw * 1.0))
            else:  # piscando
                d.arc((cx - .11 * r, cy - .08 * r, cx + .11 * r, cy + .06 * r), 20, 160, fill=K, width=int(lw * .9))
            b = ex.get("brow")
            if b is not None:
                inner, outer = b
                y0 = -.43
                d.line([P(sx * .14, y0 + inner), P(sx * .26, y0 + (inner + outer) / 2 - .04), P(sx * .38, y0 + outer)],
                       fill=K, width=max(1, int(lw * .75)), joint="curve")
        mx, my = P(0, .3)
        shape = ex.get("mouth", "smile")
        if mouth:
            shape = {"o": "o", "shout": "shout"}.get(shape, "talk1" if mouth == 1 else "talk2")
            if shape == "o" and mouth == 2:
                shape = "shout"
        if shape in ("talk1", "talk2", "shout"):
            mw, mh = {"talk1": (.2, .1), "talk2": (.27, .18), "shout": (.32, .26)}[shape]
            box = (mx - mw * r, my - mh * r * .6, mx + mw * r, my + mh * r * 1.4)
            d.chord(box, 0, 180, fill=(80, 22, 30), outline=K, width=max(1, int(lw * .8)))
            d.line([(box[0], my - mh * r * .6 + (box[3] - box[1]) / 2), (box[2], my - mh * r * .6 + (box[3] - box[1]) / 2)], fill=K, width=max(1, int(lw * .8)))
            tg = (mx - mw * r * .5, my + mh * r * .35, mx + mw * r * .5, box[3] - lw * .5)
            d.chord(tg, 180, 360, fill=(230, 95, 105))
        elif shape == "smile":
            d.arc((mx - .4 * r, my - .45 * r, mx + .4 * r, my + .2 * r), 22, 158, fill=K, width=int(lw * .95))
        elif shape == "smile_s":
            d.arc((mx - .3 * r, my - .35 * r, mx + .3 * r, my + .12 * r), 30, 150, fill=K, width=int(lw * .95))
        elif shape == "grin":
            box = (mx - .38 * r, my - .3 * r, mx + .38 * r, my + .26 * r)
            d.chord(box, 0, 180, fill=(80, 22, 30), outline=K, width=max(1, int(lw * .9)))
            d.chord((mx - .2 * r, my + .02 * r, mx + .2 * r, my + .24 * r), 180, 360, fill=(230, 95, 105))
        elif shape == "frown":
            d.arc((mx - .24 * r, my + .02 * r, mx + .24 * r, my + .32 * r), 205, 335, fill=K, width=int(lw * .95))
        elif shape == "o":
            d.ellipse((mx - .09 * r, my - .02 * r, mx + .09 * r, my + .2 * r), fill=(80, 22, 30), outline=K, width=max(1, int(lw * .8)))
        elif shape == "smirk":
            d.line([P(-.2, .32), P(.05, .34), P(.26, .2)], fill=K, width=int(lw * .95), joint="curve")
        else:
            d.line([P(-.16, .34), P(.16, .33)], fill=K, width=int(lw * .95))



# ------------------------------------------------------------------ audio
async def _tts(text, voice, rate, pitch):
    com = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    audio, words = bytearray(), []
    async for ch in com.stream():
        if ch["type"] == "audio":
            audio += ch["data"]
        elif ch["type"] == "WordBoundary":
            words.append([ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]])
    return bytes(audio), words


def tts(text, voice, rate="+22%", pitch="+0Hz"):
    mp3, words = asyncio.run(_tts(text, voice, rate, pitch))
    c = av.open(io.BytesIO(mp3))
    rs = av.AudioResampler(format="flt", layout="mono", rate=SR)
    pcm = np.concatenate([f2.to_ndarray().reshape(-1) for fr in c.decode(audio=0) for f2 in rs.resample(fr)])
    # corta silencio do comeco e do fim
    env = np.abs(pcm) > .02
    idx = np.nonzero(env)[0]
    a, b = (idx[0], idx[-1]) if len(idx) else (0, len(pcm))
    a = max(0, a - int(.03 * SR))
    b = min(len(pcm), b + int(.08 * SR))
    off = a / SR
    words = [[max(0, s - off), max(0, e - off), w] for s, e, w in words]
    return pcm[a:b], words


def whoosh(n=int(.22 * SR), seed=0):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(n).astype(np.float32)
    # filtro passa-baixa variavel (simples) + envelope
    y = np.zeros_like(x)
    for i in range(1, n):
        k = .05 + .25 * math.sin(math.pi * i / n)
        y[i] = y[i - 1] + k * (x[i] - y[i - 1])
    env = np.sin(np.linspace(0, math.pi, n)) ** 2
    return (y * env * .35).astype(np.float32)


def pop():
    t = np.linspace(0, .09, int(.09 * SR), dtype=np.float32)
    return (np.sin(2 * math.pi * (900 - 5000 * t) * t) * np.exp(-t * 45) * .35).astype(np.float32)


def cash_sfx():
    out = np.zeros(int(.35 * SR), np.float32)
    for i, f in enumerate((2100, 2800, 3500)):
        t = np.linspace(0, .2, int(.2 * SR), dtype=np.float32)
        s = np.sin(2 * math.pi * f * t) * np.exp(-t * 18) * .18
        o = int(i * .05 * SR)
        out[o:o + len(s)] += s
    return out


# ------------------------------------------------------------------ fundo / camera
def load_bg(path):
    im = Image.open(path).convert("RGB")
    s = max(W / im.width, H / im.height)
    return im.resize((int(im.width * s + .5), int(im.height * s + .5)), Image.LANCZOS).point(lambda v: 16 + v * 239 // 255).point(lambda v: 16 + v * 239 // 255)


def cam_box(bg, zoom, cx, cy):
    cw, ch = W / zoom, H / zoom
    cx = min(max(cx, cw / 2), bg.width - cw / 2)
    cy = min(max(cy, ch / 2), bg.height - ch / 2)
    return cx - cw / 2, cy - ch / 2, cw, ch


def ease(t):
    t = min(max(t, 0), 1)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ overlays
def caption(img, word, scale):
    d = ImageDraw.Draw(img)
    f = font(FONT_CAP, 132 * scale)
    num = any(ch.isdigit() for ch in word)
    d.text((W / 2, H * .66), word.upper(), font=f, anchor="mm",
           fill=(120, 255, 110) if num else (255, 228, 50), stroke_width=int(11 * scale), stroke_fill=(0, 0, 0))


def hook_box(img, text):
    d = ImageDraw.Draw(img)
    f = font(FONT_HAT, 60)
    lines, cur = [], ""
    for wd in text.split():
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=f) > W * .66:
            lines.append(cur)
            cur = wd
        else:
            cur = t
    lines.append(cur)
    lh = 72
    bw = max(d.textlength(l, font=f) for l in lines) + 64
    bh = lh * len(lines) + 40
    x0, y0 = (W - bw) / 2, 170
    d.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), radius=16, fill=(255, 200, 40), outline=(0, 0, 0), width=5)
    for i, l in enumerate(lines):
        d.text((W / 2, y0 + 20 + lh * i + lh / 2), l, font=f, anchor="mm", fill=(20, 20, 20))


def counter(img, g, p, top=False):
    v = g["to"] if abs(g["to"]) <= 20 else g["to"] * ease(min(p * 4.0, 1))
    num = f"{v:,.1f}" if g["to"] != int(g["to"]) else (f"{int(round(v))}" if 1900 <= g["to"] <= 2100 else f"{int(round(v)):,}")
    txt = g.get("prefix", "") + num + g.get("suffix", "")
    d = ImageDraw.Draw(img)
    sc = 1 + .08 * math.sin(min(p * 1.3, 1) * math.pi)
    f = font(FONT_CAP, 165 * sc)
    y0 = H * (.13 if top else .47)
    d.rounded_rectangle((90, y0, W - 90, y0 + 220), radius=30, fill=(20, 60, 30), outline=(0, 0, 0), width=8)
    d.text((W / 2, y0 + 110), txt, font=f, anchor="mm", fill=(120, 255, 110), stroke_width=10, stroke_fill=(0, 0, 0))


# ------------------------------------------------------------------ montagem
def load_audio(path):
    c = av.open(path)
    rs = av.AudioResampler(format="flt", layout="mono", rate=SR)
    return np.concatenate([f2.to_ndarray().reshape(-1) for fr in c.decode(audio=0) for f2 in rs.resample(fr)])


def load_words(path):
    """aceita alinhamento por caractere (ElevenLabs/Kokoro: alignment.characters + *_times_seconds)
    ou lista de palavras ({words:[{word,start,end}]} ou [{word,start,end}])."""
    a = json.load(open(path, encoding="utf-8-sig"))
    if isinstance(a, dict) and "words" in a:
        a = a["words"]
    if isinstance(a, list):
        return [[float(w.get("start", w.get("start_time", 0))), float(w.get("end", w.get("end_time", 0))),
                 str(w.get("word", w.get("text", "")))] for w in a]
    al = a.get("alignment") or a.get("normalized_alignment") or a
    ch, st, en = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    words, cur, s0, e0 = [], "", None, None
    for c, s, e in zip(ch, st, en):
        if c.isspace():
            if cur:
                words.append([s0, e0, cur])
            cur, s0 = "", None
            continue
        if s0 is None:
            s0 = s
        cur += c
        e0 = e
    if cur:
        words.append([s0, e0, cur])
    return words


def _norm(w):
    return "".join(ch for ch in w.lower() if ch.isalnum())


def timeline(script, audio_path=None, align_path=None):
    """define inicio/duracao/palavras de cada tomada. Dois modos:
    - narracao pronta (audio + alinhamento): cada tomada tem "text" = trecho seguido da narracao
    - dialogo (sem audio): cada tomada tem "speaker" + "line", voz gerada com edge-tts"""
    shots = script["shots"]
    if audio_path:
        audio = load_audio(audio_path)
        words = load_words(align_path)
        wi = 0
        for sh in shots:
            n = len([t for t in (_norm(x) for x in sh.get("text", "").split()) if t])
            sh["_wi"] = (wi, min(len(words), wi + max(1, n)))
            wi = sh["_wi"][1]
        if wi < len(words):  # sobrou narracao: vai para a ultima tomada
            shots[-1]["_wi"] = (shots[-1]["_wi"][0], len(words))
        end_audio = len(audio) / SR
        for i, sh in enumerate(shots):
            a, b = sh["_wi"]
            t0 = 0.0 if i == 0 else (words[a][0] if a < len(words) else end_audio)
            sh["_t0"] = t0
            sh["_words"] = words[a:b]
        for i, sh in enumerate(shots):
            t1 = shots[i + 1]["_t0"] if i + 1 < len(shots) else end_audio + .35
            sh["_dur"] = max(.4, t1 - sh["_t0"])
        audio = audio / (np.max(np.abs(audio)) or 1) * .85
        total = shots[-1]["_t0"] + shots[-1]["_dur"]
        audio = np.concatenate([audio, np.zeros(max(0, int(total * SR) - len(audio)), np.float32)])
        return audio, total
    pcm_all, t = [], 0.0
    for sh in shots:
        cv = script["chars"][sh["speaker"]]
        pcm, words = tts(sh["line"], cv["voice"], cv.get("rate", "+22%"), cv.get("pitch", "+0Hz"))
        gap = sh.get("gap", .06)
        sh["_dur"] = len(pcm) / SR + gap
        sh["_t0"] = t
        sh["_words"] = [[a + t, b + t, w] for a, b, w in words]
        sh["_pcm"] = pcm
        pcm_all.append(np.concatenate([pcm, np.zeros(int(gap * SR), np.float32)]))
        t += sh["_dur"]
    audio = np.concatenate(pcm_all + [np.zeros(int(.5 * SR), np.float32)])
    return audio / (np.max(np.abs(audio)) or 1) * .85, t + .5


def plan(script, audio_path=None, align_path=None, music=None):
    """divide cada tomada em cortes curtos (~1,25 s) e mistura efeitos e musica."""
    audio, total = timeline(script, audio_path, align_path)
    segs, sfx = [], []
    for li, sh in enumerate(script["shots"]):
        names = list(sh["place"])
        focus = sh.get("focus") or sh.get("speaker") or names[0]
        sh["speaker"] = focus
        others = [n for n in names if n != focus]
        t, dur = sh["_t0"], sh["_dur"]
        cuts = [t]
        for a, b, w in sh["_words"][1:]:
            if a - cuts[-1] >= sh.get("cut_every", script.get("cut_every", 1.3)) and t + dur - a > .6:
                cuts.append(a)
        first = sh.get("cam", "close:" + focus)
        cams = sh.get("cams") or [first]
        cycle = [first, "close:" + focus] + (["close:" + others[0]] if others else []) + (["wide"] if others else [])
        for i, c0 in enumerate(cuts):
            c1 = cuts[i + 1] if i + 1 < len(cuts) else t + dur
            cam = cams[i] if i < len(cams) else cycle[i % len(cycle)]
            segs.append(dict(sh=sh, t0=c0, t1=c1, cam=cam, line=li))
            sfx.append((c0, "whoosh" if (i == 0 and li > 0) else "pop"))
        if sh.get("graphic"):
            sfx.append((t + .1, "cash"))
    fx = {"whoosh": whoosh(), "pop": pop(), "cash": cash_sfx()}
    for ts, kind in sfx[1:]:
        s = fx[kind] * (.55 if kind == "pop" else .9)
        o = int(ts * SR)
        n = min(len(s), len(audio) - o)
        if n > 0:
            audio[o:o + n] += s[:n]
    if music and os.path.exists(music):
        m = load_audio(music)
        reps = int(len(audio) / len(m)) + 1
        m = np.tile(m, reps)[:len(audio)]
        m = m / (np.max(np.abs(m)) or 1)
        # ducking: musica a ~-22 dB com voz, ~-14 dB nas pausas
        env = np.convolve(np.abs(audio), np.ones(4800) / 4800, mode="same")
        gain = np.where(env > .02, .08, .2).astype(np.float32)
        gain = np.convolve(gain, np.ones(9600) / 9600, mode="same")
        fade = np.minimum(1, np.minimum(np.arange(len(m)) / SR / .5, (len(m) - np.arange(len(m))) / SR / 1.0))
        audio = audio + m * gain * fade
    return segs, np.clip(audio, -.98, .98).astype(np.float32), total


LIBRARY = ["kitchen", "living_room", "office", "bank", "street", "supermarket", "car_dealer", "bedroom",
           "restaurant", "park"]


def render(script, out, audio_path=None, align_path=None, music=None):
    base = os.path.dirname(os.path.abspath(script["_path"]))
    chars = {k: Char(v) for k, v in script["chars"].items()}
    scenes = {n: {"bg": os.path.join(_HERE, "bg", n + ".png"), "floor": .9, "R": 130} for n in LIBRARY}
    for k, v in script.get("scenes", {}).items():
        scenes[k] = dict(scenes.get(k, {}), **v)
        if not os.path.isabs(scenes[k]["bg"]):
            scenes[k]["bg"] = os.path.join(base, scenes[k]["bg"]) if os.path.exists(os.path.join(base, scenes[k]["bg"])) \
                else os.path.join(_HERE, scenes[k]["bg"])
    used = {sh.get("scene", "kitchen") for sh in script["shots"]}
    bgs = {k: load_bg(scenes[k]["bg"]) for k in used}
    script["_default_scene"] = script["shots"][0].get("scene", "kitchen")
    segs, audio, total = plan(script, audio_path, align_path, music)

    o = av.open(out, "w")
    vs = o.add_stream("libx264", rate=FPS)
    vs.width, vs.height, vs.pix_fmt = W, H, "yuv420p"
    vs.options = {"crf": "18", "preset": __import__("os").environ.get("TOON_PRESET", "veryfast")}
    ast = o.add_stream("aac", rate=SR)
    ast.layout = "mono"

    rng = random.Random(5)
    blinks = {k: [] for k in chars}
    for k in blinks:
        b = rng.uniform(.5, 2.5)
        while b < total:
            blinks[k].append(b)
            b += rng.uniform(1.8, 4.2)
    arm_state = {k: None for k in chars}  # (pose_from, pose_to, t_change)
    si = 0
    for fi in range(int(total * FPS)):
        tt = fi / FPS
        while si < len(segs) - 1 and tt >= segs[si + 1]["t0"]:
            si += 1
        sg = segs[si]
        sh = sg["sh"]
        sc = scenes[sh.get("scene", script["_default_scene"])]
        bg = bgs[sh.get("scene", script["_default_scene"])]
        floor = sc["floor"] * bg.height
        Rw = sc.get("R", 150)
        lt = (tt - sg["t0"])
        # posicoes no mundo
        pos = {}
        for n, (fx, facing) in sh["place"].items():
            pos[n] = (fx * bg.width, floor, facing)
        # camera
        cam = sg["cam"]
        if cam == "wide":
            xs = [p[0] for p in pos.values()]
            cx = (min(xs) + max(xs)) / 2
            cy = floor - Rw * 3.0
            zt = min(1.25, max(1.0, W * .82 / (max(xs) - min(xs) + 4.2 * Rw)))
        else:
            who = cam.split(":")[1]
            px, py, _ = pos[who]
            zt = (H * .13) / Rw  # raio da cabeca = 13% da altura
            cx, cy = px, py - Rw * FEET + Rw * (.2 / .13)
        punch = 1.07 if sg is not segs[0] else 1.0
        zoom = zt * (1 + .035 * lt) * (1 + (punch - 1) * (1 - ease(lt / .14)))
        x0, y0, cw, ch = cam_box(bg, zoom, cx, cy)
        frame = bg.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize((W, H), Image.BILINEAR)
        if cam != "wide":
            frame = frame.resize((W // 2, H // 2), Image.BILINEAR).filter(ImageFilter.GaussianBlur(1.25)).resize((W, H), Image.BILINEAR)
        sc_f = W / cw
        sd = ImageDraw.Draw(frame, "RGBA")
        # personagens (os de tras primeiro)
        for n, (wx, wy, facing) in sorted(pos.items(), key=lambda kv: kv[1][1]):
            speaking = n == sh["speaker"]
            m = 0
            if speaking and LIP_SYNC:
                i0 = int((tt - sh["_t0"]) * SR)
                seg = np.abs(sh["_pcm"][max(0, i0 - 700): i0 + 700])
                a = float(seg.mean()) if len(seg) else 0
                m = 2 if a > .1 else (1 if a > .035 else 0)
            blink = any(0 <= tt - b < .11 for b in blinks[n])
            expr = sh.get("expr", {}).get(n, "normal")
            pose = sh.get("pose", {}).get(n, "down")
            # transicao suave de pose
            st = arm_state[n]
            if st is None:
                st = arm_state[n] = [pose, pose, tt]
            if st[1] != pose:
                cur = st[1]
                arm_state[n] = st = [cur, pose, tt]
            k = ease((tt - st[2]) / .18)
            A, B = POSES.get(st[0], POSES["down"]), POSES.get(st[1], POSES["down"])
            arms = [[(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k) for a, b in zip(A[s], B[s])] for s in ("F", "B")]
            # balanco / respiracao e pulinho de reacao no corte
            bob = math.sin(tt * 3.1 + len(n)) * .012
            hop = .12 * math.sin(math.pi * min(lt / .25, 1)) if (cam.endswith(":" + n) and lt < .25
                                                                 and expr in ("shock", "happy", "angry", "shout")) else 0
            Rs = Rw * sc_f
            Rq = max(8, int(round(Rs / 6) * 6))
            spr = chars[n].sprite(Rq, expr, m, arms, blink, facing, sh.get("prop", {}).get(n))
            if Rq != int(Rs):
                f = Rs / Rq
                spr = spr.resize((max(1, int(spr.width * f)), max(1, int(spr.height * f))), Image.BILINEAR)
            sx_ = (wx - x0) * sc_f
            feet = (wy - y0) * sc_f
            # sombra no chao
            sd.ellipse((sx_ - 1.05 * Rs, feet - .12 * Rs, sx_ + 1.05 * Rs, feet + .16 * Rs), fill=(0, 0, 0, 50))
            top = feet - (1.35 + FEET) * Rs + (bob - hop) * Rs
            frame.paste(spr, (int(sx_ - spr.width / 2), int(top)), spr)
        # grafico
        g = sh.get("graphic")
        if g:
            p = (tt - sh["_t0"]) / max(.5, sh["_dur"] - .2)
            counter(frame, g, max(0, min(p, 1)), top=(cam == "wide"))
        # legenda: 1 palavra, com "pop"
        for a, b, wd in sh["_words"]:
            if a <= tt < max(b + .05, a + .22):
                caption(frame, wd.strip(".,!?\"'"), 1 + .12 * (1 - ease((tt - a) / .09)))
                break
        if script.get("hook") and tt < min(2.4, segs[1]["t0"] if len(segs) > 1 else 2.4):
            hook_box(frame, script["hook"])
        for p_ in vs.encode(av.VideoFrame.from_image(frame)):
            o.mux(p_)
    for p_ in vs.encode():
        o.mux(p_)
    for i in range(0, len(audio), 1024):
        af = av.AudioFrame.from_ndarray(audio[i:i + 1024].reshape(1, -1), format="flt", layout="mono")
        af.sample_rate, af.pts = SR, i
        for p_ in ast.encode(af):
            o.mux(p_)
    for p_ in ast.encode():
        o.mux(p_)
    o.close()
    print("ok", out, round(total, 1), "s", len(segs), "tomadas")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="channel 1 stickman renderer")
    ap.add_argument("script", nargs="?", help="modo dialogo: roteiro.json")
    ap.add_argument("out_pos", nargs="?", help="modo dialogo: saida.mp4")
    ap.add_argument("--scenes", help="modo narracao: cenas.json")
    ap.add_argument("--audio", help="narracao mp3/wav")
    ap.add_argument("--alignment", help="alignment.json (por caractere ou por palavra)")
    ap.add_argument("--music", help="musica de fundo (opcional, abaixa sozinha sob a voz)")
    ap.add_argument("--out")
    a = ap.parse_args()
    path = a.scenes or a.script
    sc = json.load(open(path, encoding="utf-8-sig"))
    sc["_path"] = path
    render(sc, a.out or a.out_pos, a.audio, a.alignment, a.music)
