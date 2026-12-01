"""Cenários 2D ilustrados (flat, claros, coloridos), em camadas com paralaxe.
Cada cenário desenha em coordenadas do mundo (1080x1920 no zoom 1), chão (pés) em GY.
"""
from __future__ import annotations
import math
import random
from . import gfx as G
from .gfx import INK, skia, W, H
from . import props as P

GY = 1370          # linha do chão (pés dos personagens); legendas ficam abaixo (~1350)

# 8 paletas (variantes por vídeo, para o canal não parecer feito em série)
PALETTES = {
    "sunny":    dict(wall=(255, 236, 200), floor=(232, 200, 160), accent=(250, 150, 90), grass=(140, 205, 110), hill=(110, 185, 120)),
    "mint":     dict(wall=(210, 242, 228), floor=(200, 215, 210), accent=(60, 180, 150), grass=(130, 210, 140), hill=(90, 180, 140)),
    "peach":    dict(wall=(255, 220, 205), floor=(225, 190, 170), accent=(240, 110, 100), grass=(160, 210, 110), hill=(120, 190, 110)),
    "lavender": dict(wall=(232, 222, 250), floor=(210, 200, 225), accent=(140, 110, 220), grass=(140, 200, 130), hill=(100, 170, 130)),
    "sky":      dict(wall=(215, 235, 252), floor=(205, 210, 220), accent=(70, 140, 230), grass=(130, 205, 120), hill=(95, 175, 125)),
    "golden":   dict(wall=(255, 240, 190), floor=(220, 190, 130), accent=(230, 170, 40), grass=(170, 210, 100), hill=(130, 185, 95)),
    "coral":    dict(wall=(255, 228, 220), floor=(220, 200, 195), accent=(250, 110, 120), grass=(140, 205, 120), hill=(100, 180, 120)),
    "teal":     dict(wall=(215, 240, 240), floor=(190, 210, 210), accent=(40, 160, 170), grass=(120, 200, 130), hill=(80, 170, 135)),
}
SKIES = {"day": ((110, 190, 245), (205, 236, 255)), "sunset": ((250, 150, 120), (255, 220, 160)),
         "night": ((24, 32, 80), (70, 80, 150))}
ENVS = ["suburb", "city", "park", "office", "home", "shop", "bank", "warehouse", "studio", "kitchen", "street_market", "night_city"]
OUTDOOR = {"suburb", "city", "park", "street_market", "night_city"}


class Cam:
    """Câmera: zoom z e centro (cx, cy) no mundo. layer(d) aplica a paralaxe (d=0 fundo fixo, d=1 plano dos atores)."""
    def __init__(self, z=1.0, cx=W / 2, cy=H / 2):
        self.z, self.cx, self.cy = z, cx, cy

    def apply(self, cv, d=1.0):
        z = 1 + (self.z - 1) * d
        cx = W / 2 + (self.cx - W / 2) * d
        cy = H / 2 + (self.cy - H / 2) * d
        cv.translate(W / 2, H / 2); cv.scale(z, z); cv.translate(-cx, -cy)


def _sky(cv, time):
    a, b = SKIES.get(time, SKIES["day"])
    cv.drawRect(skia.Rect.MakeXYWH(-600, -600, W + 1200, GY + 600), G.lin_grad(0, 0, 0, GY, [a, b]))
    if time == "night":
        rnd = random.Random(7)
        for _ in range(70):
            cv.drawCircle(rnd.uniform(-300, W + 300), rnd.uniform(-300, GY - 400), rnd.uniform(1.5, 4), G.fill((255, 255, 230), 200))
        G.circle(cv, 820, 300, 70, (250, 245, 220))
    elif time == "sunset":
        cv.drawCircle(760, GY - 480, 150, G.fill((255, 235, 170), 220))
    else:
        cv.drawCircle(840, 290, 220, G.rad_grad(840, 290, 220, [skia.Color(255, 250, 220, 200), skia.Color(255, 250, 220, 0)]))
        G.circle(cv, 840, 290, 85, (255, 240, 160))


def _clouds(cv, t, n=4, seed=1, alpha=235):
    rnd = random.Random(seed)
    for i in range(n):
        x = (rnd.uniform(-200, W + 200) + t * rnd.uniform(8, 22)) % (W + 600) - 300
        y = rnd.uniform(150, 650)
        s = rnd.uniform(0.7, 1.3)
        for dx, dy, r in ((-60, 10, 50), (0, -15, 68), (65, 8, 52), (20, 20, 50)):
            cv.drawCircle(x + dx * s, y + dy * s, r * s, G.fill((255, 255, 255), alpha))


def _hills(cv, col, y0, amp, seed, alpha=255):
    p = skia.Path(); p.moveTo(-700, GY + 10)
    rnd = random.Random(seed); ph = rnd.uniform(0, 6)
    for i in range(0, 25):
        x = -700 + i * 110
        p.lineTo(x, y0 - amp * (0.5 + 0.5 * math.sin(i * 0.7 + ph)))
    p.lineTo(W + 700, GY + 10); p.close()
    cv.drawPath(p, G.fill(col, alpha))


def _ground(cv, top, bottom_col=None, line=True):
    cv.drawRect(skia.Rect.MakeXYWH(-700, GY - 30, W + 1400, H - GY + 700), G.lin_grad(0, GY - 30, 0, H, [top, bottom_col or G.shade(top, -0.12)]))
    if line:
        cv.drawLine(-700, GY - 30, W + 700, GY - 30, G.stroke(G.shade(top, -0.25), 5))


def _wall(cv, col, time):
    cv.drawRect(skia.Rect.MakeXYWH(-700, -700, W + 1400, GY + 700), G.lin_grad(0, 0, 0, GY, [G.shade(col, 0.15), col]))
    if time == "night":
        cv.drawRect(skia.Rect.MakeXYWH(-700, -700, W + 1400, GY + 700), G.fill((20, 20, 60), 70))
    cv.drawRect(skia.Rect.MakeXYWH(-700, GY - 70, W + 1400, 40), G.fill(G.shade(col, -0.15)))


def _window(cv, x, y, w, h, time, city=False):
    G.box(cv, x, y, w, h, 10, (255, 255, 255), line=7)
    a, b = SKIES.get(time, SKIES["day"])
    cv.drawRect(skia.Rect.MakeXYWH(x + 14, y + 14, w - 28, h - 28), G.lin_grad(0, y, 0, y + h, [a, b]))
    if city:
        rnd = random.Random(int(x))
        cv.save(); cv.clipRect(skia.Rect.MakeXYWH(x + 14, y + 14, w - 28, h - 28))
        bx = x + 14
        while bx < x + w:
            bw = rnd.uniform(40, 80); bh = rnd.uniform(h * 0.3, h * 0.8)
            cv.drawRect(skia.Rect.MakeXYWH(bx, y + h - 14 - bh, bw - 6, bh), G.fill((150, 170, 210) if time != "night" else (50, 60, 110)))
            bx += bw
        cv.restore()
    cv.drawLine(x + w / 2, y + 14, x + w / 2, y + h - 14, G.stroke(INK, 6))
    cv.drawLine(x + 14, y + h / 2, x + w - 14, y + h / 2, G.stroke(INK, 6))


def _skyline(cv, col, base, hmin, hmax, seed, lights=False, time="day"):
    rnd = random.Random(seed)
    x = -500
    while x < W + 500:
        bw = rnd.uniform(90, 170); bh = rnd.uniform(hmin, hmax)
        cv.drawRect(skia.Rect.MakeXYWH(x, base - bh, bw - 8, bh + 40), G.fill(col))
        if lights:
            for r in range(int(bh // 55)):
                for k in range(int(bw // 45)):
                    if rnd.random() < (0.45 if time == "night" else 0.9):
                        cv.drawRect(skia.Rect.MakeXYWH(x + 14 + k * 42, base - bh + 20 + r * 55, 22, 28),
                                    G.fill((255, 230, 140) if time == "night" else G.shade(col, 0.35)))
        x += bw


def draw_env(cv, env: str, time: str, pal: dict, t: float, cam: Cam):
    env = env if env in ENVS else "studio"
    if env == "night_city":
        env, time = "city", "night"
    night = time == "night"

    def L(d):
        cv.restore(); cv.save(); cam.apply(cv, d)

    cv.save(); cam.apply(cv, 0.15)
    if env in OUTDOOR:
        _sky(cv, time)
        if not night:
            _clouds(cv, t, 4, seed=len(env))
        if env == "city":
            L(0.35); _skyline(cv, G.mix(SKIES[time][1], (120, 140, 190), 0.45), GY - 60, 380, 760, 3)
            L(0.6); _skyline(cv, (120, 135, 185) if not night else (40, 45, 90), GY - 20, 260, 560, 5, lights=True, time=time)
            L(1.0); _ground(cv, (200, 200, 210)); cv.drawRect(skia.Rect.MakeXYWH(-700, GY + 140, W + 1400, 300), G.fill((90, 92, 105)))
            for i in range(-4, 12):
                G.rrect(cv, i * 200 + 40, GY + 270, 110, 18, 6, G.fill((250, 250, 250)))
        elif env == "street_market":
            L(0.4); _hills(cv, G.mix(pal["hill"], SKIES[time][1], 0.4), GY - 260, 140, 2)
            L(0.65)
            for i, x in enumerate((-180, 220, 620, 1020, 1420)):
                P.draw_prop(cv, "stand", x, GY - 60, 0.8, color=[(250, 120, 100), (90, 170, 230), (250, 200, 60), (120, 200, 130), (200, 120, 220)][i % 5])
            L(1.0); _ground(cv, (225, 215, 200))
        else:
            L(0.3); _hills(cv, G.mix(pal["hill"], SKIES[time][1], 0.45), GY - 330, 160, 1)
            L(0.5); _hills(cv, pal["hill"] if not night else (50, 80, 90), GY - 180, 110, 4)
            if env == "suburb":
                for i, x in enumerate((-260, 140, 560, 980, 1380)):
                    P.draw_prop(cv, "house", x, GY - 90, 0.62, color=[(250, 220, 170), (200, 225, 250), (250, 200, 200), (220, 240, 200), (240, 220, 250)][i])
                    P.draw_prop(cv, "tree", x + 210, GY - 90, 0.5, t=t)
            else:
                for i, x in enumerate((-200, 120, 470, 860, 1250)):
                    P.draw_prop(cv, "tree", x, GY - 70 - (i % 2) * 30, 0.75 + 0.15 * (i % 2), t=t)
            L(1.0)
            _ground(cv, pal["grass"] if env == "park" else (215, 215, 222), line=False)
            if env == "suburb":
                cv.drawRect(skia.Rect.MakeXYWH(-700, GY - 40, W + 1400, 26), G.fill(pal["grass"]))
                cv.drawRect(skia.Rect.MakeXYWH(-700, GY + 150, W + 1400, 330), G.fill((120, 122, 135)))
                for i in range(-4, 12):
                    G.rrect(cv, i * 200 + 40, GY + 300, 110, 16, 6, G.fill((250, 250, 250)))
            elif env == "park":
                p = skia.Path(); p.moveTo(380, GY - 30); p.cubicTo(300, GY + 200, 800, GY + 300, 650, H + 300); p.lineTo(1050, H + 300)
                p.cubicTo(1150, GY + 300, 600, GY + 200, 560, GY - 30); p.close()
                cv.drawPath(p, G.fill((235, 215, 175)))
        if night:
            cv.drawRect(skia.Rect.MakeXYWH(-700, -700, W + 1400, H + 1400), G.fill((10, 10, 50), 40))
        cv.restore()
        return
    # ---------- interiores ----------
    base = {"office": (222, 234, 246), "shop": (250, 240, 222), "kitchen": (228, 244, 236), "warehouse": (226, 220, 208),
            "bank": (240, 232, 215)}.get(env)
    wall = G.mix(base, pal["wall"], 0.3) if base else pal["wall"]
    _wall(cv, wall, time)
    L(0.4)
    if env == "office":
        _window(cv, 80, 260, 480, 560, time, city=True); _window(cv, 640, 260, 360, 560, time, city=True)
    elif env == "home":
        for i in range(-6, 16):
            cv.drawRect(skia.Rect.MakeXYWH(i * 120, -700, 50, GY + 600), G.fill(G.shade(wall, -0.05)))
        _window(cv, 620, 300, 340, 420, time)
        G.box(cv, 120, 340, 220, 170, 6, pal["accent"], line=7); G.circle(cv, 230, 425, 40, (255, 240, 180))
    elif env == "shop":
        for r in range(3):
            y = 420 + r * 230
            G.box(cv, 60, y, 960, 24, 4, (190, 140, 90), line=5, shadow=False)
            for k in range(9):
                c = [(232, 72, 72), (250, 200, 60), (84, 186, 96), (66, 128, 230), (246, 140, 50)][(k + r) % 5]
                G.box(cv, 80 + k * 105, y - 120 + (k % 2) * 20, 80, 120 - (k % 2) * 20, 8, c, line=5, shadow=False)
    elif env == "bank":
        for x in (40, 330, 620, 910):
            G.box(cv, x, 200, 110, 900, 6, (250, 248, 240), line=6, shadow=False)
            for k in range(3):
                cv.drawLine(x + 25 + k * 30, 230, x + 25 + k * 30, 1070, G.stroke((220, 215, 200), 5))
        G.box(cv, 0, 150, W, 60, 4, (250, 248, 240), line=6, shadow=False)
    elif env == "warehouse":
        for x in (40, 560):
            for r in range(4):
                G.box(cv, x, 330 + r * 210, 480, 18, 2, (230, 140, 60), line=5, shadow=False)
                for k in range(4):
                    G.box(cv, x + 15 + k * 118, 330 + r * 210 - 110, 100, 110, 4, (215, 170, 110), line=5, shadow=False)
    elif env == "kitchen":
        for r in range(0, 6):
            for k in range(-2, 12):
                cv.drawRect(skia.Rect.MakeXYWH(k * 110 + (r % 2) * 55, 560 + r * 70, 104, 64), G.fill(G.shade(wall, 0.25)))
        G.box(cv, 740, 380, 260, 760, 20, (245, 245, 250), line=7)
        cv.drawLine(780, 700, 780, 820, G.stroke(INK, 10))
        G.box(cv, 60, 920, 640, 40, 6, (190, 140, 90), line=6, shadow=False)
    elif env == "studio":
        cv.drawRect(skia.Rect.MakeXYWH(-700, -700, W + 1400, GY + 700),
                    G.rad_grad(W / 2, 700, 900, [G.shade(pal["wall"], 0.5), G.shade(pal["accent"], 0.35)]))
        for i in range(14):
            a = i * math.pi / 7 + t * 0.08
            p = skia.Path(); p.moveTo(W / 2, 700)
            p.lineTo(W / 2 + 2000 * math.cos(a), 700 + 2000 * math.sin(a)); p.lineTo(W / 2 + 2000 * math.cos(a + 0.18), 700 + 2000 * math.sin(a + 0.18)); p.close()
            cv.drawPath(p, G.fill((255, 255, 255), 38))
    L(1.0)
    floor = {"office": (190, 200, 215), "kitchen": (230, 225, 215), "warehouse": (200, 200, 205), "bank": (225, 220, 210),
             "shop": (225, 215, 200)}.get(env, pal["floor"])
    _ground(cv, floor)
    if env in ("office", "bank", "kitchen"):
        for k in range(-6, 16):
            cv.drawLine(k * 160, GY - 30, k * 160 - 400 + k * 20, H + 400, G.stroke(G.shade(floor, -0.08), 4))
    if env == "home":
        cv.drawOval(skia.Rect.MakeXYWH(140, GY + 20, 800, 160), G.fill(G.shade(pal["accent"], 0.3)))
    if env == "office":
        P.draw_prop(cv, "tree", 1020, GY - 20, 0.45, t=t)
    if time == "night":
        cv.drawRect(skia.Rect.MakeXYWH(-700, -700, W + 1400, H + 1400), G.fill((20, 20, 60), 60))
    cv.restore()
