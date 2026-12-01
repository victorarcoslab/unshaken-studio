"""Illustrated sets, drawn in the same hand as the characters (flat colour, soft outline).
World coordinates: x in [-1400, 1400] centred on the action, wall/floor line at y=FLOOR,
characters stand on y=GROUND. Everything is vector, so it is crisp at any framing."""
import math
import random

import skia

from .draw import G, INK, WHITE, col, fill_paint, mix, shade, soft_ink, stroke_paint, tint

FLOOR = 760.0
GROUND = 850.0
X0, X1, Y0, Y1 = -1500.0, 1500.0, -500.0, 1500.0

SKY = {
    "day": ((120, 190, 245), (214, 238, 252)),
    "sunset": ((250, 150, 96), (254, 220, 160)),
    "night": ((22, 30, 70), (58, 70, 130)),
}


# ---------------------------------------------------------------- building blocks
def wall(g, c, c2=None, pattern=None):
    c2 = c2 or tint(c, 0.16)
    g.grad_rect(X0, Y0, X1 - X0, FLOOR - Y0, c2, c)
    if pattern == "stripes":
        for x in range(int(X0), int(X1), 120):
            g.rect(x, Y0, 60, FLOOR - Y0, shade(c, 0.965), ow=0, a=140)
    elif pattern == "tiles":
        for x in range(int(X0), int(X1), 90):
            g.line([(x, 330), (x, FLOOR)], 2.5, shade(c, 0.9), a=150)
        for y in range(330, int(FLOOR), 90):
            g.line([(X0, y), (X1, y)], 2.5, shade(c, 0.9), a=150)
    elif pattern == "panel":
        g.rect(X0, 520, X1 - X0, FLOOR - 520, shade(c, 0.9), ow=0)
        g.line([(X0, 520), (X1, 520)], 5, shade(c, 0.6))
        for x in range(int(X0), int(X1), 220):
            g.rect(x + 30, 556, 160, 150, None, r=6, ow=3.5, ink=shade(c, 0.7))
    g.glow(0, 250, 900, WHITE, 60)
    # room corners: the wall falls into shade toward the sides
    g.fade(X0, Y0, 520, FLOOR - Y0, (30, 24, 70), 70, 0, vertical=False)
    g.fade(X1 - 520, Y0, 520, FLOOR - Y0, (30, 24, 70), 0, 70, vertical=False)
    g.fade(X0, Y0, X1 - X0, 330, (30, 24, 70), 54, 0)


def clock(g, x, y, r=52, c=(250, 248, 240)):
    g.shadow(x + 10, y + 14, r, r, 60, 8)
    g.oval(x, y, r, r, c, ow=7, ink=(70, 60, 60))
    for a in range(0, 360, 30):
        ra = math.radians(a)
        g.line([(x + math.cos(ra) * r * 0.74, y + math.sin(ra) * r * 0.74),
                (x + math.cos(ra) * r * 0.86, y + math.sin(ra) * r * 0.86)], 3.5, (90, 84, 84))
    g.line([(x, y), (x, y - r * 0.56)], 5, (50, 50, 60))
    g.line([(x, y), (x + r * 0.4, y + r * 0.16)], 5, (50, 50, 60))
    g.oval(x, y, 5, 5, (220, 70, 64), ow=0)


def hanging_plant(g, x, y1=40, s=1.0):
    g.line([(x, Y0), (x, y1 - 40 * s)], 3.5, (110, 100, 96))
    leaf = (92, 164, 108)
    for dx, ln, sw in ((-46, 150, -30), (-20, 190, -8), (8, 170, 10), (38, 140, 30), (0, 110, 0)):
        p = skia.Path()
        p.moveTo(x + dx * 0.4 * s, y1)
        p.cubicTo(x + dx * s, y1 + 30 * s, x + (dx + sw) * s, y1 + ln * 0.6 * s, x + (dx + sw * 1.5) * s, y1 + ln * s)
        g.c.drawPath(p, stroke_paint(shade(leaf, 0.7), 5))
        for t in (0.35, 0.6, 0.85):
            lx = x + (dx * (1 - t) * 0.6 + (dx + sw * 1.5) * t) * s
            ly = y1 + ln * t * s
            g.oval(lx - 12 * s, ly, 13 * s, 8 * s, leaf, ow=3)
            g.oval(lx + 12 * s, ly + 8 * s, 13 * s, 8 * s, shade(leaf, 0.9), ow=3)
    g.poly([(x - 44 * s, y1 - 44 * s), (x + 44 * s, y1 - 44 * s), (x + 32 * s, y1 + 8 * s), (x - 32 * s, y1 + 8 * s)],
           (224, 150, 110))


def side_table(g, x, c=(170, 126, 92), what="vase"):
    y = FLOOR + 24
    g.shadow(x, y + 2, 90, 12, 55)
    g.rect(x - 60, y - 150, 120, 150, c, r=6)
    g.rect(x - 48, y - 136, 96, 52, tint(c, 0.12), r=5, ow=3.5)
    g.oval(x, y - 110, 6, 6, (236, 196, 90), ow=3)
    g.rect(x - 74, y - 168, 148, 22, tint(c, 0.1), r=6)
    if what == "vase":
        for a, cc in ((-24, (240, 120, 130)), (0, (250, 200, 90)), (22, (240, 150, 190))):
            ra = math.radians(a)
            tx, ty = x + math.sin(ra) * 110, y - 232 - math.cos(ra) * 110
            g.line([(x, y - 232), (tx, ty)], 4, (90, 150, 100))
            g.oval(tx, ty, 17, 17, cc, ow=3.5)
        g.poly([(x - 20, y - 250), (x + 20, y - 250), (x + 30, y - 168), (x - 30, y - 168)], (150, 200, 220))
    else:
        for i, cc in enumerate(((214, 96, 86), (86, 150, 200), (240, 190, 90))):
            g.rect(x - 52 + i * 6, y - 190 - i * 20, 100 - i * 10, 20, cc, r=4, ow=3.5)


def poster(g, x, y, w, h, c=(96, 150, 200), kind=0):
    g.rect(x, y, w, h, (252, 250, 244), r=5)
    g.rect(x + 14, y + 14, w - 28, h * 0.42, c, r=4, ow=0)
    if kind == 0:
        g.oval(x + w * 0.5, y + 14 + h * 0.21, h * 0.12, h * 0.12, WHITE, ow=0, a=220)
    else:
        g.line([(x + 30, y + h * 0.36), (x + w * 0.45, y + h * 0.2), (x + w - 30, y + h * 0.3)], 6, WHITE)
    for i in range(3):
        g.line([(x + 22, y + h * 0.56 + i * h * 0.12), (x + w - 22 - (i % 2) * w * 0.25, y + h * 0.56 + i * h * 0.12)],
               5, (150, 150, 160))


def floor(g, c, kind="wood", base=None):
    g.grad_rect(X0, FLOOR, X1 - X0, Y1 - FLOOR, tint(c, 0.08), shade(c, 0.88))
    ln = shade(c, 0.8)
    if kind == "wood":
        y, step, row = FLOOR + 34.0, 34.0, 0
        while y < Y1:
            g.line([(X0, y), (X1, y)], 3, ln, a=150)
            off = 90 if row % 2 else 0
            for x in range(int(X0) + off, int(X1), 380):
                g.line([(x, y - step), (x, y)], 3, ln, a=120)
            step *= 1.22
            y += step
            row += 1
    elif kind == "tile":
        y, step = FLOOR + 30.0, 30.0
        while y < Y1:
            g.line([(X0, y), (X1, y)], 3, ln, a=150)
            step *= 1.3
            y += step
        for i in range(-16, 17):
            g.line([(i * 150, FLOOR), (i * 150 * 2.3, Y1)], 3, ln, a=130)
    elif kind == "carpet":
        rnd = random.Random(4)
        for _ in range(260):
            x, y = rnd.uniform(X0, X1), rnd.uniform(FLOOR + 10, Y1)
            g.line([(x, y), (x + 9, y)], 3, ln, a=70)
    elif kind == "grass":
        rnd = random.Random(7)
        for _ in range(170):
            x, y = rnd.uniform(X0, X1), rnd.uniform(FLOOR + 16, Y1)
            g.line([(x - 8, y), (x, y - 15), (x + 8, y)], 3.5, ln, a=130)
    elif kind == "pave":
        y, step = FLOOR + 44.0, 44.0
        while y < Y1:
            g.line([(X0, y), (X1, y)], 3, ln, a=120)
            step *= 1.3
            y += step
    if base:
        g.rect(X0, FLOOR - 26, X1 - X0, 26, base, ow=0)
        g.line([(X0, FLOOR - 26), (X1, FLOOR - 26)], 4, shade(base, 0.6))
    g.line([(X0, FLOOR), (X1, FLOOR)], 5, shade(c, 0.5))
    if kind not in ("grass", "pave"):
        g.fade(X0, FLOOR, X1 - X0, 90, (30, 24, 60), 58, 0)          # the wall's shadow on the floor
        g.fade(X0, FLOOR - 150, X1 - X0, 124 if base else 150, (30, 24, 60), 0, 30)   # wall darkens toward the floor
        if kind in ("tile", "wood"):
            g.fade(X0, FLOOR + 150, X1 - X0, 260, WHITE, 0, 34)       # soft sheen toward the camera
    else:
        g.fade(X0, FLOOR, X1 - X0, 70, (30, 40, 60), 40, 0)


def sky(g, time, horizon=FLOOR):
    c0, c1 = SKY.get(time, SKY["day"])
    g.grad_rect(X0, Y0, X1 - X0, horizon - Y0, c0, c1)
    if time == "night":
        rnd = random.Random(11)
        for _ in range(90):
            g.oval(rnd.uniform(X0, X1), rnd.uniform(Y0, horizon - 240), rnd.choice([2.5, 3.5, 5]), None,
                   (255, 250, 220), ow=0, a=220)
        g.glow(520, -40, 260, (255, 250, 210), 90)
        g.oval(520, -40, 62, 62, (255, 248, 214), ow=0)
        g.oval(546, -58, 52, 52, c0, ow=0)
    else:
        sun = (255, 236, 150) if time == "day" else (255, 214, 130)
        sy = -120 if time == "day" else 430
        g.glow(-560, sy, 330, sun, 150)
        g.oval(-560, sy, 76, 76, sun, ow=0)
        for cx, cy, s in ((-1050, 30, 1.1), (250, -150, 1.3), (960, 90, 1.0), (-180, 190, 0.8)):
            cloud(g, cx, cy, s, (255, 255, 255) if time == "day" else (255, 232, 214))


def cloud(g, x, y, s=1.0, c=WHITE):
    p = skia.Path()
    for dx, dy, r in ((-70, 10, 44), (-20, -18, 58), (44, -6, 50), (92, 14, 36), (10, 22, 52)):
        p.addCircle(x + dx * s, y + dy * s, r * s)
    g.c.drawPath(p, fill_paint(c, 235))


def window(g, x, y, w, h, time="day", curtain=None, frame=(250, 248, 244)):
    c0, c1 = SKY.get(time, SKY["day"])
    g.rect(x - 14, y - 14, w + 28, h + 28, frame, r=8)
    g.c.save()
    g.c.clipRect(skia.Rect.MakeXYWH(x, y, w, h))
    g.grad_rect(x, y, w, h, c0, c1)
    if time == "night":
        g.oval(x + w * 0.72, y + h * 0.28, 30, 30, (255, 248, 214), ow=0)
        for i in range(9):
            g.oval(x + (i * 97 % int(w)), y + (i * 53 % int(h * 0.7)), 3, 3, (255, 250, 220), ow=0)
    else:
        cloud(g, x + w * 0.35, y + h * 0.36, 0.55, WHITE if time == "day" else (255, 230, 210))
        cloud(g, x + w * 0.8, y + h * 0.62, 0.4, WHITE if time == "day" else (255, 230, 210))
    # distant skyline
    sk = mix(c1, (90, 110, 150), 0.55)
    for i, bh in enumerate((0.34, 0.5, 0.28, 0.42, 0.3, 0.46)):
        bw = w / 6.0
        g.rect(x + i * bw, y + h * (1 - bh), bw + 1, h * bh, sk if i % 2 else shade(sk, 0.92), ow=0)
    g.c.restore()
    g.rect(x, y, w, h, None, ow=5, ink=shade(frame, 0.55))
    g.line([(x + w / 2, y), (x + w / 2, y + h)], 9, frame)
    g.line([(x, y + h / 2), (x + w, y + h / 2)], 9, frame)
    g.line([(x + w / 2, y), (x + w / 2, y + h)], 2.5, shade(frame, 0.6))
    g.rect(x - 26, y + h + 12, w + 52, 20, frame, r=5)
    if curtain:
        for sx in (-1, 1):
            cx = x - 30 if sx < 0 else x + w + 30
            p = skia.Path()
            p.moveTo(cx - 46, y - 36)
            p.lineTo(cx + 46, y - 36)
            p.quadTo(cx + 30 * sx * -1, y + h * 0.5, cx + 52, y + h + 46)
            p.lineTo(cx - 52, y + h + 46)
            p.quadTo(cx - 30 * sx, y + h * 0.5, cx - 46, y - 36)
            g.path(p, curtain)
            for k in (-18, 12):
                g.line([(cx + k, y - 20), (cx + k * 1.3, y + h + 30)], 3, shade(curtain, 0.78), a=160)
        g.line([(x - 100, y - 38), (x + w + 100, y - 38)], 9, (120, 96, 80))
    if time != "night":
        # light falling on the floor
        p = skia.Path()
        p.moveTo(x - 40, FLOOR + 30)
        p.lineTo(x + w - 40, FLOOR + 30)
        p.lineTo(x + w + 190, FLOOR + 330)
        p.lineTo(x - 130, FLOOR + 330)
        p.close()
        g.c.drawPath(p, fill_paint((255, 250, 220), 38))


def door(g, x, c=(150, 108, 76), h=560, w=250, glass=False):
    y = FLOOR - h
    g.rect(x - 16, y - 16, w + 32, h + 16, shade(c, 0.72))
    g.rect(x, y, w, h, c)
    if glass:
        g.rect(x + 34, y + 40, w - 68, h * 0.42, (200, 232, 246), r=6)
        g.line([(x + 60, y + 70), (x + 110, y + 160)], 7, WHITE, a=170)
    else:
        g.rect(x + 30, y + 34, w - 60, h * 0.36, None, r=6, ow=4, ink=shade(c, 0.66))
    g.rect(x + 30, y + h * 0.5, w - 60, h * 0.42, None, r=6, ow=4, ink=shade(c, 0.66))
    g.oval(x + w - 36, y + h * 0.52, 12, 12, (236, 196, 90))


def picture(g, x, y, w, h, kind=0, frame=(120, 92, 70)):
    g.rect(x, y, w, h, frame, r=4)
    g.rect(x + 14, y + 14, w - 28, h - 28, (246, 240, 226), ow=3)
    g.c.save()
    g.c.clipRect(skia.Rect.MakeXYWH(x + 14, y + 14, w - 28, h - 28))
    if kind == 0:   # landscape
        g.rect(x, y, w, h * 0.62, (176, 216, 240), ow=0)
        g.poly([(x, y + h), (x + w * 0.3, y + h * 0.36), (x + w * 0.56, y + h * 0.8), (x + w * 0.74, y + h * 0.5),
                (x + w, y + h)], (132, 176, 140), ow=3)
        g.oval(x + w * 0.76, y + h * 0.3, 16, 16, (250, 214, 110), ow=0)
    elif kind == 1:  # abstract
        g.oval(x + w * 0.4, y + h * 0.5, w * 0.2, w * 0.2, (240, 150, 120), ow=0)
        g.rect(x + w * 0.5, y + h * 0.3, w * 0.3, h * 0.45, (120, 170, 210), ow=0, a=220)
        g.line([(x + 20, y + h - 30), (x + w - 20, y + 34)], 6, (250, 204, 90))
    elif kind == 2:  # chart
        pts = [(x + w * 0.16, y + h * 0.76), (x + w * 0.36, y + h * 0.56), (x + w * 0.52, y + h * 0.64),
               (x + w * 0.82, y + h * 0.26)]
        g.line(pts, 7, (60, 170, 100))
        g.poly([(x + w * 0.82, y + h * 0.26), (x + w * 0.68, y + h * 0.27), (x + w * 0.8, y + h * 0.42)],
               (60, 170, 100), ow=0)
    else:            # diploma
        for i in range(4):
            g.line([(x + 34, y + 40 + i * 20), (x + w - 34, y + 40 + i * 20)], 4, (170, 160, 150))
        g.oval(x + w - 46, y + h - 44, 13, 13, (220, 80, 70), ow=0)
    g.c.restore()


def plant(g, x, s=1.0, pot=(214, 130, 90), y=None):
    y = FLOOR if y is None else y
    leaf = (86, 160, 104)
    for a, ln in ((-52, 150), (-24, 200), (0, 230), (26, 196), (54, 146)):
        r = math.radians(a)
        tx, ty = x + math.sin(r) * ln * s, y - 96 * s - math.cos(r) * ln * s
        mx, my = x + math.sin(r) * ln * 0.5 * s, y - 96 * s - math.cos(r) * ln * 0.5 * s
        p = skia.Path()
        p.moveTo(x, y - 90 * s)
        nx, ny = math.cos(r) * 34 * s, math.sin(r) * 34 * s
        p.quadTo(mx - nx, my - ny, tx, ty)
        p.quadTo(mx + nx, my + ny, x, y - 90 * s)
        g.path(p, leaf if a % 4 else shade(leaf, 0.88))
        g.line([(x, y - 90 * s), (mx + (tx - mx) * 0.6, my + (ty - my) * 0.6)], 2.5, shade(leaf, 0.66))
    g.poly([(x - 56 * s, y - 100 * s), (x + 56 * s, y - 100 * s), (x + 42 * s, y), (x - 42 * s, y)], pot)
    g.rect(x - 62 * s, y - 112 * s, 124 * s, 26 * s, tint(pot, 0.12), r=6)


def shelf(g, x, y, w, items=6, wood=(170, 126, 90), seed=1):
    rnd = random.Random(seed)
    cx = x + 16
    cols = [(214, 96, 86), (86, 150, 200), (240, 190, 90), (120, 180, 130), (160, 120, 190), (240, 240, 236)]
    while cx < x + w - 40:
        kind = rnd.random()
        if kind < 0.72:
            bw, bh = rnd.uniform(20, 34), rnd.uniform(80, 124)
            g.rect(cx, y - bh, bw, bh, rnd.choice(cols), r=3, ow=3.5)
            cx += bw + 2
        else:
            g.oval(cx + 28, y - 30, 28, 30, rnd.choice(cols), ow=3.5)
            cx += 66
        if rnd.random() < 0.2:
            cx += 30
    g.rect(x, y, w, 18, wood, r=4)


def sofa(g, x, c=(108, 150, 190), w=560):
    y = FLOOR + 34
    g.shadow(x, y + 6, w * 0.56, 22, 55)
    g.rect(x - w / 2, y - 290, w, 240, c, r=44)
    g.rect(x - w / 2 - 44, y - 210, 96, 200, shade(c, 0.9), r=40)
    g.rect(x + w / 2 - 52, y - 210, 96, 200, shade(c, 0.9), r=40)
    g.rect(x - w / 2 + 40, y - 150, w - 80, 120, tint(c, 0.1), r=28)
    g.line([(x, y - 146), (x, y - 36)], 4, shade(c, 0.6))
    g.rect(x - w / 2 + 30, y - 36, w - 60, 30, shade(c, 0.82), r=8)
    for sx in (-1, 1):
        g.rect(x + sx * (w / 2 - 40) - 12, y - 8, 24, 24, (90, 70, 60), r=4)
    g.rect(x - w / 2 + 70, y - 236, 120, 110, (244, 196, 110), r=22)


def lamp(g, x, c=(250, 226, 150), on=True):
    y = FLOOR + 20
    if on:
        g.glow(x, y - 470, 260, (255, 240, 170), 110)
    g.line([(x, y), (x, y - 400)], 9, (90, 80, 76))
    g.oval(x, y, 54, 13, (90, 80, 76))
    g.poly([(x - 56, y - 520), (x + 56, y - 520), (x + 96, y - 392), (x - 96, y - 392)], c)


def ceiling_lamp(g, x, c=(250, 226, 150), y=Y0):
    g.line([(x, y), (x, -90)], 5, (80, 80, 90))
    g.glow(x, -30, 300, (255, 244, 190), 80)
    g.poly([(x - 34, -100), (x + 34, -100), (x + 96, 0), (x - 96, 0)], c)
    g.oval(x, 2, 30, 12, (255, 250, 210))


def rug(g, x, w=900, c=(214, 120, 110)):
    g.oval(x, GROUND + 26, w / 2, 86, c, ow=4)
    g.oval(x, GROUND + 26, w / 2 - 42, 62, None, ow=5, ink=tint(c, 0.5))


def counter(g, x, w, top=(236, 232, 226), body=(120, 160, 170), h=250, doors=True):
    y = FLOOR + 20
    g.rect(x, y - h, w, h, body, r=4)
    if doors:
        n = max(1, int(w // 170))
        dw = w / n
        for i in range(n):
            g.rect(x + i * dw + 14, y - h + 44, dw - 28, h - 64, tint(body, 0.1), r=6, ow=3.5)
            g.oval(x + i * dw + dw - 34, y - h / 2, 7, 7, (240, 236, 230), ow=3)
    g.rect(x - 14, y - h - 22, w + 28, 30, top, r=6)


def desk(g, x, w=520, c=(190, 146, 104), y=None, monitor=True):
    y = (FLOOR + 30) if y is None else y
    g.shadow(x, y + 4, w * 0.5, 18, 50)
    for sx in (-1, 1):
        g.rect(x + sx * (w / 2 - 40) - 14, y - 216, 28, 216, shade(c, 0.8), r=4)
    g.rect(x - w / 2 + 40, y - 190, 150, 150, shade(c, 0.9), r=6)
    g.rect(x - w / 2 - 10, y - 240, w + 20, 34, c, r=8)
    if monitor:
        g.rect(x - 26, y - 290, 52, 54, (70, 76, 90), ow=4)
        g.rect(x - 70, y - 248, 140, 12, (70, 76, 90), r=5)
        g.rect(x - 150, y - 470, 300, 190, (54, 60, 76), r=12)
        g.rect(x - 134, y - 454, 268, 158, (150, 204, 236), r=6, ow=0)
        g.line([(x - 104, y - 330), (x - 40, y - 384), (x + 10, y - 356), (x + 96, y - 424)], 7, WHITE)


def building(g, x, w, h, c, time="day", seed=0, shop=None):
    y = FLOOR
    rnd = random.Random(seed)
    g.rect(x, y - h, w, h, c)
    g.rect(x - 12, y - h - 22, w + 24, 26, shade(c, 0.86), r=4)
    lit = (255, 226, 140)
    cols = max(2, int(w // 110))
    rows = max(1, int((h - (230 if shop else 60)) // 130))
    cw = w / cols
    for r in range(rows):
        for k in range(cols):
            wx, wy = x + k * cw + cw * 0.2, y - h + 44 + r * 130
            on = time == "night" and rnd.random() < 0.6
            g.rect(wx, wy, cw * 0.6, 84, lit if on else ((70, 84, 130) if time == "night" else (190, 224, 242)),
                   r=5, ow=3.5)
    if shop:
        g.rect(x + 24, y - 200, w - 48, 200, (206, 232, 244), r=4)
        g.rect(x + w * 0.5 - 60, y - 190, 120, 190, shade(c, 0.7), r=4)
        aw = shop
        n = 6
        sw = (w + 20) / n
        for i in range(n):
            g.poly([(x - 10 + i * sw, y - 262), (x - 10 + (i + 1) * sw, y - 262),
                    (x - 10 + (i + 1) * sw, y - 196), (x - 10 + i * sw, y - 196)], aw if i % 2 else WHITE, ow=3.5)


def tree(g, x, s=1.0, y=None, c=(96, 170, 110)):
    y = FLOOR + 16 if y is None else y
    g.rect(x - 20 * s, y - 250 * s, 40 * s, 250 * s, (140, 100, 72), r=8)
    p = skia.Path()
    for dx, dy, r in ((-90, -300, 96), (0, -390, 120), (96, -300, 100), (-10, -260, 110)):
        p.addCircle(x + dx * s, y + dy * s, r * s)
    g.path(p, c)
    g.c.drawPath(p, fill_paint(c))
    g.oval(x - 30 * s, y - 380 * s, 46 * s, 34 * s, tint(c, 0.22), ow=0, a=200)


# ---------------------------------------------------------------- the sets
def living_room(g, time):
    wall(g, (232, 214, 196), pattern="stripes")
    floor(g, (196, 152, 110), "wood", base=(248, 244, 238))
    window(g, -170, 120, 420, 360, time, curtain=(226, 140, 120))
    sofa(g, -760)
    picture(g, -960, 110, 190, 150, 0)
    picture(g, -740, 150, 130, 110, 1)
    lamp(g, 560)
    shelf(g, 760, 300, 420, seed=3)
    shelf(g, 760, 480, 420, seed=5)
    plant(g, 1040, 1.1)
    clock(g, 400, 150)
    side_table(g, -380, what="vase")
    rug(g, 0)
    ceiling_lamp(g, -40)
    hanging_plant(g, -520, -40, 0.8)


def kitchen(g, time):
    wall(g, (214, 232, 226), pattern="tiles")
    floor(g, (226, 214, 196), "tile", base=None)
    window(g, -200, 110, 400, 300, time)
    counter(g, -1300, 900, body=(104, 156, 160))
    counter(g, 420, 520, body=(104, 156, 160))
    # upper cabinets
    for x in (-1250, -980, -710, 520, 790):
        g.rect(x, -70, 250, 280, (240, 236, 228), r=6)
        g.oval(x + 214, 150, 7, 7, (150, 150, 150), ow=3)
    # stove + hood
    g.rect(-620, 470, 250, 32, (70, 76, 90), r=6)
    for k in (0, 1):
        g.oval(-560 + k * 130, 480, 44, 9, (40, 44, 54), ow=3)
    g.rect(-470, 420, 110, 54, (214, 80, 70), r=10)
    g.line([(-490, 440), (-340, 440)], 7, (60, 60, 70))
    # fridge
    g.rect(960, 130, 300, 650, (236, 240, 244), r=16)
    g.line([(960, 380), (1260, 380)], 5, (170, 176, 186))
    g.rect(990, 250, 14, 90, (170, 176, 186), r=6)
    g.rect(990, 420, 14, 130, (170, 176, 186), r=6)
    g.rect(1090, 190, 80, 62, (250, 226, 130), ow=3)
    # things on the counter
    g.rect(-1180, 430, 120, 74, (240, 240, 240), r=8)
    g.rect(-1010, 410, 60, 96, (220, 120, 96), r=8)
    g.oval(520, 484, 70, 26, (244, 240, 232))
    for i, cc in enumerate(((230, 90, 70), (246, 190, 70), (120, 180, 96))):
        g.oval(490 + i * 30, 462 - (i % 2) * 8, 20, 20, cc, ow=3)
    plant(g, 800, 0.5, y=508)
    clock(g, 340, 70, 46, (250, 240, 214))
    # utensil rail
    g.line([(250, 250), (430, 250)], 7, (150, 156, 170))
    for i, cc in enumerate(((214, 80, 70), (70, 76, 90), (236, 190, 90))):
        ux = 280 + i * 60
        g.line([(ux, 252), (ux, 320)], 6, (110, 96, 90))
        g.oval(ux, 340, 17, 24, cc, ow=3.5)
    g.rect(-380, 438, 60, 66, (236, 232, 220), r=8)
    g.rect(-300, 452, 44, 52, (120, 170, 130), r=8)
    ceiling_lamp(g, 0, (240, 240, 236))


def office(g, time):
    wall(g, (214, 224, 236))
    floor(g, (150, 164, 186), "carpet", base=(244, 244, 246))
    for x in (-1180, -420, 340, 1100):
        window(g, x - 300, 60, 600, 440, time, frame=(236, 238, 244))
    desk(g, -760)
    desk(g, 760)
    g.rect(-1010, 300, 0, 0, None)
    plant(g, -1180, 1.0, pot=(240, 240, 240))
    plant(g, 1230, 1.0, pot=(240, 240, 240))
    # filing cabinet + water cooler
    g.rect(300, 430, 190, 350, (150, 160, 176), r=6)
    for i in range(3):
        g.rect(318, 450 + i * 108, 154, 92, (170, 180, 196), r=5, ow=3.5)
        g.rect(370, 484 + i * 108, 50, 12, (110, 118, 134), r=5, ow=0)
    g.rect(-420, 520, 110, 260, (236, 240, 244), r=8)
    g.rect(-412, 370, 94, 150, (150, 206, 240), r=24)
    for x in (-600, 0, 600):
        g.rect(x - 140, -110, 280, 26, (252, 252, 244), r=8)
        g.glow(x, -60, 260, (255, 255, 240), 60)
    # pillars between the windows carry a poster and a clock
    clock(g, -40, 170, 44)
    side_table(g, 60, (150, 160, 176), what="books")


def bank(g, time):
    wall(g, (226, 220, 206), pattern="panel")
    floor(g, (214, 206, 196), "tile")
    # columns
    for x in (-1120, -380, 380, 1120):
        g.rect(x - 56, Y0, 112, FLOOR - Y0, (244, 240, 230), ow=4)
        g.rect(x - 76, FLOOR - 50, 152, 50, (236, 230, 216), r=4)
        for k in (-22, 0, 22):
            g.line([(x + k, Y0), (x + k, FLOOR - 56)], 3, (206, 198, 180))
    # sign
    g.rect(-250, -166, 500, 130, (40, 84, 70), r=14)
    g.text("BANK", 0, -60, 104, (250, 214, 110))
    # teller counter with glass
    for x0 in (-1000, 500):
        g.rect(x0, 330, 500, 220, (200, 232, 244), r=6, a=150)
        g.line([(x0 + 60, 360), (x0 + 150, 500)], 8, WHITE, a=170)
        g.rect(x0 - 20, 540, 540, 240, (124, 92, 70), r=6)
        g.rect(x0 - 34, 524, 568, 30, (160, 124, 96), r=6)
        g.rect(x0 + 170, 470, 160, 24, (60, 60, 70), r=4)
    # vault door
    g.oval(0, 440, 190, 190, (176, 184, 196))
    g.oval(0, 440, 150, 150, (200, 208, 218))
    for a in range(0, 360, 60):
        r = math.radians(a)
        g.line([(0, 440), (math.cos(r) * 92, 440 + math.sin(r) * 92)], 12, (120, 128, 144))
    g.oval(0, 440, 36, 36, (236, 196, 90))
    clock(g, -700, 180, 50)
    # rates board
    g.rect(590, 100, 330, 200, (36, 44, 60), r=10)
    for i in range(4):
        g.line([(616, 140 + i * 40), (760, 140 + i * 40)], 6, (200, 206, 220), a=220)
        g.line([(800, 140 + i * 40), (890, 140 + i * 40)], 6, (110, 230, 140) if i % 2 == 0 else (240, 110, 100), a=230)
    plant(g, -1290, 1.0, pot=(214, 176, 80))
    plant(g, 1290, 1.0, pot=(214, 176, 80))
    # rope posts
    for x in (-700, -560, 560, 700):
        g.rect(x - 7, FLOOR - 90, 14, 130, (214, 176, 80), r=5)
        g.oval(x, FLOOR - 96, 14, 14, (236, 196, 90))
    for a, b in ((-700, -560), (560, 700)):
        g.curve((a, FLOOR - 80), ((a + b) / 2, FLOOR - 20), (b, FLOOR - 80), 8, (190, 50, 60))


def street(g, time):
    sky(g, time)
    cols = [(232, 196, 160), (190, 208, 226), (236, 214, 150), (214, 176, 176), (186, 214, 190), (220, 200, 226)]
    xs = [(-1500, 420, 760), (-1070, 380, 560), (-680, 460, 700), (-210, 420, 520), (220, 400, 780),
          (630, 440, 600), (1080, 430, 720)]
    shops = [None, (214, 90, 80), None, (70, 150, 120), None, (236, 170, 60), None]
    for i, (x, w, h) in enumerate(xs):
        building(g, x, w - 12, h, cols[i % len(cols)], time, seed=i, shop=shops[i])
    floor(g, (206, 206, 212), "pave")
    # road
    g.rect(X0, GROUND + 110, X1 - X0, 500, (104, 108, 122), ow=0)
    g.line([(X0, GROUND + 110), (X1, GROUND + 110)], 12, (236, 236, 240))
    for x in range(int(X0), int(X1), 260):
        g.rect(x, GROUND + 250, 140, 16, (246, 240, 200), r=4, ow=0)
    for x in (-900, 900):
        g.line([(x, FLOOR + 30), (x, 150)], 12, (70, 76, 90))
        g.line([(x, 150), (x + 70, 150)], 12, (70, 76, 90))
        g.oval(x + 86, 164, 34, 16, (255, 240, 170) if time == "night" else (240, 240, 230))
        if time == "night":
            g.glow(x + 86, 220, 260, (255, 240, 170), 110)
    tree(g, -430, 0.78, c=(104, 176, 116))
    tree(g, 460, 0.7, c=(104, 176, 116))


def store(g, time):
    wall(g, (240, 232, 214))
    floor(g, (226, 226, 220), "tile")
    for x0 in (-1320, -640, 220, 900):
        g.rect(x0, 60, 430, 720, (236, 240, 244), r=6)
        for r in range(4):
            y = 200 + r * 150
            rnd = random.Random(int(x0) + r)
            cx = x0 + 18
            while cx < x0 + 380:
                k = rnd.random()
                cc = rnd.choice([(230, 96, 84), (250, 196, 80), (96, 170, 210), (120, 190, 120), (236, 140, 180),
                                 (246, 246, 240)])
                if k < 0.5:
                    g.rect(cx, y - 96, 44, 96, cc, r=5, ow=3.5)
                    g.rect(cx + 7, y - 66, 30, 26, WHITE, ow=0, a=200)
                    cx += 48
                elif k < 0.8:
                    g.rect(cx, y - 70, 58, 70, cc, r=14, ow=3.5)
                    cx += 62
                else:
                    g.oval(cx + 26, y - 30, 26, 30, cc, ow=3.5)
                    g.rect(cx + 16, y - 78, 20, 22, shade(cc, 0.8), r=4, ow=3)
                    cx += 58
            g.rect(x0 - 8, y, 446, 18, (200, 206, 214), r=4)
            g.rect(x0 + 20, y + 22, 110, 34, (250, 226, 110), r=4, ow=3)
    g.rect(-190, -168, 380, 140, (220, 70, 64), r=16)
    g.text("SALE", 0, -54, 112, WHITE)
    for x in (-700, 700):
        g.rect(x - 150, -120, 300, 26, (252, 252, 244), r=8)
        g.glow(x, -60, 280, (255, 255, 240), 60)


def bedroom(g, time):
    wall(g, (206, 214, 236), pattern="stripes")
    floor(g, (190, 150, 116), "wood", base=(246, 244, 240))
    window(g, 80, 110, 360, 340, time, curtain=(150, 170, 220))
    # bed
    y = FLOOR + 40
    g.rect(-1160, y - 420, 60, 420, (150, 110, 84), r=12)
    g.rect(-1120, y - 190, 860, 150, (244, 240, 232), r=20)
    g.rect(-800, y - 204, 560, 176, (120, 150, 214), r=26)
    g.rect(-1090, y - 250, 250, 90, WHITE, r=34)
    g.rect(-300, y - 250, 46, 250, (150, 110, 84), r=10)
    g.rect(-1120, y - 50, 860, 50, (134, 98, 76), r=6)
    # night stand + lamp
    g.rect(-190, y - 190, 190, 190, (170, 126, 92), r=8)
    g.rect(-170, y - 170, 150, 66, (190, 146, 108), r=5, ow=3.5)
    g.rect(-170, y - 90, 150, 66, (190, 146, 108), r=5, ow=3.5)
    g.line([(-95, y - 190), (-95, y - 270)], 8, (90, 80, 76))
    if time == "night":
        g.glow(-95, y - 300, 220, (255, 240, 170), 130)
    g.poly([(-135, y - 340), (-55, y - 340), (-30, y - 262), (-160, y - 262)], (250, 226, 150))
    # wardrobe
    g.rect(720, 60, 520, 720, (176, 132, 98), r=8)
    g.line([(980, 70), (980, 770)], 4, (110, 80, 60))
    for x in (950, 1010):
        g.rect(x - 6, 380, 12, 80, (236, 196, 90), r=5, ow=3)
    picture(g, -780, 110, 200, 150, 0)
    picture(g, -540, 140, 120, 120, 1)
    shelf(g, 480, 250, 200, seed=21)
    plant(g, 600, 0.9, pot=(236, 236, 230))
    rug(g, 100, 800, (150, 170, 220))
    ceiling_lamp(g, -300, (250, 240, 214))


def cafe(g, time):
    wall(g, (120, 86, 70), (150, 110, 90))
    floor(g, (214, 176, 130), "wood", base=(90, 64, 54))
    window(g, -1150, 120, 520, 400, time, frame=(60, 44, 40))
    # menu board
    g.rect(-190, 30, 380, 260, (46, 54, 56), r=10, ink=(190, 150, 110), ow=10)
    g.text("MENU", 0, 104, 62, (250, 240, 220))
    for i in range(4):
        g.line([(-140, 140 + i * 34), (60, 140 + i * 34)], 5, (220, 214, 200), a=200)
        g.line([(100, 140 + i * 34), (140, 140 + i * 34)], 5, (250, 214, 110), a=220)
    # counter
    counter(g, 320, 940, top=(236, 220, 196), body=(84, 60, 52), doors=False, h=270)
    g.rect(420, 300, 200, 190, (190, 196, 206), r=14)
    g.rect(450, 330, 140, 60, (60, 64, 76), r=6)
    g.oval(520, 440, 22, 22, (60, 64, 76))
    g.rect(700, 330, 300, 160, (214, 236, 244), r=14, a=200)
    for i, cc in enumerate(((236, 190, 130), (214, 140, 110), (250, 220, 160))):
        g.oval(770 + i * 80, 450, 30, 22, cc, ow=3.5)
    for x in (-520, 0, 520):
        ceiling_lamp(g, x, (236, 170, 90))
    hanging_plant(g, -330, 30, 0.9)
    hanging_plant(g, 330, 10, 0.8)
    # bottles shelf behind the counter
    g.rect(1040, 300, 300, 16, (190, 146, 104), r=4)
    for i, cc in enumerate(((120, 170, 130), (214, 150, 90), (150, 110, 170), (96, 150, 190))):
        g.rect(1062 + i * 66, 216, 34, 84, cc, r=8, ow=3.5)
        g.rect(1072 + i * 66, 190, 14, 30, shade(cc, 0.8), r=4, ow=3)
    # small round table
    g.oval(-760, FLOOR - 120, 150, 26, (190, 146, 104))
    g.rect(-772, FLOOR - 110, 24, 150, (110, 84, 70), r=6)
    g.oval(-760, FLOOR + 40, 70, 14, (110, 84, 70))
    plant(g, 1280, 1.0, pot=(60, 44, 40))


def park(g, time):
    sky(g, time, FLOOR + 10)
    hill = (140, 200, 140) if time != "night" else (60, 110, 100)
    p = skia.Path()
    p.moveTo(X0, FLOOR + 10)
    p.cubicTo(-900, 430, -500, 520, 0, 600)
    p.cubicTo(500, 500, 900, 440, X1, FLOOR + 10)
    p.close()
    g.path(p, hill)
    floor(g, (126, 190, 120) if time != "night" else (60, 120, 100), "grass")
    for x, s in ((-1150, 1.25), (-560, 0.9), (640, 1.0), (1180, 1.3)):
        tree(g, x, s, c=(88, 164, 104) if time != "night" else (50, 110, 96))
    # path
    p = skia.Path()
    p.moveTo(-260, FLOOR + 6)
    p.cubicTo(-200, 900, -700, 1100, -1100, Y1)
    p.lineTo(900, Y1)
    p.cubicTo(500, 1100, 120, 900, -140, FLOOR + 6)
    p.close()
    g.path(p, (236, 220, 180) if time != "night" else (120, 130, 140), ow=4)
    # bench
    y = FLOOR + 40
    for k in range(3):
        g.rect(160, y - 230 + k * 44, 480, 32, (176, 124, 84), r=8)
    g.rect(150, y - 96, 500, 34, (176, 124, 84), r=8)
    for x in (200, 580):
        g.rect(x, y - 240, 22, 240, (70, 76, 90), r=6)
    # lamp post
    g.line([(-860, FLOOR + 30), (-860, 140)], 12, (70, 76, 90))
    g.oval(-860, 110, 40, 40, (255, 240, 170) if time == "night" else (244, 244, 236))
    if time == "night":
        g.glow(-860, 110, 300, (255, 240, 170), 120)


def car_dealer(g, time):
    wall(g, (236, 238, 244))
    floor(g, (214, 220, 230), "tile")
    for x in (-1400, -700, 0, 700):
        window(g, x + 40, 40, 620, 520, time, frame=(214, 220, 232))
    g.rect(-330, -168, 660, 130, (36, 60, 110), r=14)
    g.text("AUTO SALES", 0, -66, 96, WHITE)
    from .objetos import car
    car(g, -780, FLOOR + 60, (214, 64, 60), 1.15)
    car(g, 800, FLOOR + 60, (60, 120, 214), 1.15, flip=True)
    for x in range(-1300, 1400, 200):
        cc = [(214, 64, 60), (250, 204, 70), (60, 120, 214)][(x // 200) % 3]
        g.poly([(x, -210), (x + 70, -210), (x + 35, -130)], cc, ow=3.5)
    g.line([(X0, -212), (X1, -212)], 4, (90, 90, 100))


def classroom(g, time):
    wall(g, (232, 226, 200))
    floor(g, (190, 156, 120), "wood", base=(120, 96, 80))
    g.rect(-640, 90, 1280, 420, (46, 96, 80), r=10, ink=(150, 110, 80), ow=14)
    g.line([(-520, 250), (-250, 250)], 7, (240, 240, 230), a=200)
    g.line([(-520, 310), (-330, 310)], 7, (240, 240, 230), a=200)
    g.line([(140, 430), (260, 330), (360, 370), (540, 200)], 9, (250, 220, 110))
    g.rect(-600, 500, 1200, 22, (170, 126, 92), r=5)
    window(g, 830, 110, 380, 380, time)
    picture(g, -1150, 110, 300, 200, 3, frame=(60, 60, 70))
    g.oval(-1000, 440, 70, 70, (246, 246, 240))
    g.line([(-1000, 440), (-1000, 396)], 6, (40, 40, 50))
    g.line([(-1000, 440), (-970, 452)], 6, (40, 40, 50))
    desk(g, -900, 380, monitor=False)
    ceiling_lamp(g, 0, (240, 240, 236))


def studio(g, time):
    """Clean backdrop for abstract beats (numbers, ideas)."""
    base = {"day": (250, 226, 150), "sunset": (250, 170, 130), "night": (60, 70, 130)}.get(time, (250, 226, 150))
    g.grad_rect(X0, Y0, X1 - X0, Y1 - Y0, tint(base, 0.3), base)
    g.glow(0, 380, 1000, WHITE, 120)
    for i in range(18):
        a = math.radians(i * 20)
        p = skia.Path()
        p.moveTo(0, 420)
        p.lineTo(math.cos(a) * 2600, 420 + math.sin(a) * 2600)
        p.lineTo(math.cos(a + 0.17) * 2600, 420 + math.sin(a + 0.17) * 2600)
        p.close()
        g.c.drawPath(p, fill_paint(WHITE, 28))
    g.grad_rect(X0, FLOOR, X1 - X0, Y1 - FLOOR, shade(base, 0.9), shade(base, 0.74))
    g.line([(X0, FLOOR), (X1, FLOOR)], 5, shade(base, 0.55))


def hospital(g, time):
    wall(g, (214, 236, 232))
    g.rect(X0, 470, X1 - X0, 40, (150, 206, 200), ow=0)
    floor(g, (206, 226, 226), "tile", base=(236, 244, 244))
    window(g, 560, 100, 420, 330, time, curtain=(170, 214, 206))
    door(g, -1180, (170, 204, 200), glass=True)
    # bed
    y = FLOOR + 40
    g.rect(-760, y - 380, 40, 380, (190, 196, 206), r=10)
    g.rect(-740, y - 210, 760, 110, (246, 248, 250), r=18)
    g.rect(-460, y - 222, 480, 130, (150, 210, 200), r=22)
    g.rect(-720, y - 262, 210, 80, WHITE, r=30)
    g.rect(0, y - 280, 36, 280, (190, 196, 206), r=10)
    g.rect(-740, y - 104, 760, 40, (176, 184, 196), r=6)
    for x in (-700, -40):
        g.oval(x, y - 10, 24, 24, (70, 76, 90))
    # monitor
    g.rect(150, 250, 230, 170, (70, 76, 90), r=12)
    g.rect(166, 266, 198, 138, (30, 50, 50), r=6, ow=0)
    g.line([(176, 340), (220, 340), (240, 290), (262, 380), (284, 340), (354, 340)], 6, (90, 230, 140))
    g.line([(265, 420), (265, FLOOR + 20)], 10, (150, 156, 170))
    g.rect(-80, -166, 220, 150, WHITE, r=12)
    g.rect(10, -140, 40, 98, (220, 70, 64), r=4, ow=0)
    g.rect(-19, -111, 98, 40, (220, 70, 64), r=4, ow=0)
    poster(g, -420, 150, 170, 230, (120, 190, 180), 0)
    clock(g, 430, 160, 46)
    # supply cabinet
    g.rect(1040, 380, 300, 400, (236, 244, 244), r=8)
    g.line([(1190, 392), (1190, 770)], 4, (170, 190, 190))
    for i in range(3):
        g.line([(1056, 480 + i * 96), (1324, 480 + i * 96)], 3.5, (190, 206, 206))
    for dx in (1166, 1214):
        g.rect(dx - 5, 550, 10, 60, (150, 170, 170), r=4, ow=0)
    ceiling_lamp(g, -300, (240, 240, 236))


def _bread(g, x, y, kind=0):
    if kind == 0:
        g.oval(x, y - 16, 44, 18, (224, 164, 96), ow=3.5)
        for k in (-18, 0, 18):
            g.line([(x + k - 6, y - 26), (x + k + 6, y - 10)], 3, (170, 110, 60))
    elif kind == 1:
        g.oval(x, y - 22, 28, 24, (236, 190, 120), ow=3.5)
        g.oval(x, y - 34, 16, 9, (250, 226, 170), ow=0)
    else:
        g.rect(x - 34, y - 34, 68, 34, (214, 150, 90), r=12, ow=3.5)


def bakery(g, time):
    wall(g, (250, 232, 204), pattern="stripes")
    floor(g, (226, 200, 170), "tile", base=(170, 120, 90))
    g.rect(-300, -168, 600, 130, (150, 84, 60), r=14)
    g.text("BAKERY", 0, -64, 100, (255, 236, 200))
    window(g, -1260, 120, 460, 380, time, frame=(170, 120, 90))
    for r in range(3):
        y = 190 + r * 150
        for x0 in (-640, 140):
            g.rect(x0, y, 520, 18, (170, 126, 92), r=4)
            for i in range(5):
                _bread(g, x0 + 56 + i * 102, y, (i + r) % 3)
    # glass display counter
    g.rect(-700, 560, 1400, 240, (150, 96, 70), r=8)
    g.rect(-680, 420, 1360, 150, (214, 236, 244), r=12, a=190)
    g.line([(-640, 440), (-560, 550)], 8, WHITE, a=170)
    for i in range(11):
        _bread(g, -610 + i * 122, 560, i % 3)
    g.rect(-720, 404, 1440, 24, (236, 220, 196), r=6)
    # till + stand
    g.rect(760, 430, 150, 110, (70, 76, 92), r=10)
    g.rect(780, 380, 110, 60, (150, 206, 240), r=6)
    g.rect(740, 540, 320, 260, (150, 96, 70), r=8)
    plant(g, 1250, 1.0, pot=(150, 84, 60))
    for x in (-420, 420):
        ceiling_lamp(g, x, (250, 214, 150))


def restaurant(g, time):
    wall(g, (150, 70, 66), (176, 92, 84), pattern="panel")
    floor(g, (120, 84, 64), "wood", base=(70, 44, 40))
    window(g, -230, 110, 460, 330, time, curtain=(236, 214, 170), frame=(236, 220, 190))
    for x in (-900, 880):
        picture(g, x - 110, 130, 220, 170, 0 if x < 0 else 1, frame=(214, 176, 90))
        g.glow(x, 400, 190, (255, 226, 150), 110)
        g.poly([(x - 30, 380), (x + 30, 380), (x + 46, 440), (x - 46, 440)], (250, 226, 150))
    for x in (-820, 820):
        y = FLOOR + 30
        g.rect(x - 16, y - 150, 32, 150, (90, 64, 52), r=6)
        g.oval(x, y - 6, 90, 16, (90, 64, 52))
        p = skia.Path()
        p.moveTo(x - 230, y - 190)
        p.lineTo(x + 230, y - 190)
        p.lineTo(x + 250, y - 70)
        p.quadTo(x + 130, y - 100, x, y - 70)
        p.quadTo(x - 130, y - 100, x - 250, y - 70)
        p.close()
        g.path(p, (250, 246, 238))
        g.oval(x, y - 196, 236, 22, (255, 252, 246))
        g.rect(x - 8, y - 300, 16, 100, (236, 236, 230), r=6)
        g.oval(x, y - 316, 9, 18, (255, 200, 90), ow=3)
        for dx in (-120, 120):
            g.oval(x + dx, y - 200, 54, 9, (236, 240, 244), ow=3.5)
    for x in (-480, 0, 480):
        ceiling_lamp(g, x, (236, 190, 110))
    plant(g, -1290, 1.1, pot=(70, 44, 40))


def warehouse(g, time):
    wall(g, (196, 202, 210), (214, 220, 226))
    floor(g, (170, 174, 182), "pave")
    for x0 in (-1340, -560, 420):
        g.rect(x0, -260, 24, 1020, (60, 96, 150), r=4)
        g.rect(x0 + 596, -260, 24, 1020, (60, 96, 150), r=4)
        for r in range(4):
            y = 60 + r * 220
            rnd = random.Random(int(x0) * 7 + r)
            cx = x0 + 40
            while cx < x0 + 520:
                bw, bh = rnd.uniform(110, 170), rnd.uniform(96, 150)
                cc = rnd.choice([(214, 170, 120), (200, 156, 108), (226, 186, 138)])
                g.rect(cx, y - bh, bw, bh, cc, r=5, ow=3.5)
                g.rect(cx + bw / 2 - 12, y - bh, 24, bh, tint(cc, 0.3), ow=0)
                cx += bw + 12
            g.rect(x0, y, 620, 20, (236, 150, 60), r=4)
    # roller door
    g.rect(-190 + 0, 250, 0, 0, None)
    g.rect(1090, 180, 330, 580, (150, 158, 170), r=6)
    for i in range(12):
        g.line([(1094, 220 + i * 44), (1416, 220 + i * 44)], 3.5, (110, 118, 132))
    # pallet jack / pallet
    g.rect(-160, FLOOR - 20, 320, 26, (176, 124, 84), r=4)
    for k in (-130, 0, 130):
        g.rect(k - 20, FLOOR + 6, 40, 22, (150, 100, 66), r=3)
    for x in (-700, 0, 700):
        ceiling_lamp(g, x, (236, 240, 244))
    for x in range(-1400, 1400, 120):
        g.poly([(x, FLOOR + 70), (x + 60, FLOOR + 70), (x + 30, FLOOR + 96), (x - 30, FLOOR + 96)],
               (246, 204, 60), ow=0, a=150)


def home_office(g, time):
    wall(g, (224, 232, 214), pattern="stripes")
    floor(g, (190, 150, 110), "wood", base=(246, 244, 238))
    window(g, -1180, 120, 400, 360, time, curtain=(170, 200, 160))
    desk(g, 620, 620, (200, 160, 116))
    # desk lamp + mug + papers
    g.line([(880, 548), (900, 440), (850, 400)], 8, (70, 76, 90))
    g.poly([(820, 380), (880, 396), (860, 440), (800, 424)], (240, 190, 70))
    g.rect(360, 506, 44, 42, (220, 110, 96), r=6)
    g.rect(420, 536, 110, 12, (250, 250, 244), r=3)
    # cork board
    g.rect(-420, 110, 560, 330, (214, 170, 120), r=8, ink=(140, 100, 70), ow=10)
    notes = [(250, 226, 110), (250, 170, 170), (170, 220, 250), (190, 236, 180), (250, 250, 244)]
    for i in range(8):
        nx, ny = -390 + (i % 4) * 132, 140 + (i // 4) * 150
        g.c.save()
        g.c.translate(nx + 50, ny + 50)
        g.c.rotate((i * 37) % 13 - 6)
        g.rect(-50, -50, 100, 100, notes[i % 5], r=3, ow=3)
        for k in range(3):
            g.line([(-32, -22 + k * 20), (30 - (k % 2) * 16, -22 + k * 20)], 3.5, (120, 120, 130), a=180)
        g.oval(0, -42, 6, 6, (220, 70, 64), ow=0)
        g.c.restore()
    shelf(g, 1010, 300, 360, seed=9)
    shelf(g, 1010, 150, 360, seed=12)
    plant(g, -660, 1.0, pot=(236, 236, 230))
    rug(g, -100, 820, (150, 190, 170))
    ceiling_lamp(g, 0, (250, 240, 214))


def market(g, time):
    sky(g, time)
    for i, (x, w, h) in enumerate([(-1500, 520, 520), (-940, 460, 640), (560, 480, 600), (1060, 460, 500)]):
        building(g, x, w, h, [(236, 214, 190), (214, 226, 236), (240, 226, 190), (226, 206, 206)][i], time, seed=20 + i)
    floor(g, (214, 200, 180), "pave")
    fruit = [(230, 80, 70), (250, 170, 50), (250, 214, 70), (120, 190, 96), (150, 96, 170)]
    for n, (x0, cc) in enumerate(((-1180, (214, 70, 64)), (-390, (60, 150, 110)), (400, (60, 120, 200)))):
        w = 700
        for px in (x0 + 20, x0 + w - 40):
            g.rect(px, 150, 20, 640, (120, 90, 70), r=5)
        sw = w / 7.0
        for i in range(7):
            p = skia.Path()
            p.moveTo(x0 + i * sw, 110)
            p.lineTo(x0 + (i + 1) * sw, 110)
            p.lineTo(x0 + (i + 1) * sw, 220)
            p.quadTo(x0 + (i + 0.5) * sw, 262, x0 + i * sw, 220)
            p.close()
            g.path(p, cc if i % 2 else WHITE, ow=3.5, ink=shade(cc, 0.5))
        g.rect(x0 + 10, 560, w - 20, 230, (176, 130, 92), r=6)
        for k in range(4):
            bx = x0 + 30 + k * 166
            g.poly([(bx, 480), (bx + 150, 480), (bx + 136, 566), (bx + 14, 566)], (200, 156, 108), ow=3.5)
            rnd = random.Random(n * 10 + k)
            for j in range(7):
                g.oval(bx + 24 + (j % 4) * 34 + rnd.uniform(-4, 4), 474 - (j // 4) * 24, 19, 19,
                       fruit[(k + n) % 5], ow=3)
        g.rect(x0 + w / 2 - 70, 300, 140, 70, (250, 246, 230), r=6, ow=3.5)
        g.line([(x0 + w / 2 - 44, 324), (x0 + w / 2 + 44, 324)], 5, (120, 110, 100))
        g.line([(x0 + w / 2 - 44, 346), (x0 + w / 2 + 20, 346)], 5, (120, 110, 100))
    if time == "night":
        for x in range(-1300, 1400, 130):
            g.glow(x, 96, 70, (255, 236, 150), 150)
            g.oval(x, 96, 11, 11, (255, 240, 170), ow=0)


def meeting_room(g, time):
    wall(g, (226, 230, 238))
    floor(g, (130, 146, 170), "carpet", base=(244, 244, 246))
    window(g, -1340, 60, 560, 440, time, frame=(236, 238, 244))
    # screen with chart
    g.rect(-420, 60, 840, 440, (50, 56, 72), r=14)
    g.rect(-396, 84, 792, 392, (244, 248, 252), r=6, ow=0)
    for i, h in enumerate((90, 140, 120, 200, 260)):
        g.rect(-330 + i * 110, 430 - h, 70, h, (96, 170, 220) if i < 4 else (88, 190, 120), r=5, ow=3.5)
    g.line([(-300, 330), (-190, 270), (-80, 290), (30, 210), (150, 140)], 8, (240, 150, 60))
    g.rect(190, 120, 170, 16, (170, 176, 190), r=5, ow=0)
    g.rect(190, 156, 120, 16, (200, 206, 216), r=5, ow=0)
    # whiteboard
    g.rect(620, 110, 520, 340, WHITE, r=8, ink=(170, 176, 190), ow=9)
    for i in range(4):
        g.line([(660, 170 + i * 56), (900 + (i % 2) * 120, 170 + i * 56)], 6, [(60, 120, 214), (220, 70, 64)][i % 2], a=210)
    g.oval(1040, 360, 44, 44, None, ow=6, ink=(60, 170, 100))
    # long table with chairs behind it
    y = FLOOR + 36
    for x in range(-560, 600, 280):
        g.rect(x - 60, y - 330, 120, 150, (70, 76, 92), r=24)
    g.rect(-760, y - 210, 1520, 40, (176, 132, 98), r=10)
    g.rect(-700, y - 172, 1400, 172, (150, 110, 84), r=4)
    for x in (-420, 0, 420):
        g.rect(x - 50, y - 222, 100, 12, (250, 250, 244), r=3, ow=3)
    plant(g, 1300, 1.0, pot=(240, 240, 240))
    for x in (-600, 0, 600):
        g.rect(x - 140, -110, 280, 26, (252, 252, 244), r=8)
        g.glow(x, -60, 260, (255, 255, 240), 60)


SCENES = {
    "living_room": living_room, "kitchen": kitchen, "office": office, "bank": bank, "street": street,
    "store": store, "bedroom": bedroom, "cafe": cafe, "park": park, "car_dealer": car_dealer,
    "classroom": classroom, "studio": studio, "hospital": hospital, "bakery": bakery, "restaurant": restaurant,
    "warehouse": warehouse, "home_office": home_office, "market": market, "meeting_room": meeting_room,
}
OUTDOOR = {"street", "park", "market"}


def draw_scene(canvas, name, time="day"):
    g = G(canvas, ow=4.5)
    g.vol = True
    SCENES.get(name, studio)(g, time)
    return g
