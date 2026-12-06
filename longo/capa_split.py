"""Capa ANTES / DEPOIS (2026-12-06, referência mandada pelo dono): a tela dividida por um raio.

Esquerda (antes): fundo vermelho sujo, o protagonista preocupado segurando o problema concreto da história
(celular rachado com o saldo, a conta, a carta...), valor enorme branco embaixo.
Direita (depois): fundo verde com raios e brilhos, o MESMO protagonista sorrindo, o resultado da história atrás
dele (vitrine, dinheiro, gráfico subindo, loja...), valor enorme amarelo em cima.

Estrutura de capa de canal de histórias com CTR alto (contraste antes/depois, mesmo personagem, números grandes);
desenho todo nosso, feito por código, com o boneco do próprio vídeo (cabeça grande + moletom).

compor(conceito, cast, out, fontes, variante) — conceito: {"who", "before": {"object", "object_text", "number",
"emotion"}, "after": {"object", "object_text", "number", "emotion"}}.
"""
from __future__ import annotations

import math
import random
import re
from pathlib import Path

import numpy as np
import skia
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import capa_historia as CH
from capa_draw import G, INK, WHITE, col, shade, tint

try:
    from traco import boneco
except ImportError:          # canais documentais: sem bonecos
    boneco = None

W, H = 1280, 720
YEL = (255, 226, 40)

MAO = ["phone", "receipt", "letter", "terminal", "tag", "card", "calendar", "envelope", "laptop", "piggy", "cash",
       "gift_card", "key", "mug", "clock", "chat"]
TROCA = {"house": "letter", "shop": "letter", "boxes": "receipt", "car": "receipt", "building": "letter",
         "factory": "letter", "chart": "phone", "trap": "receipt", "bomb": "letter", "brain": "chat", "magnifier": "letter"}
PROMPT_SPLIT = (
    '"thumb_split": {"who": the protagonist\'s name exactly as in the characters list; '
    '"before": {"object": one of [' + ", ".join(MAO) + '] -- the concrete thing (small enough to hold in the hands) the protagonist is stuck '
    'with at the WORST moment (cracked phone with the balance, the bill, the letter, the declined card...); '
    '"object_text": what is written on it, max 9 characters, or ""; "number": the huge white figure for the '
    'bad side, a real amount from the script like "$3,000" or "-$6,000" (max 8 characters), or a 1-2 word state; '
    '"emotion": one of [worried, sad, scared, cry, shocked, angry]}; '
    '"after": {"object": one of [cash, chart, shop, house, piggy, car, phone, boxes, laptop, receipt] -- the '
    'concrete result once it is solved (shown behind the character); "object_text": max 9 characters or ""; '
    '"number": the huge yellow figure of the good side, a real amount from the script (max 9 characters, e.g. '
    '"$74,000", "+$9,000"); "emotion": one of [happy, joy, proud]}} -- both numbers MUST appear '
    'in the script; if the story has no happy ending figure, use the amount saved or recovered.')

HOODIES = [(120, 160, 215), (140, 190, 235), (240, 180, 60), (150, 120, 210), (235, 140, 170), (120, 200, 200)]


# ------------------------------------------------------------------ fundo
def _fundo(var: int, split_x0: int, split_x1: int) -> Image.Image:
    rng = np.random.default_rng(7 + var)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # vermelho sujo (manchas e respingos escuros)
    red = np.zeros((H, W, 3), np.float32) + np.array([190, 28, 30], np.float32)
    def blot(k):
        n = rng.random((H // k + 1, W // k + 1)).astype(np.float32)
        n = Image.fromarray((n * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(k / 3))
        return np.asarray(n, np.float32) / 255
    n = 0.6 * blot(60) + 0.4 * blot(14)
    spots = (blot(6) > 0.82).astype(np.float32) * 0.18          # respingos escuros
    red *= (0.8 + 0.35 * (n - 0.5) - spots)[..., None]
    v = 1 - 0.45 * np.clip(((xx - 260) ** 2 / 700 ** 2 + (yy - 360) ** 2 / 520 ** 2), 0, 1)
    red *= v[..., None]
    # verde com raios a partir de trás do personagem da direita
    cx, cy = 960, 330
    ang = np.arctan2(yy - cy, xx - cx)
    rays = (np.sin(ang * 14) > 0.35).astype(np.float32)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    glow = np.clip(1 - d / 760, 0, 1)
    green = np.zeros((H, W, 3), np.float32) + np.array([24, 150, 90], np.float32)
    green = green * (0.75 + 0.25 * glow[..., None]) + np.array([255, 236, 140], np.float32) * (glow ** 2.2)[..., None] * 0.85
    green += rays[..., None] * np.array([40, 60, 30], np.float32) * glow[..., None]
    # divisão: linha entre (split_x0, 0) e (split_x1, H)
    sx = split_x0 + (split_x1 - split_x0) * yy / H
    m = (xx > sx)[..., None]
    img = np.where(m, green, red)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def _brilhos(var: int) -> Image.Image:
    rnd = random.Random(var)
    def draw(c):
        for _ in range(16):
            x, y, s = rnd.uniform(700, 1260), rnd.uniform(20, 560), rnd.uniform(8, 22)
            p = skia.Path()
            p.moveTo(x, y - s * 2); p.quadTo(x, y, x + s * 2, y); p.quadTo(x, y, x, y + s * 2); p.quadTo(x, y, x - s * 2, y)
            p.quadTo(x, y, x, y - s * 2)
            c.drawPath(p, skia.Paint(AntiAlias=True, Color=col((255, 250, 200), 235)))
    return CH._layer(draw)


def _raio(x0: int, x1: int, var: int) -> Image.Image:
    rnd = random.Random(100 + var)
    pts, y = [], 0.0
    while y < H:
        t = y / H
        pts.append((x0 + (x1 - x0) * t + rnd.uniform(-34, 34), y))
        y += rnd.uniform(40, 80)
    pts.append((x1, H))
    def draw(c):
        p = skia.Path(); p.moveTo(*pts[0])
        for q in pts[1:]:
            p.lineTo(*q)
        for w, cc, a, blur in ((60, (255, 240, 120), 120, 22), (26, (255, 250, 190), 230, 6), (9, WHITE, 255, 0)):
            pa = skia.Paint(AntiAlias=True, Color=col(cc, a), Style=skia.Paint.kStroke_Style, StrokeWidth=w,
                            StrokeJoin=skia.Paint.kMiter_Join)
            if blur:
                pa.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
            c.drawPath(p, pa)
        for k in range(3, len(pts) - 1, 3):   # galhos
            x, y = pts[k]
            dx = rnd.choice((-1, 1)) * rnd.uniform(40, 80)
            q = skia.Path(); q.moveTo(x, y); q.lineTo(x + dx, y + rnd.uniform(20, 60))
            c.drawPath(q, skia.Paint(AntiAlias=True, Color=col(WHITE, 230), Style=skia.Paint.kStroke_Style, StrokeWidth=4))
    return CH._layer(draw)


# ------------------------------------------------------------------ personagem: cabeça grande + moletom
def _busto(look: dict, expr: str, head_r: float, hoodie, facing=1, maos=None) -> tuple[Image.Image, tuple]:
    """Camada com cabeça (boneco do vídeo) + moletom; devolve (camada, centro da cabeça)."""
    S = int(head_r * 7)
    hx, hy = S / 2, head_r * 1.9
    sc = head_r / boneco.R
    sk = boneco.skeleton("stand")
    shx, shy = sk["head"]

    def draw(c):
        g = G(c, ow=9, ink=INK)
        # moletom (atrás da cabeça): capuz + tronco largo, vai até embaixo da camada
        top = hy + head_r * 0.72
        hood = skia.Path()
        hood.addRoundRect(skia.Rect.MakeLTRB(hx - head_r * 1.05, top - head_r * 0.25, hx + head_r * 1.05,
                                             top + head_r * 0.55), head_r * 0.4, head_r * 0.4)
        body = skia.Path()
        body.moveTo(hx - head_r * 1.15, top + head_r * 0.05)
        body.cubicTo(hx - head_r * 2.0, top + head_r * 0.25, hx - head_r * 2.25, top + head_r * 1.2,
                     hx - head_r * 2.0, S + 10)
        body.lineTo(hx + head_r * 2.0, S + 10)
        body.cubicTo(hx + head_r * 2.25, top + head_r * 1.2, hx + head_r * 2.0, top + head_r * 0.25,
                     hx + head_r * 1.15, top + head_r * 0.05)
        body.close()
        g.path(body, hoodie, ow=9, ink=INK)
        # sombra suave do lado
        c.save(); c.clipPath(body, True)
        c.drawCircle(hx + head_r * 2.4, S, head_r * 2.2, skia.Paint(AntiAlias=True, Color=col(shade(hoodie, 0.75), 120)))
        c.restore()
        g.path(hood, tint(hoodie, 0.12), ow=9, ink=INK)
        for s_ in (-1, 1):   # cordões
            g.line([(hx + s_ * head_r * 0.35, top + head_r * 0.5), (hx + s_ * head_r * 0.4, top + head_r * 1.25)], 7,
                   tint(hoodie, 0.6))
        g.line([(hx - head_r * 0.8, top + head_r * 1.9), (hx - head_r * 0.6, S)], 6, shade(hoodie, 0.7))
        # cabeça do boneco (corta o pescoço e o corpo de palito)
        c.save()
        clip = skia.Path()
        clip.addRect(skia.Rect.MakeLTRB(0, 0, S, hy + head_r * 0.98))
        c.clipPath(clip, True)
        lk = dict(look); lk.pop("neck", None)
        gy = hy - shy * sc
        boneco.draw_actor(c, hx - shx * sc * facing, gy, lk, "stand", expr, facing, sc, shadow=False)
        c.restore()
        if maos:
            maos(c, g, hx, hy, head_r)
    return CH._layer(draw, S, S), (int(hx), int(hy))


def _glove(g, x, y, ang, s=1.0):
    g.c.save(); g.c.translate(x, y); g.c.scale(s, s)
    boneco._hand(g, 0, 0, ang, "open")
    g.c.restore()


# ------------------------------------------------------------------ números enormes
def _numero(im: Image.Image, txt: str, caixa, cor, fonte: Path, grunge=False, rot=0.0):
    if not txt:
        return
    x0, y0, x1, y1 = caixa
    size = 260
    while size > 50:
        f = ImageFont.truetype(str(fonte), size)
        bb = ImageDraw.Draw(im).textbbox((0, 0), txt, font=f, stroke_width=size // 11)
        if bb[2] - bb[0] <= x1 - x0 and bb[3] - bb[1] <= y1 - y0:
            break
        size -= 6
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    bb = d.textbbox((0, 0), txt, font=f, stroke_width=size // 11)
    x = x0 + ((x1 - x0) - (bb[2] - bb[0])) / 2 - bb[0]
    y = y0 + ((y1 - y0) - (bb[3] - bb[1])) / 2 - bb[1]
    d.text((x + 8, y + 10), txt, font=f, fill=(0, 0, 0, 150), stroke_width=size // 11, stroke_fill=(0, 0, 0, 150))
    d.text((x, y), txt, font=f, fill=cor + (255,), stroke_width=size // 11, stroke_fill=(14, 14, 14, 255))
    if grunge:   # textura gasta no branco
        a = np.asarray(lay).copy()
        rng = np.random.default_rng(3)
        holes = rng.random(a.shape[:2]) < 0.0025
        holes = np.asarray(Image.fromarray((holes * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))
                           .filter(ImageFilter.GaussianBlur(1))) > 60
        white = (a[..., 0] > 200) & (a[..., 3] > 200)
        a[holes & white, :3] = (150, 150, 150)
        lay = Image.fromarray(a)
    if rot:
        lay = lay.rotate(rot, resample=Image.BICUBIC, center=((x0 + x1) / 2, (y0 + y1) / 2))
    im.alpha_composite(lay)


# ------------------------------------------------------------------ composição
def compor(conceito: dict, cast, out: Path, fontes: Path, variante: int = 0) -> dict:
    CH.FONTES_DIR = Path(fontes)
    fonte = Path(fontes) / "Anton-Regular.ttf"
    if isinstance(cast, dict):
        looks = {k.lower(): v for k, v in cast.items()}
    else:
        looks = {c["name"].lower(): c["look"] for c in (cast or []) if isinstance(c, dict) and c.get("name")}
    who = (conceito.get("who") or "").strip().lower()
    look = looks.get(who) or (list(looks.values())[0] if looks else {})
    bef, aft = conceito.get("before") or {}, conceito.get("after") or {}
    hoodie = HOODIES[(variante + sum(map(ord, who or "x"))) % len(HOODIES)]
    x0, x1 = 600, 540                     # raio: de cima (600) para baixo (540)
    im = _fundo(variante, x0, x1)
    im.alpha_composite(_brilhos(variante))

    # depois (direita): resultado atrás do personagem
    oa = aft.get("object") if aft.get("object") in CH.DESENHO else "cash"
    st_a = "glowing" if oa == "chart" else "normal"
    o = CH._crop_alpha(CH._objeto_layer(oa, aft.get("object_text", ""), "", st_a, YEL))
    CH._paste(im, o, 1085, 500, min(380 / o.height, 330 / o.width), 4)
    if boneco is not None and look is not None:
        ea = aft.get("emotion") if aft.get("emotion") in ("happy", "joy", "proud") else "happy"
        b, (hx, hy) = _busto(look, ea, 145, hoodie, -1)
        CH._paste(im, b, 880, 400, 1.0, 0, sticker=False, ancora=(hx, hy))
    # antes (esquerda): personagem segurando o problema
    ob = bef.get("object") if bef.get("object") in CH.DESENHO else "phone"
    ob = ob if ob in MAO else TROCA.get(ob, "phone")
    st_b = "cracked" if ob in ("phone", "card", "piggy", "mug") else "normal"
    if boneco is not None and look is not None:
        eb = bef.get("emotion") if bef.get("emotion") in boneco.EXPR else "worried"
        b, (hx, hy) = _busto(look, eb, 160, hoodie, 1)
        CH._paste(im, b, 270, 270, 1.0, 0, sticker=False, ancora=(hx, hy))
    o = CH._crop_alpha(CH._objeto_layer(ob, bef.get("object_text", ""), "", st_b, (255, 214, 0)))
    sc = min(300 / o.height, 270 / o.width)
    ox, oy = 462, 430
    CH._paste(im, o, ox, oy, sc, -12, sticker=False)
    # luvas segurando o objeto
    ow_, oh_ = o.width * sc, o.height * sc
    def maos(c):
        g = G(c, ow=6, ink=INK)
        _glove(g, ox - ow_ * 0.50, oy + oh_ * 0.22, 100, 1.9)
        _glove(g, ox + ow_ * 0.47, oy + oh_ * 0.30, -100, 1.9)
    im.alpha_composite(CH._layer(maos))
    if boneco is None:   # documentais: só objetos dos dois lados
        pass
    # raio por cima de tudo
    im.alpha_composite(_raio(x0, x1, variante))
    # números
    _numero(im, str(bef.get("number") or "")[:9].upper(), (20, 545, 560, 708), (250, 250, 250), fonte, grunge=True)
    _numero(im, str(aft.get("number") or aft.get("object_text") or "FIXED")[:10].upper(), (640, 14, 1265, 190), YEL, fonte)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W - 1, H - 1], outline=(12, 12, 16), width=5)
    im.convert("RGB").save(out, quality=90)
    return {"layout": "split", "objeto": f"{ob}>{oa}"}
