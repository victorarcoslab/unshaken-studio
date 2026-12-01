"""The stickman: classic look (big round white head, thick outline, single-line body,
white glove hands, dark oval feet). Identity comes from small fixed details
(hair, tie, mustache, glasses, hat), so the same character is identical in every still."""
import hashlib
import math

import skia

from .draw import G, INK, WHITE, col, fill_paint, pol, shade, stroke_paint, tint

R = 88.0          # head radius
TORSO = 150.0
UA, LA = 92.0, 88.0     # upper / lower arm
UL, LL = 108.0, 108.0   # upper / lower leg
LW = 15.0         # limb line width
HW = 12.0         # head outline width

# pose = arms (upper, lower) for back arm "b" and front arm "f", legs, lean, head tilt...
# angles: 0 = straight down, + = toward the direction the character faces.
POSES = {
    "stand":     dict(b=(-14, -6), f=(14, 8), lb=(-13, -13), lf=(13, 13)),
    "open":      dict(b=(-112, -116), f=(112, 116), lb=(-16, -16), lf=(16, 16)),
    "wave":      dict(b=(-14, -6), f=(128, 172), lb=(-13, -13), lf=(13, 13), tilt=5),
    "point":     dict(b=(-18, -4), f=(84, 88), lb=(-13, -13), lf=(15, 15), hand_f="point", lean=4),
    "point_up":  dict(b=(-18, -4), f=(115, 165), lb=(-13, -13), lf=(13, 13), hand_f="point"),
    "think":     dict(b=(-10, 62), f=(26, 166), lb=(-12, -12), lf=(12, 12), tilt=-7),
    "shrug":     dict(b=(-52, -118), f=(52, 118), lb=(-14, -14), lf=(14, 14), palms=True, shoulder=-10),
    "hips":      dict(b=(-62, 24), f=(62, -24), lb=(-17, -17), lf=(17, 17)),
    "cheer":     dict(b=(-125, -155), f=(125, 155), lb=(-24, -10), lf=(24, 10), lift=46),
    "facepalm":  dict(b=(-12, -4), f=(120, -130), lb=(-12, -12), lf=(12, 12), tilt=14, lean=5),
    "slump":     dict(b=(-3, 4), f=(6, 10), lb=(-9, -9), lf=(9, 9), tilt=16, lean=9),
    "walk":      dict(b=(34, 52), f=(-30, -8), lb=(-26, -44), lf=(27, 6), lean=5),
    "run":       dict(b=(62, 128), f=(-58, 30), lb=(-34, -108), lf=(62, 14), lean=17, lift=14),
    "sit":       dict(b=(8, 62), f=(20, 70), lb=(78, 2), lf=(84, 6), sit=True),
    "type":      dict(b=(26, 84), f=(34, 88), lb=(78, 2), lf=(84, 6), sit=True, lean=6),
    "hold":      dict(b=(-14, -6), f=(34, 104), lb=(-13, -13), lf=(13, 13)),
    "show":      dict(b=(-14, -6), f=(70, 128), lb=(-13, -13), lf=(13, 13), tilt=-3),
    "carry":     dict(b=(22, 86), f=(34, 92), lb=(-13, -13), lf=(13, 13), lean=-3),
    "phone":     dict(b=(-14, -6), f=(100, -164), lb=(-13, -13), lf=(13, 13), tilt=-6),
    "crossed":   dict(b=(-24, 78), f=(24, -78), lb=(-15, -15), lf=(15, 15), hide_hands=True),
    "beg":       dict(b=(40, 118), f=(52, 126), lb=(-10, -10), lf=(12, 12), lean=12, palms=True),
    "celebrate": dict(b=(-14, -6), f=(128, 165), lb=(-16, -16), lf=(20, 8), lift=20, hand_f="fist"),
    "stop":      dict(b=(-14, -6), f=(92, 150), lb=(-13, -13), lf=(15, 15), palms=True, lean=-4),
    "pockets":   dict(b=(-20, 14), f=(20, -14), lb=(-12, -12), lf=(12, 12), hide_hands=True, lean=-3),
}

# expression = eyes, brows (inner dy, outer dy, raise), mouth, extras
EXPR = {
    "happy":     dict(eyes="dot", brows=(0, 0, 0), mouth="smile"),
    "joy":       dict(eyes="arc", brows=(0, 0, 4), mouth="open_smile"),
    "neutral":   dict(eyes="dot", brows=(0, 0, 0), mouth="flat"),
    "sad":       dict(eyes="dot", brows=(-10, 8, 0), mouth="frown"),
    "cry":       dict(eyes="arc_down", brows=(-12, 8, 0), mouth="open_frown", extra=["tear"]),
    "angry":     dict(eyes="dot", brows=(13, -9, -5), mouth="grit", extra=["anger"]),
    "annoyed":   dict(eyes="half", brows=(8, -4, -3), mouth="frown_small"),
    "shocked":   dict(eyes="wide", brows=(0, 0, 14), mouth="o"),
    "worried":   dict(eyes="wide_small", brows=(-11, 7, 4), mouth="wavy", extra=["sweat"]),
    "smug":      dict(eyes="half", brows=(4, -2, 2), mouth="smirk", brow_asym=9),
    "thinking":  dict(eyes="look_up", brows=(0, 0, 3), mouth="side", brow_asym=8),
    "confused":  dict(eyes="dot", brows=(-4, 2, 2), mouth="side", brow_asym=11),
    "proud":     dict(eyes="arc", brows=(0, 0, 2), mouth="smile"),
    "tired":     dict(eyes="half", brows=(-6, 5, -2), mouth="flat", extra=["bags"]),
    "scared":    dict(eyes="wide", brows=(-12, 8, 8), mouth="open_frown", extra=["sweat"]),
    "determined": dict(eyes="dot", brows=(9, -6, -4), mouth="small_smile"),
}

HAIR_COLORS = [(46, 38, 34), (92, 58, 34), (150, 96, 44), (214, 170, 78), (176, 72, 44),
               (120, 120, 128), (30, 30, 36)]
TIE_COLORS = [(46, 160, 92), (214, 64, 60), (60, 120, 214), (236, 170, 40), (150, 84, 200),
              (236, 110, 160), (40, 170, 170)]


def auto_look(name, gender=None):
    """Deterministic look from the character's name: same name -> same character, forever."""
    h = int(hashlib.sha256(name.strip().lower().encode()).hexdigest(), 16)
    male = ["strands", "spiky", "side", "short", "curly", "bald"]
    female = ["long", "bun", "ponytail", "bob"]
    if gender is None:
        gender = "f" if (h >> 3) % 2 else "m"
    styles = female if gender == "f" else male
    look = {"hair": styles[h % len(styles)], "hair_color": HAIR_COLORS[(h >> 8) % len(HAIR_COLORS)]}
    if gender == "m":
        look["neck"] = "tie"
        look["neck_color"] = TIE_COLORS[(h >> 16) % len(TIE_COLORS)]
        if (h >> 24) % 4 == 0:
            look["face"] = "mustache"
        elif (h >> 24) % 4 == 1:
            look["face"] = "glasses"
    else:
        look["neck"] = ["necklace", "scarf", "bow"][(h >> 16) % 3]
        look["neck_color"] = TIE_COLORS[(h >> 20) % len(TIE_COLORS)]
        look["lashes"] = True
    return look


def _rgb(v, default):
    if v is None:
        return default
    if isinstance(v, str):
        v = v.lstrip("#")
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(v)


def skeleton(pose_name):
    """Joint positions in local coords (feet on y=0, facing +x)."""
    p = POSES.get(pose_name, POSES["stand"])
    lean = p.get("lean", 0)
    legs = {}
    reach = 0
    for k in ("lb", "lf"):
        ua, la = p[k]
        knee = pol(0, 0, ua, UL)
        foot = pol(knee[0], knee[1], la, LL)
        legs[k] = (knee, foot)
        reach = max(reach, foot[1])
    hip_y = -reach - p.get("lift", 0)
    if p.get("sit"):
        hip_y = -(legs["lf"][1][1])
    hip = (0.0, hip_y)
    a = math.radians(lean)
    neck = (hip[0] + TORSO * math.sin(a), hip[1] - TORSO * math.cos(a))
    sh_y = p.get("shoulder", 0)
    shoulder = (hip[0] + (TORSO - 16) * math.sin(a), hip[1] - (TORSO - 16) * math.cos(a) + sh_y * 0.3)
    t = math.radians(lean + p.get("tilt", 0))
    head = (neck[0] + R * 0.96 * math.sin(t), neck[1] - R * 0.96 * math.cos(t))
    out = dict(p=p, hip=hip, neck=neck, shoulder=shoulder, head=head, legs={}, arms={})
    for k, (knee, foot) in legs.items():
        out["legs"][k] = ((hip[0] + knee[0], hip[1] + knee[1]), (hip[0] + foot[0], hip[1] + foot[1]))
    for k in ("b", "f"):
        ua, la = p[k]
        el = pol(shoulder[0], shoulder[1], ua, UA)
        hd = pol(el[0], el[1], la, LA)
        out["arms"][k] = (el, hd, la)
    return out


def _hand(g, x, y, ang, kind="open", palms=False):
    """White glove hand. ang = forearm direction (from-down convention)."""
    c = g.c
    c.save()
    c.translate(x, y)
    c.rotate(-ang)  # local +y now points along the forearm
    c.scale(1.22, 1.22)
    ow = 5.5
    if kind == "point":
        g.rect(-6.5, 4, 13, 34, WHITE, r=6.5, ow=ow, ink=INK)
        g.oval(-13, 6, 7, 8, WHITE, ow=ow, ink=INK)
        g.oval(0, 2, 16, 15, WHITE, ow=ow, ink=INK)
    elif kind == "fist":
        g.oval(0, 6, 18, 17, WHITE, ow=ow, ink=INK)
        g.line([(-9, 12), (9, 12)], 3.5)
        g.line([(-3, 4), (-3, 16)], 3)
        g.line([(5, 4), (5, 16)], 3)
    else:
        spread = 1.25 if palms else 1.0
        for dx, dy, rot in ((-13 * spread, 15, 24), (0, 22, 0), (13 * spread, 15, -24)):
            c.save()
            c.translate(dx, dy)
            c.rotate(rot)
            g.rect(-5.5, -8, 11, 21, WHITE, r=5.5, ow=ow, ink=INK)
            c.restore()
        c.save()
        c.translate(-17, 2)
        c.rotate(58)
        g.rect(-5.5, -6, 11, 18, WHITE, r=5.5, ow=ow, ink=INK)
        c.restore()
        g.oval(0, 5, 15.5, 15, WHITE, ow=ow, ink=INK)
        g.oval(0, 5, 12.5, 12, WHITE, ow=0)
    c.restore()


def _eyes(g, expr, ox, look):
    e = expr["eyes"]
    ex = 0.31 * R
    ey = -0.13 * R
    for side in (-1, 1):
        x = ox + side * ex
        if e == "dot":
            g.oval(x, ey, 0.085 * R, 0.14 * R, INK, ow=0)
            g.oval(x + 2.2, ey - 5, 2.4, 3.2, WHITE, ow=0)
        elif e in ("wide", "wide_small"):
            rr = (0.2 if e == "wide" else 0.165) * R
            g.oval(x, ey, rr, rr * 1.08, WHITE, ow=4.5, ink=INK)
            g.oval(x + 3, ey + 1, rr * 0.34, rr * 0.38, INK, ow=0)
        elif e == "arc":
            g.arc(x, ey + 5, 0.12 * R, 0.13 * R, 200, 140, 6)
        elif e == "arc_down":
            g.arc(x, ey - 6, 0.12 * R, 0.12 * R, 20, 140, 6)
        elif e == "half":
            g.oval(x, ey + 2, 0.09 * R, 0.12 * R, INK, ow=0)
            g.rect(x - 0.16 * R, ey - 0.2 * R, 0.32 * R, 0.17 * R, WHITE, ow=0)
            g.line([(x - 0.14 * R, ey - 0.03 * R), (x + 0.14 * R, ey - 0.03 * R)], 5)
        elif e == "look_up":
            g.oval(x + 4, ey - 5, 0.085 * R, 0.13 * R, INK, ow=0)
            g.oval(x + 6, ey - 10, 2.4, 3.0, WHITE, ow=0)
        if look.get("lashes") and e in ("dot", "half", "look_up", "wide", "wide_small"):
            top = ey - (0.2 * R if e.startswith("wide") else 0.13 * R)
            g.line([(x + side * 6, top), (x + side * 15, top - 8)], 3.6)
            g.line([(x + side * 1, top - 2), (x + side * 6, top - 11)], 3.2)


def _brows(g, expr, ox):
    inner, outer, rise = expr["brows"]
    asym = expr.get("brow_asym", 0)
    by = -0.47 * R - rise
    for side in (-1, 1):
        extra = -asym if side == 1 else 0
        x_in = ox + side * 0.17 * R
        x_out = ox + side * 0.47 * R
        g.curve((x_in, by + inner + extra), ((x_in + x_out) / 2, by - 7 + extra + (inner + outer) / 2),
                (x_out, by + outer + extra), 5.5)


def _mouth(g, expr, ox):
    m = expr["mouth"]
    my = 0.36 * R
    w = 0.5 * R
    if m == "smile":
        g.curve((ox - w, my - 10), (ox, my + 34), (ox + w, my - 10), 6)
    elif m == "small_smile":
        g.curve((ox - w * 0.6, my), (ox, my + 16), (ox + w * 0.6, my), 6)
    elif m == "open_smile":
        p = skia.Path()
        p.moveTo(ox - w, my - 10)
        p.quadTo(ox, my - 4, ox + w, my - 10)
        p.quadTo(ox + w * 0.7, my + 40, ox, my + 40)
        p.quadTo(ox - w * 0.7, my + 40, ox - w, my - 10)
        p.close()
        g.path(p, (70, 24, 30), ow=5.5, ink=INK)
        g.c.save()
        g.c.clipPath(p, True)
        g.oval(ox, my + 42, w * 0.55, 15, (236, 110, 120), ow=0)
        g.c.restore()
        g.path(p, None, ow=5.5, ink=INK)
    elif m == "flat":
        g.line([(ox - w * 0.55, my + 6), (ox + w * 0.55, my + 6)], 6)
    elif m == "frown":
        g.curve((ox - w * 0.8, my + 20), (ox, my - 12), (ox + w * 0.8, my + 20), 6)
    elif m == "frown_small":
        g.curve((ox - w * 0.5, my + 14), (ox, my), (ox + w * 0.5, my + 14), 6)
    elif m == "open_frown":
        p = skia.Path()
        p.moveTo(ox - w * 0.7, my + 26)
        p.quadTo(ox, my - 22, ox + w * 0.7, my + 26)
        p.quadTo(ox, my + 12, ox - w * 0.7, my + 26)
        p.close()
        g.path(p, (70, 24, 30), ow=5.5, ink=INK)
    elif m == "o":
        g.oval(ox, my + 10, 0.15 * R, 0.2 * R, (70, 24, 30), ow=5.5, ink=INK)
    elif m == "wavy":
        p = skia.Path()
        p.moveTo(ox - w * 0.7, my + 8)
        p.cubicTo(ox - w * 0.35, my - 8, ox - w * 0.2, my + 22, ox, my + 8)
        p.cubicTo(ox + w * 0.2, my - 6, ox + w * 0.35, my + 22, ox + w * 0.7, my + 6)
        g.c.drawPath(p, stroke_paint(INK, 6))
    elif m == "smirk":
        g.curve((ox - w * 0.5, my + 8), (ox + w * 0.2, my + 22), (ox + w * 0.8, my - 8), 6)
    elif m == "side":
        g.curve((ox + w * 0.05, my + 8), (ox + w * 0.4, my + 2), (ox + w * 0.7, my + 10), 6)
    elif m == "grit":
        g.rect(ox - w * 0.62, my - 4, w * 1.24, 26, WHITE, r=9, ow=5.5, ink=INK)
        g.line([(ox - w * 0.6, my + 9), (ox + w * 0.6, my + 9)], 3)
        for k in (-0.3, 0, 0.3):
            g.line([(ox + w * k, my - 3), (ox + w * k, my + 21)], 3)


def _hair_back(g, look):
    h = look.get("hair", "strands")
    hc = _rgb(look.get("hair_color"), (46, 38, 34))
    if h == "long":
        p = skia.Path()
        p.moveTo(-R * 1.06, -R * 0.25)
        p.cubicTo(-R * 1.2, R * 0.9, -R * 1.02, R * 1.5, -R * 0.6, R * 1.55)
        p.lineTo(R * 0.52, R * 1.55)
        p.cubicTo(R * 0.94, R * 1.5, R * 1.1, R * 0.8, R * 1.0, -R * 0.25)
        p.close()
        g.path(p, hc, ow=7, ink=INK)
    elif h == "ponytail":
        p = skia.Path()
        p.moveTo(-R * 0.8, -R * 0.55)
        p.cubicTo(-R * 1.75, -R * 0.5, -R * 1.6, R * 0.7, -R * 1.25, R * 1.05)
        p.cubicTo(-R * 1.2, R * 0.4, -R * 1.05, R * 0.1, -R * 0.75, -R * 0.1)
        p.close()
        g.path(p, hc, ow=7, ink=INK)
    elif h == "bun":
        g.oval(-R * 0.25, -R * 1.2, R * 0.36, R * 0.33, hc, ow=7, ink=INK)
    elif h == "bob":
        p = skia.Path()
        p.moveTo(-R * 1.08, -R * 0.3)
        p.cubicTo(-R * 1.25, R * 0.5, -R * 1.1, R * 0.95, -R * 0.7, R * 0.98)
        p.lineTo(R * 0.6, R * 0.98)
        p.cubicTo(R * 1.02, R * 0.95, R * 1.15, R * 0.4, R * 1.02, -R * 0.3)
        p.close()
        g.path(p, hc, ow=7, ink=INK)


def _hair_front(g, look):
    h = look.get("hair", "strands")
    hc = _rgb(look.get("hair_color"), (46, 38, 34))
    c = g.c
    head = skia.Path()
    head.addCircle(0, 0, R)
    if h == "strands":
        for x0, x1, y1 in ((-0.34, -0.42, -1.3), (-0.12, -0.04, -1.36), (0.08, 0.3, -1.3)):
            g.curve((x0 * R, -R * 0.97), ((x0 + x1) / 2 * R - 3, -R * 1.2), (x1 * R, y1 * R), 6)
    elif h == "spiky":
        p = skia.Path()
        pts = [(-0.97, -0.34), (-1.1, -0.8), (-0.8, -0.78), (-0.78, -1.14), (-0.46, -0.98), (-0.3, -1.3),
               (-0.04, -1.06), (0.2, -1.32), (0.36, -1.0), (0.7, -1.16), (0.72, -0.82), (1.06, -0.84),
               (0.95, -0.34)]
        p.moveTo(pts[0][0] * R, pts[0][1] * R)
        for q in pts[1:]:
            p.lineTo(q[0] * R, q[1] * R)
        p.quadTo(0, -R * 0.98, pts[0][0] * R, pts[0][1] * R)
        p.close()
        g.path(p, hc, ow=7, ink=INK)
    elif h in ("side", "short", "long", "ponytail", "bun", "bob", "curly"):
        # hair cap clipped to the head, with a fringe line
        cap = skia.Path()
        if h == "curly":
            for i in range(9):
                a = math.radians(-205 + i * 28.5)
                cap.addCircle(math.cos(a) * R * 0.97, math.sin(a) * R * 0.97 - 2, R * 0.3)
            g.path(cap, hc, ow=7, ink=INK)
            g.oval(0, -R * 0.58, R * 0.84, R * 0.44, hc, ow=0)
        else:
            fr = {"side": (-0.2, 0.42), "short": (-0.44, -0.44), "long": (-0.34, -0.08),
                  "ponytail": (-0.4, -0.3), "bun": (-0.42, -0.36), "bob": (-0.3, 0.0)}[h]
            cap.moveTo(-R * 1.2, -R * 1.3)
            cap.lineTo(R * 1.2, -R * 1.3)
            cap.lineTo(R * 1.2, fr[1] * R)
            cap.quadTo(R * 0.55, -R * 0.74, R * 0.1, -R * 0.56)
            cap.quadTo(-R * 0.5, -R * 0.36, -R * 1.2, fr[0] * R)
            cap.close()
            c.save()
            grow = skia.Path()
            grow.addCircle(0, -2, R + 6)
            c.clipPath(grow, True)
            g.path(cap, hc, ow=0)
            c.restore()
            # outline of the hair: outer rim + fringe
            c.save()
            c.clipPath(cap, True)
            c.drawCircle(0, -2, R + 6, stroke_paint(INK, 9))
            c.restore()
            c.save()
            c.clipPath(grow, True)
            fl = skia.Path()
            fl.moveTo(R * 1.2, fr[1] * R)
            fl.quadTo(R * 0.55, -R * 0.74, R * 0.1, -R * 0.56)
            fl.quadTo(-R * 0.5, -R * 0.36, -R * 1.2, fr[0] * R)
            c.drawPath(fl, stroke_paint(INK, 6))
            c.restore()


def _hat(g, look):
    hat = look.get("hat")
    if not hat:
        return
    hc = _rgb(look.get("hat_color"), (214, 64, 60))
    if hat == "cap":
        p = skia.Path()
        p.moveTo(-R * 0.98, -R * 0.52)
        p.cubicTo(-R * 1.0, -R * 1.45, R * 0.9, -R * 1.5, R * 0.98, -R * 0.6)
        p.quadTo(0, -R * 0.86, -R * 0.98, -R * 0.52)
        p.close()
        g.path(p, hc, ow=7, ink=INK)
        b = skia.Path()
        b.moveTo(R * 0.3, -R * 0.74)
        b.quadTo(R * 1.25, -R * 0.82, R * 1.62, -R * 0.5)
        b.quadTo(R * 1.1, -R * 0.52, R * 0.96, -R * 0.56)
        b.close()
        g.path(b, shade(hc, 0.82), ow=7, ink=INK)
        g.oval(0, -R * 1.3, 8, 6, shade(hc, 0.8), ow=4, ink=INK)
    elif hat == "beanie":
        p = skia.Path()
        p.moveTo(-R * 1.02, -R * 0.42)
        p.cubicTo(-R * 1.0, -R * 1.55, R * 1.0, -R * 1.55, R * 1.02, -R * 0.42)
        p.close()
        g.path(p, hc, ow=7, ink=INK)
        g.rect(-R * 1.08, -R * 0.62, R * 2.16, R * 0.3, tint(hc, 0.25), r=12, ow=7, ink=INK)
        g.oval(0, -R * 1.42, 15, 15, tint(hc, 0.4), ow=6, ink=INK)
    elif hat == "hardhat":
        p = skia.Path()
        p.moveTo(-R * 0.96, -R * 0.56)
        p.cubicTo(-R * 0.94, -R * 1.5, R * 0.94, -R * 1.5, R * 0.96, -R * 0.56)
        p.close()
        g.path(p, (246, 196, 40), ow=7, ink=INK)
        g.rect(-R * 1.2, -R * 0.66, R * 2.5, R * 0.17, (246, 196, 40), r=7, ow=7, ink=INK)
    elif hat == "grad":
        g.rect(-R * 0.72, -R * 1.12, R * 1.44, R * 0.4, (40, 40, 50), r=6, ow=7, ink=INK)
        g.poly([(-R * 1.2, -R * 1.14), (0, -R * 1.42), (R * 1.2, -R * 1.14), (0, -R * 0.9)],
               (52, 52, 64), ow=7, ink=INK)
        g.line([(R * 0.8, -R * 1.1), (R * 0.86, -R * 0.62)], 5, (236, 190, 60))
    elif hat == "crown":
        g.poly([(-R * 0.66, -R * 0.84), (-R * 0.78, -R * 1.42), (-R * 0.34, -R * 1.12), (0, -R * 1.52),
                (R * 0.34, -R * 1.12), (R * 0.78, -R * 1.42), (R * 0.66, -R * 0.84)],
               (250, 204, 60), ow=7, ink=INK)


def _face_extras(g, look, ox):
    f = look.get("face")
    faces = f if isinstance(f, (list, tuple)) else [f]
    if "mustache" in faces:
        p = skia.Path()
        y = 0.2 * R
        p.moveTo(ox, y - 5)
        p.cubicTo(ox + 0.2 * R, y - 16, ox + 0.46 * R, y - 2, ox + 0.56 * R, y + 16)
        p.cubicTo(ox + 0.34 * R, y + 14, ox + 0.16 * R, y + 12, ox, y + 5)
        p.cubicTo(ox - 0.16 * R, y + 12, ox - 0.34 * R, y + 14, ox - 0.56 * R, y + 16)
        p.cubicTo(ox - 0.46 * R, y - 2, ox - 0.2 * R, y - 16, ox, y - 5)
        p.close()
        g.path(p, _rgb(look.get("hair_color"), (46, 38, 34)), ow=3, ink=INK)
    if "glasses" in faces:
        for side in (-1, 1):
            g.oval(ox + side * 0.31 * R, -0.12 * R, 0.235 * R, 0.225 * R, None, ow=5.5, ink=INK)
        g.line([(ox - 0.08 * R, -0.14 * R), (ox + 0.08 * R, -0.14 * R)], 5)
    if "beard" in faces:
        g.c.save()
        clip = skia.Path()
        clip.addCircle(0, 0, R - 4)
        g.c.clipPath(clip, True)
        ring = skia.Path()
        ring.addCircle(0, 0, R + 4)
        ring.addCircle(ox * 0.6, -R * 0.3, R * 0.98)
        ring.setFillType(skia.PathFillType.kEvenOdd)
        g.c.clipRect(skia.Rect.MakeLTRB(-R, R * 0.02, R, R))
        g.path(ring, _rgb(look.get("hair_color"), (46, 38, 34)), ow=0)
        g.c.restore()
    if look.get("blush"):
        for side in (-1, 1):
            g.oval(ox + side * 0.52 * R, 0.2 * R, 0.13 * R, 0.08 * R, (255, 150, 150), ow=0, a=150)


def _neck(g, look, sk):
    n = look.get("neck")
    if not n:
        return
    nc = _rgb(look.get("neck_color"), (46, 160, 92))
    x, y = sk["neck"]
    y += 4
    if n == "tie":
        g.poly([(x - 10, y + 2), (x + 10, y + 2), (x + 7, y + 17), (x - 7, y + 17)], nc, ow=4.5, ink=INK)
        g.poly([(x - 8, y + 18), (x + 8, y + 18), (x + 15, y + 74), (x, y + 92), (x - 15, y + 74)],
               nc, ow=4.5, ink=INK)
    elif n == "bow":
        g.poly([(x, y + 10), (x - 26, y - 4), (x - 26, y + 26)], nc, ow=4.5, ink=INK)
        g.poly([(x, y + 10), (x + 26, y - 4), (x + 26, y + 26)], nc, ow=4.5, ink=INK)
        g.oval(x, y + 10, 8, 8, shade(nc, 0.85), ow=4, ink=INK)
    elif n == "necklace":
        for i in range(-3, 4):
            g.oval(x + i * 8.5, y + 13 - abs(i) * 3.2, 5.5, 5.5, nc, ow=3, ink=INK)
    elif n == "scarf":
        g.rect(x - 30, y - 2, 60, 22, nc, r=10, ow=4.5, ink=INK)
        g.poly([(x + 6, y + 16), (x + 26, y + 16), (x + 30, y + 64), (x + 10, y + 64)], nc, ow=4.5, ink=INK)
    elif n == "stetho":
        g.arc(x, y + 22, 24, 34, 0, 180, 5, (70, 80, 96))
        g.oval(x + 24, y + 60, 9, 9, (190, 196, 206), ow=4, ink=INK)


def draw_actor(canvas, x, gy, look, pose="stand", expr="happy", facing=1, scale=1.0,
               item=None, shadow=True, draw_item=None):
    """Draw one stickman with its feet at (x, gy). Returns the head centre in canvas coords."""
    g = G(canvas, ow=LW, ink=INK)
    sk = skeleton(pose)
    p = sk["p"]
    ex = EXPR.get(expr, EXPR["happy"])
    sc = scale * float(look.get("scale", 1.0))
    c = canvas
    if shadow:
        lift = p.get("lift", 0)
        g.shadow(x, gy + 4, (118 - lift * 0.6) * sc, (20 - lift * 0.12) * sc, a=75, blur=9 * sc)
    c.save()
    c.translate(x, gy)
    c.scale(sc * (1 if facing >= 0 else -1), sc)

    def limb(pts):
        g.line(pts, LW)

    def arm(k):
        el, hd, la = sk["arms"][k]
        limb([sk["shoulder"], el, hd])
        if p.get("hide_hands"):
            return
        kind = p.get("hand_" + k, "open")
        _hand(g, hd[0], hd[1], la, kind, p.get("palms", False))

    def leg(k):
        knee, foot = sk["legs"][k]
        limb([sk["hip"], knee, foot])
        toe = 1 if (k == "lf" or pose in ("walk", "run", "sit", "type")) else -1
        c.save()
        c.translate(foot[0] + toe * 15, foot[1] - 7)
        if foot[1] < -24:   # foot in the air: follow the shin
            c.rotate(-p[k][1] * 0.6)
        g.oval(0, 0, 31, 13, INK, ow=0)
        c.restore()

    # hair behind the head
    c.save()
    c.translate(*sk["head"])
    c.rotate(p.get("tilt", 0) + p.get("lean", 0))
    _hair_back(g, look)
    c.restore()

    arm("b")
    leg("lb")
    leg("lf")
    limb([sk["hip"], sk["neck"]])
    _neck(g, look, sk)

    # head
    c.save()
    c.translate(*sk["head"])
    c.rotate(p.get("tilt", 0) + p.get("lean", 0))
    c.drawCircle(0, 0, R, fill_paint(WHITE))
    # soft form shadow so the head reads as a ball, still flat cartoon
    c.save()
    clip = skia.Path()
    clip.addCircle(0, 0, R)
    c.clipPath(clip, True)
    c.drawCircle(-R * 0.26, -R * 0.2, R * 1.14, stroke_paint((206, 212, 226), R * 0.3, 150))
    c.restore()
    ox = 0.15 * R
    c.drawCircle(0, 0, R, stroke_paint(INK, HW))
    _hair_front(g, look)
    if look.get("hair") in ("side", "short", "long", "ponytail", "bun", "bob"):
        pass
    _eyes(g, ex, ox, look)
    _brows(g, ex, ox)
    _mouth(g, ex, ox)
    _face_extras(g, look, ox)
    _hat(g, look)
    for e in ex.get("extra", []):
        if e == "sweat":
            d = skia.Path()
            d.moveTo(-R * 0.62, -R * 0.62)
            d.quadTo(-R * 0.8, -R * 0.3, -R * 0.62, -R * 0.26)
            d.quadTo(-R * 0.44, -R * 0.3, -R * 0.62, -R * 0.62)
            g.path(d, (120, 200, 250), ow=4, ink=INK)
        elif e == "tear":
            for side in (-1, 1):
                d = skia.Path()
                xx = ox + side * 0.33 * R
                d.moveTo(xx, 0.02 * R)
                d.quadTo(xx - 11, 0.3 * R, xx, 0.36 * R)
                d.quadTo(xx + 11, 0.3 * R, xx, 0.02 * R)
                g.path(d, (120, 200, 250), ow=3.5, ink=INK)
        elif e == "anger":
            ax, ay = R * 0.62, -R * 0.84
            for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                g.curve((ax + dx * 5, ay + dy * 17), (ax + dx * 5, ay + dy * 5), (ax + dx * 17, ay + dy * 5),
                        5, (220, 50, 50))
        elif e == "bags":
            for side in (-1, 1):
                g.arc(ox + side * 0.31 * R, 0.0, 0.13 * R, 0.08 * R, 20, 140, 3.5, (150, 150, 165))
    c.restore()

    arm("f")
    if item and draw_item:
        el, hd, la = sk["arms"]["f"]
        c.save()
        c.translate(hd[0], hd[1])
        draw_item(c, item, pose)
        c.restore()
        if not p.get("hide_hands"):
            _hand(g, hd[0], hd[1], la, "fist" if item not in ("phone",) else "open")
    c.restore()
    hx = x + sk["head"][0] * sc * (1 if facing >= 0 else -1)
    hy = gy + sk["head"][1] * sc
    return hx, hy, R * sc
