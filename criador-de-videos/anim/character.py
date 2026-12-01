"""Personagem do channel 1: boneco de palito animado (esqueleto com juntas), cabeça branca redonda com
contorno grosso, rosto muito expressivo e uma "camisa" colorida que identifica cada personagem.
Desenho próprio do canal, animado quadro a quadro (andar, correr, apontar, comemorar, susto...).
"""
from __future__ import annotations
import math
import re
from . import gfx as G
from .gfx import INK

COLORS = {
    "red": (232, 72, 72), "crimson": (200, 40, 60), "orange": (246, 140, 50), "tangerine": (250, 130, 40),
    "yellow": (250, 206, 60), "gold": (236, 182, 40), "golden": (236, 182, 40), "mustard": (214, 170, 40),
    "green": (84, 186, 96), "lime": (150, 210, 70), "mint": (110, 214, 170), "olive": (130, 140, 60),
    "teal": (40, 170, 170), "turquoise": (60, 200, 200), "cyan": (70, 200, 230), "blue": (66, 128, 230),
    "navy": (40, 60, 130), "sky": (110, 180, 240), "purple": (150, 90, 210), "violet": (140, 100, 230),
    "lavender": (180, 150, 230), "pink": (245, 130, 180), "magenta": (220, 60, 160), "coral": (250, 120, 100),
    "peach": (250, 180, 140), "brown": (150, 96, 60), "tan": (210, 170, 120), "beige": (225, 205, 170),
    "gray": (150, 150, 160), "grey": (150, 150, 160), "silver": (190, 195, 205), "black": (50, 50, 60),
    "white": (245, 245, 245), "charcoal": (70, 70, 80), "maroon": (130, 40, 50), "plum": (130, 60, 120),
    "emerald": (40, 170, 110), "ruby": (200, 30, 70), "cream": (245, 235, 205), "rust": (190, 90, 50), "burgundy": (150, 40, 70), "wine": (140, 35, 60), "indigo": (75, 70, 170),
    "sage": (150, 185, 140), "salmon": (250, 140, 120), "khaki": (190, 175, 120), "denim": (80, 120, 180), "cobalt": (40, 90, 200),
    "aqua": (90, 210, 220), "amber": (245, 170, 40), "scarlet": (230, 40, 40), "forest": (40, 120, 60), "chocolate": (110, 70, 40),
}
SHIRTS = [(66, 128, 230), (246, 140, 50), (84, 186, 96), (150, 90, 210), (232, 72, 72), (40, 170, 170)]
HATS = ["bucket hat", "top hat", "hard hat", "cowboy", "police", "officer", "chef", "crown", "beanie", "beret",
        "cap", "fedora", "helmet", "headband", "party hat"]
ITEM_WORDS = {"clipboard": "clipboard", "phone": "phone", "briefcase": "briefcase", "laptop": "laptop",
              "coffee": "coffee", "mug": "coffee", "cash": "cash", "money": "cash", "coin": "coin", "bag": "bag",
              "sack": "bag", "card": "card", "key": "key", "receipt": "receipt", "magnifying": "magnifier"}


def _color_before(look: str, word: str):
    m = re.search(r"(\w+)[ -](?:\w+[ -])?" + word, look)
    if m and m.group(1) in COLORS:
        return COLORS[m.group(1)]
    m = re.search(word + r"[^,.;]*?\b(" + "|".join(COLORS) + r")\b", look)
    return COLORS[m.group(1)] if m else None


def parse_look(look: str, idx: int = 0) -> dict:
    l = (look or "").lower()
    shirt = None
    for w in ("capsule body", "body", "shirt", "hoodie", "jacket", "suit", "dress", "blazer", "sweater", "uniform", "vest", "top"):
        if w in l:
            shirt = _color_before(l, w)
            if shirt:
                break
    if not shirt:
        for name, c in COLORS.items():
            if re.search(r"\b" + name + r"\b", l) and name not in ("white", "black"):
                shirt = c; break
    shirt = shirt or SHIRTS[idx % len(SHIRTS)]
    hat = next((h for h in HATS if re.search(r"\b" + h + r"s?\b", l)), None)
    hair = None
    for h in ("curly", "afro", "bun", "ponytail", "pigtail", "spiky", "long", "bob", "mohawk", "messy", "slick", "side part", "buzz", "bald"):
        if h in l:
            hair = h; break
    if not hair and "hair" in l:
        hair = "short"
    hair_c = None
    m = re.search(r"(\w+)[ -](?:\w+[ -])?(?:hair|bob|bun|ponytail|curls|afro|mohawk)", l)
    if m and m.group(1) in COLORS:
        hair_c = COLORS[m.group(1)]
    if not hair_c:
        m = re.search(r"\b(" + "|".join(COLORS) + r")[ -](?:\w+[ -])?(?:hair|bob|bun|ponytail|curls|afro|mohawk)", l)
        hair_c = COLORS[m.group(1)] if m else None
    for k, c in (("blond", (240, 200, 90)), ("ginger", (220, 110, 50)), ("brunette", (110, 70, 40))):
        if k in l:
            hair_c = c
    look_d = {
        "shirt": shirt, "hat": hat, "hat_c": (_color_before(l, hat.split()[-1]) if hat else None) or shade(shirt, -0.25),
        "hair": hair, "hair_c": (hair_c or (60, 45, 40)) if hair else None,
        "glasses": "sunglasses" if "sunglass" in l else ("glasses" if "glasses" in l or "spectacles" in l else None),
        "mustache": "mustache" in l or "moustache" in l, "beard": "beard" in l,
        "tie": "bow tie" if "bow tie" in l or "bowtie" in l else ("tie" if re.search(r"\btie\b", l) else None),
        "tie_c": _color_before(l, "tie") or (220, 60, 60),
        "freckles": "freckle" in l, "blush": "blush" in l or "rosy" in l,
        "item": next((v for k, v in ITEM_WORDS.items() if re.search(r"(holds?|carries|carrying|holding|with)\b[^,.;]*\b" + k, l)), None),
        "nonhuman": None,
    }
    if look_d["hair"] == "bald":
        look_d["hair"] = None
    return look_d


def shade(c, k):
    return G.shade(c, k)


# ---------------- poses ----------------
def _sin(t, per, ph=0.0):
    return math.sin(2 * math.pi * t / per + ph)


def pose_angles(pose: str, t: float, seed: float = 0.0) -> dict:
    """Ângulos em graus a partir de 'para baixo'; positivo = para a frente (para onde o boneco olha).
    fa/ba = braço da frente/de trás (ombro, cotovelo), fl/bl = perna da frente/de trás (quadril, joelho)."""
    b = _sin(t + seed, 3.1)                         # respiração
    p = dict(lean=0, bob=b * 3, head=b * 2, fa=(14 + b * 3, 12), ba=(-14 - b * 3, 12),
             fl=(5, 0), bl=(-5, 0), jump=0, shake=0)
    if pose in ("walk", "run", "panic", "chase"):
        per = 0.95 if pose == "walk" else 0.5
        amp = 26 if pose == "walk" else 44
        ph = 2 * math.pi * t / per + seed
        s = math.sin(ph)
        knee = lambda q: (12 if pose == "walk" else 30) + (28 if pose == "walk" else 60) * max(0.0, math.sin(q + 1.2))
        p.update(lean=4 if pose == "walk" else 16, bob=-abs(math.cos(ph)) * (6 if pose == "walk" else 16),
                 fl=(amp * s, knee(ph)), bl=(-amp * s, knee(ph + math.pi)), head=2)
        if pose == "walk":
            p.update(fa=(-24 * s, 18), ba=(24 * s, 18))
        elif pose == "panic":
            p.update(fa=(150 + 25 * s, 30), ba=(-150 + 25 * s, -30), lean=-4, head=8 * s)
        else:
            p.update(fa=(-42 * s + 10, 90), ba=(42 * s + 10, 90))
    elif pose == "point":
        p.update(fa=(98 + b * 2, 4), ba=(-28, 70), lean=3)
    elif pose in ("cheer", "celebrate"):
        w = _sin(t, 0.45)
        p.update(fa=(160 + 12 * w, 15), ba=(-160 - 12 * w, -15), head=6 * w)
        if pose == "celebrate" or t % 1.4 < 0.7:
            p["jump"] = max(0.0, math.sin(2 * math.pi * t / 0.7)) * (70 if pose == "celebrate" else 30)
    elif pose == "wave":
        p.update(fa=(150, 30 + 25 * _sin(t, 0.4)), ba=(-12, 10))
    elif pose == "shock":
        p.update(fa=(140, 60), ba=(-140, -60), lean=-10, shake=4, head=-6)
        p["jump"] = 40 * max(0.0, 1 - t / 0.25) if t < 0.25 else 0
    elif pose == "think":
        p.update(fa=(38, 150), ba=(20, 95), head=8 + 3 * b, lean=2)
    elif pose == "shrug":
        k = 0.5 + 0.5 * _sin(t, 1.2)
        p.update(fa=(55, 80 + 10 * k), ba=(-55, -80 - 10 * k), head=-8 * k, bob=-6 * k)
    elif pose == "facepalm":
        p.update(fa=(30, 160), ba=(-10, 10), head=14, lean=6)
    elif pose in ("hold", "count", "show"):
        p.update(fa=(70, 30), ba=(-16, 14))
        if pose == "count":
            p["ba"] = (40, 70 + 18 * _sin(t, 0.35))
    elif pose == "sad":
        p.update(fa=(4, 4), ba=(-4, 4), head=18, lean=10, bob=6)
    elif pose == "angry":
        s = _sin(t, 0.22)
        p.update(fa=(70 + 10 * s, 110), ba=(-60 - 10 * s, -100), lean=6, shake=2)
    elif pose == "talk":
        s = _sin(t, 1.3, seed)
        p.update(fa=(45 + 20 * s, 60 + 15 * s), ba=(-20 + 10 * s, 20))
    elif pose == "type":
        tt = _sin(t, 0.18)
        p.update(fa=(68 + 4 * tt, 45), ba=(60 - 4 * tt, 45), head=10, lean=4)
    elif pose == "sit":
        p.update(fl=(88, 88), bl=(80, 85), fa=(40, 40), ba=(30, 40), bob=0)
    elif pose == "fall":
        p.update(lean=-70, fa=(150, 20), ba=(-130, 20), fl=(40, 10), bl=(70, 10))
    return p


# ---------------- desenho ----------------
HEAD_R, TORSO, HIP_H, UA, FA, TH, SH = 78, 150, 176, 80, 76, 90, 88


def _dir(a):
    r = math.radians(a)
    return math.sin(r), math.cos(r)


def draw(cv, x: float, y: float, look: dict, pose: str = "stand", expr: str = "neutral", t: float = 0.0,
         facing: int = 1, scale: float = 1.0, item: str | None = None, label: str = "", talking: bool = False,
         seed: float = 0.0, look_at: float = 0.0):
    """Desenha o personagem com os pés em (x, y)."""
    p = pose_angles(pose, t, seed)
    f = 1 if facing >= 0 else -1
    lw = 13  # espessura dos membros
    # juntas em coordenadas locais (f aplicado em x)
    hip = [0.0, -HIP_H + p["bob"]]
    if pose == "sit":
        hip[1] = -HIP_H * 0.52

    def at(o, a, L):
        dx, dy = _dir(a)
        return (o[0] + dx * L * f, o[1] + dy * L)

    lean = p["lean"]
    sh = at(hip, 180 - lean, TORSO) if True else None
    sh = (hip[0] + math.sin(math.radians(lean)) * TORSO * f, hip[1] - math.cos(math.radians(lean)) * TORSO)
    neck = (sh[0] + math.sin(math.radians(lean + p["head"] * 0.3)) * 22 * f, sh[1] - 22)
    head_c = (neck[0] + math.sin(math.radians(lean + p["head"])) * HEAD_R * f * 0.9, neck[1] - HEAD_R * 0.92)

    def leg(a):
        knee = at(hip, a[0], TH)
        foot = at(knee, a[0] - a[1], SH)
        return knee, foot

    def arm(a):
        el = at(sh, a[0] + lean, UA)
        ha = at(el, a[0] + lean + a[1], FA)
        return el, ha

    fk, ff = leg(p["fl"]); bk, bf = leg(p["bl"])
    fe, fh = arm(p["fa"]); be, bh = arm(p["ba"])
    if pose == "sit":
        ground = 0.0
    else:
        ground = -max(ff[1], bf[1])           # pés no chão
    jump = p["jump"]
    shake = p["shake"] * math.sin(t * 90) if p["shake"] else 0

    cv.save()
    cv.translate(x + shake, y + ground - jump)
    cv.scale(scale, scale)
    # sombra no chão
    cv.save(); cv.translate(0, -ground + jump)
    k = max(0.4, 1 - jump / 160)
    cv.drawOval(G.skia.Rect.MakeXYWH(-70 * k, -9, 140 * k, 18), G.fill((0, 0, 0), 45))
    cv.restore()
    back = G.shade(INK, 0.18)
    _limb(cv, hip, bk, bf, back, lw); _shoe(cv, bf, f, back)
    _limb(cv, sh, be, bh, back, lw)
    _hand(cv, bh, back)
    # tronco: palito + camisa
    _shirt(cv, hip, sh, look, f, lean)
    _limb(cv, hip, fk, ff, INK, lw); _shoe(cv, ff, f, INK)
    # cabeça
    _head(cv, head_c, look, expr, t, f, talking, seed, p["head"], look_at)
    _limb(cv, sh, fe, fh, INK, lw)
    it = item or None
    if it:
        draw_item(cv, fh, it, f, label, t)
    _hand(cv, fh, INK)
    cv.restore()
    return {"head": (x + head_c[0] * scale, y + (head_c[1] + ground - jump) * scale), "hand": (x + fh[0] * scale, y + (fh[1] + ground - jump) * scale)}


def _limb(cv, a, b, c, col, w):
    p = G.skia.Path(); p.moveTo(*a); p.quadTo(*b, *b); p.lineTo(*c)
    cv.drawPath(p, G.stroke(col, w))


def _shoe(cv, foot, f, col):
    cv.drawOval(G.skia.Rect.MakeXYWH(foot[0] - 12 + 8 * f, foot[1] - 10, 30, 16), G.fill(col))


def _hand(cv, h, col):
    cv.drawCircle(h[0], h[1], 10, G.fill(col))


def _shirt(cv, hip, sh, look, f, lean):
    c = look["shirt"]
    cv.save()
    mx, my = (hip[0] + sh[0]) / 2, (hip[1] + sh[1]) / 2
    cv.translate(mx, my); cv.rotate(lean * f)
    L = TORSO + 10
    r = G.skia.RRect.MakeRectXY(G.skia.Rect.MakeXYWH(-34, -L / 2 - 6, 68, L * 0.78), 30, 30)
    cv.drawRRect(r, G.fill(c))
    cv.drawRRect(G.skia.RRect.MakeRectXY(G.skia.Rect.MakeXYWH(-34 + 6 * f, -L / 2 + 6, 20, L * 0.5), 10, 10),
                 G.fill(G.shade(c, 0.25), 140))
    cv.drawRRect(r, G.stroke(INK, 6))
    if look.get("tie") == "tie":
        G.poly(cv, [(0, -L / 2), (-9, -L / 2 + 12), (0, -L / 2 + 70), (9, -L / 2 + 12)], look["tie_c"], line=3)
    elif look.get("tie") == "bow tie":
        G.poly(cv, [(0, -L / 2 + 4), (-18, -L / 2 - 6), (-18, -L / 2 + 14)], look["tie_c"], line=3)
        G.poly(cv, [(0, -L / 2 + 4), (18, -L / 2 - 6), (18, -L / 2 + 14)], look["tie_c"], line=3)
    cv.restore()


EXPRS = ["neutral", "happy", "grin", "worried", "shocked", "angry", "smirk", "sad", "love", "confused", "sleepy",
         "determined", "excited", "crying", "proud", "nervous", "greedy"]


def _head(cv, c, look, expr, t, f, talking, seed, tilt, look_at):
    R = HEAD_R
    cx, cy = c
    cv.save(); cv.translate(cx, cy); cv.rotate(tilt * 0.5 * f)
    hair, hc = look.get("hair"), look.get("hair_c")
    if hair in ("long", "ponytail", "bob"):
        G.rrect(cv, -R * 1.02, -R * 0.6, R * 2.04, R * (1.55 if hair == "long" else 1.15), R * 0.5, G.fill(hc))
        G.rrect(cv, -R * 1.02, -R * 0.6, R * 2.04, R * (1.55 if hair == "long" else 1.15), R * 0.5, G.stroke(INK, 6))
        if hair == "ponytail":
            G.circle(cv, -R * 0.95 * f, -R * 0.2, R * 0.38, hc, line=6)
    if hair in ("bun",):
        G.circle(cv, 0, -R * 1.05, R * 0.38, hc, line=6)
    if hair in ("curly", "afro"):
        k = 1.25 if hair == "afro" else 1.0
        for i in range(9):
            a = math.radians(-170 + i * 20)
            G.circle(cv, math.cos(a) * R * 0.92 * k, math.sin(a) * R * 0.9 * k - R * 0.05, R * 0.33 * k, hc, line=5)
    G.circle(cv, 0, 0, R, (255, 255, 255), line=7)
    if hair in ("short", "messy", "slick", "side part", "spiky", "mohawk", "buzz", "curly", "afro", "long", "bob", "ponytail", "bun"):
        p = G.skia.Path()
        if hair == "spiky":
            pts = [(-R * 0.98, -R * 0.15)]
            for i in range(7):
                a = math.radians(-175 + i * 28)
                pts += [(math.cos(a) * R * 1.32, math.sin(a) * R * 1.3), (math.cos(a + 0.24) * R * 0.95, math.sin(a + 0.24) * R * 0.95)]
            pts += [(R * 0.98, -R * 0.15)]
            G.poly(cv, pts, hc, line=6)
        elif hair == "mohawk":
            G.rrect(cv, -R * 0.16, -R * 1.45, R * 0.32, R * 0.7, R * 0.15, G.fill(hc))
        elif hair not in ("curly", "afro"):
            p.addArc(G.skia.Rect.MakeXYWH(-R, -R, 2 * R, 2 * R), 190, 160)
            p.quadTo(R * 0.4 * f, -R * 0.35, -R * 0.2 * f, -R * 0.62)
            p.quadTo(-R * 0.6 * f, -R * 0.4, -R * 0.98, -R * 0.17)
            p.close()
            cv.drawPath(p, G.fill(hc)); cv.drawPath(p, G.stroke(INK, 6))
    _face(cv, R, expr, t, f, look, talking, seed, look_at)
    _hat(cv, R, look, f)
    cv.restore()


def _face(cv, R, expr, t, f, look, talking, seed, look_at):
    ex = R * 0.17 * f                      # rosto virado para onde o boneco olha
    eyes = [(-R * 0.32 + ex, -R * 0.08), (R * 0.3 + ex, -R * 0.08)]
    blink = ((t + seed * 1.7) % 3.3) < 0.11 and expr not in ("shocked", "love")
    erx, ery = R * 0.2, R * 0.25
    if expr in ("shocked", "excited", "greedy"):
        erx, ery = R * 0.25, R * 0.31
    for i, (x, y) in enumerate(eyes):
        if expr == "love":
            _heart(cv, x, y, R * 0.22, (235, 60, 90)); continue
        if expr == "greedy":
            G.text(cv, "$", x, y, R * 0.5, (60, 170, 80), outline=0); continue
        if blink or expr == "sleepy":
            cv.drawLine(x - erx, y + 2, x + erx, y + 2, G.stroke(INK, 6)); continue
        if expr in ("happy", "proud") and not blink:
            p = G.skia.Path(); p.moveTo(x - erx, y + 6); p.quadTo(x, y - ery * 1.2, x + erx, y + 6)
            cv.drawPath(p, G.stroke(INK, 7)); continue
        cv.drawOval(G.skia.Rect.MakeXYWH(x - erx, y - ery, erx * 2, ery * 2), G.fill((255, 255, 255)))
        cv.drawOval(G.skia.Rect.MakeXYWH(x - erx, y - ery, erx * 2, ery * 2), G.stroke(INK, 5))
        pr = R * (0.07 if expr == "shocked" else 0.105)
        px = x + (erx - pr - 4) * 0.55 * f + look_at * 6
        py = y + (ery * 0.25 if expr in ("sad", "crying") else 2)
        if expr == "confused" and i == 1:
            py -= 6
        cv.drawCircle(px, py, pr, G.fill(INK))
        cv.drawCircle(px + pr * 0.35, py - pr * 0.4, pr * 0.32, G.fill((255, 255, 255)))
        if expr in ("worried", "nervous", "sad", "crying"):
            cv.drawLine(x - erx, y - ery * 0.35, x + erx, y - ery * 0.6 * (1 if i else -1) - ery * 0.1, G.stroke(INK, 4))
    # óculos
    if look.get("glasses"):
        for x, y in eyes:
            if look["glasses"] == "sunglasses":
                G.rrect(cv, x - erx * 1.2, y - ery * 0.7, erx * 2.4, ery * 1.5, 10, G.fill(INK))
            else:
                cv.drawCircle(x, y, erx * 1.25, G.stroke(INK, 5))
        cv.drawLine(eyes[0][0] + erx * 1.2, eyes[0][1], eyes[1][0] - erx * 1.2, eyes[1][1], G.stroke(INK, 5))
    # sobrancelhas
    by = -R * 0.45
    brow = {"angry": (14, 22), "determined": (8, 14), "worried": (-12, 0), "sad": (-14, 0), "nervous": (-10, 0),
            "shocked": (0, -14), "excited": (0, -12), "confused": (0, 0), "smirk": (0, 0), "crying": (-14, 0),
            "greedy": (10, 6)}.get(expr, (0, -4))
    for i, (x, _) in enumerate(eyes):
        s = 1 if i == 0 else -1
        tilt = brow[0] * s
        yy = by + brow[1] - (10 if expr == "confused" and i == 1 else 0)
        cv.drawLine(x - R * 0.18, yy - tilt * 0.5, x + R * 0.18, yy + tilt * 0.5, G.stroke(INK, 8))
    # bochechas / sardas
    if look.get("blush") or expr in ("love", "happy", "proud"):
        for x, y in eyes:
            cv.drawOval(G.skia.Rect.MakeXYWH(x - R * 0.17, y + R * 0.3, R * 0.3, R * 0.14), G.fill((250, 150, 160), 150))
    # boca
    mx, my = ex * 0.9, R * 0.45
    open_k = 0.0
    if talking:
        open_k = 0.5 + 0.5 * math.sin(t * 22 + seed)
    m = expr
    if m in ("happy", "proud", "love"):
        p = G.skia.Path(); p.moveTo(mx - R * 0.3, my - 4); p.quadTo(mx, my + R * 0.28, mx + R * 0.3, my - 4)
        cv.drawPath(p, G.stroke(INK, 7))
    elif m in ("grin", "excited", "greedy"):
        p = G.skia.Path(); p.moveTo(mx - R * 0.36, my - 10); p.quadTo(mx, my + R * 0.5, mx + R * 0.36, my - 10); p.close()
        cv.drawPath(p, G.fill(INK))
        cv.save(); cv.clipPath(p, doAntiAlias=True)
        cv.drawRect(G.skia.Rect.MakeXYWH(mx - R * 0.4, my - 12, R * 0.8, R * 0.1), G.fill((255, 255, 255)))
        cv.drawCircle(mx, my + R * 0.38, R * 0.17, G.fill((235, 100, 110)))
        cv.restore()
        cv.drawPath(p, G.stroke(INK, 5))
    elif m == "shocked":
        cv.drawOval(G.skia.Rect.MakeXYWH(mx - R * 0.14, my - R * 0.08, R * 0.28, R * 0.36), G.fill(INK))
    elif m in ("sad", "crying", "worried", "nervous"):
        p = G.skia.Path(); p.moveTo(mx - R * 0.24, my + 10); p.quadTo(mx, my - R * 0.16, mx + R * 0.24, my + 10)
        if m == "nervous":
            p = G.skia.Path(); p.moveTo(mx - R * 0.26, my)
            for i in range(1, 7):
                p.lineTo(mx - R * 0.26 + i * R * 0.087, my + (6 if i % 2 else -6))
        cv.drawPath(p, G.stroke(INK, 7))
    elif m == "angry":
        G.rrect(cv, mx - R * 0.26, my - 8, R * 0.52, R * 0.2, 6, G.fill((255, 255, 255)))
        G.rrect(cv, mx - R * 0.26, my - 8, R * 0.52, R * 0.2, 6, G.stroke(INK, 5))
        cv.drawLine(mx - R * 0.26, my + R * 0.02, mx + R * 0.26, my + R * 0.02, G.stroke(INK, 3))
    elif m == "smirk":
        p = G.skia.Path(); p.moveTo(mx - R * 0.22, my + 4); p.quadTo(mx + R * 0.1, my + 12, mx + R * 0.28 * f, my - 12)
        cv.drawPath(p, G.stroke(INK, 7))
    elif m == "confused":
        p = G.skia.Path(); p.moveTo(mx - R * 0.22, my + 4); p.quadTo(mx - R * 0.08, my - 10, mx, my + 2); p.quadTo(mx + R * 0.1, my + 14, mx + R * 0.22, my - 2)
        cv.drawPath(p, G.stroke(INK, 7))
    elif m == "determined":
        cv.drawLine(mx - R * 0.22, my + 4, mx + R * 0.22, my, G.stroke(INK, 8))
    else:
        if open_k > 0.15:
            cv.drawOval(G.skia.Rect.MakeXYWH(mx - R * 0.16, my - 6, R * 0.32, R * 0.08 + R * 0.22 * open_k), G.fill(INK))
        else:
            p = G.skia.Path(); p.moveTo(mx - R * 0.18, my + 2); p.quadTo(mx, my + 10, mx + R * 0.18, my + 2)
            cv.drawPath(p, G.stroke(INK, 7))
    if m == "crying":
        for x, y in eyes:
            k = (t * 1.6 + x * 0.01) % 1
            cv.drawOval(G.skia.Rect.MakeXYWH(x - 7, y + ery + k * R * 0.6, 14, 20), G.fill((90, 170, 250)))
    if m in ("nervous", "worried") and (t % 1.6) < 1.1:
        k = (t % 1.6) / 1.1
        x0 = R * 0.85 * f
        p = G.skia.Path(); p.moveTo(x0, -R * 0.5 + k * 30); p.quadTo(x0 - 10, -R * 0.25 + k * 30, x0, -R * 0.2 + k * 30)
        p.quadTo(x0 + 10, -R * 0.25 + k * 30, x0, -R * 0.5 + k * 30)
        cv.drawPath(p, G.fill((110, 190, 250)))
    if look.get("mustache"):
        p = G.skia.Path(); p.moveTo(mx - R * 0.34, my - 2); p.quadTo(mx - R * 0.18, my - R * 0.26, mx, my - R * 0.12)
        p.quadTo(mx + R * 0.18, my - R * 0.26, mx + R * 0.34, my - 2); p.quadTo(mx, my - R * 0.02, mx - R * 0.34, my - 2)
        cv.drawPath(p, G.fill(look.get("hair_c") or INK))
    if look.get("beard"):
        p = G.skia.Path(); p.addArc(G.skia.Rect.MakeXYWH(-R, -R, 2 * R, 2 * R), 15, 150)
        p.quadTo(mx, my + R * 0.1, R * math.cos(math.radians(15)), R * math.sin(math.radians(15)))
        cv.drawPath(p, G.fill(look.get("hair_c") or (90, 60, 40)))


def _heart(cv, x, y, s, col):
    p = G.skia.Path()
    p.moveTo(x, y + s * 0.9)
    p.cubicTo(x - s * 1.6, y - s * 0.2, x - s * 0.6, y - s * 1.2, x, y - s * 0.35)
    p.cubicTo(x + s * 0.6, y - s * 1.2, x + s * 1.6, y - s * 0.2, x, y + s * 0.9)
    cv.drawPath(p, G.fill(col)); cv.drawPath(p, G.stroke(INK, 4))


def _hat(cv, R, look, f):
    h = look.get("hat")
    if not h:
        return
    c = look["hat_c"]
    if h == "cap":
        p = G.skia.Path(); p.addArc(G.skia.Rect.MakeXYWH(-R * 0.98, -R * 1.08, R * 1.96, R * 1.7), 180, 180); p.close()
        cv.drawPath(p, G.fill(c)); cv.drawPath(p, G.stroke(INK, 6))
        G.rrect(cv, (R * 0.2 if f > 0 else -R * 1.35), -R * 0.32, R * 1.15, R * 0.2, 8, G.fill(G.shade(c, -0.15)))
        G.rrect(cv, (R * 0.2 if f > 0 else -R * 1.35), -R * 0.32, R * 1.15, R * 0.2, 8, G.stroke(INK, 5))
    elif h in ("police", "officer"):
        G.rrect(cv, -R * 0.9, -R * 1.3, R * 1.8, R * 0.75, 14, G.fill((40, 55, 110))); G.rrect(cv, -R * 0.9, -R * 1.3, R * 1.8, R * 0.75, 14, G.stroke(INK, 6))
        G.rrect(cv, -R * 0.95, -R * 0.62, R * 1.9, R * 0.2, 8, G.fill(INK))
        _star(cv, 0, -R * 0.95, R * 0.17, (250, 200, 60))
    elif h == "top hat":
        G.rrect(cv, -R * 1.0, -R * 0.82, R * 2.0, R * 0.18, 6, G.fill(c)); G.rrect(cv, -R * 0.62, -R * 1.75, R * 1.24, R * 1.0, 8, G.fill(c))
        G.rrect(cv, -R * 0.62, -R * 1.75, R * 1.24, R * 1.0, 8, G.stroke(INK, 6)); G.rrect(cv, -R * 1.0, -R * 0.82, R * 2.0, R * 0.18, 6, G.stroke(INK, 6))
    elif h == "crown":
        G.poly(cv, [(-R * 0.7, -R * 0.75), (-R * 0.75, -R * 1.45), (-R * 0.35, -R * 1.1), (0, -R * 1.6), (R * 0.35, -R * 1.1), (R * 0.75, -R * 1.45), (R * 0.7, -R * 0.75)],
               (250, 200, 50), line=6)
    elif h == "hard hat":
        p = G.skia.Path(); p.addArc(G.skia.Rect.MakeXYWH(-R * 0.95, -R * 1.25, R * 1.9, R * 1.6), 180, 180); p.close()
        cv.drawPath(p, G.fill((250, 200, 40))); cv.drawPath(p, G.stroke(INK, 6))
        G.rrect(cv, -R * 1.15, -R * 0.5, R * 2.3, R * 0.18, 6, G.fill((250, 200, 40))); G.rrect(cv, -R * 1.15, -R * 0.5, R * 2.3, R * 0.18, 6, G.stroke(INK, 5))
    elif h == "chef":
        for dx in (-0.45, 0, 0.45):
            G.circle(cv, R * dx, -R * 1.35, R * 0.42, (255, 255, 255), line=5)
        G.rrect(cv, -R * 0.7, -R * 1.2, R * 1.4, R * 0.5, 6, G.fill((255, 255, 255))); G.rrect(cv, -R * 0.7, -R * 1.2, R * 1.4, R * 0.5, 6, G.stroke(INK, 5))
    else:  # bucket hat, beanie, beret, fedora, cowboy, helmet, headband, party hat
        if h == "party hat":
            G.poly(cv, [(-R * 0.45, -R * 0.85), (0, -R * 1.9), (R * 0.45, -R * 0.85)], c, line=6); return
        if h == "headband":
            G.rrect(cv, -R, -R * 0.62, R * 2, R * 0.2, 6, G.fill(c)); return
        wide = 1.35 if h in ("cowboy", "fedora", "bucket hat") else 1.0
        p = G.skia.Path(); p.addArc(G.skia.Rect.MakeXYWH(-R * 0.92, -R * 1.3, R * 1.84, R * 1.5), 180, 180); p.close()
        cv.drawPath(p, G.fill(c)); cv.drawPath(p, G.stroke(INK, 6))
        if wide > 1:
            G.rrect(cv, -R * wide, -R * 0.62, R * 2 * wide, R * 0.18, 10, G.fill(G.shade(c, -0.1)))
            G.rrect(cv, -R * wide, -R * 0.62, R * 2 * wide, R * 0.18, 10, G.stroke(INK, 5))


def _star(cv, x, y, r, col):
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
    G.poly(cv, pts, col, line=3)


def draw_item(cv, h, item, f, label, t):
    from . import props
    x, y = h
    props.hand_item(cv, x, y, item, f, label, t)
