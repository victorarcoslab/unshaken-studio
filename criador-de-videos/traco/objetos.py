"""Props: things held in the hand (ITEMS) and things standing in the scene (PROPS)."""
import math

import skia

from .draw import G, INK, WHITE, fill_paint, shade, stroke_paint, tint

GREEN = (88, 186, 110)
GOLD = (250, 204, 70)


# ---------------------------------------------------------------- held items (origin = the hand)
def _cash(g):
    for i, rot in enumerate((-26, -8, 12)):
        g.c.save()
        g.c.rotate(rot)
        g.rect(-34, -98, 68, 104, GREEN if i != 1 else tint(GREEN, 0.18), r=7, ow=5, ink=INK)
        g.oval(0, -48, 16, 20, tint(GREEN, 0.45), ow=3.5, ink=shade(GREEN, 0.5))
        g.c.restore()


def _coin(g):
    g.oval(0, -44, 44, 44, GOLD, ow=6, ink=INK)
    g.oval(0, -44, 31, 31, None, ow=4, ink=shade(GOLD, 0.66))
    g.line([(0, -64), (0, -24)], 6, shade(GOLD, 0.55))
    g.arc(0, -52, 11, 9, 20, -220, 5, shade(GOLD, 0.55))
    g.arc(0, -36, 11, 9, 200, -220, 5, shade(GOLD, 0.55))


def _phone(g):
    g.c.save()
    g.c.rotate(-12)
    g.rect(-22, -70, 44, 84, (50, 54, 70), r=9, ow=5, ink=INK)
    g.rect(-16, -62, 32, 62, (130, 200, 240), r=4, ow=0)
    g.c.restore()


def _bag(g):
    g.arc(0, 14, 26, 30, 180, 180, 6, INK)
    g.poly([(-50, 16), (50, 16), (60, 122), (-60, 122)], (240, 150, 90), ow=5.5, ink=INK)
    g.rect(-26, 52, 52, 30, WHITE, r=5, ow=0, a=200)


def _briefcase(g):
    g.rect(-24, 2, 48, 26, None, r=8, ow=6, ink=INK)
    g.rect(-66, 20, 132, 92, (134, 90, 62), r=10, ow=5.5, ink=INK)
    g.line([(-66, 56), (66, 56)], 4, shade((134, 90, 62), 0.6))
    g.rect(-12, 46, 24, 20, GOLD, r=4, ow=4, ink=INK)


def _paper(g):
    g.c.save()
    g.c.rotate(8)
    g.rect(-44, -110, 88, 118, (252, 250, 244), r=5, ow=5, ink=INK)
    for i in range(4):
        g.line([(-28, -90 + i * 18), (28 - (i % 2) * 18, -90 + i * 18)], 4, (150, 150, 160))
    g.rect(-28, -20, 30, 14, (220, 80, 70), r=3, ow=0)
    g.c.restore()


def _card(g):
    g.c.save()
    g.c.rotate(-14)
    g.rect(-48, -62, 96, 62, (70, 110, 210), r=9, ow=5, ink=INK)
    g.rect(-48, -48, 96, 13, (30, 36, 60), ow=0)
    g.rect(-36, -24, 24, 16, GOLD, r=3, ow=0)
    g.c.restore()


def _cup(g):
    g.poly([(-24, -62), (24, -62), (19, 4), (-19, 4)], (250, 250, 246), ow=5, ink=INK)
    g.rect(-28, -72, 56, 14, (150, 100, 70), r=5, ow=5, ink=INK)
    g.rect(-22, -44, 44, 22, (150, 100, 70), ow=0)


def _box(g):
    g.rect(-74, -86, 148, 110, (214, 170, 120), r=6, ow=5.5, ink=INK)
    g.rect(-14, -86, 28, 110, (236, 204, 150), ow=0)
    g.line([(-74, -50), (74, -50)], 4, shade((214, 170, 120), 0.7))


def _key(g):
    g.oval(0, -40, 20, 20, None, ow=9, ink=INK)
    g.oval(0, -40, 20, 20, None, ow=4.5, ink=GOLD)
    g.line([(0, -18), (0, 30), (14, 30)], 9, INK)
    g.line([(0, -18), (0, 30), (14, 30)], 4.5, GOLD)


def _laptop(g):
    g.rect(-70, -92, 140, 88, (70, 76, 92), r=8, ow=5, ink=INK)
    g.rect(-60, -82, 120, 68, (150, 206, 240), r=4, ow=0)
    g.rect(-84, -6, 168, 16, (190, 196, 208), r=6, ow=5, ink=INK)


def _piggy(g, s=1.0):
    pk = (250, 170, 180)
    g.oval(0, -50 * s, 62 * s, 46 * s, pk, ow=5.5, ink=INK)
    g.oval(54 * s, -52 * s, 20 * s, 16 * s, tint(pk, 0.2), ow=5, ink=INK)
    g.poly([(18 * s, -92 * s), (38 * s, -116 * s), (44 * s, -84 * s)], pk, ow=5, ink=INK)
    g.oval(34 * s, -64 * s, 4.5 * s, 6 * s, INK, ow=0)
    g.rect(-16 * s, -98 * s, 34 * s, 8 * s, shade(pk, 0.6), r=3, ow=0)
    for dx in (-34, 26):
        g.rect((dx - 9) * s, -12 * s, 18 * s, 22 * s, pk, r=5, ow=5, ink=INK)


def _sign_up(g, good=True):
    cc = (60, 180, 100) if good else (224, 70, 64)
    g.rect(-70, -150, 140, 110, WHITE, r=10, ow=5.5, ink=INK)
    pts = [(-48, -70), (-18, -98), (6, -84), (44, -126)] if good else [(-48, -126), (-18, -98), (6, -110), (44, -66)]
    g.line(pts, 8, cc)
    ax, ay = pts[-1]
    d = -1 if good else 1
    g.poly([(ax + 8, ay + d * 10), (ax - 18, ay + d * 6), (ax + 2, ay - d * 16)], cc, ow=0)
    g.line([(0, -40), (0, 10)], 9, INK)


def _wallet(g):
    """Open, empty wallet (a little moth flies out)."""
    g.c.save()
    g.c.rotate(-8)
    g.rect(-58, -64, 116, 70, (134, 90, 62), r=10, ow=5.5, ink=INK)
    g.rect(-50, -56, 100, 30, (60, 40, 30), r=6, ow=0)
    g.line([(0, -64), (0, 6)], 4, shade((134, 90, 62), 0.55))
    g.c.restore()
    for sx in (-1, 1):
        g.oval(30 + sx * 11, -104, 12, 9, (236, 232, 214), ow=3.5, ink=INK)
    g.oval(30, -100, 4, 9, (120, 110, 100), ow=0)


ITEMS = {
    "cash": _cash, "coin": _coin, "phone": _phone, "bag": _bag, "briefcase": _briefcase, "paper": _paper,
    "card": _card, "cup": _cup, "wallet": _wallet, "box": _box, "key": _key, "laptop": _laptop,
    "piggy": lambda g: (g.c.translate(0, 30), _piggy(g, 0.9)),
    "chart_up": lambda g: _sign_up(g, True), "chart_down": lambda g: _sign_up(g, False),
}


def draw_item(canvas, name, pose=None):
    fn = ITEMS.get(name)
    if fn:
        canvas.save()
        fn(G(canvas, ow=5, ink=INK))
        canvas.restore()


# ---------------------------------------------------------------- scene props (origin = ground point)
def car(g, x, y, c=(214, 64, 60), s=1.0, flip=False):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(-s if flip else s, s)
    g.shadow(0, 0, 250, 22, 70)
    p = skia.Path()
    p.moveTo(-250, -40)
    p.lineTo(-250, -110)
    p.quadTo(-240, -150, -180, -156)
    p.lineTo(-120, -160)
    p.quadTo(-70, -250, 10, -250)
    p.lineTo(80, -250)
    p.quadTo(140, -246, 180, -160)
    p.quadTo(250, -150, 256, -100)
    p.lineTo(256, -40)
    p.close()
    g.path(p, c, ow=6, ink=shade(c, 0.4))
    w = skia.Path()
    w.moveTo(-96, -160)
    w.quadTo(-56, -228, 8, -230)
    w.lineTo(30, -230)
    w.lineTo(30, -160)
    w.close()
    g.path(w, (200, 232, 246), ow=4.5, ink=shade(c, 0.4))
    w2 = skia.Path()
    w2.moveTo(48, -230)
    w2.lineTo(76, -230)
    w2.quadTo(120, -226, 150, -160)
    w2.lineTo(48, -160)
    w2.close()
    g.path(w2, (200, 232, 246), ow=4.5, ink=shade(c, 0.4))
    g.rect(-250, -72, 506, 16, shade(c, 0.8), ow=0)
    g.rect(226, -128, 30, 22, (255, 240, 170), r=6, ow=4, ink=shade(c, 0.4))
    for wx in (-150, 150):
        g.oval(wx, -36, 50, 50, (44, 46, 56), ow=5, ink=INK)
        g.oval(wx, -36, 22, 22, (200, 204, 214), ow=4, ink=INK)
    k.restore()


def house(g, x, y, s=1.0, c=(250, 232, 200)):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s, s)
    g.shadow(0, 0, 230, 20, 60)
    g.rect(-190, -270, 380, 270, c, ow=6, ink=INK)
    g.poly([(-236, -260), (0, -440), (236, -260)], (214, 90, 80), ow=6, ink=INK)
    g.rect(-40, -150, 80, 150, (140, 100, 72), r=4, ow=5, ink=INK)
    g.oval(22, -76, 6, 6, GOLD, ow=0)
    for wx in (-136, 80):
        g.rect(wx, -214, 66, 66, (190, 224, 242), r=4, ow=5, ink=INK)
        g.line([(wx + 33, -214), (wx + 33, -148)], 4, INK)
    k.restore()


def money_pile(g, x, y, s=1.0):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s, s)
    g.shadow(0, 0, 170, 18, 60)
    rows = [(-110, 0, 5), (0, 0, 7), (110, 0, 4), (-56, 0, 0), (56, 0, 0)]
    for dx, _, n in rows[:3]:
        for i in range(n):
            yy = -i * 26
            g.rect(dx - 52, yy - 26, 104, 26, GREEN if i % 2 else tint(GREEN, 0.14), r=5, ow=4.5, ink=INK)
            g.rect(dx - 9, yy - 26, 18, 26, (250, 246, 230), ow=0)
    for dx, dy in ((-170, -6), (176, -4), (150, -4), (-60, 2), (40, 4)):
        g.oval(dx, dy - 12, 26, 12, GOLD, ow=4.5, ink=INK)
    k.restore()


def piggy_bank(g, x, y, s=1.0):
    k = g.c
    k.save()
    k.translate(x, y)
    g.shadow(0, 0, 120 * s, 14 * s, 60)
    _piggy(g, 1.9 * s)
    k.restore()


def safe(g, x, y, s=1.0):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s, s)
    g.shadow(0, 0, 150, 16, 60)
    g.rect(-120, -260, 240, 260, (120, 130, 150), r=14, ow=6, ink=INK)
    g.rect(-96, -236, 192, 212, (150, 160, 180), r=8, ow=4.5, ink=INK)
    g.oval(0, -130, 46, 46, (200, 206, 218), ow=5, ink=INK)
    for a in range(0, 360, 90):
        r = math.radians(a + 45)
        g.line([(0, -130), (math.cos(r) * 40, -130 + math.sin(r) * 40)], 7, INK)
    g.rect(64, -150, 14, 44, GOLD, r=5, ow=4, ink=INK)
    k.restore()


def chart(g, x, y, up=True, s=1.0):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s, s)
    g.line([(-110, 0), (-40, -330)], 9, (110, 90, 80))
    g.line([(110, 0), (40, -330)], 9, (110, 90, 80))
    g.rect(-190, -520, 380, 280, WHITE, r=14, ow=6, ink=INK)
    cc = (60, 180, 100) if up else (224, 70, 64)
    hs = (60, 96, 130, 180) if up else (180, 130, 110, 56)
    for i, h in enumerate(hs):
        g.rect(-150 + i * 76, -270 - h, 54, h, tint(cc, 0.35), r=5, ow=4, ink=INK)
    pts = [(-124 + i * 76, -290 - h) for i, h in enumerate(hs)]
    g.line(pts, 9, cc)
    ax, ay = pts[-1]
    d = -1 if up else 1
    g.poly([(ax + 22, ay + d * 26), (ax - 20, ay + d * 14), (ax + 10, ay - d * 22)], cc, ow=0)
    k.restore()


def atm(g, x, y, s=1.0):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s, s)
    g.shadow(0, 0, 130, 14, 60)
    g.rect(-110, -430, 220, 430, (70, 110, 180), r=14, ow=6, ink=INK)
    g.rect(-80, -390, 160, 110, (150, 210, 240), r=8, ow=4.5, ink=INK)
    g.text("ATM", 0, -316, 56, WHITE)
    for r in range(3):
        for cidx in range(3):
            g.rect(-62 + cidx * 44, -250 + r * 34, 34, 24, (236, 240, 244), r=4, ow=3.5, ink=INK)
    g.rect(-70, -130, 140, 16, (30, 36, 60), r=5, ow=0)
    g.rect(-40, -128, 80, 30, GREEN, r=3, ow=4, ink=INK)
    k.restore()


def cart(g, x, y, s=1.0):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s, s)
    g.shadow(0, 0, 130, 14, 55)
    for dx, cc in ((-50, (230, 96, 84)), (0, (250, 196, 80)), (46, (96, 170, 210))):
        g.rect(dx - 24, -250, 48, 80, cc, r=6, ow=4.5, ink=INK)
    g.poly([(-110, -200), (110, -200), (86, -80), (-90, -80)], (220, 226, 236), ow=6, ink=INK)
    for i in range(1, 5):
        g.line([(-110 + i * 44, -200), (-90 + i * 36, -80)], 4, (140, 150, 170))
    g.line([(-110, -140), (98, -140)], 4, (140, 150, 170))
    g.line([(110, -200), (150, -250), (176, -250)], 9, INK)
    g.line([(-80, -80), (-70, -34), (90, -34)], 8, INK)
    for wx in (-64, 80):
        g.oval(wx, -18, 18, 18, (50, 54, 66), ow=4, ink=INK)
    k.restore()


def chair(g, x, y, s=1.0, c=(170, 120, 84), facing=1):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s * facing, s)
    g.shadow(10, 0, 96, 13, 55)
    g.rect(-70, -250, 22, 250, c, r=7, ow=5, ink=INK)
    g.rect(-70, -250, 26, 124, shade(c, 0.9), r=7, ow=5, ink=INK)
    g.rect(40, -112, 20, 112, c, r=7, ow=5, ink=INK)
    g.rect(-76, -126, 150, 26, tint(c, 0.12), r=9, ow=5, ink=INK)
    k.restore()


def table(g, x, y, s=1.0, c=(190, 146, 104), w=300):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s, s)
    g.shadow(0, 0, w * 0.6, 14, 55)
    for sx in (-1, 1):
        g.rect(sx * (w / 2 - 26) - 10, -190, 20, 190, shade(c, 0.82), r=6, ow=5, ink=INK)
    g.rect(-w / 2, -214, w, 30, c, r=9, ow=5, ink=INK)
    k.restore()


def tv(g, x, y, s=1.0):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s, s)
    g.rect(-190, -100, 380, 100, (120, 96, 80), r=8, ow=5, ink=INK)
    g.rect(-170, -340, 340, 220, (44, 48, 60), r=12, ow=6, ink=INK)
    g.rect(-152, -322, 304, 184, (120, 190, 230), r=6, ow=0)
    g.line([(-110, -180), (-40, -240), (10, -210), (110, -290)], 8, WHITE)
    k.restore()


def stack_boxes(g, x, y, s=1.0):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s, s)
    g.shadow(0, 0, 150, 14, 55)
    for dx, dy, w in ((-70, 0, 150), (84, 0, 140), (0, -112, 150)):
        g.rect(dx - w / 2, dy - 112, w, 112, (214, 170, 120), r=6, ow=5.5, ink=INK)
        g.rect(dx - 13, dy - 112, 26, 112, (236, 204, 150), ow=0)
    k.restore()


def calendar(g, x, y, s=1.0, o=None):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s, s)
    g.line([(-100, 0), (-36, -300)], 9, (110, 90, 80))
    g.line([(100, 0), (36, -300)], 9, (110, 90, 80))
    g.rect(-180, -540, 360, 330, WHITE, r=14, ow=6, ink=INK)
    g.rect(-180, -540, 360, 76, (224, 70, 64), r=14, ow=6, ink=INK)
    for dx in (-100, 100):
        g.rect(dx - 9, -566, 18, 50, (70, 76, 92), r=8, ow=4, ink=INK)
    for r in range(4):
        for c in range(6):
            cx, cy = -144 + c * 58, -436 + r * 54
            hit = (r, c) == (2, 3)
            g.rect(cx - 20, cy - 18, 40, 36, (250, 204, 70) if hit else (232, 236, 242), r=6, ow=0)
    g.oval(-144 + 3 * 58, -436 + 2 * 54, 30, 27, None, ow=6, ink=(224, 70, 64))
    k.restore()


def cash_register(g, x, y, s=1.0, o=None):
    k = g.c
    k.save()
    k.translate(x, y)
    k.scale(s, s)
    g.shadow(0, 0, 170, 16, 60)
    g.rect(-150, -230, 300, 230, (150, 110, 84), r=8, ow=6, ink=INK)
    g.rect(-166, -252, 332, 30, (190, 146, 108), r=8, ow=5.5, ink=INK)
    g.rect(-110, -330, 220, 82, (70, 76, 92), r=10, ow=6, ink=INK)
    g.rect(-124, -296, 248, 50, (96, 104, 124), r=8, ow=5.5, ink=INK)
    g.rect(-70, -420, 140, 96, (60, 66, 82), r=10, ow=6, ink=INK)
    g.rect(-56, -406, 112, 58, (150, 230, 170), r=5, ow=0)
    g.text("$", 0, -360, 50, (30, 90, 50))
    for r in range(2):
        for c in range(5):
            g.rect(-96 + c * 40, -288 + r * 20, 30, 13, (236, 240, 244), r=3, ow=0)
    g.rect(-130, -356, 14, 60, GREEN, r=3, ow=4, ink=INK)
    k.restore()


PROPS = {
    "car": lambda g, x, y, s, o: car(g, x, y, o.get("color", (214, 64, 60)), s * 0.95, flip=o.get("flip", False)),
    "house": lambda g, x, y, s, o: house(g, x, y, s),
    "money_pile": lambda g, x, y, s, o: money_pile(g, x, y, s),
    "piggy_bank": lambda g, x, y, s, o: piggy_bank(g, x, y, s),
    "safe": lambda g, x, y, s, o: safe(g, x, y, s),
    "chart_up": lambda g, x, y, s, o: chart(g, x, y, True, s),
    "chart_down": lambda g, x, y, s, o: chart(g, x, y, False, s),
    "atm": lambda g, x, y, s, o: atm(g, x, y, s),
    "cart": lambda g, x, y, s, o: cart(g, x, y, s),
    "chair": lambda g, x, y, s, o: chair(g, x, y, s),
    "table": lambda g, x, y, s, o: table(g, x, y, s),
    "tv": lambda g, x, y, s, o: tv(g, x, y, s),
    "boxes": lambda g, x, y, s, o: stack_boxes(g, x, y, s),
    "calendar": lambda g, x, y, s, o: calendar(g, x, y, s),
    "cash_register": lambda g, x, y, s, o: cash_register(g, x, y, s),
}
