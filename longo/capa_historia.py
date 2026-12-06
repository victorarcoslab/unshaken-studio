"""Capa de vídeo longo feita para clique, ESPECÍFICA de cada história (2026-12-06, pedido do dono: as capas
estavam "horríveis e genéricas").

O que mudou em relação a capa_ctr.py (close do boneco + painel de cor + texto): a capa agora mostra a COISA
concreta da história, desenhada enorme (o celular com o saldo de $90, a pilha de caixas encalhadas, a carta de
"FINAL NOTICE", a maquininha com "DECLINED", a etiqueta de -15%...), o protagonista com a emoção forte reagindo a
ela, uma seta/círculo vermelho levando o olho até o detalhe e 2 a 4 palavras que COMPLETAM o título (não repetem).
Estrutura comum dos canais de histórias animadas e documentários com CTR alto (sujeito grande e legível no celular,
contraste alto, um ponto de tensão, pouco texto); nunca arte de ninguém: tudo é desenhado por código, com o mesmo
boneco do vídeo.

Entrada: o "conceito" que o Rei do SEO pede ao Gemini junto com o título (ver PROMPT_CONCEITO) ou, sem Gemini,
`conceito_por_regras`. Saída: JPG 1280x720 < 2 MB.

Rodízio de 3 dias: `variante` (0..n) troca composição (4), paleta (6) e fonte; o conteúdo (objeto, emoção, texto)
vem sempre da história.

Uso: compor(conceito, cast, out, fontes_dir, variante, canal="cashflow")
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import skia
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from capa_draw import G, INK, WHITE, col, shade, tint   # cópia de traco/draw.py (canais documentais não têm o traco)
try:
    from traco import boneco                                # bonecos: só nos canais com o motor traco
except ImportError:
    boneco = None

W, H = 1280, 720
RED = (232, 36, 48)
YEL = (255, 214, 0)
GRN = (60, 190, 100)

# ------------------------------------------------------------------ catálogo de objetos (o Gemini escolhe um)
OBJETOS = {
    "phone": "smartphone showing a notification or app screen (bank balance, message, order, review, alert)",
    "receipt": "long paper receipt or invoice with a big TOTAL",
    "letter": "official letter or document with a red stamp (FINAL NOTICE, DENIED, EVICTION, FIRED, AUDIT)",
    "terminal": "card payment terminal whose screen says DECLINED or a charge",
    "tag": "big price tag (discount, price)",
    "boxes": "stack of unsold cardboard boxes / inventory",
    "cash": "stacks of cash (can be burning or flying away)",
    "piggy": "piggy bank (can be cracked / empty)",
    "chart": "chart board with a line crashing down or shooting up",
    "calendar": "calendar page with a date or a number of days crossed out",
    "clock": "alarm clock (time pressure, hours, late)",
    "house": "house with a sign (SOLD, FOR SALE, FORECLOSED)",
    "shop": "small storefront with a sign on the window (CLOSED, OPEN, SALE)",
    "trap": "mousetrap with a cash bill as bait (a deal that is a trap)",
    "bomb": "cartoon bomb with lit fuse (a hidden risk about to blow up)",
    "chat": "big chat bubble with a message (insult, rumor, angry text, comment)",
    "card": "credit card (can be cracked / maxed out)",
    "car": "car with a price sign on the windshield",
    "envelope": "sealed envelope or anonymous note",
    "key": "big old key (mystery, secret, access)",
    "magnifier": "magnifying glass over a clue (footprint, fingerprint)",
    "mug": "coffee mug (can be spilled / broken)",
    "gift_card": "gift card (scams paid with gift cards)",
    "brain": "cartoon brain (mind, bias, decision)",
    "laptop": "laptop whose screen shows a word or number (crash, error, email, launch, followers)",
    "building": "tall office tower / headquarters (a company), can be cracked",
    "factory": "factory with chimneys (a company, a plant, production)",
    "bridge": "bridge or structure, can be cracked or collapsing (engineering)",
    "rocket": "rocket (launch, space, a bold bet)",
    "planet": "planet or the Earth (space, what-if science)",
    "map": "map with a red route or arrows (war, borders, geography)",
}
EMOCOES = ["shocked", "scared", "worried", "angry", "cry", "confused", "smug", "determined", "thinking", "sad"]
ESTADOS = ["normal", "burning", "cracked", "flying", "glowing"]

PROMPT_CONCEITO = (
    '"thumb_concept": {"object": one of [' + ", ".join(OBJETOS) + '] -- the ONE concrete thing from THIS story that '
    'carries the tension (the declined card, the $90 balance, the dead stock, the angry text), never a generic symbol; '
    '"object_text": what is WRITTEN on that object in huge letters, max 9 characters, specific to the story and '
    'different from the thumbnail text (one dollar amount from the script like "$90.00" or "-$6,000", or one word like '
    'DECLINED, ILLEGAL, DENIED, -15%), never empty for money stories; "object_sub": tiny label above it, max 16 '
    'characters (e.g. "Balance", "Kitchen rent"), or ""; "state": one of [' + ", ".join(ESTADOS) + ']; '
    '"emotion": the protagonist\'s face at that moment, one of [' + ", ".join(EMOCOES) + '] (use shocked only for a '
    'sudden surprise; dread is worried or scared, loss is sad or cry, conflict is angry, a calm fix is determined); '
    'if no object in the list really is the thing in the story, pick the one that shows the MONEY or the MESSAGE '
    'involved (phone, receipt, letter), never an object that is something else; "who": the protagonist\'s name exactly as '
    'in the characters list; "rival": another character name if the story is a conflict between two people, else ""; '
    '"rival_emotion": one of the emotions or ""}')

# --------------------------------------------------------------- paletas (fundo, fundo2, destaque, texto, contorno)
PALETAS = [
    ((255, 206, 0), (255, 150, 0), RED, WHITE, INK),          # amarelo quente
    ((18, 22, 40), (40, 60, 120), YEL, WHITE, INK),            # azul noite
    ((230, 30, 50), (120, 0, 20), YEL, WHITE, INK),            # vermelho alarme
    ((0, 170, 255), (0, 80, 200), YEL, WHITE, INK),            # azul elétrico
    ((40, 200, 110), (0, 110, 70), YEL, WHITE, INK),           # verde dinheiro
    ((245, 240, 230), (210, 200, 185), RED, INK, WHITE),       # papel claro
]
FONTES = ["Anton-Regular.ttf", "Montserrat-ExtraBold.ttf", "Anton-Regular.ttf", "Chewy-Regular.ttf",
          "Anton-Regular.ttf", "PermanentMarker-Regular.ttf"]
LAYOUTS = ["reacao", "heroi", "duelo", "close"]


# ================================================================== camadas (skia -> PIL RGBA)
def _layer(draw, w=W, h=H) -> Image.Image:
    info = skia.ImageInfo.Make(w, h, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
    s = skia.Surface.MakeRaster(info)
    c = s.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    draw(c)
    a = s.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kUnpremul_AlphaType)
    return Image.fromarray(np.ascontiguousarray(a), "RGBA")


def _sticker(im: Image.Image, rim=9, rim_c=WHITE, sh=(14, 18), sh_a=150) -> Image.Image:
    """Borda branca (adesivo) + sombra projetada, para o elemento saltar do fundo."""
    a = im.split()[-1]
    big = a.filter(ImageFilter.MaxFilter(rim * 2 + 1)) if rim else a
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    if sh_a:
        s = Image.new("RGBA", im.size, (10, 10, 20, 0))
        s.putalpha(big.point(lambda v: v * sh_a // 255).filter(ImageFilter.GaussianBlur(10)))
        out.alpha_composite(s, sh)
    if rim:
        r = Image.new("RGBA", im.size, rim_c + (255,))
        r.putalpha(big)
        out.alpha_composite(r)
    out.alpha_composite(im)
    return out


def _font(fontes: Path, nome: str, size: int):
    for p in (fontes / nome, fontes / "Anton-Regular.ttf"):
        if p.exists():
            return skia.Font(skia.Typeface.MakeFromFile(str(p)), size)
    return skia.Font(skia.Typeface.MakeDefault(), size)


FONTES_DIR = Path(__file__).resolve().parent / "fonts"


def _txt(g, s, x, y, size, fill=INK, align="center", font="Anton-Regular.ttf", ow=0, ink=INK, maxw=None):
    f = _font(FONTES_DIR, font, size)
    w = f.measureText(s)
    if maxw and w > maxw:
        f = _font(FONTES_DIR, font, max(10, int(size * maxw / w)))
        w = f.measureText(s)
    x0 = x - w / 2 if align == "center" else (x - w if align == "right" else x)
    if ow:
        g.c.drawString(s, x0, y, f, skia.Paint(AntiAlias=True, Color=col(ink), Style=skia.Paint.kStroke_Style,
                                               StrokeWidth=ow, StrokeJoin=skia.Paint.kRound_Join))
    g.c.drawString(s, x0, y, f, skia.Paint(AntiAlias=True, Color=col(fill)))
    return w


def _money_color(t: str):
    t = t.strip()
    if t.startswith("-") or t.startswith("$0") or re.fullmatch(r"\$?0(\.00)?", t):
        return RED
    return None


# ================================================================== objetos (centro em 0,0; caixa ~ -220..220)
def o_phone(g, t, sub, st, acc):
    g.c.save(); g.c.rotate(-8)
    g.rect(-150, -260, 300, 520, (34, 36, 48), r=42, ow=9, ink=INK)
    g.rect(-128, -232, 256, 466, (240, 244, 250), r=22, ow=0)
    g.rect(-46, -248, 92, 14, (20, 20, 26), r=7, ow=0)
    # cartão de notificação
    g.rect(-114, -150, 228, 210, WHITE, r=20, ow=6, ink=(200, 204, 214))
    g.oval(-80, -112, 22, 22, acc if acc != WHITE else GRN, ow=0)
    money = bool(re.search(r"[$€£]|\d", t or ""))
    _txt(g, (sub or ("Balance" if money else "Now"))[:16], -48, -102, 30, (90, 96, 110), align="left", font="Montserrat-ExtraBold.ttf", maxw=150)
    c = _money_color(t) or (RED if st in ("cracked", "burning") else INK)
    _txt(g, t or "$0.00", 0, 20, 96, c, maxw=208)
    for i in range(3):
        g.rect(-110, 90 + i * 40, 220 - i * 50, 18, (214, 218, 228), r=9, ow=0)
    g.c.restore()
    if st == "cracked":
        g.line([(60, -225), (90, -170), (70, -150), (120, -60)], 5, (60, 60, 70))
        g.line([(60, 140), (20, 190), (50, 225)], 5, (60, 60, 70))


def o_receipt(g, t, sub, st, acc):
    g.c.save(); g.c.rotate(6)
    pts = [(-140, -270), (140, -270), (140, 250)]
    for i in range(14):
        x = 140 - (i + 1) * 20
        pts.append((x + 10, 270 if i % 2 == 0 else 250))
    pts.append((-140, 250))
    g.poly(pts, (252, 250, 242), ow=8, ink=INK)
    _txt(g, (sub or "INVOICE").upper()[:16], 0, -200, 44, INK, maxw=240)
    for i in range(6):
        g.line([(-110, -150 + i * 36), (40 - (i % 3) * 30, -150 + i * 36)], 7, (170, 170, 180))
        g.line([(70, -150 + i * 36), (110, -150 + i * 36)], 7, (170, 170, 180))
    g.line([(-120, 80), (120, 80)], 5, INK)
    _txt(g, "TOTAL", -110, 130, 34, INK, align="left", font="Montserrat-ExtraBold.ttf")
    _txt(g, t or "???", 0, 220, 92, _money_color(t) or RED, maxw=250)
    g.c.restore()


def _stamp(g, t, x, y, ang, color=RED, size=70, w=None):
    g.c.save(); g.c.translate(x, y); g.c.rotate(ang)
    f = _font(FONTES_DIR, "Anton-Regular.ttf", size)
    tw = min(w or 9999, f.measureText(t))
    pw = tw + 50
    g.rect(-pw / 2, -size * 0.75, pw, size * 1.15, None, r=10, ow=10, ink=color)
    _txt(g, t, 0, size * 0.28, size, color, maxw=tw)
    g.c.restore()


def o_letter(g, t, sub, st, acc):
    g.c.save(); g.c.rotate(-5)
    g.rect(-170, -240, 340, 470, (252, 250, 244), r=8, ow=8, ink=INK)
    g.rect(-170, -240, 340, 70, (60, 70, 100), r=8, ow=8, ink=INK)
    _txt(g, (sub or "NOTICE").upper()[:16], 0, -190, 40, WHITE, maxw=300)
    for i in range(8):
        g.line([(-130, -120 + i * 34), (130 - (i % 3) * 40, -120 + i * 34)], 7, (170, 170, 182))
    g.c.restore()
    if t:
        _stamp(g, t.upper()[:14], 0, 40, -14, RED, 84, 300)


def o_terminal(g, t, sub, st, acc):
    g.c.save(); g.c.rotate(-6)
    g.rect(-140, -250, 280, 500, (50, 54, 66), r=36, ow=9, ink=INK)
    g.rect(-112, -220, 224, 170, (200, 40, 50) if (t or "DECLINED").upper().startswith("DECL") else (30, 160, 90),
           r=14, ow=6, ink=INK)
    _txt(g, (t or "DECLINED").upper()[:12], 0, -115, 64, WHITE, maxw=200)
    if sub:
        _txt(g, sub[:16], 0, -70, 28, WHITE, font="Montserrat-ExtraBold.ttf", maxw=200)
    for r_ in range(4):
        for c_ in range(3):
            g.rect(-90 + c_ * 64, -20 + r_ * 56, 52, 42, (226, 228, 236) if not (r_ == 3 and c_ == 2) else GRN,
                   r=9, ow=5, ink=INK)
    g.c.restore()


def o_tag(g, t, sub, st, acc):
    g.c.save(); g.c.rotate(-10)
    p = [(-120, -200), (120, -200), (120, 220), (-120, 220)]
    g.poly([(-60, -260), (60, -260), (120, -200)] + p[1:] + [(-120, -200)], (255, 226, 60) if acc != YEL else (255, 120, 60),
           ow=9, ink=INK)
    g.oval(0, -210, 22, 22, WHITE, ow=7, ink=INK)
    g.curve((0, -232), (60, -330), (150, -320), 7, INK)
    _txt(g, t or "-50%", 0, 60, 170, RED if (t or "").startswith("-") else INK, maxw=228)
    if sub:
        _txt(g, sub.upper()[:16], 0, 130, 40, INK, maxw=210)
    g.c.restore()


def o_boxes(g, t, sub, st, acc):
    bx = (214, 168, 112)
    for (x, y, s) in ((-150, 120, 1.0), (40, 120, 1.0), (-60, -60, 1.0), (130, -60, 0.8), (-30, -230, 0.9)):
        w, h = 180 * s, 170 * s
        g.rect(x - w / 2, y - h / 2, w, h, bx, r=6, ow=8, ink=INK)
        g.rect(x - 22 * s, y - h / 2, 44 * s, h, tint(bx, 0.3), ow=0)
        g.line([(x - w / 2 + 6, y - h / 2 + 34 * s), (x + w / 2 - 6, y - h / 2 + 34 * s)], 5, shade(bx, 0.7))
        g.rect(x - w / 2, y - h / 2, w, h, None, r=6, ow=8, ink=INK)
    if t:
        g.c.save(); g.c.translate(-40, 120); g.c.rotate(-8)
        g.rect(-150, -60, 300, 110, WHITE, r=10, ow=8, ink=INK)
        _txt(g, t[:14], 0, 30, 84, _money_color(t) or RED, maxw=270)
        g.c.restore()


def _flames(g, x0, x1, y, h):
    n = 6
    for i in range(n):
        x = x0 + (x1 - x0) * (i + 0.5) / n
        hh = h * (0.7 + 0.3 * math.sin(i * 2.3))
        for c, k in (((240, 80, 30), 1.0), ((255, 180, 40), 0.65), ((255, 240, 150), 0.3)):
            p = skia.Path()
            p.moveTo(x - 46 * k, y)
            p.quadTo(x - 50 * k, y - hh * k * 0.6, x, y - hh * k)
            p.quadTo(x + 50 * k, y - hh * k * 0.6, x + 46 * k, y)
            p.close()
            g.path(p, c, ow=0)


def o_cash(g, t, sub, st, acc):
    for i, (x, y) in enumerate(((-90, 120), (90, 120), (0, 40), (-90, -40), (90, -40), (0, -120))):
        g.rect(x - 120, y - 52, 240, 104, (110, 190, 120), r=8, ow=7, ink=INK)
        g.oval(x, y, 34, 34, (170, 225, 170), ow=5, ink=shade((110, 190, 120), 0.5))
        g.rect(x - 16, y - 52, 32, 104, (240, 236, 220), ow=4, ink=INK)
        _txt(g, "$", x, y + 18, 50, shade((110, 190, 120), 0.4))
    if st == "burning":
        _flames(g, -220, 220, -100, 260)
    if st == "flying":
        for x, y, a in ((-190, -250, -20), (170, -290, 15)):
            g.c.save(); g.c.translate(x, y); g.c.rotate(a)
            g.rect(-90, -38, 180, 76, (110, 190, 120), r=6, ow=7, ink=INK)
            g.oval(0, 0, 24, 24, (170, 225, 170), ow=4, ink=shade((110, 190, 120), 0.5))
            g.c.restore()
    if t:
        _stamp(g, t[:12], 0, 230, -6, RED, 80, 360)


def o_piggy(g, t, sub, st, acc):
    pk = (250, 160, 175)
    g.oval(0, 0, 230, 180, pk, ow=9, ink=INK)
    g.oval(210, -10, 60, 50, tint(pk, 0.2), ow=8, ink=INK)
    g.oval(195, -10, 8, 14, INK, ow=0); g.oval(225, -10, 8, 14, INK, ow=0)
    g.poly([(60, -160), (120, -250), (150, -140)], pk, ow=8, ink=INK)
    g.oval(110, -60, 14, 18, INK, ow=0)
    g.rect(-60, -186, 120, 22, shade(pk, 0.6), r=8, ow=0)
    for dx in (-130, 90):
        g.rect(dx - 34, 150, 68, 80, pk, r=14, ow=8, ink=INK)
    if st == "cracked" or not st or st == "normal":
        g.line([(-40, -178), (-10, -100), (-50, -30), (0, 40), (-30, 120)], 8, INK)
        g.line([(-10, -100), (50, -80)], 6, INK)
    if t:
        _stamp(g, t[:12], -20, 60, -8, RED, 70, 300)


def o_chart(g, t, sub, st, acc):
    up = st == "glowing" or (t or "").startswith("+")
    g.rect(-230, -220, 460, 400, WHITE, r=16, ow=9, ink=INK)
    for i in range(1, 5):
        g.line([(-200, -220 + i * 80), (200, -220 + i * 80)], 3, (220, 224, 232))
    pts = [(-190, 120), (-120, 40), (-60, 80), (10, -60), (80, -20), (190, -170)] if up else \
          [(-190, -160), (-120, -110), (-60, -150), (10, -30), (80, -60), (190, 140)]
    c = GRN if up else RED
    g.line(pts, 22, INK); g.line(pts, 14, c)
    ax, ay = pts[-1]; px, py = pts[-2]
    ang = math.atan2(ay - py, ax - px)
    tip = (ax + 40 * math.cos(ang), ay + 40 * math.sin(ang))
    l = (ax + 34 * math.cos(ang + 2.2), ay + 34 * math.sin(ang + 2.2))
    r_ = (ax + 34 * math.cos(ang - 2.2), ay + 34 * math.sin(ang - 2.2))
    g.poly([tip, l, r_], c, ow=7, ink=INK)
    if t:
        g.rect(-210, 190, 420, 100, c, r=14, ow=8, ink=INK)
        _txt(g, t[:14], 0, 272, 86, WHITE, maxw=390)


def o_calendar(g, t, sub, st, acc):
    g.rect(-200, -230, 400, 450, WHITE, r=18, ow=9, ink=INK)
    g.rect(-200, -230, 400, 110, RED, r=18, ow=9, ink=INK)
    for x in (-110, 110):
        g.rect(x - 14, -270, 28, 80, (200, 204, 214), r=10, ow=7, ink=INK)
    _txt(g, (sub or "DEADLINE").upper()[:14], 0, -152, 54, WHITE, maxw=360)
    if t:
        _txt(g, t[:12], 0, 120, 190, INK, maxw=360)
    else:
        for r_ in range(3):
            for c_ in range(4):
                x, y = -150 + c_ * 100, -60 + r_ * 90
                g.line([(x - 26, y - 26), (x + 26, y + 26)], 9, RED)
                g.line([(x + 26, y - 26), (x - 26, y + 26)], 9, RED)


def o_clock(g, t, sub, st, acc):
    for s_ in (-1, 1):
        g.oval(s_ * 130, -190, 70, 60, (240, 200, 60), ow=9, ink=INK)
        g.line([(s_ * 160, 170), (s_ * 200, 240)], 16, INK)
    g.oval(0, 0, 220, 220, RED, ow=10, ink=INK)
    g.oval(0, 0, 180, 180, WHITE, ow=7, ink=INK)
    for i in range(12):
        a = math.radians(i * 30)
        g.line([(150 * math.sin(a), -150 * math.cos(a)), (170 * math.sin(a), -170 * math.cos(a))], 8, INK)
    g.line([(0, 0), (0, -120)], 14, INK); g.line([(0, 0), (90, 40)], 14, INK)
    g.oval(0, 0, 16, 16, INK, ow=0)
    if t:
        g.rect(-160, 50, 320, 90, YEL, r=12, ow=7, ink=INK)
        _txt(g, t[:10], 0, 125, 80, INK, maxw=290)


def o_house(g, t, sub, st, acc):
    g.rect(-200, -60, 400, 280, (250, 236, 200), ow=9, ink=INK)
    g.poly([(-240, -50), (0, -260), (240, -50)], (200, 70, 60), ow=9, ink=INK)
    g.rect(-40, 80, 80, 140, (150, 100, 70), ow=7, ink=INK)
    for x in (-140, 80):
        g.rect(x, 0, 70, 70, (150, 210, 245), ow=7, ink=INK)
    g.line([(170, 220), (170, 20)], 14, (130, 90, 60))
    g.c.save(); g.c.translate(170, 10); g.c.rotate(-8)
    g.rect(-120, -60, 240, 110, WHITE, r=8, ow=8, ink=INK)
    _txt(g, (t or "FOR SALE").upper()[:12], 0, 22, 72, RED, maxw=210)
    g.c.restore()
    if st == "burning":
        _flames(g, -200, 200, -40, 230)


def o_shop(g, t, sub, st, acc):
    g.rect(-240, -200, 480, 420, (90, 140, 200), ow=9, ink=INK)
    for i in range(8):
        g.poly([(-240 + i * 60, -200), (-180 + i * 60, -200), (-180 + i * 60, -130), (-210 + i * 60, -110),
                (-240 + i * 60, -130)], RED if i % 2 == 0 else WHITE, ow=6, ink=INK)
    g.rect(-200, -80, 240, 220, (200, 230, 250), ow=7, ink=INK)
    g.rect(80, -60, 120, 280, (150, 100, 70), ow=7, ink=INK)
    _txt(g, (sub or "SHOP").upper()[:12], 0, -232, 56, WHITE, ow=10, ink=INK, maxw=420)
    g.c.save(); g.c.translate(-80, 30); g.c.rotate(-6)
    g.line([(-60, -80), (0, -40), (60, -80)], 5, INK)
    g.rect(-120, -40, 240, 100, WHITE, r=8, ow=8, ink=INK)
    _txt(g, (t or "CLOSED").upper()[:10], 0, 36, 76, RED, maxw=210)
    g.c.restore()


def o_trap(g, t, sub, st, acc):
    g.rect(-240, 60, 480, 120, (200, 150, 96), r=10, ow=9, ink=INK)
    g.line([(-160, 70), (160, 70)], 10, (150, 150, 160))
    g.arc(-100, 70, 100, 150, 180, 180, 12, (160, 160, 170))
    g.line([(-200, 70), (-200, -60)], 10, (150, 150, 160))
    g.c.save(); g.c.translate(110, 20); g.c.rotate(-10)
    g.rect(-120, -52, 240, 104, (110, 190, 120), r=8, ow=7, ink=INK)
    g.oval(0, 0, 34, 34, (170, 225, 170), ow=5, ink=shade((110, 190, 120), 0.5))
    _txt(g, (t or "$")[:8], 0, 22, 64, shade((110, 190, 120), 0.35), maxw=200)
    g.c.restore()


def o_bomb(g, t, sub, st, acc):
    g.oval(0, 40, 200, 200, (40, 42, 54), ow=9, ink=INK)
    g.oval(-70, -30, 50, 36, (90, 94, 110), ow=0)
    g.rect(-50, -190, 100, 60, (70, 72, 86), r=8, ow=8, ink=INK)
    g.curve((0, -190), (40, -280), (120, -260), 10, (150, 110, 70))
    for i, c in enumerate(((255, 200, 40), (255, 120, 30), WHITE)):
        g.oval(124, -262, 40 - i * 12, 40 - i * 12, c, ow=0)
    if t:
        _txt(g, t[:10], 0, 90, 110, YEL, maxw=320)


def o_chat(g, t, sub, st, acc):
    p = skia.Path()
    p.addRoundRect(skia.Rect.MakeXYWH(-250, -180, 500, 300), 50, 50)
    g.path(p, WHITE, ow=9, ink=INK)
    g.poly([(-150, 110), (-200, 210), (-60, 116)], WHITE, ow=0)
    g.line([(-150, 118), (-200, 210), (-60, 120)], 9, INK)
    g.oval(-200, -130, 28, 28, RED, ow=5, ink=INK)
    _txt(g, (sub or "New message")[:18], -160, -118, 30, (100, 100, 110), align="left",
         font="Montserrat-ExtraBold.ttf", maxw=360)
    words = (t or "...").split()
    lines = [" ".join(words[:2]), " ".join(words[2:4])] if len(words) > 2 else [" ".join(words)]
    for i, ln in enumerate(lines):
        _txt(g, ln, 0, -10 + i * 100 if len(lines) > 1 else 40, 96, INK, maxw=440)


def o_card(g, t, sub, st, acc):
    g.c.save(); g.c.rotate(-12)
    g.rect(-250, -160, 500, 320, (40, 60, 150), r=30, ow=9, ink=INK)
    g.rect(-250, -100, 500, 54, (16, 20, 40), ow=0)
    g.rect(-190, -20, 90, 66, (240, 200, 80), r=10, ow=6, ink=INK)
    _txt(g, "•••• 4821", 80, 110, 46, WHITE, font="Montserrat-ExtraBold.ttf")
    if st == "cracked":
        g.line([(140, -160), (110, -90), (150, -40), (120, 30)], 9, WHITE)
    g.c.restore()
    if t:
        _stamp(g, t[:12], 0, 250, -6, RED, 90, 420)


def o_car(g, t, sub, st, acc):
    red = (214, 64, 60)
    g.poly([(-300, 120), (-290, 20), (-170, 0), (-100, -110), (110, -110), (190, 0), (300, 30), (300, 120)], red,
           ow=9, ink=INK)
    g.poly([(-80, -90), (0, -90), (0, -10), (-140, -10)], (190, 225, 250), ow=6, ink=INK)
    g.poly([(20, -90), (100, -90), (160, -10), (20, -10)], (190, 225, 250), ow=6, ink=INK)
    for x in (-170, 170):
        g.oval(x, 120, 62, 62, (40, 40, 48), ow=8, ink=INK); g.oval(x, 120, 26, 26, (190, 190, 200), ow=0)
    g.c.save(); g.c.translate(0, -150); g.c.rotate(-6)
    g.rect(-150, -60, 300, 110, YEL, r=10, ow=8, ink=INK)
    _txt(g, (t or "$0")[:10], 0, 30, 90, INK, maxw=270)
    g.c.restore()


def o_envelope(g, t, sub, st, acc):
    g.c.save(); g.c.rotate(-8)
    g.rect(-240, -150, 480, 300, (250, 244, 226), r=8, ow=9, ink=INK)
    g.poly([(-240, -150), (0, 40), (240, -150)], (236, 226, 200), ow=8, ink=INK)
    g.oval(0, 30, 50, 50, (190, 30, 40), ow=7, ink=INK)
    g.c.restore()
    if t:
        _stamp(g, t[:14], 0, 130, -4, RED, 72, 400)


def o_key(g, t, sub, st, acc):
    gold = (240, 196, 60)
    g.c.save(); g.c.rotate(-30)
    g.oval(-170, 0, 110, 110, gold, ow=10, ink=INK)
    g.oval(-170, 0, 50, 50, (30, 30, 40), ow=8, ink=INK)
    g.rect(-70, -26, 330, 52, gold, r=10, ow=9, ink=INK)
    for x in (170, 220):
        g.rect(x, 20, 34, 70, gold, ow=8, ink=INK)
    g.c.restore()
    if t:
        _txt(g, t[:12], 40, 230, 80, YEL, ow=12, maxw=400)


def o_magnifier(g, t, sub, st, acc):
    g.rect(-250, -200, 420, 360, (250, 246, 236), r=10, ow=8, ink=INK)
    for x, y in ((-170, 60), (-90, -20), (-10, 40)):
        g.oval(x, y, 26, 40, (120, 100, 90), ow=0)
    g.line([(110, 110), (240, 250)], 40, INK); g.line([(110, 110), (240, 250)], 26, (150, 100, 60))
    g.oval(20, 20, 150, 150, (200, 230, 250), ow=14, ink=INK, a=160)
    g.oval(20, 20, 150, 150, None, ow=14, ink=INK)
    if t:
        _txt(g, t[:10], 20, 50, 90, RED, maxw=240)


def o_mug(g, t, sub, st, acc):
    g.c.save()
    if st in ("cracked", "flying"):
        g.c.rotate(-70)
    g.rect(-140, -180, 280, 330, WHITE, r=30, ow=10, ink=INK)
    g.arc(140, -20, 80, 90, -90, 180, 22, INK); g.arc(140, -20, 80, 90, -90, 180, 12, WHITE)
    if t:
        _txt(g, t[:8], 0, 20, 90, RED, maxw=240)
    g.c.restore()
    if st in ("cracked", "flying"):
        p = skia.Path(); p.addOval(skia.Rect.MakeLTRB(-260, 150, 200, 270))
        g.path(p, (120, 80, 50), ow=7, ink=INK)


def o_gift_card(g, t, sub, st, acc):
    g.c.save(); g.c.rotate(10)
    g.rect(-230, -150, 460, 300, (150, 60, 200), r=28, ow=9, ink=INK)
    g.rect(-40, -150, 80, 300, YEL, ow=0); g.rect(-230, -30, 460, 60, YEL, ow=0)
    g.rect(-230, -150, 460, 300, None, r=28, ow=9, ink=INK)
    _txt(g, t or "$500", 0, 120, 90, WHITE, ow=12, maxw=380)
    _txt(g, (sub or "GIFT CARD").upper()[:14], 0, -90, 50, WHITE, ow=10, maxw=380)
    g.c.restore()


def o_brain(g, t, sub, st, acc):
    pk = (250, 170, 190)
    for x, y, r in ((-120, -40, 120), (0, -110, 130), (120, -40, 120), (-60, 60, 120), (80, 60, 120)):
        g.oval(x, y, r, r * 0.85, pk, ow=9, ink=INK)
    for x, y, r in ((-120, -40, 120), (0, -110, 130), (120, -40, 120), (-60, 60, 120), (80, 60, 120)):
        g.oval(x, y, r - 6, r * 0.85 - 6, pk, ow=0)
    for pts in ([(-160, -60), (-100, -20), (-140, 40)], [(20, -160), (-10, -80), (40, -30)],
                [(120, 0), (160, 60), (100, 110)]):
        g.line(pts, 8, shade(pk, 0.6))
    if t:
        _stamp(g, t[:12], 0, 30, -8, RED, 76, 380)


def o_laptop(g, t, sub, st, acc):
    g.rect(-250, -200, 500, 320, (50, 54, 66), r=20, ow=9, ink=INK)
    bad = st == "cracked" or bool(re.search(r"error|crash|fail|fired|denied|-", (t or "").lower()))
    g.rect(-224, -176, 448, 270, (200, 40, 50) if bad else (40, 120, 220), r=10, ow=0)
    if sub:
        _txt(g, sub[:20], 0, -110, 36, WHITE, font="Montserrat-ExtraBold.ttf", maxw=400)
    _txt(g, (t or "ERROR")[:12], 0, 30, 120, WHITE, maxw=410)
    g.poly([(-300, 120), (300, 120), (340, 170), (-340, 170)], (190, 196, 208), ow=9, ink=INK)


def o_building(g, t, sub, st, acc):
    g.rect(-150, -300, 300, 560, (90, 120, 170), ow=9, ink=INK)
    for r_ in range(7):
        for c_ in range(3):
            g.rect(-115 + c_ * 85, -260 + r_ * 70, 60, 44, (200, 228, 250) if (r_ + c_) % 3 else (250, 220, 120),
                   ow=5, ink=INK)
    if st == "cracked":
        g.line([(-150, -120), (-60, -60), (-90, 20), (10, 90), (-20, 180), (60, 260)], 12, INK)
    if t:
        g.rect(-200, -380, 400, 100, WHITE, r=10, ow=8, ink=INK)
        _txt(g, t[:12], 0, -302, 80, RED if st == "cracked" else INK, maxw=370)


def o_factory(g, t, sub, st, acc):
    for x, h in ((-170, 300), (-90, 240)):
        g.rect(x - 30, -h, 60, h, (170, 90, 70), ow=8, ink=INK)
        for i, r in enumerate((40, 55, 70)):
            g.oval(x + i * 30, -h - 40 - i * 50, r, r * 0.7, (200, 200, 210), ow=6, ink=(120, 120, 130))
    g.poly([(-240, 200), (-240, -40), (-120, 40), (-120, -40), (0, 40), (0, -40), (120, 40), (240, 40), (240, 200)],
           (200, 120, 90), ow=9, ink=INK)
    for x in (-180, -60, 60, 180):
        g.rect(x - 30, 80, 60, 60, (250, 220, 120), ow=6, ink=INK)
    if t:
        _stamp(g, t[:12], 0, 160, -6, RED, 80, 420)


def o_bridge(g, t, sub, st, acc):
    g.rect(-280, 120, 560, 120, (90, 160, 220), ow=0)
    for x in (-170, 170):
        g.rect(x - 26, -220, 52, 360, (180, 180, 190), ow=8, ink=INK)
    g.curve((-280, -40), (-170, -300), (-26, -40), 9, INK); g.curve((26, -40), (170, -300), (280, -40), 9, INK)
    if st == "cracked":
        g.poly([(-280, 0), (-30, 0), (-10, 40), (-280, 40)], (150, 150, 160), ow=8, ink=INK)
        g.c.save(); g.c.rotate(18, 30, 20)
        g.poly([(30, 0), (280, 0), (280, 40), (50, 40)], (150, 150, 160), ow=8, ink=INK)
        g.c.restore()
    else:
        g.rect(-280, 0, 560, 40, (150, 150, 160), ow=8, ink=INK)
    if t:
        _txt(g, t[:12], 0, 230, 100, YEL, ow=14, maxw=500)


def o_rocket(g, t, sub, st, acc):
    g.c.save(); g.c.rotate(25)
    p = skia.Path(); p.moveTo(0, -300); p.quadTo(110, -180, 90, 140); p.lineTo(-90, 140); p.quadTo(-110, -180, 0, -300)
    g.path(p, WHITE, ow=9, ink=INK)
    g.oval(0, -110, 48, 48, (120, 200, 250), ow=8, ink=INK)
    for s_ in (-1, 1):
        g.poly([(s_ * 90, 40), (s_ * 170, 170), (s_ * 80, 140)], RED, ow=8, ink=INK)
    _flames(g, -80, 80, 300, 160) if st != "cracked" else None
    if t:
        _txt(g, t[:8], 0, 60, 70, RED, maxw=150)
    g.c.restore()


def o_planet(g, t, sub, st, acc):
    g.oval(0, 0, 230, 230, (60, 140, 230), ow=10, ink=INK)
    for x, y, rx, ry in ((-80, -60, 90, 60), (90, 60, 70, 90), (-40, 120, 60, 40)):
        g.oval(x, y, rx, ry, (90, 190, 110), ow=6, ink=shade((90, 190, 110), 0.6))
    g.oval(0, 0, 230, 230, None, ow=10, ink=INK)
    if st == "burning":
        _flames(g, -200, 200, -150, 200)
    if st == "cracked":
        g.line([(-200, -100), (-60, -20), (-100, 80), (60, 140)], 12, INK)
    if t:
        _txt(g, t[:10], 0, 50, 120, YEL, ow=16, maxw=420)


def o_map(g, t, sub, st, acc):
    g.c.save(); g.c.rotate(-4)
    g.rect(-280, -200, 560, 400, (240, 226, 190), r=8, ow=9, ink=INK)
    for pts in ([(-260, -120), (-120, -170), (-40, -80), (-140, 20), (-250, 0)],
                [(20, -160), (200, -180), (250, -40), (120, 60), (40, -20)],
                [(-200, 80), (-40, 60), (60, 160), (-180, 180)]):
        g.poly(pts, (170, 200, 140), ow=5, ink=(110, 130, 90))
    g.line([(-180, -60), (-60, -40), (60, -90), (170, -110)], 16, RED)
    g.poly([(190, -116), (150, -140), (160, -86)], RED, ow=0)
    g.line([(-120, 130), (0, 90), (110, 40)], 16, (40, 70, 200))
    g.c.restore()
    if t:
        _stamp(g, t[:12], 0, 150, -5, RED, 76, 420)


DESENHO = {k: globals()["o_" + k] for k in OBJETOS}


# ================================================================== personagem (bust grande)
POSE_DA_EMOCAO = {"shocked": "grab", "scared": "grab", "worried": "think", "angry": "point", "cry": "slump",
                  "confused": "shrug", "smug": "crossed", "determined": "crossed", "thinking": "think", "sad": "slump"}
if boneco is not None:
    boneco.POSES["grab"] = dict(b=(-128, -172), f=(128, 172), lb=(-12, -12), lf=(12, 12), tilt=-3)   # mãos para cima, ao lado da cabeça


def personagem(look, expr="shocked", facing=1, head_r=150, pose=None) -> tuple[Image.Image, tuple]:
    """Desenha o boneco grande numa camada do tamanho da capa, cabeça em (0,0) relativa. Devolve camada e centro."""
    pose = pose or POSE_DA_EMOCAO.get(expr, "open")
    sc = head_r / boneco.R
    sk = boneco.skeleton(pose)
    hx, hy = sk["head"]
    S = int(head_r * 9)
    def draw(c):
        boneco.draw_actor(c, S / 2 - hx * sc * (1 if facing >= 0 else -1), S / 2 - hy * sc, look, pose, expr,
                          facing, sc, shadow=False)
    return _layer(draw, S, S), (S // 2, S // 2)


# ================================================================== fundo e destaques
def fundo(pal, lay, foco):
    bg, bg2, acc, _, _ = pal
    def draw(c):
        g = G(c)
        sh = skia.GradientShader.MakeRadial(center=foco, radius=W * 0.9, colors=[col(tint(bg, 0.12)), col(bg2)])
        c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Shader=sh))
        # raios de "explosão" atrás do objeto (energia, leva o olho)
        for i in range(18):
            a0 = math.radians(i * 20)
            p = skia.Path(); p.moveTo(*foco)
            p.lineTo(foco[0] + 1600 * math.cos(a0), foco[1] + 1600 * math.sin(a0))
            p.lineTo(foco[0] + 1600 * math.cos(a0 + 0.17), foco[1] + 1600 * math.sin(a0 + 0.17))
            p.close()
            c.drawPath(p, skia.Paint(AntiAlias=True, Color=col(WHITE, 26)))
        g.glow(foco[0], foco[1], 380, WHITE, 120)
    return _layer(draw)


def seta(de, ate, cor=RED):
    def draw(c):
        g = G(c)
        (x0, y0), (x1, y1) = de, ate
        mx, my = (x0 + x1) / 2, min(y0, y1) - 90
        p = skia.Path(); p.moveTo(x0, y0); p.quadTo(mx, my, x1, y1)
        c.drawPath(p, skia.Paint(AntiAlias=True, Color=col(WHITE), Style=skia.Paint.kStroke_Style, StrokeWidth=40,
                                 StrokeCap=skia.Paint.kRound_Cap))
        c.drawPath(p, skia.Paint(AntiAlias=True, Color=col(cor), Style=skia.Paint.kStroke_Style, StrokeWidth=24,
                                 StrokeCap=skia.Paint.kRound_Cap))
        ang = math.atan2(y1 - my, x1 - mx)
        tip = (x1 + 34 * math.cos(ang), y1 + 34 * math.sin(ang))
        l = (x1 + 50 * math.cos(ang + 2.4), y1 + 50 * math.sin(ang + 2.4))
        r = (x1 + 50 * math.cos(ang - 2.4), y1 + 50 * math.sin(ang - 2.4))
        g.poly([tip, l, r], cor, ow=8, ink=WHITE)
    return _layer(draw)


def circulo(cx, cy, rx, ry, cor=RED):
    def draw(c):
        p = skia.Path(); p.addOval(skia.Rect.MakeLTRB(cx - rx, cy - ry, cx + rx, cy + ry))
        c.save(); c.rotate(-6, cx, cy)
        c.drawPath(p, skia.Paint(AntiAlias=True, Color=col(WHITE), Style=skia.Paint.kStroke_Style, StrokeWidth=26))
        c.drawPath(p, skia.Paint(AntiAlias=True, Color=col(cor), Style=skia.Paint.kStroke_Style, StrokeWidth=14))
        c.restore()
    return _layer(draw)


# ================================================================== texto da capa
def texto_capa(im: Image.Image, texto: str, caixa, pal, fonte: Path, destaque_idx=None):
    """2-4 palavras em até 2 linhas, o maior possível dentro de `caixa` (x0,y0,x1,y1); uma palavra vai num
    bloco de cor (destaque) para o olho bater nela primeiro."""
    _, _, acc, tinta, contorno = pal
    palavras = (texto or "").upper().split()[:4]
    if not palavras:
        return
    if len(palavras) >= 3:
        linhas = [palavras[:2], palavras[2:]]
    elif len(palavras) == 2 and sum(len(p) for p in palavras) > 9:
        linhas = [palavras[:1], palavras[1:]]
    else:
        linhas = [palavras]
    x0, y0, x1, y1 = caixa
    d = ImageDraw.Draw(im)
    if destaque_idx is None:   # destaca o número/valor, senão a última palavra
        nums = [i for i, p in enumerate(palavras) if re.search(r"\d", p)]
        destaque_idx = nums[0] if nums else len(palavras) - 1
    size = 190
    while size > 50:
        f = ImageFont.truetype(str(fonte), size)
        larg = [d.textlength(" ".join(l), font=f) + (size * 0.3) for l in linhas]
        if max(larg) <= (x1 - x0) and size * 1.08 * len(linhas) <= (y1 - y0):
            break
        size -= 4
    f = ImageFont.truetype(str(fonte), size)
    asc, desc = f.getmetrics()
    lh = int(size * 1.08)
    y = y0 + ((y1 - y0) - lh * len(linhas)) // 2
    k = 0
    sw = max(5, size // 14)
    for l in linhas:
        x = x0
        for p in l:
            wpal = d.textlength(p, font=f)
            if k == destaque_idx:
                pad = size * 0.12
                bb = d.textbbox((x, y), p, font=f)
                box = Image.new("RGBA", im.size, (0, 0, 0, 0))
                bd = ImageDraw.Draw(box)
                bd.rounded_rectangle([bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad], radius=int(pad),
                                     fill=acc + (255,), outline=contorno + (255,), width=sw)
                box = box.rotate(2, center=((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2), resample=Image.BICUBIC)
                im.alpha_composite(box)
                d = ImageDraw.Draw(im)
                fill = INK if acc in (YEL, (255, 226, 60)) else WHITE
                d.text((x, y), p, font=f, fill=fill)
            else:
                d.text((x, y), p, font=f, fill=tinta, stroke_width=sw, stroke_fill=contorno)
            x += wpal + size * 0.3
            k += 1
        y += lh


# ================================================================== composição
def _paste(base: Image.Image, layer: Image.Image, cx, cy, scale=1.0, rot=0.0, sticker=True, ancora=None):
    im = layer
    if scale != 1.0:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)
    if rot:
        im = im.rotate(rot, resample=Image.BICUBIC, expand=True)
    if sticker:
        im = _sticker(im, rim=8)
    ax, ay = ancora if ancora else (im.width / 2, im.height / 2)
    base.alpha_composite(im, (int(cx - ax), int(cy - ay))) if (0 <= cx - ax and 0 <= cy - ay and
                                                               cx - ax + im.width <= W and cy - ay + im.height <= H) \
        else _paste_clip(base, im, int(cx - ax), int(cy - ay))


def _paste_clip(base, im, x, y):
    L, T = max(0, x), max(0, y)
    R, B = min(W, x + im.width), min(H, y + im.height)
    if R <= L or B <= T:
        return
    base.alpha_composite(im.crop((L - x, T - y, R - x, B - y)), (L, T))


def _objeto_layer(nome, t, sub, st, acc, size=520):
    fn = DESENHO.get(nome, o_phone)
    S = 1000
    def draw(c):
        c.translate(S / 2, S / 2)
        c.scale(size / 520, size / 520)
        fn(G(c, ow=8, ink=INK), (t or "").strip(), (sub or "").strip(), st or "normal", acc)
    return _layer(draw, S, S)


def _crop_alpha(im):
    bb = im.split()[-1].getbbox()
    return im.crop(bb) if bb else im


def _bust(look, expr, facing, head_r, pose=None):
    """Personagem cortado da cintura para cima, cabeça no topo da camada (a capa corta o resto)."""
    lay, (cx, cy) = personagem(look, expr, facing, head_r, pose)
    top = cy - int(head_r * 1.6)                      # sobra para chapéu / mãos na cabeça
    box = (cx - int(head_r * 2.6), max(0, top), cx + int(head_r * 2.6), cy + int(head_r * 4.2))
    return lay.crop(box), (cx - box[0], cy - box[1])


def compor(conceito: dict, cast: list, out: Path, fontes: Path, variante: int = 0, texto: str = "") -> dict:
    """conceito: dict do thumb_concept; cast: [{"name","look"}] do traco; texto: 2-4 palavras (thumb_text)."""
    global FONTES_DIR
    FONTES_DIR = Path(fontes)
    import zlib                                # paleta muda por vídeo (grade do canal colorida); composição e fonte por bloco
    pal = PALETAS[(variante + zlib.crc32((texto or "").encode())) % len(PALETAS)]
    lay = LAYOUTS[(variante // 2 + variante) % len(LAYOUTS)]
    fonte = FONTES_DIR / FONTES[variante % len(FONTES)]
    if not fonte.exists():
        fonte = FONTES_DIR / "Anton-Regular.ttf"
    if isinstance(cast, dict):
        looks = {k.lower(): v for k, v in cast.items()}
    else:
        looks = {c["name"].lower(): c["look"] for c in (cast or []) if isinstance(c, dict) and c.get("name")}
    def look_of(n):
        n = (n or "").strip().lower()
        return looks.get(n) or (list(looks.values())[0] if looks else {})
    obj = conceito.get("object") if conceito.get("object") in DESENHO else "phone"
    emo = conceito.get("emotion") if conceito.get("emotion") in EMOCOES else "shocked"
    if boneco is None:
        looks = {}
    rival = (conceito.get("rival") or "").strip()
    if lay == "duelo" and not (rival and rival.lower() in looks and rival.lower() != (conceito.get("who") or "").lower()):
        lay = "reacao"
    st = conceito.get("state") if conceito.get("state") in ESTADOS else "normal"
    t, sub = conceito.get("object_text", ""), conceito.get("object_sub", "")
    acc = pal[2]
    esquerda = variante % 2 == 0             # lado do personagem

    im = Image.new("RGBA", (W, H), pal[0] + (255,))
    if not looks:                             # canal sem bonecos (documentais): objeto gigante + texto enorme
        lay = "objeto"
        ocx = 860 if esquerda else 420
        im.alpha_composite(fundo(pal, lay, (ocx, 380)))
        o = _crop_alpha(_objeto_layer(obj, t, sub, st, acc))
        _paste(im, o, ocx, 380, min(620 / o.height, 600 / o.width), -4 if esquerda else 4)
        texto_capa(im, texto, (40, 60, 560, 660) if esquerda else (W - 560, 60, W - 40, 660), pal, fonte)
    elif lay == "reacao":
        # personagem enorme num lado, objeto grande do outro, seta do rosto ao objeto, texto em cima do objeto
        px, ox = (300, 880) if esquerda else (980, 400)
        im.alpha_composite(fundo(pal, lay, (ox, 420)))
        o = _crop_alpha(_objeto_layer(obj, t, sub, st, acc))
        sc = min(500 / o.height, 520 / o.width)
        _paste(im, o, ox, 460, sc, 0)
        b, (hx, hy) = _bust(look_of(conceito.get("who")), emo, 1 if esquerda else -1, 150)
        _paste(im, b, px, 380, 1.0, 0, ancora=(hx, hy))
        im.alpha_composite(seta((px + (150 if esquerda else -150), 600), (ox + (-230 if esquerda else 230), 520)))
        caixa = (ox - 250, 16, ox + 340, 200) if esquerda else (ox - 340, 16, ox + 250, 200)
        texto_capa(im, texto, caixa, pal, fonte)
    elif lay == "heroi":
        # objeto gigante no centro-alto, personagem pequeno no canto de baixo reagindo, texto embaixo do outro lado
        im.alpha_composite(fundo(pal, lay, (W // 2 + (-150 if esquerda else 150), 355)))
        o = _crop_alpha(_objeto_layer(obj, t, sub, st, acc, 560))
        sc = min(600 / o.height, 600 / o.width)
        ocx = W // 2 + (-150 if esquerda else 150)
        _paste(im, o, ocx, 355, sc, 0)
        b, (hx, hy) = _bust(look_of(conceito.get("who")), emo, 1 if esquerda else -1, 120)
        _paste(im, b, W - 170 if esquerda else 170, 500, 1.0, 0, ancora=(hx, hy))
        im.alpha_composite(seta((W - 300 if esquerda else 300, 600), (ocx + (250 if esquerda else -250), 520)))
        texto_capa(im, texto, (W - 540, 24, W - 28, 310) if esquerda else (28, 24, 540, 310), pal, fonte)
    elif lay == "duelo":
        # dois personagens frente a frente, objeto entre eles, texto no topo
        im.alpha_composite(fundo(pal, lay, (W // 2, 460)))
        o = _crop_alpha(_objeto_layer(obj, t, sub, st, acc))
        _paste(im, o, W // 2, 470, min(470 / o.height, 420 / o.width), 0)
        b1, a1 = _bust(look_of(conceito.get("who")), emo, 1, 130)
        e2 = conceito.get("rival_emotion") if conceito.get("rival_emotion") in EMOCOES else "smug"
        b2, a2 = _bust(look_of(rival), e2, -1, 130)
        _paste(im, b1, 190, 360, 1.0, 0, ancora=a1)
        _paste(im, b2, W - 190, 360, 1.0, 0, ancora=a2)
        texto_capa(im, texto, (330, 14, 950, 200), pal, fonte)
    else:  # close: rosto gigante cortado na borda, objeto na frente em primeiro plano, texto no meio
        im.alpha_composite(fundo(pal, lay, (W // 2, 360)))
        b, (hx, hy) = _bust(look_of(conceito.get("who")), emo, 1 if esquerda else -1, 260)
        _paste(im, b, 250 if esquerda else W - 250, 330, 1.0, 0, ancora=(hx, hy))
        o = _crop_alpha(_objeto_layer(obj, t, sub, st, acc))
        ocx = 930 if esquerda else 350
        _paste(im, o, ocx, 460, min(540 / o.height, 520 / o.width), -6 if esquerda else 6)
        texto_capa(im, texto, (ocx - 250, 14, ocx + 330, 200) if esquerda else (ocx - 330, 14, ocx + 250, 200), pal, fonte)
    # borda fina escura (separa do fundo branco do YouTube)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W - 1, H - 1], outline=(12, 12, 16), width=6)
    out = Path(out)
    im.convert("RGB").save(out, quality=90)
    return {"layout": "historia-" + lay, "paleta": PALETAS.index(pal), "objeto": obj, "emocao": emo}


# ================================================================== conceito sem Gemini (regras)
def conceito_por_regras(script: dict, seo: dict) -> dict:
    txt = " ".join([script.get("title", ""), seo.get("thumb_text", ""), seo.get("thumb_beat", ""),
                    script.get("premise", "") or ""]).lower()
    regras = [("declin", "terminal", "DECLINED"), ("inventory", "boxes", ""), ("stock", "boxes", ""),
              ("discount", "tag", ""), ("% off", "tag", ""), ("invoice", "receipt", ""), ("bill", "receipt", ""),
              ("law", "letter", "ILLEGAL"), ("illegal", "letter", "ILLEGAL"), ("notice", "letter", "FINAL NOTICE"),
              ("rent", "house", "FOR RENT"), ("house", "house", "FOR SALE"), ("car", "car", ""),
              ("credit card", "card", "MAXED"), ("debt", "card", "DEBT"), ("scam", "trap", ""),
              ("trap", "trap", ""), ("hours", "clock", ""), ("deadline", "calendar", ""), ("days", "calendar", ""),
              ("text", "chat", ""), ("message", "chat", ""), ("comment", "chat", ""), ("coffee", "mug", ""),
              ("gift card", "gift_card", ""), ("key", "key", ""), ("clue", "magnifier", ""),
              ("mind", "brain", ""), ("bias", "brain", ""), ("sales", "chart", ""), ("profit", "chart", ""),
              ("balance", "phone", ""), ("bank", "phone", ""), ("saved", "piggy", ""), ("savings", "piggy", "")]
    obj, otext = "phone", ""
    for k, o, tx in regras:
        if k in txt:
            obj, otext = o, tx
            break
    if not otext:
        m = re.search(r"[-+]?\$[\d,.]+[kKmM]?|\d+%", txt)
        otext = m.group(0).upper() if m else ""
    chars = script.get("characters") or [{}]
    return {"object": obj, "object_text": otext, "object_sub": "", "state": "normal", "emotion": "shocked",
            "who": chars[0].get("name", ""), "rival": "", "rival_emotion": ""}
