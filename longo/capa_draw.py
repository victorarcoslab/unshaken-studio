"""Low-level drawing helpers (skia) shared by characters, scenes and props."""
import math
import os

import skia

INK = (24, 24, 30)
WHITE = (255, 255, 255)
HERE = os.path.dirname(os.path.abspath(__file__))
_FONT = None


def col(c, a=255):
    return skia.Color(int(c[0]), int(c[1]), int(c[2]), int(a))


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c[:3])


def tint(c, f):
    return tuple(int(v + (255 - v) * f) for v in c[:3])


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def soft_ink(fill):
    """Outline colour for background objects: a darker version of the fill."""
    return mix(shade(fill, 0.42), (40, 40, 60), 0.25)


def fill_paint(c, a=255):
    return skia.Paint(AntiAlias=True, Color=col(c, a))


def stroke_paint(c, w, a=255):
    return skia.Paint(AntiAlias=True, Color=col(c, a), Style=skia.Paint.kStroke_Style,
                      StrokeWidth=w, StrokeCap=skia.Paint.kRound_Cap,
                      StrokeJoin=skia.Paint.kRound_Join)


def typeface():
    global _FONT
    if _FONT is None:
        _FONT = skia.Typeface.MakeFromFile(os.path.join(HERE, "fonts", "Anton-Regular.ttf"))
    return _FONT


class G:
    """Canvas wrapper. ow = default outline width; ink=None -> outline derived from fill."""

    def __init__(self, canvas, ow=4.0, ink=None):
        self.c = canvas
        self.ow = ow
        self.ink = ink
        self.vol = False   # scenes: give big boxes a cast shadow and a little form shading

    def _ink(self, fill, ink):
        if ink is not None:
            return ink
        if self.ink is not None:
            return self.ink
        return soft_ink(fill if fill else (90, 90, 90))

    def path(self, p, fill=None, ow=None, ink=None, a=255):
        ow = self.ow if ow is None else ow
        if fill is not None:
            self.c.drawPath(p, fill_paint(fill, a))
        if ow > 0:
            self.c.drawPath(p, stroke_paint(self._ink(fill, ink), ow, a))

    def rect(self, x, y, w, h, fill=None, r=0, ow=None, ink=None, a=255):
        p = skia.Path()
        if r > 0:
            p.addRoundRect(skia.Rect.MakeXYWH(x, y, w, h), r, r)
        else:
            p.addRect(skia.Rect.MakeXYWH(x, y, w, h))
        if (self.vol and fill is not None and a == 255 and w >= 56 and h >= 56 and w * h >= 8000
                and w < 2400 and (self.ow if ow is None else ow) > 0):
            sp = skia.Paint(AntiAlias=True, Color=col((24, 22, 60), 50),
                            MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 10))
            self.c.drawRoundRect(skia.Rect.MakeXYWH(x + 12, y + 16, w, h), r, r, sp)
            self.c.drawPath(p, fill_paint(fill))
            self.c.save()
            self.c.clipPath(p, True)
            band = min(46.0, h * 0.2)
            sh = skia.GradientShader.MakeLinear(points=[(x, y + h - band), (x, y + h)],
                                                colors=[col((20, 20, 60), 0), col((20, 20, 60), 44)])
            self.c.drawRect(skia.Rect.MakeXYWH(x, y + h - band, w, band), skia.Paint(Shader=sh))
            hl = skia.GradientShader.MakeLinear(points=[(x, y), (x, y + band)],
                                                colors=[col(WHITE, 52), col(WHITE, 0)])
            self.c.drawRect(skia.Rect.MakeXYWH(x, y, w, band), skia.Paint(Shader=hl))
            side = min(30.0, w * 0.12)
            ss = skia.GradientShader.MakeLinear(points=[(x + w - side, y), (x + w, y)],
                                                colors=[col((20, 20, 60), 0), col((20, 20, 60), 30)])
            self.c.drawRect(skia.Rect.MakeXYWH(x + w - side, y, side, h), skia.Paint(Shader=ss))
            self.c.restore()
            self.path(p, None, ow, self._ink(fill, ink), a)
            return
        self.path(p, fill, ow, ink, a)

    def fade(self, x, y, w, h, c, a0, a1, vertical=True):
        """Rectangle fading from alpha a0 to a1 (contact shadows, light pools)."""
        pts = [(x, y), (x, y + h)] if vertical else [(x, y), (x + w, y)]
        sh = skia.GradientShader.MakeLinear(points=pts, colors=[col(c, a0), col(c, a1)])
        self.c.drawRect(skia.Rect.MakeXYWH(x, y, w, h), skia.Paint(AntiAlias=True, Shader=sh))

    def oval(self, cx, cy, rx, ry=None, fill=None, ow=None, ink=None, a=255):
        ry = rx if ry is None else ry
        p = skia.Path()
        p.addOval(skia.Rect.MakeLTRB(cx - rx, cy - ry, cx + rx, cy + ry))
        self.path(p, fill, ow, ink, a)

    def poly(self, pts, fill=None, ow=None, ink=None, closed=True, a=255):
        p = skia.Path()
        p.moveTo(*pts[0])
        for q in pts[1:]:
            p.lineTo(*q)
        if closed:
            p.close()
        self.path(p, fill, ow, ink, a)

    def line(self, pts, w, color=INK, a=255):
        p = skia.Path()
        p.moveTo(*pts[0])
        for q in pts[1:]:
            p.lineTo(*q)
        self.c.drawPath(p, stroke_paint(color, w, a))

    def arc(self, cx, cy, rx, ry, a0, sweep, w, color=INK):
        p = skia.Path()
        p.addArc(skia.Rect.MakeLTRB(cx - rx, cy - ry, cx + rx, cy + ry), a0, sweep)
        self.c.drawPath(p, stroke_paint(color, w))

    def curve(self, p0, c1, p1, w, color=INK):
        p = skia.Path()
        p.moveTo(*p0)
        p.quadTo(c1[0], c1[1], p1[0], p1[1])
        self.c.drawPath(p, stroke_paint(color, w))

    def grad_rect(self, x, y, w, h, c0, c1, vertical=True):
        pts = [(x, y), (x, y + h)] if vertical else [(x, y), (x + w, y)]
        sh = skia.GradientShader.MakeLinear(points=pts, colors=[col(c0), col(c1)])
        self.c.drawRect(skia.Rect.MakeXYWH(x, y, w, h), skia.Paint(AntiAlias=True, Shader=sh))

    def glow(self, cx, cy, r, c, a=120):
        sh = skia.GradientShader.MakeRadial(center=(cx, cy), radius=r,
                                            colors=[col(c, a), col(c, 0)])
        self.c.drawCircle(cx, cy, r, skia.Paint(AntiAlias=True, Shader=sh))

    def shadow(self, cx, cy, rx, ry, a=70, blur=10):
        p = skia.Paint(AntiAlias=True, Color=col((10, 10, 30), a),
                       MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
        self.c.drawOval(skia.Rect.MakeLTRB(cx - rx, cy - ry, cx + rx, cy + ry), p)

    def text(self, s, x, y, size, fill=WHITE, ow=0, ink=INK, align="center", a=255):
        font = skia.Font(typeface(), size)
        w = font.measureText(s)
        if align == "center":
            x -= w / 2
        elif align == "right":
            x -= w
        if ow > 0:
            self.c.drawString(s, x, y, font, stroke_paint(ink, ow, a))
        self.c.drawString(s, x, y, font, fill_paint(fill, a))
        return w


def text_width(s, size):
    return skia.Font(typeface(), size).measureText(s)


def pol(x, y, ang_deg, length):
    """Point at `length` from (x,y); angle measured from straight down, + toward +x."""
    a = math.radians(ang_deg)
    return (x + length * math.sin(a), y + length * math.cos(a))
