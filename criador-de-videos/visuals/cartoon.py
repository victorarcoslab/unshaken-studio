"""Personagens cartoon 2D no estilo da referência, desenhados em alta resolução (PNG com transparência).

Cabeça redonda branca com contorno marrom-escuro grosso, rosto simples e expressivo, corpo em cápsula
colorida com detalhes, braços e pernas de palito. O visual de cada personagem vem do campo "look" do
roteiro (cor do corpo, cabelo, acessório), então ele fica igual no vídeo inteiro.
"""
from __future__ import annotations
import math
import re
from PIL import Image, ImageDraw

OUT = (60, 38, 28)            # contorno marrom-escuro da referência
SKIN = (252, 251, 247)
S = 4                         # supersampling

COLORS = {
    "orange": (238, 138, 48), "navy": (45, 60, 110), "blue": (70, 120, 205), "green": (90, 165, 95),
    "red": (210, 70, 70), "purple": (140, 100, 190), "pink": (235, 140, 170), "yellow": (240, 200, 70),
    "grey": (135, 140, 150), "gray": (135, 140, 150), "black": (50, 50, 58), "white": (235, 235, 235),
    "brown": (130, 85, 55), "teal": (60, 165, 160), "coral": (240, 120, 100), "mustard": (215, 170, 50), "beige": (220, 195, 150), "gold": (215, 170, 60),
}
HAIR = {"blond": (230, 190, 90), "brown": (115, 72, 40), "black": (40, 34, 32), "blonde": (230, 190, 90), "red": (190, 80, 40),
        "grey": (170, 170, 170), "gray": (170, 170, 170), "white": (225, 225, 225), "ginger": (200, 100, 45)}

EXPRESSIONS = ["neutral", "happy", "grin", "worried", "shocked", "angry", "smirk", "sad", "love", "confused", "sleepy", "determined"]
POSES = ["stand", "wave", "point", "cheer", "think", "shrug", "hold", "facepalm", "walk", "sit"]


def parse_look(look: str, idx: int = 0) -> dict:
    """Extrai cor do corpo, cabelo e acessórios de um texto livre como 'messy brown hair, orange capsule body, green beanie'."""
    l = (look or "").lower()
    body = None
    m = re.search(r"(\w+)\s+(?:capsule\s+)?(?:body|suit|hoodie|shirt|jacket|uniform|dress|sweater|blazer)", l)
    if m and m.group(1) in COLORS:
        body = COLORS[m.group(1)]
    if body is None:
        body = list(COLORS.values())[[0, 2, 3, 4, 5][idx % 5]]
    hair_c = None
    m = re.search(r"((?:\w+\s+){0,2})(?:hair|ponytail|bob|haircut|curls|bun)", l)
    if m:
        for wd in m.group(1).split():
            if wd in HAIR:
                hair_c = HAIR[wd]
    style = "quiff"
    for k, v in [("bald", "bald"), ("messy", "messy"), ("curly", "curly"), ("bun", "bun"), ("ponytail", "bun"),
                 ("long", "long"), ("bob", "long"), ("spiky", "messy"), ("side part", "side"), ("neat", "side"), ("slicked", "side")]:
        if k in l:
            style = v; break
    hat = None
    for k in ("beanie", "top hat", "hard hat", "cap", "crown", "headband", "helmet"):
        if re.search(r"\b" + k + r"\b", l):
            hat = k; break
    hat_c = None
    if hat:
        m = re.search(r"(\w+)\s+" + hat + r"\b", l)
        hat_c = COLORS.get(m.group(1)) if m else None
    return {"body": body, "hair": hair_c or HAIR["brown"], "style": style, "hat": hat, "hat_color": hat_c or (80, 150, 90),
            "glasses": "glasses" in l or "sunglasses" in l, "sunglasses": "sunglasses" in l,
            "tie": "tie" in l or "suit" in l, "mustache": "mustache" in l or "moustache" in l,
            "phone": "phone" in l}


def _l(d, pts, w, fill=OUT):
    d.line(pts, fill=fill, width=w, joint="curve")
    for p in (pts[0], pts[-1]):
        d.ellipse([p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2], fill=fill)


def _face(d, cx, cy, r, expr, look):
    w = int(r * 0.075)
    ex, ey, er = r * 0.36, cy - r * 0.02, r * 0.125
    # olhos
    if expr == "love":
        for sx in (-1, 1):
            x = cx + sx * ex
            d.polygon([(x, ey + er * 1.4), (x - er * 1.5, ey - er * 0.2), (x - er * 0.75, ey - er * 1.2), (x, ey - er * 0.5),
                       (x + er * 0.75, ey - er * 1.2), (x + er * 1.5, ey - er * 0.2)], fill=(225, 60, 80), outline=OUT)
    elif expr in ("happy", "grin") and not look["sunglasses"]:
        for sx in (-1, 1):
            x = cx + sx * ex
            d.arc([x - er * 1.3, ey - er, x + er * 1.3, ey + er * 1.6], 200, 340, fill=OUT, width=w)
    elif expr == "sleepy":
        for sx in (-1, 1):
            x = cx + sx * ex
            d.line([(x - er * 1.2, ey + er * 0.3), (x + er * 1.2, ey + er * 0.3)], fill=OUT, width=w)
    elif not look["sunglasses"]:
        big = 1.6 if expr == "shocked" else 1.0
        for sx in (-1, 1):
            x = cx + sx * ex
            d.ellipse([x - er * 1.25 * big, ey - er * 1.25 * big, x + er * 1.25 * big, ey + er * 1.25 * big], fill="white", outline=OUT, width=int(w * 0.7))
            px = x + (r * 0.03 if expr != "confused" else sx * r * 0.04)
            d.ellipse([px - er * 0.62, ey - er * 0.55, px + er * 0.62, ey + er * 0.7], fill=OUT)
    if look["sunglasses"]:
        for sx in (-1, 1):
            x = cx + sx * ex
            d.rounded_rectangle([x - er * 2, ey - er * 1.2, x + er * 2, ey + er * 1.3], radius=er * 0.8, fill=(30, 30, 40), outline=OUT, width=w)
            d.line([(x - er * 1.2, ey - er * 0.6), (x - er * 0.2, ey - er * 0.6)], fill=(140, 180, 230), width=max(2, w // 2))
        d.line([(cx - ex + er * 2, ey), (cx + ex - er * 2, ey)], fill=OUT, width=w)
    elif look["glasses"]:
        for sx in (-1, 1):
            x = cx + sx * ex
            d.ellipse([x - er * 2, ey - er * 2, x + er * 2, ey + er * 2], outline=OUT, width=int(w * 0.8))
        d.line([(cx - ex + er * 2, ey), (cx + ex - er * 2, ey)], fill=OUT, width=int(w * 0.8))
    # sobrancelhas
    by = ey - er * 2.3
    tilt = {"angry": 0.5, "determined": 0.35, "worried": -0.45, "sad": -0.45, "shocked": -0.1, "confused": 0.0,
            "smirk": 0.15}.get(expr, 0.0)
    for sx in (-1, 1):
        x = cx + sx * ex
        lift = -er * 1.0 if expr in ("shocked",) else 0
        if expr == "confused" and sx > 0:
            lift = -er * 0.9
        inner = by + lift + tilt * er * 1.8
        outer = by + lift - tilt * er * 1.2
        _l(d, [(x - sx * er * 1.6, outer), (x + sx * er * 1.4, inner)] if sx < 0 else [(x + sx * er * 1.6, outer), (x - sx * er * 1.4, inner)], w)
    # boca
    my = cy + r * 0.38
    mw = r * 0.34
    if expr in ("happy",):
        d.chord([cx - mw, my - mw * 0.75, cx + mw, my + mw * 0.75], 0, 180, fill=(120, 40, 45), outline=OUT, width=w)
        d.chord([cx - mw * 0.55, my + mw * 0.25, cx + mw * 0.55, my + mw * 0.85], 180, 360, fill=(230, 110, 120))
    elif expr == "grin":
        d.rounded_rectangle([cx - mw * 1.1, my - mw * 0.35, cx + mw * 1.1, my + mw * 0.45], radius=mw * 0.3, fill="white", outline=OUT, width=w)
        for k in range(-3, 4):
            d.line([(cx + k * mw * 0.3, my - mw * 0.35), (cx + k * mw * 0.3, my + mw * 0.45)], fill=OUT, width=max(2, w // 2))
        d.line([(cx - mw * 1.1, my + mw * 0.05), (cx + mw * 1.1, my + mw * 0.05)], fill=OUT, width=max(2, w // 2))
    elif expr == "shocked":
        d.ellipse([cx - mw * 0.45, my - mw * 0.5, cx + mw * 0.45, my + mw * 0.6], fill=(120, 40, 45), outline=OUT, width=w)
    elif expr in ("worried", "sad"):
        d.arc([cx - mw * 0.8, my + mw * 0.05, cx + mw * 0.8, my + mw * 0.95], 200, 340, fill=OUT, width=w)
        if expr == "worried":
            d.ellipse([cx + r * 0.62, cy - r * 0.55, cx + r * 0.78, cy - r * 0.3], fill=(150, 200, 240), outline=OUT, width=max(2, w // 2))
    elif expr == "angry":
        d.rounded_rectangle([cx - mw * 0.9, my - mw * 0.2, cx + mw * 0.9, my + mw * 0.3], radius=mw * 0.15, fill="white", outline=OUT, width=w)
        for k in range(-2, 3):
            d.line([(cx + k * mw * 0.35, my - mw * 0.2), (cx + k * mw * 0.35, my + mw * 0.3)], fill=OUT, width=max(2, w // 2))
    elif expr == "smirk":
        _l(d, [(cx - mw * 0.7, my + mw * 0.15), (cx + mw * 0.3, my + mw * 0.1), (cx + mw * 0.8, my - mw * 0.25)], w)
    elif expr == "confused":
        _l(d, [(cx - mw * 0.6, my + mw * 0.1), (cx - mw * 0.2, my - mw * 0.05), (cx + mw * 0.2, my + mw * 0.15), (cx + mw * 0.6, my)], w)
    elif expr == "love":
        d.arc([cx - mw * 0.8, my - mw * 0.6, cx + mw * 0.8, my + mw * 0.6], 20, 160, fill=OUT, width=w)
    elif expr == "determined":
        _l(d, [(cx - mw * 0.6, my + mw * 0.1), (cx + mw * 0.6, my + mw * 0.1)], w)
    else:
        d.arc([cx - mw * 0.6, my - mw * 0.35, cx + mw * 0.6, my + mw * 0.35], 20, 160, fill=OUT, width=w)
    if look["mustache"]:
        d.chord([cx - mw * 0.9, my - mw * 0.75, cx + mw * 0.9, my + mw * 0.1], 180, 360, fill=OUT)


def _hair_and_hat(d, cx, cy, r, look):
    w = int(r * 0.075)
    hc = look["hair"]
    st = look["style"]
    if st != "bald" and look["hat"] not in ("beanie", "cap", "top hat", "hard hat", "helmet"):
        if st == "long":
            d.rounded_rectangle([cx - r * 1.08, cy - r * 0.6, cx + r * 1.08, cy + r * 0.95], radius=r * 0.5, fill=hc, outline=OUT, width=w)
        d.chord([cx - r, cy - r, cx + r, cy + r], 180, 360, fill=hc, outline=OUT, width=w)
        d.rectangle([cx - r + w, cy - r * 0.05, cx + r - w, cy + r * 0.05], fill=hc)
        # recorte da testa: elipse branca por cima
        d.chord([cx - r * 0.82, cy - r * 0.62, cx + r * 0.82, cy + r * 0.98], 180, 360, fill=SKIN)
        if st == "quiff":
            d.polygon([(cx - r * 0.25, cy - r * 0.92), (cx + r * 0.05, cy - r * 1.55), (cx + r * 0.32, cy - r * 0.9)], fill=hc, outline=OUT)
            d.line([(cx - r * 0.25, cy - r * 0.92), (cx + r * 0.05, cy - r * 1.55), (cx + r * 0.32, cy - r * 0.9)], fill=OUT, width=w, joint="curve")
        elif st == "messy":
            for a in range(200, 345, 24):
                x = cx + math.cos(math.radians(a)) * r * 1.02; y = cy + math.sin(math.radians(a)) * r * 1.02
                d.ellipse([x - r * 0.22, y - r * 0.2, x + r * 0.22, y + r * 0.2], fill=hc, outline=OUT, width=int(w * 0.8))
        elif st == "curly":
            for a in range(190, 355, 18):
                x = cx + math.cos(math.radians(a)) * r * 1.0; y = cy + math.sin(math.radians(a)) * r * 1.0
                d.ellipse([x - r * 0.2, y - r * 0.2, x + r * 0.2, y + r * 0.2], fill=hc, outline=OUT, width=int(w * 0.7))
        elif st == "bun":
            d.ellipse([cx - r * 0.3, cy - r * 1.5, cx + r * 0.3, cy - r * 0.9], fill=hc, outline=OUT, width=w)
        elif st == "side":
            d.chord([cx - r * 1.0, cy - r * 1.05, cx + r * 0.5, cy - r * 0.2], 180, 360, fill=hc, outline=OUT, width=w)
    hat = look["hat"]; hcol = look["hat_color"]
    if hat == "beanie":
        d.chord([cx - r * 0.98, cy - r * 1.12, cx + r * 0.98, cy + r * 0.1], 180, 360, fill=hcol, outline=OUT, width=w)
        d.rounded_rectangle([cx - r * 1.03, cy - r * 0.66, cx + r * 1.03, cy - r * 0.42], radius=r * 0.12, fill=tuple(int(c * 0.82) for c in hcol), outline=OUT, width=w)
        d.ellipse([cx - r * 0.18, cy - r * 1.4, cx + r * 0.18, cy - r * 1.06], fill=hcol, outline=OUT, width=w)
    elif hat in ("cap", "helmet", "hard hat"):
        d.chord([cx - r * 0.98, cy - r * 1.05, cx + r * 0.98, cy + r * 0.3], 180, 360, fill=hcol, outline=OUT, width=w)
        d.rounded_rectangle([cx - r * 0.2, cy - r * 0.42, cx + r * 1.4, cy - r * 0.24], radius=r * 0.08, fill=hcol, outline=OUT, width=w)
    elif hat == "top hat":
        d.rectangle([cx - r * 0.55, cy - r * 1.9, cx + r * 0.55, cy - r * 0.75], fill=(35, 35, 40), outline=OUT, width=w)
        d.rounded_rectangle([cx - r * 0.95, cy - r * 0.85, cx + r * 0.95, cy - r * 0.65], radius=r * 0.08, fill=(35, 35, 40), outline=OUT, width=w)
    elif hat == "crown":
        pts = [(cx - r * 0.6, cy - r * 0.85), (cx - r * 0.6, cy - r * 1.35), (cx - r * 0.3, cy - r * 1.1), (cx, cy - r * 1.45),
               (cx + r * 0.3, cy - r * 1.1), (cx + r * 0.6, cy - r * 1.35), (cx + r * 0.6, cy - r * 0.85)]
        d.polygon(pts, fill=(240, 200, 60), outline=OUT)
    elif hat == "headband":
        d.rounded_rectangle([cx - r * 0.98, cy - r * 0.62, cx + r * 0.98, cy - r * 0.45], radius=r * 0.05, fill="white", outline=OUT, width=w)


def draw(look: dict, expression: str = "neutral", pose: str = "stand", item: str | None = None,
         height_px: int = 1400, facing: int = 1) -> Image.Image:
    """Devolve um RGBA com o personagem de pé, pés na borda de baixo."""
    H = height_px * S; W = int(H * 0.75)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = W / 2
    r = H * 0.2                       # raio da cabeça
    w = int(r * 0.085)
    feet = H - w
    leg_top = H * 0.68
    body_top, body_bot = H * 0.40, H * 0.72
    bw = r * 1.25
    body = look["body"]
    # pernas
    walk = pose == "walk"
    for sx in (-1, 1):
        x0 = cx + sx * bw * 0.32
        x1 = x0 + (sx * r * 0.35 if walk else sx * r * 0.08)
        _l(d, [(x0, leg_top), (x1, feet - w * 1.5)], w)
        d.ellipse([x1 - r * 0.22 + sx * r * 0.08, feet - w * 2.6, x1 + r * 0.22 + sx * r * 0.08, feet], fill=OUT)
    # braços atrás do corpo começam no ombro
    sh_y = body_top + (body_bot - body_top) * 0.28
    hand = {}
    arm_targets = {
        "stand": ((-1.05, 0.95), (1.05, 0.95)), "wave": ((-1.05, 0.95), (1.25, -0.9)), "point": ((-1.05, 0.95), (1.9, -0.1)),
        "cheer": ((-1.2, -1.0), (1.2, -1.0)), "think": ((-1.05, 0.95), (0.25, -0.55)), "shrug": ((-1.5, -0.25), (1.5, -0.25)),
        "hold": ((-0.75, 0.25), (0.85, 0.25)), "facepalm": ((-1.05, 0.95), (0.15, -0.85)), "walk": ((-0.9, 0.85), (1.0, 0.6)),
        "sit": ((-0.9, 0.55), (0.9, 0.55)),
    }[pose if pose in POSES else "stand"]
    for side, (tx, ty) in zip((-1, 1), arm_targets):
        sx0 = cx + side * bw * 0.48
        hx = cx + tx * r * facing if side == 1 else cx + tx * r
        hy = sh_y + ty * r
        mx = (sx0 + hx) / 2 + side * r * 0.15; my = (sh_y + hy) / 2 + r * 0.1
        hand[side] = (hx, hy)
        if not (pose in ("think", "facepalm") and side == 1):
            _l(d, [(sx0, sh_y), (mx, my), (hx, hy)], w)
    # corpo em cápsula
    d.rounded_rectangle([cx - bw / 2, body_top, cx + bw / 2, body_bot], radius=bw * 0.48, fill=body, outline=OUT, width=w)
    shade = tuple(int(c * 0.86) for c in body)
    d.chord([cx - bw / 2 + w, body_top + (body_bot - body_top) * 0.55, cx + bw / 2 - w, body_bot - w], 0, 180, fill=shade)
    # gola + botões
    d.polygon([(cx - bw * 0.22, body_top + w), (cx, body_top + bw * 0.28), (cx + bw * 0.22, body_top + w)], fill=tuple(min(255, int(c * 1.12)) for c in body), outline=OUT)
    if look["tie"]:
        d.polygon([(cx - r * 0.09, body_top + bw * 0.22), (cx + r * 0.09, body_top + bw * 0.22), (cx + r * 0.13, body_top + bw * 0.75),
                   (cx, body_top + bw * 0.88), (cx - r * 0.13, body_top + bw * 0.75)], fill=(200, 55, 60), outline=OUT)
    else:
        for k in range(3):
            y = body_top + bw * (0.38 + k * 0.17)
            d.ellipse([cx - r * 0.05, y - r * 0.05, cx + r * 0.05, y + r * 0.05], fill=(250, 245, 235), outline=OUT, width=max(2, w // 3))
    # cabeça
    hy = body_top - r * 0.82
    _hair_and_hat_bg = look["style"] == "long"
    if _hair_and_hat_bg:
        _hair_and_hat(d, cx, hy, r, look)
    d.ellipse([cx - r, hy - r, cx + r, hy + r], fill=SKIN, outline=OUT, width=w)
    if not _hair_and_hat_bg:
        _hair_and_hat(d, cx, hy, r, look)
    _face(d, cx, hy, r, expression, look)
    # braço da frente (pensar / facepalm passam na frente do rosto)
    if pose in ("think", "facepalm"):
        sx0 = cx + bw * 0.48; hx, hy2 = hand[1]
        _l(d, [(sx0, sh_y), (cx + r * 0.9, sh_y + r * 0.2), (hx, hy2 + (r * 0.7 if pose == "think" else 0))], w)
        hand[1] = (hx, hy2 + (r * 0.7 if pose == "think" else 0))
    # mãos
    for side in (-1, 1):
        x, y = hand[side]
        d.ellipse([x - r * 0.13, y - r * 0.13, x + r * 0.13, y + r * 0.13], fill=OUT)
    # item na mão
    item = item or ("phone" if look.get("phone") and pose in ("hold",) else None)
    if item:
        x, y = hand[1]
        if item == "phone":
            d.rounded_rectangle([x - r * 0.18, y - r * 0.55, x + r * 0.18, y + r * 0.05], radius=r * 0.06, fill=(40, 45, 60), outline=OUT, width=w // 2)
            d.rounded_rectangle([x - r * 0.13, y - r * 0.49, x + r * 0.13, y - r * 0.02], radius=r * 0.04, fill=(140, 210, 255))
        elif item in ("money", "cash"):
            d.rounded_rectangle([x - r * 0.45, y - r * 0.25, x + r * 0.45, y + r * 0.2], radius=r * 0.05, fill=(120, 190, 110), outline=OUT, width=w // 2)
            d.ellipse([x - r * 0.12, y - r * 0.15, x + r * 0.12, y + r * 0.1], outline=(60, 120, 60), width=w // 2)
        elif item == "note":
            d.rectangle([x - r * 0.3, y - r * 0.5, x + r * 0.3, y + r * 0.05], fill=(255, 230, 110), outline=OUT, width=w // 2)
        elif item == "coin":
            d.ellipse([x - r * 0.25, y - r * 0.25, x + r * 0.25, y + r * 0.25], fill=(240, 195, 60), outline=OUT, width=w // 2)
        elif item == "bag":
            d.rounded_rectangle([x - r * 0.4, y - r * 0.1, x + r * 0.4, y + r * 0.7], radius=r * 0.08, fill=(230, 120, 140), outline=OUT, width=w // 2)
            d.arc([x - r * 0.22, y - r * 0.35, x + r * 0.22, y + r * 0.1], 180, 360, fill=OUT, width=w // 2)
    if pose == "sit":
        im = im.crop((0, 0, W, int(H * 0.86)))
    out = im.resize((im.width // S, im.height // S), Image.LANCZOS)
    if facing < 0:
        out = out.transpose(Image.FLIP_LEFT_RIGHT)
    return out


if __name__ == "__main__":   # folha de teste
    import sys
    look = parse_look(sys.argv[1] if len(sys.argv) > 1 else "messy brown hair, orange capsule body, green beanie, holds a phone")
    sheet = Image.new("RGBA", (6 * 420, 2 * 560), (200, 215, 230, 255))
    combos = list(zip(EXPRESSIONS, POSES + POSES))[:12]
    for k, (e, p) in enumerate(combos):
        c = draw(look, e, p, item="phone" if p == "hold" else None, height_px=520)
        sheet.alpha_composite(c, (k % 6 * 420 + (420 - c.width) // 2, k // 6 * 560 + 20))
    sheet.save(sys.argv[2] if len(sys.argv) > 2 else "sheet.png")
