"""Efeitos animados: chuva de moedas/dinheiro, confete, brilhos, linhas de velocidade, fumaça, texto flutuante,
símbolos sobre a cabeça (? ! ♥ zzz), chuva."""
from __future__ import annotations
import math
import random
from . import gfx as G
from .gfx import INK, skia, W, H
from . import props as P


def draw(cv, fx, t: float, dur: float, heads: list, seed: int = 0):
    if isinstance(fx, str):
        fx = {"type": fx}
    typ = fx.get("type", "")
    rnd = random.Random(seed * 31 + len(typ))
    if typ in ("coins_rain", "money_rain"):
        for i in range(26):
            x = rnd.uniform(40, W - 40); sp = rnd.uniform(700, 1200); ph = rnd.uniform(0, 1.6)
            y = -120 + (t + ph) * sp - 200
            if y > H:
                continue
            if typ == "coins_rain":
                P.coin(cv, x, y, 34, math.cos(t * 6 + i))
            else:
                P.bill(cv, x + 40 * math.sin(t * 3 + i), y, 120, math.sin(t * 4 + i) * 40)
    elif typ == "confetti":
        cols = [(232, 72, 72), (250, 200, 60), (84, 186, 96), (66, 128, 230), (150, 90, 210)]
        for i in range(70):
            x = rnd.uniform(0, W) + 40 * math.sin(t * 3 + i); y = (rnd.uniform(-400, 0) + t * rnd.uniform(400, 800))
            cv.save(); cv.translate(x, y); cv.rotate(t * 300 + i * 20)
            cv.drawRect(skia.Rect.MakeXYWH(-12, -6, 24, 12), G.fill(cols[i % 5])); cv.restore()
    elif typ == "sparkle":
        for i in range(10):
            x = rnd.uniform(120, W - 120); y = rnd.uniform(250, 1150)
            k = max(0.0, math.sin((t * 2.2 + rnd.uniform(0, 6))))
            _spark(cv, x, y, 34 * k, (255, 220, 80))
    elif typ == "speed_lines":
        for i in range(22):
            y = rnd.uniform(300, 1250); L = rnd.uniform(200, 500)
            x = W + 200 - ((t * 2600 + rnd.uniform(0, W + 600)) % (W + 900))
            cv.drawLine(x, y, x + L, y, G.stroke((255, 255, 255), rnd.uniform(4, 9), 200))
    elif typ == "smoke":
        for i in range(6):
            u = (t * 0.9 + i / 6) % 1
            x = fx.get("x", W / 2) + (i - 3) * 40 + 160 * u * (1 if i % 2 else -1)
            cv.drawCircle(x, 1230 - 80 * u, 40 + 70 * u, G.fill((240, 240, 245), int(220 * (1 - u))))
    elif typ == "float_text":
        s = str(fx.get("text", "+$"))
        u = t / max(dur, 0.5)
        k = G.back_out(t / 0.25)
        col = (70, 180, 100) if not s.startswith("-") else (230, 75, 75)
        cv.save(); cv.translate(fx.get("x", W / 2), 700 - 160 * u); cv.scale(k, k)
        G.text(cv, s, 0, 0, 120, col, outline=14, outline_color=(255, 255, 255), max_w=900)
        cv.restore()
    elif typ == "rain":
        for i in range(90):
            x = rnd.uniform(-100, W + 100); y = (rnd.uniform(0, H) + t * 1800) % (H + 200) - 100
            cv.drawLine(x, y, x - 14, y + 50, G.stroke((150, 180, 230), 4, 180))
    elif typ in ("question", "exclaim", "hearts", "zzz", "anger", "idea", "dollar"):
        for (hx, hy) in heads[:1]:
            k = G.back_out(t / 0.3)
            bob = 8 * math.sin(t * 6)
            cv.save(); cv.translate(hx + 90, hy - 140 + bob); cv.scale(k, k)
            if typ == "question":
                G.text(cv, "?", 0, 0, 130, (66, 128, 230), outline=12, outline_color=(255, 255, 255))
            elif typ == "exclaim":
                G.text(cv, "!", 0, 0, 140, (232, 72, 72), outline=12, outline_color=(255, 255, 255))
            elif typ == "dollar":
                G.text(cv, "$", 0, 0, 140, (70, 180, 100), outline=12, outline_color=(255, 255, 255))
            elif typ == "zzz":
                for j in range(3):
                    G.text(cv, "z", j * 40, -j * 50, 60 + j * 14, INK, outline=8, outline_color=(255, 255, 255))
            elif typ == "anger":
                for a in (45, 135, 225, 315):
                    r = math.radians(a)
                    cv.drawLine(14 * math.cos(r), 14 * math.sin(r), 44 * math.cos(r), 44 * math.sin(r), G.stroke((232, 72, 72), 12))
            elif typ == "idea":
                G.circle(cv, 0, 0, 50, (255, 225, 90), line=7)
                G.rrect(cv, -22, 48, 44, 30, 6, G.fill((160, 160, 170)))
                for a in range(-150, -20, 32):
                    r = math.radians(a)
                    cv.drawLine(70 * math.cos(r), 70 * math.sin(r), 100 * math.cos(r), 100 * math.sin(r), G.stroke((255, 200, 60), 9))
            else:
                from .character import _heart
                _heart(cv, 0, 0, 40, (235, 60, 90))
            cv.restore()


def _spark(cv, x, y, r, col):
    if r < 1:
        return
    p = skia.Path()
    for i in range(8):
        a = i * math.pi / 4
        rr = r if i % 2 == 0 else r * 0.3
        (p.moveTo if i == 0 else p.lineTo)(x + math.cos(a) * rr, y + math.sin(a) * rr)
    p.close()
    cv.drawPath(p, G.fill(col))
