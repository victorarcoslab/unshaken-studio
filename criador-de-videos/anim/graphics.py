"""Gráficos explicativos animados (sobre a tela, terço de cima): números que contam, contas passo a passo,
barras, linha, comparação, checklist, carimbo, ícones, progresso, linha do tempo, pizza, título.
É o que deixa o vídeo "explicativo": o número dito aparece grande e se mexe no momento da fala.
"""
from __future__ import annotations
import math
import re
from . import gfx as G
from .gfx import INK, skia, W
from . import props as P

ACC = {"green": (70, 180, 100), "red": (230, 75, 75), "blue": (66, 128, 230), "yellow": (245, 190, 40),
       "purple": (150, 90, 210), "orange": (246, 140, 50), "teal": (40, 170, 170)}
TOP = 210          # topo da área dos gráficos
CARD_W = 920


def _acc(c, default="green"):
    if isinstance(c, (list, tuple)):
        return tuple(c)
    return ACC.get(c or default, ACC[default])


def _num(s):
    m = re.search(r"-?[\d,]*\.?\d+", str(s))
    return float(m.group(0).replace(",", "")) if m else 0.0


def fmt(v, prefix="", suffix="", decimals=0):
    if abs(v) >= 1e9 and not suffix:
        s = f"{v / 1e9:.1f}".rstrip("0").rstrip(".") + "B"
    elif abs(v) >= 1e6 and not suffix:
        s = f"{v / 1e6:.1f}".rstrip("0").rstrip(".") + "M"
    else:
        s = f"{v:,.{decimals}f}"
    return f"{prefix}{s}{suffix}"


def _card(cv, x, y, w, h, a=1.0, col=(255, 255, 255)):
    G.box(cv, x, y, w, h, 34, col, line=8, alpha=int(255 * a))


def _pop(cv, u, cx, cy):
    """Escala de entrada com passada (pop)."""
    k = G.back_out(u / 0.32)
    cv.translate(cx, cy); cv.scale(k, k); cv.translate(-cx, -cy)
    return k


def draw(cv, g: dict, t: float, dur: float, pal_accent=(250, 150, 90)):
    typ = g.get("type", "counter")
    start = float(g.get("at", 0.0)) * dur
    u = t - start
    if u < 0:
        return
    fn = GRAPHICS.get(typ)
    if not fn:
        return
    cv.save()
    try:
        fn(cv, g, u, max(dur - start, 0.4), pal_accent)
    finally:
        cv.restore()


def _counter(cv, g, u, d, acc):
    to = _num(g.get("to", g.get("value", 0))); fr = _num(g.get("from", 0))
    dec = int(g.get("decimals", 0 if float(to).is_integer() else 1))
    k = G.ease_out(u / min(1.0, d * 0.6))
    v = fr + (to - fr) * k
    col = _acc(g.get("color"), "green")
    label = g.get("label", "")
    h = 330 if label else 250
    cy = TOP + h / 2
    _pop(cv, u, W / 2, cy)
    _card(cv, (W - CARD_W) / 2, TOP, CARD_W, h)
    s = fmt(v, g.get("prefix", ""), g.get("suffix", ""), dec)
    G.text(cv, s, W / 2, TOP + 120, 150, col, outline=0, max_w=CARD_W - 80)
    if label:
        G.text(cv, label.upper(), W / 2, TOP + 255, 52, INK, max_w=CARD_W - 80)
    if k >= 1 and u < d:
        for i in range(8):        # brilho quando termina de contar
            a = i * math.pi / 4 + u
            r = 60 + 300 * min(1, (u - min(1.0, d * 0.6)) * 3)
            al = int(255 * max(0, 1 - (u - min(1.0, d * 0.6)) * 3))
            if al > 0:
                cv.drawCircle(W / 2 + math.cos(a) * r * 1.4, TOP + 120 + math.sin(a) * r * 0.5, 10, G.fill((255, 210, 70), al))


def _equation(cv, g, u, d, acc):
    items = [str(x) for x in g.get("items", [])][:7]
    if not items:
        return
    step = min(0.45, max(0.18, d * 0.6 / max(len(items), 1)))
    label = g.get("label", "")
    h = 300 if label else 230
    _card(cv, (W - CARD_W) / 2, TOP, CARD_W, h)
    sizes = [G.text_width(s, 96) + 26 for s in items]
    tot = sum(sizes)
    sc = min(1.0, (CARD_W - 70) / tot)
    x = W / 2 - tot * sc / 2
    for i, (s, w) in enumerate(zip(items, sizes)):
        uu = u - i * step
        cx = x + w * sc / 2
        x += w * sc
        if uu < 0:
            continue
        k = G.back_out(uu / 0.25)
        is_res = i == len(items) - 1 and len(items) > 2
        col = _acc(g.get("color"), "green") if is_res else (INK if s not in ("-", "−", "+", "=", "×", "÷", "x", "/") else (150, 150, 160))
        cv.save(); cv.translate(cx, TOP + 115); cv.scale(k, k)
        if is_res:
            G.rrect(cv, -w * sc / 2 + 4, -70, w * sc - 8, 140, 24, G.fill(G.shade(col, 0.75)))
        G.text(cv, s, 0, 0, 96 * sc, col)
        cv.restore()
    if label and u > step * len(items):
        G.text(cv, label.upper(), W / 2, TOP + 235, 46, (110, 110, 120), max_w=CARD_W - 80)


def _bars(cv, g, u, d, acc):
    vals = [_num(v) for v in g.get("values", [])][:6]
    if not vals:
        return
    labels = (g.get("labels") or [""] * len(vals))[:len(vals)]
    hi = g.get("highlight", -1)
    h = 590
    _pop(cv, u, W / 2, TOP + h / 2)
    _card(cv, (W - CARD_W) / 2, TOP, CARD_W, h)
    if g.get("title"):
        G.text(cv, g["title"].upper(), W / 2, TOP + 60, 50, INK, max_w=CARD_W - 80)
    base = TOP + h - 110
    mx = max(max(vals), 1e-9)
    n = len(vals)
    bw = min(150, (CARD_W - 120) / n - 30)
    gap = (CARD_W - 80 - n * bw) / max(n, 1)
    for i, v in enumerate(vals):
        k = G.ease_out((u - 0.15 - i * 0.12) / 0.6)
        if k <= 0:
            continue
        bh = (h - 290) * v / mx * k
        x = (W - CARD_W) / 2 + 40 + gap / 2 + i * (bw + gap)
        col = _acc(g.get("color"), "blue") if i != hi else ACC["green"] if g.get("color") != "green" else ACC["orange"]
        if hi == -1 and i == n - 1:
            col = ACC["green"]
        G.box(cv, x, base - bh, bw, bh, 14, col, line=6, shadow=False)
        G.text(cv, fmt(v * k if k < 1 else v, g.get("prefix", ""), g.get("suffix", "")), x + bw / 2, base - bh - 40, 44, INK, max_w=bw + gap)
        G.text(cv, str(labels[i]), x + bw / 2, base + 50, 38, (90, 90, 100), max_w=bw + gap - 6)
    cv.drawLine((W - CARD_W) / 2 + 30, base, (W + CARD_W) / 2 - 30, base, G.stroke(INK, 6))


def _line(cv, g, u, d, acc):
    vals = [_num(v) for v in g.get("values", [])] or [1, 2, 3]
    up = vals[-1] >= vals[0]
    col = _acc(g.get("color"), "green" if up else "red")
    h = 560
    _pop(cv, u, W / 2, TOP + h / 2)
    _card(cv, (W - CARD_W) / 2, TOP, CARD_W, h)
    if g.get("title"):
        G.text(cv, g["title"].upper(), W / 2, TOP + 60, 50, INK, max_w=CARD_W - 80)
    x0, x1, y0, y1 = (W - CARD_W) / 2 + 70, (W + CARD_W) / 2 - 70, TOP + 130, TOP + h - 80
    mn, mx = min(vals), max(vals)
    rng = (mx - mn) or 1
    pts = [(x0 + (x1 - x0) * i / max(len(vals) - 1, 1), y1 - (y1 - y0) * (v - mn) / rng) for i, v in enumerate(vals)]
    for k in range(4):
        cv.drawLine(x0, y0 + k * (y1 - y0) / 3, x1, y0 + k * (y1 - y0) / 3, G.stroke((225, 225, 232), 3))
    k = G.ease_in_out((u - 0.15) / max(0.5, d * 0.7))
    if k <= 0:
        return
    path = G.path_curve(pts)
    meas = skia.PathMeasure(path, False)
    L = meas.getLength()
    seg = skia.Path(); meas.getSegment(0, L * k, seg, True)
    fillp = skia.Path(seg); pos = meas.getPosTan(L * k)
    end = pos[0] if isinstance(pos, tuple) else pos
    try:
        ex, ey = end.x(), end.y()
    except Exception:  # noqa: BLE001
        ex, ey = pts[-1]
    fillp.lineTo(ex, y1); fillp.lineTo(x0, y1); fillp.close()
    cv.drawPath(fillp, G.fill(col, 50))
    cv.drawPath(seg, G.stroke(col, 12))
    G.circle(cv, ex, ey, 18, col, line=6)
    if g.get("label") and k > 0.6:
        G.text(cv, str(g["label"]), min(max(ex, x0 + 150), x1 - 150), ey - 60 if up else ey + 60, 50, col, outline=8, outline_color=(255, 255, 255))


def _compare(cv, g, u, d, acc):
    L, R = g.get("left", {}), g.get("right", {})
    win = g.get("winner")
    h = 480
    _card(cv, (W - CARD_W) / 2, TOP, CARD_W, h)
    cv.drawLine(W / 2, TOP + 40, W / 2, TOP + h - 40, G.stroke((220, 220, 228), 6))
    for side, it, sx in (("left", L, W / 2 - CARD_W / 4), ("right", R, W / 2 + CARD_W / 4)):
        uu = u - (0 if side == "left" else 0.35)
        if uu < 0:
            continue
        k = G.back_out(uu / 0.3)
        cv.save(); cv.translate(sx, TOP + h / 2); cv.scale(k, k)
        col = ACC["green"] if win == side else (ACC["red"] if win else ACC["blue"])
        G.text(cv, str(it.get("label", "")).upper(), 0, -150, 48, (90, 90, 100), max_w=CARD_W / 2 - 50)
        G.text(cv, str(it.get("value", "")), 0, -20, 110, col, max_w=CARD_W / 2 - 110)
        if it.get("note"):
            G.text(cv, str(it["note"]), 0, 100, 38, (120, 120, 130), max_w=CARD_W / 2 - 50)
        cv.restore()
    if win and u > 0.9:
        k = G.back_out((u - 0.9) / 0.3)
        sx = W / 2 - CARD_W / 4 if win == "left" else W / 2 + CARD_W / 4
        cv.save(); cv.translate(sx + 178, TOP + 52); cv.scale(k * 0.8, k * 0.8)
        G.circle(cv, 0, 0, 46, ACC["green"], line=6)
        p = skia.Path(); p.moveTo(-20, 0); p.lineTo(-5, 16); p.lineTo(22, -16); cv.drawPath(p, G.stroke((255, 255, 255), 10))
        cv.restore()
    G.text(cv, "VS", W / 2, TOP + h / 2, 54, INK, outline=10, outline_color=(255, 255, 255))


def _checklist(cv, g, u, d, acc):
    items = [str(x) for x in g.get("items", [])][:5]
    h = 110 + 110 * len(items)
    _card(cv, (W - CARD_W) / 2, TOP, CARD_W, h)
    step = min(0.6, max(0.25, d * 0.7 / max(len(items), 1)))
    for i, s in enumerate(items):
        uu = u - i * step
        y = TOP + 100 + i * 110
        x = (W - CARD_W) / 2 + 70
        G.rrect(cv, x - 30, y - 34, 68, 68, 14, G.stroke(INK, 6))
        al = 255 if uu > 0 else 90
        G.text(cv, s, x + 70, y, 54, INK, align="left", max_w=CARD_W - 190, alpha=al)
        if uu > 0:
            k = G.ease_out(uu / 0.2)
            p = skia.Path(); p.moveTo(x - 16, y); p.lineTo(x - 2, y + 16 * k); p.lineTo(x - 2 + 34 * k, y + 16 * k - 44 * k)
            cv.drawPath(p, G.stroke(ACC["green"] if not g.get("cross") else ACC["red"], 12))


def _stamp(cv, g, u, d, acc):
    s = str(g.get("text", "")).upper()
    col = _acc(g.get("color"), "red")
    k = 1 + 2.2 * (1 - G.ease_out(u / 0.18)) if u < 0.18 else 1 + 0.04 * math.exp(-(u - 0.18) * 8) * math.sin((u - 0.18) * 40)
    al = int(255 * min(1, u / 0.12))
    size = G.fit_size(s, 140, 780)
    w = G.text_width(s, size) + 90
    cv.save(); cv.translate(W / 2, TOP + 260); cv.rotate(-9); cv.scale(k, k)
    G.rrect(cv, -w / 2, -size * 0.8, w, size * 1.6, 26, G.fill((255, 255, 255), int(al * 0.85)))
    G.rrect(cv, -w / 2, -size * 0.8, w, size * 1.6, 26, G.stroke(col, 14, al))
    G.text(cv, s, 0, 0, size, col, alpha=al)
    cv.restore()


def _icons(cv, g, u, d, acc):
    n = int(min(max(_num(g.get("n", 10)), 1), 40))
    lit = int(_num(g.get("fill", n)))
    icon = g.get("icon", "coin")
    cols = 5 if n <= 20 else 8
    rows = math.ceil(n / cols)
    cell = min(150, (CARD_W - 80) / cols)
    label = g.get("label", "")
    h = rows * cell + 80 + (90 if label else 0)
    _card(cv, (W - CARD_W) / 2, TOP, CARD_W, h)
    x0 = W / 2 - cols * cell / 2 + cell / 2
    step = min(0.08, d * 0.6 / n)
    for i in range(n):
        uu = u - i * step
        if uu < 0:
            continue
        k = G.back_out(uu / 0.2)
        cx, cy = x0 + (i % cols) * cell, TOP + 40 + cell / 2 + (i // cols) * cell
        cv.save(); cv.translate(cx, cy); cv.scale(k * cell / 150, k * cell / 150)
        on = i < lit
        _icon(cv, icon, on)
        cv.restore()
    if label:
        G.text(cv, label.upper(), W / 2, TOP + h - 60, 52, INK, max_w=CARD_W - 60)


def _icon(cv, icon, on=True):
    a = 255 if on else 70
    if icon == "coin":
        P.coin(cv, 0, 0, 52, 1.0, alpha=a)
    elif icon == "cash":
        P.bill(cv, 0, 0, 120, 0, alpha=a)
    elif icon == "house":
        G.poly(cv, [(-50, -10), (0, -55), (50, -10)], (230, 90, 80), line=5, alpha=a); G.box(cv, -40, -12, 80, 62, 4, (250, 215, 160), line=5, shadow=False, alpha=a)
    elif icon == "person":
        G.circle(cv, 0, -30, 26, (255, 255, 255), line=5, alpha=a); G.rrect(cv, -26, 2, 52, 52, 22, G.fill(ACC["blue"], a))
    elif icon == "check":
        G.circle(cv, 0, 0, 50, ACC["green"], line=5, alpha=a)
        p = skia.Path(); p.moveTo(-22, 0); p.lineTo(-6, 18); p.lineTo(24, -18); cv.drawPath(p, G.stroke((255, 255, 255), 10, a))
    elif icon == "box":
        G.box(cv, -45, -45, 90, 90, 8, (215, 170, 110), line=5, shadow=False, alpha=a)
    else:
        G.circle(cv, 0, 0, 48, ACC["blue"], line=5, alpha=a)


def _progress(cv, g, u, d, acc):
    v = float(g.get("value", 0.5))
    v = v / 100 if v > 1 else v
    col = _acc(g.get("color"), "green")
    label = g.get("label", "")
    h = 300
    _pop(cv, u, W / 2, TOP + h / 2)
    _card(cv, (W - CARD_W) / 2, TOP, CARD_W, h)
    k = G.ease_out((u - 0.1) / max(0.6, d * 0.6)) * v
    x0, y0, bw = (W - CARD_W) / 2 + 60, TOP + 160, CARD_W - 120
    G.rrect(cv, x0, y0, bw, 80, 40, G.fill((232, 232, 240)))
    if k > 0.02:
        G.rrect(cv, x0, y0, bw * k, 80, 40, G.fill(col))
    G.rrect(cv, x0, y0, bw, 80, 40, G.stroke(INK, 6))
    G.text(cv, f"{round(k * 100)}%", x0 + max(bw * k, 120) - 70, y0 + 40, 44, (255, 255, 255) if k > 0.15 else INK)
    if label:
        G.text(cv, label.upper(), W / 2, TOP + 90, 54, INK, max_w=CARD_W - 80)


def _timeline(cv, g, u, d, acc):
    pts = [str(x) for x in g.get("points", [])][:5]
    labels = (g.get("labels") or [""] * len(pts))[:len(pts)]
    if not pts:
        return
    h = 420
    _card(cv, (W - CARD_W) / 2, TOP, CARD_W, h)
    x0, x1, y = (W - CARD_W) / 2 + 90, (W + CARD_W) / 2 - 90, TOP + 210
    k = G.ease_in_out(u / max(0.5, d * 0.7))
    cv.drawLine(x0, y, x0 + (x1 - x0) * k, y, G.stroke(INK, 8))
    for i, (p, l) in enumerate(zip(pts, labels)):
        fx = i / max(len(pts) - 1, 1)
        if fx > k + 1e-3:
            continue
        x = x0 + (x1 - x0) * fx
        last = i == len(pts) - 1
        G.circle(cv, x, y, 26 if last else 20, ACC["orange"] if last else ACC["blue"], line=6)
        G.text(cv, p, x, y - 80, 56, INK, max_w=(x1 - x0) / max(len(pts) - 1, 1) + 40)
        if l:
            G.text(cv, l, x, y + 85, 38, (100, 100, 110), max_w=(x1 - x0) / max(len(pts) - 1, 1) + 30)


def _pie(cv, g, u, d, acc):
    v = float(g.get("value", 0.3)); v = v / 100 if v > 1 else v
    col = _acc(g.get("color"), "green")
    label = g.get("label", "")
    h = 600
    _card(cv, (W - CARD_W) / 2, TOP, CARD_W, h)
    k = G.ease_out(u / max(0.6, d * 0.6)) * v
    cx, cy, r = W / 2, TOP + 270, 190
    G.circle(cv, cx, cy, r, (232, 232, 240))
    p = skia.Path(); p.moveTo(cx, cy); p.arcTo(skia.Rect.MakeXYWH(cx - r, cy - r, 2 * r, 2 * r), -90, 360 * k, False); p.close()
    cv.drawPath(p, G.fill(col))
    cv.drawCircle(cx, cy, r, G.stroke(INK, 7))
    G.circle(cv, cx, cy, r * 0.52, (255, 255, 255), line=6)
    G.text(cv, f"{round(k * 100)}%", cx, cy, 80, INK)
    if label:
        G.text(cv, label.upper(), W / 2, TOP + h - 60, 50, INK, max_w=CARD_W - 80)


def _title(cv, g, u, d, acc):
    s = str(g.get("text", "")).upper()
    col = _acc(g.get("color"), "yellow")
    words = s.split()
    size = G.fit_size(s, 130, 900)
    y = TOP + 190
    tot = G.text_width(s, size)
    x = W / 2 - tot / 2
    for i, w in enumerate(words):
        ww = G.text_width(w + " ", size)
        uu = u - i * 0.12
        if uu >= 0:
            k = G.back_out(uu / 0.25)
            cv.save(); cv.translate(x + G.text_width(w, size) / 2, y); cv.scale(k, k); cv.rotate(-4 + 8 * (i % 2))
            G.text(cv, w, 0, 0, size, col, outline=16)
            cv.restore()
        x += ww


GRAPHICS = {"counter": _counter, "equation": _equation, "bars": _bars, "line": _line, "compare": _compare,
            "checklist": _checklist, "stamp": _stamp, "icons": _icons, "progress": _progress, "timeline": _timeline,
            "pie": _pie, "title": _title}
