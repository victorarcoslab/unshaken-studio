"""Primitivas de desenho (skia, vetorial com antialiasing) do motor de animação 2D "anim".

Tudo é desenhado por código, sem API e sem imagens de terceiros. Coordenadas em pixels do quadro 1080x1920.
"""
from __future__ import annotations
import math
from functools import lru_cache
from pathlib import Path
import skia

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
W, H = 1080, 1920
INK = (38, 30, 36)          # contorno quase preto, levemente quente (assinatura do canal)


def rgb(c, a: int = 255) -> int:
    if isinstance(c, str):
        c = c.lstrip("#"); c = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return skia.Color(int(c[0]), int(c[1]), int(c[2]), int(a))


def mix(c1, c2, t: float):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


def shade(c, k: float):
    """k<0 escurece, k>0 clareia."""
    return mix(c, (0, 0, 0), -k) if k < 0 else mix(c, (255, 255, 255), k)


def fill(c, a=255) -> skia.Paint:
    return skia.Paint(AntiAlias=True, Color=rgb(c, a), Style=skia.Paint.kFill_Style)


def stroke(c, w, a=255, cap="round") -> skia.Paint:
    p = skia.Paint(AntiAlias=True, Color=rgb(c, a), Style=skia.Paint.kStroke_Style, StrokeWidth=w)
    p.setStrokeCap(skia.Paint.kRound_Cap if cap == "round" else skia.Paint.kButt_Cap)
    p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


def lin_grad(x0, y0, x1, y1, colors, pos=None) -> skia.Paint:
    p = skia.Paint(AntiAlias=True)
    p.setShader(skia.GradientShader.MakeLinear([skia.Point(x0, y0), skia.Point(x1, y1)],
                                               [rgb(c) if not isinstance(c, int) else c for c in colors], pos))
    return p


def rad_grad(x, y, r, colors, pos=None) -> skia.Paint:
    p = skia.Paint(AntiAlias=True)
    p.setShader(skia.GradientShader.MakeRadial(skia.Point(x, y), r, [rgb(c) if not isinstance(c, int) else c for c in colors], pos))
    return p


@lru_cache(maxsize=8)
def typeface(name="Montserrat-Black.ttf"):
    return skia.Typeface.MakeFromFile(str(FONTS / name))


@lru_cache(maxsize=64)
def font(size: float, name="Montserrat-Black.ttf"):
    f = skia.Font(typeface(name), size)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    return f


def text_width(s: str, size: float, name="Montserrat-Black.ttf") -> float:
    return font(size, name).measureText(s)


def fit_size(s: str, size: float, max_w: float, name="Montserrat-Black.ttf") -> float:
    w = text_width(s, size, name)
    return size if w <= max_w else max(size * max_w / max(w, 1), 10)


def text(cv, s: str, x, y, size, color=(255, 255, 255), align="center", name="Montserrat-Black.ttf",
         outline=0, outline_color=INK, max_w=None, alpha=255):
    """y = linha de base aproximada do centro vertical (desenha centralizado em y)."""
    if not s:
        return
    if max_w:
        size = fit_size(s, size, max_w, name)
    f = font(size, name)
    w = f.measureText(s)
    x0 = x - w / 2 if align == "center" else (x - w if align == "right" else x)
    yb = y + size * 0.36
    blob = skia.TextBlob.MakeFromString(s, f)
    if outline:
        cv.drawTextBlob(blob, x0, yb, stroke(outline_color, outline, alpha))
    cv.drawTextBlob(blob, x0, yb, fill(color, alpha))


def rrect(cv, x, y, w, h, r, paint):
    cv.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x, y, w, h), r, r), paint)


def box(cv, x, y, w, h, r, color, line=6, ink=INK, shadow=True, alpha=255):
    """Retângulo arredondado com contorno grosso e sombra deslocada (assinatura flat do canal)."""
    if shadow:
        rrect(cv, x + 8, y + 10, w, h, r, fill((0, 0, 0), int(40 * alpha / 255)))
    rrect(cv, x, y, w, h, r, fill(color, alpha))
    if line:
        rrect(cv, x, y, w, h, r, stroke(ink, line, alpha))


def circle(cv, x, y, r, color, line=0, ink=INK, alpha=255):
    cv.drawCircle(x, y, r, fill(color, alpha))
    if line:
        cv.drawCircle(x, y, r, stroke(ink, line, alpha))


def poly(cv, pts, color, line=0, ink=INK, alpha=255, close=True):
    p = skia.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    if close:
        p.close()
    if color is not None:
        cv.drawPath(p, fill(color, alpha))
    if line:
        cv.drawPath(p, stroke(ink, line, alpha))


def path_curve(pts):
    """Caminho suave (Catmull-Rom -> Bézier) passando pelos pontos."""
    p = skia.Path()
    p.moveTo(*pts[0])
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i else pts[i]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        p.cubicTo(*c1, *c2, *p2)
    return p


# ---------------- easing ----------------
def clamp(u, a=0.0, b=1.0):
    return a if u < a else b if u > b else u


def ease_out(u):
    u = clamp(u); return 1 - (1 - u) ** 3


def ease_in_out(u):
    u = clamp(u); return 0.5 - 0.5 * math.cos(math.pi * u)


def back_out(u, s=1.9):
    """Entrada com leve passada do ponto (pop)."""
    u = clamp(u) - 1
    return 1 + (s + 1) * u ** 3 + s * u ** 2


def elastic_out(u):
    u = clamp(u)
    if u in (0, 1):
        return u
    return 2 ** (-9 * u) * math.sin((u * 10 - 0.75) * 2 * math.pi / 3) + 1
