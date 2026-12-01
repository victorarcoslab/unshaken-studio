"""Objetos desenhados por código: itens na mão do personagem e objetos de cena (com rótulo opcional)."""
from __future__ import annotations
import math
from . import gfx as G
from .gfx import INK, skia

GREEN = (96, 190, 110)
CASH = (120, 200, 120)
GOLD = (250, 200, 60)


def bill(cv, x, y, w=120, rot=0.0, alpha=255):
    cv.save(); cv.translate(x, y); cv.rotate(rot)
    h = w * 0.5
    G.rrect(cv, -w / 2, -h / 2, w, h, 8, G.fill(CASH, alpha)); G.rrect(cv, -w / 2, -h / 2, w, h, 8, G.stroke(INK, 4, alpha))
    cv.drawCircle(0, 0, h * 0.3, G.fill(G.shade(CASH, 0.35), alpha))
    G.text(cv, "$", 0, 0, h * 0.5, (40, 120, 60), alpha=alpha)
    cv.restore()


def coin(cv, x, y, r=30, spin=1.0, alpha=255):
    cv.save(); cv.translate(x, y); cv.scale(max(abs(spin), 0.12), 1)
    cv.drawCircle(0, 0, r, G.fill(GOLD, alpha)); cv.drawCircle(0, 0, r, G.stroke(INK, 4, alpha))
    cv.drawCircle(0, 0, r * 0.7, G.stroke(G.shade(GOLD, -0.2), 3, alpha))
    if abs(spin) > 0.4:
        G.text(cv, "$", 0, 0, r * 0.9, G.shade(GOLD, -0.35), alpha=alpha)
    cv.restore()


def hand_item(cv, x, y, item, f, label="", t=0.0):
    if item in ("cash", "money"):
        for i in range(3):
            bill(cv, x + 20 * f, y - 10 - i * 8, 110, -10 * f + i * 6 * f)
    elif item == "coin":
        coin(cv, x + 14 * f, y - 18, 26, math.cos(t * 5))
    elif item == "phone":
        G.box(cv, x - 22 + 10 * f, y - 70, 44, 80, 10, (60, 60, 72), line=4, shadow=False)
        G.rrect(cv, x - 16 + 10 * f, y - 62, 32, 60, 5, G.fill((140, 210, 250)))
    elif item == "bag":
        cv.drawOval(skia.Rect.MakeXYWH(x - 45 + 25 * f, y - 10, 90, 90), G.fill((214, 180, 120)))
        cv.drawOval(skia.Rect.MakeXYWH(x - 45 + 25 * f, y - 10, 90, 90), G.stroke(INK, 5))
        G.text(cv, "$", x + 25 * f, y + 38, 46, (60, 140, 70))
    elif item == "briefcase":
        G.box(cv, x - 50 + 20 * f, y + 4, 100, 70, 10, (140, 90, 50), line=5, shadow=False)
        cv.drawLine(x - 12 + 20 * f, y + 4, x - 12 + 20 * f, y - 6, G.stroke(INK, 5)); cv.drawLine(x + 12 + 20 * f, y + 4, x + 12 + 20 * f, y - 6, G.stroke(INK, 5))
    elif item == "laptop":
        G.box(cv, x - 60 + 30 * f, y - 70, 120, 78, 8, (70, 75, 90), line=5, shadow=False)
        G.rrect(cv, x - 52 + 30 * f, y - 62, 104, 62, 4, G.fill((140, 210, 250)))
    elif item in ("sign", "clipboard", "receipt", "card"):
        w, h = {"sign": (190, 110), "clipboard": (90, 120), "receipt": (80, 140), "card": (110, 70)}[item]
        col = {"sign": (255, 250, 235), "clipboard": (250, 245, 230), "receipt": (255, 255, 255), "card": (90, 120, 230)}[item]
        G.box(cv, x - w / 2 + (w / 2 - 10) * f, y - h + 10, w, h, 10, col, line=5, shadow=False)
        if item == "clipboard":
            G.rrect(cv, x - 20 + (w / 2 - 10) * f, y - h + 2, 40, 18, 5, G.fill((150, 150, 160)))
            for i in range(3):
                cv.drawLine(x - 28 + (w / 2 - 10) * f, y - h + 45 + i * 22, x + 28 + (w / 2 - 10) * f, y - h + 45 + i * 22, G.stroke((150, 150, 170), 5))
        if item == "card":
            G.rrect(cv, x - 40 + (w / 2 - 10) * f, y - h + 26, 26, 18, 4, G.fill(GOLD))
        if label:
            G.text(cv, label, x + (w / 2 - 10) * f, y - h / 2 + 10, 34, INK, max_w=w - 16)
    elif item == "coffee":
        G.box(cv, x - 22 + 12 * f, y - 50, 44, 56, 8, (250, 250, 250), line=4, shadow=False)
        G.rrect(cv, x - 22 + 12 * f, y - 34, 44, 18, 2, G.fill((170, 110, 70)))
    elif item == "key":
        cv.drawCircle(x + 14 * f, y - 20, 16, G.stroke(GOLD, 8)); cv.drawLine(x + 30 * f, y - 20, x + 70 * f, y - 20, G.stroke(GOLD, 8))
    elif item == "magnifier":
        cv.drawLine(x, y, x + 30 * f, y - 30, G.stroke((120, 80, 50), 10))
        cv.drawCircle(x + 52 * f, y - 52, 30, G.fill((200, 230, 255), 160)); cv.drawCircle(x + 52 * f, y - 52, 30, G.stroke(INK, 7))


# ---------------- objetos de cena (ancorados na base: x, y = centro do chão) ----------------
def _label(cv, label, x, y, w, size=42, color=INK):
    if label:
        G.text(cv, label, x, y, size, color, max_w=w)


def draw_prop(cv, kind: str, x: float, y: float, s: float = 1.0, label: str = "", color=None, t: float = 0.0):
    cv.save(); cv.translate(x, y); cv.scale(s, s)
    fn = PROPS.get(kind) or PROPS["box"]
    fn(cv, label, color, t)
    cv.restore()


def _house(cv, label, color, t):
    c = color or (250, 210, 160)
    G.box(cv, -150, -230, 300, 230, 6, c, line=7)
    G.poly(cv, [(-180, -225), (0, -380), (180, -225)], (220, 90, 80), line=7)
    G.box(cv, -40, -130, 80, 130, 6, (150, 95, 60), line=6, shadow=False)
    for dx in (-115, 55):
        G.box(cv, dx, -190, 60, 55, 4, (170, 220, 250), line=5, shadow=False)
    _label(cv, label, 0, -280, 200, 46, (255, 255, 255))


def _car(cv, label, color, t):
    c = color or (230, 80, 80)
    G.poly(cv, [(-180, -60), (-170, -120), (-90, -125), (-50, -185), (80, -185), (130, -120), (185, -110), (190, -60)], c, line=7)
    G.poly(cv, [(-40, -125), (-20, -170), (65, -170), (100, -125)], (170, 220, 250), line=5)
    for dx in (-110, 115):
        cv.save(); cv.translate(dx, -50); cv.rotate(t * -400)
        G.circle(cv, 0, 0, 42, (60, 60, 70), line=6); G.circle(cv, 0, 0, 16, (200, 200, 210))
        cv.drawLine(-16, 0, 16, 0, G.stroke(INK, 4)); cv.restore()
    _label(cv, label, 0, -95, 220, 40, (255, 255, 255))


def _bike(cv, label, color, t):
    c = color or (220, 70, 70)
    for dx in (-85, 85):
        cv.save(); cv.translate(dx, -55); cv.rotate(t * -500)
        cv.drawCircle(0, 0, 52, G.stroke(INK, 9))
        for a in range(0, 180, 45):
            r = math.radians(a); cv.drawLine(-52 * math.cos(r), -52 * math.sin(r), 52 * math.cos(r), 52 * math.sin(r), G.stroke((150, 150, 160), 3))
        cv.restore()
    G.poly(cv, [(-85, -55), (-20, -55), (40, -140), (-40, -140)], None, line=9, ink=c)
    cv.drawLine(40, -140, 85, -55, G.stroke(c, 9)); cv.drawLine(-40, -140, -50, -160, G.stroke(c, 9))
    G.rrect(cv, -75, -170, 50, 14, 6, G.fill((120, 70, 40)))


def _piggy(cv, label, color, t):
    c = color or (250, 160, 180)
    cv.drawOval(skia.Rect.MakeXYWH(-130, -200, 260, 180), G.fill(c)); cv.drawOval(skia.Rect.MakeXYWH(-130, -200, 260, 180), G.stroke(INK, 7))
    for dx in (-80, -30, 30, 80):
        G.rrect(cv, dx - 14, -40, 28, 40, 8, G.fill(c)); G.rrect(cv, dx - 14, -40, 28, 40, 8, G.stroke(INK, 5))
    cv.drawOval(skia.Rect.MakeXYWH(108, -130, 46, 54), G.fill(G.shade(c, -0.1))); cv.drawOval(skia.Rect.MakeXYWH(108, -130, 46, 54), G.stroke(INK, 5))
    cv.drawCircle(75, -140, 8, G.fill(INK))
    G.poly(cv, [(30, -190), (55, -235), (75, -185)], c, line=5)
    G.rrect(cv, -30, -205, 60, 10, 4, G.fill(INK))
    _label(cv, label, 0, -110, 200, 44, INK)


def _money_stack(cv, label, color, t):
    n = 5
    for i in range(n):
        for j in range(3):
            G.box(cv, -150 + j * 100, -40 - i * 34, 96, 34, 5, CASH, line=4, shadow=False)
            cv.drawLine(-150 + j * 100 + 30, -40 - i * 34, -150 + j * 100 + 30, -6 - i * 34, G.stroke((230, 230, 200), 8))
    _label(cv, label, 0, -240, 300, 52, (40, 120, 60))


def _coins(cv, label, color, t):
    for i, (dx, n) in enumerate(((-90, 4), (-30, 7), (30, 5), (90, 3))):
        for k in range(n):
            cv.drawOval(skia.Rect.MakeXYWH(dx - 32, -24 - k * 16, 64, 22), G.fill(GOLD)); cv.drawOval(skia.Rect.MakeXYWH(dx - 32, -24 - k * 16, 64, 22), G.stroke(INK, 4))
    _label(cv, label, 0, -175, 260, 48, INK)


def _safe(cv, label, color, t):
    c = color or (150, 160, 175)
    G.box(cv, -130, -270, 260, 270, 18, c, line=7)
    G.circle(cv, 0, -140, 62, G.shade(c, 0.2), line=6)
    cv.save(); cv.translate(0, -140); cv.rotate(t * 40)
    for a in range(0, 360, 60):
        r = math.radians(a); cv.drawLine(0, 0, 50 * math.cos(r), 50 * math.sin(r), G.stroke(INK, 5))
    cv.restore()
    _label(cv, label, 0, -300, 240, 42, INK)


def _laptop_desk(cv, label, color, t):
    G.box(cv, -200, -170, 400, 28, 6, (190, 140, 90), line=6)
    cv.drawLine(-170, -142, -170, 0, G.stroke(INK, 10)); cv.drawLine(170, -142, 170, 0, G.stroke(INK, 10))
    G.box(cv, -90, -300, 180, 125, 8, (70, 75, 90), line=6, shadow=False)
    G.rrect(cv, -78, -288, 156, 100, 4, G.fill((140, 210, 250)))
    _label(cv, label, 0, -238, 140, 34, INK)


def _desk(cv, label, color, t):
    G.box(cv, -200, -170, 400, 28, 6, (190, 140, 90), line=6)
    cv.drawLine(-170, -142, -170, 0, G.stroke(INK, 10)); cv.drawLine(170, -142, 170, 0, G.stroke(INK, 10))


def _sign(cv, label, color, t):
    cv.drawLine(0, 0, 0, -220, G.stroke((140, 90, 55), 14))
    c = color or (255, 248, 230)
    w = max(220, min(520, G.text_width(label or "", 54) + 70))
    G.box(cv, -w / 2, -360, w, 150, 14, c, line=7)
    _label(cv, label, 0, -285, w - 30, 54, INK)


def _price_tag(cv, label, color, t):
    c = color or (250, 210, 70)
    cv.save(); cv.rotate(-8 + 3 * math.sin(t * 3))
    w = max(240, min(560, G.text_width(label or "$", 70) + 110))
    G.poly(cv, [(-w / 2, -260), (w / 2 - 60, -260), (w / 2, -200), (w / 2 - 60, -140), (-w / 2, -140)], c, line=7)
    G.circle(cv, w / 2 - 50, -200, 12, (255, 255, 255), line=4)
    _label(cv, label, -30, -200, w - 110, 70, INK)
    cv.restore()


def _calendar(cv, label, color, t):
    G.box(cv, -150, -330, 300, 300, 18, (255, 255, 255), line=7)
    G.rrect(cv, -150, -330, 300, 80, 18, G.fill(color or (232, 72, 72))); G.rrect(cv, -150, -330, 300, 300, 18, G.stroke(INK, 7))
    _label(cv, label, 0, -160, 260, 84, INK)


def _clock(cv, label, color, t):
    G.circle(cv, 0, -170, 150, (255, 255, 255), line=8)
    for i in range(12):
        a = math.radians(i * 30); cv.drawLine(130 * math.sin(a), -170 - 130 * math.cos(a), 115 * math.sin(a), -170 - 115 * math.cos(a), G.stroke(INK, 6))
    a = math.radians(t * 360); cv.drawLine(0, -170, 110 * math.sin(a), -170 - 110 * math.cos(a), G.stroke((230, 70, 70), 7))
    a = math.radians(t * 30); cv.drawLine(0, -170, 70 * math.sin(a), -170 - 70 * math.cos(a), G.stroke(INK, 10))
    _label(cv, label, 0, -360, 300, 46, INK)


def _phone_big(cv, label, color, t):
    G.box(cv, -110, -420, 220, 420, 30, (50, 52, 64), line=7)
    G.rrect(cv, -94, -396, 188, 360, 18, G.fill(color or (140, 210, 250)))
    _label(cv, label, 0, -220, 170, 46, INK)


def _rocket(cv, label, color, t):
    c = color or (240, 240, 245)
    fl = 1 + 0.2 * math.sin(t * 40)
    G.poly(cv, [(-30, 0), (0, 130 * fl), (30, 0)], (250, 150, 40))
    G.poly(cv, [(-55, -10), (-55, -260), (0, -380), (55, -260), (55, -10)], c, line=7)
    G.poly(cv, [(-55, -90), (-100, 0), (-55, -10)], (230, 70, 70), line=6); G.poly(cv, [(55, -90), (100, 0), (55, -10)], (230, 70, 70), line=6)
    G.circle(cv, 0, -230, 30, (140, 210, 250), line=6)


def _building(cv, label, color, t):
    c = color or (170, 190, 230)
    G.box(cv, -140, -600, 280, 600, 8, c, line=7)
    for r in range(8):
        for k in range(3):
            G.rrect(cv, -110 + k * 80, -560 + r * 68, 50, 40, 4, G.fill((255, 240, 170) if (r * 3 + k) % 4 == 0 else (220, 235, 255)))
    _label(cv, label, 0, -640, 300, 50, INK)


def _shop(cv, label, color, t):
    c = color or (250, 120, 100)
    G.box(cv, -220, -360, 440, 360, 8, (255, 245, 230), line=7)
    for i in range(8):
        G.rrect(cv, -230 + i * 57.5, -400, 57.5, 70, 0, G.fill(c if i % 2 == 0 else (255, 255, 255)))
    G.rrect(cv, -230, -400, 460, 70, 6, G.stroke(INK, 6))
    G.box(cv, -180, -280, 200, 160, 6, (170, 220, 250), line=6, shadow=False)
    G.box(cv, 60, -230, 110, 230, 6, (150, 95, 60), line=6, shadow=False)
    _label(cv, label, 0, -440, 400, 48, INK)


def _stand(cv, label, color, t):
    c = color or (250, 200, 80)
    G.box(cv, -190, -170, 380, 170, 10, (210, 160, 100), line=7)
    cv.drawLine(-170, -170, -170, -380, G.stroke(INK, 10)); cv.drawLine(170, -170, 170, -380, G.stroke(INK, 10))
    for i in range(6):
        G.rrect(cv, -200 + i * 66.6, -420, 66.6, 60, 0, G.fill(c if i % 2 == 0 else (255, 255, 255)))
    G.rrect(cv, -200, -420, 400, 60, 6, G.stroke(INK, 6))
    _label(cv, label, 0, -90, 340, 50, INK)


def _cart(cv, label, color, t):
    G.poly(cv, [(-150, -230), (-110, -70), (130, -70), (160, -200)], (200, 205, 215), line=7)
    cv.drawLine(-150, -230, -200, -260, G.stroke(INK, 9))
    for dx in (-90, 100):
        G.circle(cv, dx, -30, 24, (70, 70, 80), line=5)
    for i, c in enumerate([(232, 72, 72), (250, 200, 60), (84, 186, 96)]):
        G.box(cv, -100 + i * 70, -260 + (i % 2) * 20, 60, 90, 6, c, line=5, shadow=False)


def _box(cv, label, color, t):
    c = color or (215, 170, 110)
    G.box(cv, -110, -180, 220, 180, 8, c, line=7)
    cv.drawLine(-110, -130, 110, -130, G.stroke(INK, 5))
    _label(cv, label, 0, -80, 190, 40, INK)


def _tree(cv, label, color, t):
    cv.drawLine(0, 0, 0, -200, G.stroke((140, 95, 60), 26))
    sw = 6 * math.sin(t * 1.5)
    for dx, dy, r in ((-60, -250, 90), (60, -250, 90), (0, -330, 110)):
        G.circle(cv, dx + sw, dy, r, color or (110, 190, 100), line=7)


def _trophy(cv, label, color, t):
    G.poly(cv, [(-90, -330), (90, -330), (60, -190), (-60, -190)], GOLD, line=7)
    G.box(cv, -20, -190, 40, 90, 4, GOLD, line=6, shadow=False); G.box(cv, -80, -100, 160, 100, 8, (140, 90, 50), line=6)
    _label(cv, label, 0, -50, 140, 34, (255, 255, 255))


def _chart_board(cv, label, color, t):
    G.box(cv, -230, -520, 460, 320, 14, (255, 255, 255), line=8)
    cv.drawLine(-120, -200, -170, 0, G.stroke(INK, 9)); cv.drawLine(120, -200, 170, 0, G.stroke(INK, 9))
    pts = [(-190 + i * 60, -260 - (i * 30 + 25 * math.sin(i * 1.7))) for i in range(7)]
    cv.drawPath(G.path_curve(pts), G.stroke(color or (84, 186, 96), 10))
    _label(cv, label, 0, -480, 400, 40, INK)


def _atm(cv, label, color, t):
    G.box(cv, -100, -360, 200, 360, 14, (90, 130, 200), line=7)
    G.rrect(cv, -70, -320, 140, 90, 8, G.fill((170, 230, 250)))
    G.rrect(cv, -60, -150, 120, 14, 6, G.fill(INK))
    _label(cv, "ATM", 0, -270, 120, 46, INK)


def _vault_door(cv, label, color, t):
    G.circle(cv, 0, -300, 280, (170, 175, 185), line=9)
    G.circle(cv, 0, -300, 200, (195, 200, 210), line=6)
    cv.save(); cv.translate(0, -300); cv.rotate(t * 30)
    for a in range(0, 360, 90):
        r = math.radians(a); cv.drawLine(0, 0, 120 * math.cos(r), 120 * math.sin(r), G.stroke(INK, 14))
    cv.restore(); G.circle(cv, 0, -300, 30, (120, 125, 135), line=6)


def _truck(cv, label, color, t):
    c = color or (250, 250, 250)
    G.box(cv, -260, -300, 330, 230, 8, c, line=7)
    G.poly(cv, [(70, -230), (170, -230), (220, -150), (220, -70), (70, -70)], (232, 72, 72), line=7)
    G.poly(cv, [(95, -215), (160, -215), (195, -160), (95, -160)], (170, 220, 250), line=5)
    for dx in (-180, 150):
        cv.save(); cv.translate(dx, -55); cv.rotate(t * -400)
        G.circle(cv, 0, 0, 45, (60, 60, 70), line=6); G.circle(cv, 0, 0, 16, (200, 200, 210)); cv.restore()
    _label(cv, label, -95, -185, 300, 54, INK)


def _bed(cv, label, color, t):
    G.box(cv, -220, -130, 440, 90, 14, color or (150, 180, 240), line=7)
    G.box(cv, -230, -230, 50, 230, 10, (160, 110, 70), line=6, shadow=False)
    G.box(cv, -175, -170, 110, 50, 20, (255, 255, 255), line=5, shadow=False)


def _couch(cv, label, color, t):
    c = color or (120, 170, 230)
    G.box(cv, -230, -240, 460, 120, 30, G.shade(c, -0.08), line=7)
    G.box(cv, -240, -140, 480, 100, 24, c, line=7)
    for dx in (-200, 200):
        cv.drawLine(dx, -40, dx, 0, G.stroke(INK, 10))


def _chair(cv, label, color, t):
    c = color or (200, 140, 90)
    G.box(cv, -70, -100, 140, 24, 6, c, line=6); G.box(cv, 40, -260, 26, 170, 6, c, line=6, shadow=False)
    cv.drawLine(-55, -76, -55, 0, G.stroke(INK, 9)); cv.drawLine(55, -76, 55, 0, G.stroke(INK, 9))


def _factory(cv, label, color, t):
    G.box(cv, -260, -300, 520, 300, 6, color or (200, 170, 150), line=7)
    for i in range(3):
        G.poly(cv, [(-260 + i * 173, -300), (-260 + i * 173 + 86, -380), (-260 + i * 173 + 173, -300)], (180, 150, 130), line=6)
    G.box(cv, 160, -520, 60, 230, 4, (160, 120, 110), line=6, shadow=False)
    for k in range(3):
        u = (t * 0.6 + k / 3) % 1
        G.circle(cv, 190 + 30 * u, -540 - 140 * u, 30 + 30 * u, (230, 230, 235), alpha=int(220 * (1 - u)))
    _label(cv, label, 0, -150, 440, 54, INK)


PROPS = {
    "house": _house, "car": _car, "bike": _bike, "piggy_bank": _piggy, "money_stack": _money_stack, "cash": _money_stack,
    "coins": _coins, "safe": _safe, "laptop": _laptop_desk, "desk": _desk, "sign": _sign, "price_tag": _price_tag,
    "calendar": _calendar, "clock": _clock, "phone": _phone_big, "rocket": _rocket, "building": _building, "shop": _shop,
    "stand": _stand, "cart": _cart, "box": _box, "tree": _tree, "trophy": _trophy, "chart_board": _chart_board,
    "atm": _atm, "vault_door": _vault_door, "truck": _truck, "bed": _bed, "couch": _couch, "chair": _chair,
    "factory": _factory,
}
