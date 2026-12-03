"""traco: still-illustration engine (stickmen over illustrated sets), CPU only, no image service.

    from traco import render_beat
    render_beat(beat, "out/beat-001", characters={"Marco": {...}})
      -> out/beat-001_v.jpg (1080x1920) and out/beat-001_h.jpg (1920x1080)

A beat is a small dict (see traco/BEAT.md). `traco.auto.beat_from_text` builds one from a plain
English scene description when no structured beat is available.
"""
import math
import os

import skia

from . import cenas, objetos
from .boneco import EXPR, POSES, auto_look, draw_actor, skeleton
from .draw import G, INK, WHITE, col, fill_paint, shade, stroke_paint, text_width, tint

VERSION = "1.0"
SIZES = (("v", 1080, 1920), ("h", 1920, 1080))
ACTOR_SCALE = 1.12
LABEL_STYLES = {
    "money": ((22, 74, 44), (120, 240, 140), (10, 40, 22)),
    "alert": ((150, 26, 30), (255, 236, 230), (70, 8, 10)),
    "plain": ((255, 255, 255), (24, 24, 30), (24, 24, 30)),
    "yellow": ((252, 212, 60), (24, 24, 30), (24, 24, 30)),
    "blue": ((30, 70, 150), (240, 246, 255), (12, 30, 70)),
}


def _look(name, actor, characters):
    look = None
    if characters:
        look = characters.get(name)
        if look is None:
            for k, v in characters.items():
                if k.lower() == str(name).lower():
                    look = v
    if look is None:
        look = auto_look(str(name or "someone"), actor.get("gender"))
    return look


def _default_xs(n):
    fixed = {1: [0.0], 2: [-0.55, 0.55], 3: [-0.82, 0.0, 0.82]}
    return fixed[n] if n in fixed else [(-0.9 + 1.8 * i / (n - 1)) for i in range(n)]


def _s(v):
    """Whatever the LLM sent -> a plain lowercase string or None ({"type": "idea"}, ["idea"], 3 ...)."""
    if isinstance(v, (list, tuple)):
        v = v[0] if v else None
    if isinstance(v, dict):
        for k in ("type", "name", "id", "value", "kind", "fx", "text"):
            if isinstance(v.get(k), str):
                v = v[k]
                break
        else:
            return None
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return str(v)
    return v.strip().lower().replace(" ", "_").replace("-", "_") if isinstance(v, str) else None


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v) if isinstance(v, str) else None
    except ValueError:
        return None


def _list(v):
    if v is None or v is False:
        return []
    return list(v) if isinstance(v, (list, tuple)) else [v]


_ITEM_ALIAS = {"invoice": "paper", "bill": "paper", "contract": "paper", "receipt": "paper", "document": "paper",
               "letter": "paper", "money": "cash", "bills": "cash", "coffee": "cup", "mug": "cup",
               "credit_card": "card", "piggy_bank": "piggy", "keys": "key", "shopping_bag": "bag"}


def normalize(beat):
    """Fill defaults, coerce types and drop unknown values, so ANY input renders (LLM output is not trusted)."""
    b = dict(beat) if isinstance(beat, dict) else {}
    sc, tm, fr = _s(b.get("scene")), _s(b.get("time")), _s(b.get("framing"))
    b["scene"] = sc if sc in cenas.SCENES else "studio"
    b["time"] = tm if tm in ("day", "sunset", "night") else "day"
    b["framing"] = fr if fr in ("wide", "medium", "close") else "wide"
    b["anchor"] = _s(b.get("anchor")) if _s(b.get("anchor")) in ("left", "right") else None
    b["focus"] = b["focus"] if isinstance(b.get("focus"), str) else None
    actors = []
    for a in _list(b.get("actors"))[:4]:
        if isinstance(a, str):
            a = {"name": a}
        if isinstance(a, dict):
            actors.append(dict(a))
    xs = _default_xs(len(actors)) if actors else []
    for i, a in enumerate(actors):
        if not isinstance(a.get("name"), str) or not a["name"].strip():
            a["name"] = "Person %d" % (i + 1)
        pose, expr, item = _s(a.get("pose")), _s(a.get("expr")), _s(a.get("item"))
        a["pose"] = pose if pose in POSES else "stand"
        a["expr"] = expr if expr in EXPR else "neutral"
        x = _num(a.get("x"))
        a["x"] = max(-1.2, min(1.2, xs[i] if x is None else x))
        f = _s(a.get("facing"))
        if f in ("left", "-1", "-1.0"):
            a["facing"] = -1
        elif f in ("right", "1", "1.0"):
            a["facing"] = 1
        else:
            a["facing"] = 1 if (a["x"] < 0 or (len(actors) == 1 and a["x"] == 0)) else -1
        item = _ITEM_ALIAS.get(item, item)
        a["item"] = item if item in objetos.ITEMS else None
        a["gender"] = _s(a.get("gender")) if _s(a.get("gender")) in ("m", "f") else None
        a["seat"] = _s(a.get("seat")) or "chair"
        if a["item"] and a["pose"] in ("stand", "hips", "pockets", "crossed", "slump"):
            a["pose"] = "hold"
        if a["pose"] == "phone":
            a["item"] = "phone"
        elif a["pose"] in ("facepalm", "think", "crossed", "shrug", "pockets"):
            a["item"] = None
    b["actors"] = actors
    props = []
    seated = any(POSES[a["pose"]].get("sit") for a in actors)
    for p in _list(b.get("props"))[:6]:
        t = _s(p)
        if t not in objetos.PROPS or (seated and t in ("table", "chair")):
            continue
        src = p if isinstance(p, dict) else {}
        q = {"type": t, "front": src.get("front") is True, "flip": src.get("flip") is True}
        if isinstance(src.get("color"), (list, tuple)) and len(src["color"]) >= 3 and \
                all(_num(c) is not None for c in src["color"][:3]):
            q["color"] = tuple(int(_num(c)) for c in src["color"][:3])
        sc_ = _num(src.get("scale"))
        q["scale"] = max(0.4, min(2.0, sc_)) if sc_ else 1.0
        x = _num(src.get("x"))
        if x is None:
            # free side of the frame: right first, then left, away from the actors
            x = [1.0, -1.0, 0.45, -0.45][len(props) % 4] if actors else [0.0, -0.8, 0.8, 0.4][len(props) % 4]
        q["x"] = max(-1.6, min(1.6, x))
        props.append(q)
    b["props"] = props[:2]
    lab = b.get("label")
    if isinstance(lab, (str, int, float)) and not isinstance(lab, bool):
        lab = {"text": str(lab)}
    if isinstance(lab, dict) and isinstance(lab.get("text"), (str, int, float)) and str(lab["text"]).strip():
        st = _s(lab.get("style"))
        txt = str(lab["text"]).strip().upper()[:28]
        b["label"] = {"text": txt, "style": st if st in LABEL_STYLES else ("money" if "$" in txt else "yellow")}
    else:
        b["label"] = None
    fx = []
    for f in _list(b.get("fx")):
        f = _s(f)
        if f in FX and f not in fx:
            fx.append(f)
    b["fx"] = fx[:3]
    b["foreground"] = b.get("foreground") is not False
    return b


# ---------------------------------------------------------------- effects (world space, around the focus head)
def _fx_question(g, hx, hy, r, ch="?"):
    g.text(ch, hx + r * 1.25, hy - r * 0.9, r * 1.5, (252, 212, 60), ow=r * 0.16, ink=INK)


def _fx_idea(g, hx, hy, r):
    cx, cy = hx + r * 0.2, hy - r * 2.0
    g.glow(cx, cy, r * 1.3, (255, 240, 150), 200)
    g.oval(cx, cy, r * 0.42, r * 0.44, (255, 226, 90), ow=6, ink=INK)
    g.rect(cx - r * 0.2, cy + r * 0.36, r * 0.4, r * 0.26, (170, 176, 190), r=5, ow=5, ink=INK)
    for a in range(-150, -20, 32):
        ra = math.radians(a)
        g.line([(cx + math.cos(ra) * r * 0.66, cy + math.sin(ra) * r * 0.66),
                (cx + math.cos(ra) * r * 0.92, cy + math.sin(ra) * r * 0.92)], 7, INK)


def _fx_hearts(g, hx, hy, r):
    for dx, dy, s in ((1.2, -1.0, 0.5), (1.75, -1.6, 0.36), (-1.3, -1.3, 0.4)):
        x, y, k = hx + dx * r, hy + dy * r, s * r
        p = skia.Path()
        p.moveTo(x, y + k * 0.7)
        p.cubicTo(x - k * 1.3, y - k * 0.2, x - k * 0.5, y - k * 1.0, x, y - k * 0.3)
        p.cubicTo(x + k * 0.5, y - k * 1.0, x + k * 1.3, y - k * 0.2, x, y + k * 0.7)
        g.path(p, (240, 80, 110), ow=5, ink=INK)


def _fx_zzz(g, hx, hy, r):
    for i, s in enumerate((0.5, 0.68, 0.9)):
        g.text("Z", hx + r * (1.0 + i * 0.5), hy - r * (0.8 + i * 0.62), r * s, WHITE, ow=r * 0.1, ink=INK)


def _fx_storm(g, hx, hy, r):
    cx, cy = hx - r * 0.1, hy - r * 2.25
    p = skia.Path()
    for dx, dy, rr in ((-0.8, 0.1, 0.5), (-0.25, -0.2, 0.66), (0.4, -0.08, 0.58), (0.9, 0.16, 0.4), (0.1, 0.2, 0.6)):
        p.addCircle(cx + dx * r, cy + dy * r, rr * r)
    g.c.drawPath(p, stroke_paint(INK, 11))
    g.c.drawPath(p, fill_paint((112, 120, 140)))
    g.poly([(cx + r * 0.1, cy + r * 0.6), (cx - r * 0.2, cy + r * 1.05), (cx + r * 0.04, cy + r * 1.05),
            (cx - r * 0.14, cy + r * 1.45), (cx + r * 0.36, cy + r * 0.9), (cx + r * 0.12, cy + r * 0.9),
            (cx + r * 0.34, cy + r * 0.6)], (252, 212, 60), ow=5, ink=INK)


def _fx_sparkle(g, hx, hy, r):
    for dx, dy, s in ((-1.5, -1.0, 0.34), (1.5, -1.3, 0.44), (1.9, -0.2, 0.26), (-1.8, 0.1, 0.24)):
        x, y, k = hx + dx * r, hy + dy * r, s * r
        p = skia.Path()
        p.moveTo(x, y - k)
        p.quadTo(x + k * 0.16, y - k * 0.16, x + k, y)
        p.quadTo(x + k * 0.16, y + k * 0.16, x, y + k)
        p.quadTo(x - k * 0.16, y + k * 0.16, x - k, y)
        p.quadTo(x - k * 0.16, y - k * 0.16, x, y - k)
        g.path(p, (255, 236, 120), ow=4.5, ink=INK)


def _fx_arrow(g, hx, hy, r, up=True):
    cc = (60, 190, 104) if up else (226, 66, 60)
    x, y = hx + r * 2.3, hy - r * 0.2
    d = -1 if up else 1
    g.poly([(x, y + d * r * 1.5), (x - r * 0.8, y + d * r * 0.5), (x - r * 0.34, y + d * r * 0.5),
            (x - r * 0.34, y - d * r * 1.3), (x + r * 0.34, y - d * r * 1.3), (x + r * 0.34, y + d * r * 0.5),
            (x + r * 0.8, y + d * r * 0.5)], cc, ow=8, ink=INK)


FX = {
    "question": _fx_question, "exclaim": lambda g, x, y, r: _fx_question(g, x, y, r, "!"),
    "idea": _fx_idea, "hearts": _fx_hearts, "zzz": _fx_zzz, "storm": _fx_storm, "sparkle": _fx_sparkle,
    "arrow_up": lambda g, x, y, r: _fx_arrow(g, x, y, r, True),
    "arrow_down": lambda g, x, y, r: _fx_arrow(g, x, y, r, False),
    "money_rain": None, "shine": None,
}


def _money_rain(canvas, W, H, seed):
    import random
    rnd = random.Random(seed)
    g = G(canvas, ow=4, ink=INK)
    u = min(W, H) / 1080.0
    for _ in range(int(16 * (W * H) / (1080 * 1920.0)) + 10):
        x, y = rnd.uniform(0, W), rnd.uniform(-0.02 * H, 0.86 * H)
        canvas.save()
        canvas.translate(x, y)
        canvas.rotate(rnd.uniform(-40, 40))
        s = rnd.uniform(0.7, 1.15) * u
        if rnd.random() < 0.68:
            g.rect(-46 * s, -24 * s, 92 * s, 48 * s, (96, 196, 118), r=6 * s, ow=4.5 * u, ink=INK)
            g.oval(0, 0, 13 * s, 13 * s, (170, 230, 180), ow=3 * u, ink=(40, 110, 60))
        else:
            g.oval(0, 0, 24 * s, 24 * s, (250, 204, 70), ow=4.5 * u, ink=INK)
            g.oval(0, 0, 14 * s, 14 * s, None, ow=3 * u, ink=(170, 124, 30))
        canvas.restore()


def _foreground(canvas, W, H, scene, time, seed):
    """Out-of-focus leaves in one corner, in front of everything: reads as depth, like a camera lens.
    Indoors they rise from a bottom corner, outdoors they hang from a top corner. Clear of captions."""
    import hashlib
    h = int(hashlib.md5(("%s%d" % (scene, seed)).encode()).hexdigest(), 16)
    if h % 4 == 3:
        return                      # not on every still: avoids a template look
    u = min(W, H) / 1080.0
    left = (h >> 3) % 2 == 0
    outdoor = scene in cenas.OUTDOOR
    night = time == "night"
    base = (38, 92, 70) if not night else (22, 52, 66)
    ox = (-0.02 * W) if left else (1.02 * W)
    oy = (-0.03 * H) if outdoor else (1.04 * H)
    d = 1 if left else -1
    v = 1 if outdoor else -1
    canvas.saveLayer(None, skia.Paint(ImageFilter=skia.ImageFilters.Blur(7 * u, 7 * u, skia.TileMode.kDecal)))
    g = G(canvas, ow=0)
    fans = ((12, 430), (30, 500), (50, 470), (70, 380), (86, 300)) if not outdoor else \
        ((8, 380), (26, 470), (46, 430), (66, 360), (84, 280))
    for i, (ang, ln) in enumerate(fans):
        ra = math.radians(ang)
        ln *= u * (0.86 + ((h >> (5 + i)) % 5) * 0.06)
        tx, ty = ox + d * math.cos(ra) * ln, oy + v * math.sin(ra) * ln
        mx, my = (ox + tx) / 2, (oy + ty) / 2
        nx, ny = -(ty - oy) / ln * 74 * u, (tx - ox) / ln * 74 * u
        p = skia.Path()
        p.moveTo(ox, oy)
        p.quadTo(mx + nx, my + ny, tx, ty)
        p.quadTo(mx - nx, my - ny, ox, oy)
        cc = base if i % 2 else tuple(min(255, int(c * 1.22)) for c in base)
        canvas.drawPath(p, fill_paint(cc, 236))
        canvas.drawPath(p, stroke_paint((16, 40, 34), 5 * u, 150))
    canvas.restore()


def _label(canvas, W, H, lab, cx, cy):
    from . import draw as _draw, estilos
    g = G(canvas, ow=0, ink=INK)
    u = min(W, H) / 1080.0
    bg, fg, edge = estilos.rotulo_cores(lab["style"], LABEL_STYLES[lab["style"]])
    keep = _draw._FONT
    _draw._FONT = estilos.typeface_rotulo() or keep
    try:
        _label_draw(canvas, g, u, W, H, lab, cx, cy, bg, fg, edge)
    finally:
        _draw._FONT = keep


def _label_draw(canvas, g, u, W, H, lab, cx, cy, bg, fg, edge):
    size = 128 * u
    txt = lab["text"]
    maxw = (W * 0.8) if W < H else W * 0.38
    while text_width(txt, size) > maxw - 90 * u and size > 40 * u:
        size *= 0.94
    tw = text_width(txt, size)
    bw, bh = tw + 92 * u, size * 1.42
    canvas.save()
    canvas.translate(cx, cy)
    canvas.rotate(-3)
    g.shadow(0, bh * 0.16, bw * 0.52, bh * 0.5, 90, 16 * u)
    g.rect(-bw / 2, -bh / 2, bw, bh, bg, r=26 * u, ow=9 * u, ink=edge)
    g.rect(-bw / 2 + 12 * u, -bh / 2 + 12 * u, bw - 24 * u, bh * 0.34, WHITE, r=16 * u, ow=0, a=26)
    from . import draw as _draw
    cap = skia.Font(_draw.typeface(), size).getMetrics().fCapHeight
    base = size * 0.385 if not cap or _draw._FONT is None else cap / 2
    g.text(txt, 0, base, size, fg, ow=0)
    canvas.restore()


def render(beat, W, H, characters=None, seed=0):
    """Return a skia.Image of the beat at WxH."""
    b = normalize(beat)
    land = W >= H
    base = (W / 1920.0) if land else (W / 740.0)
    span = 520.0 if land else 310.0
    gy = cenas.GROUND
    actors = b["actors"]
    for a in actors:
        a["look"] = _look(a["name"], a, characters)
        a["wx"] = a["x"] * span
        sk = skeleton(a["pose"])
        sc = ACTOR_SCALE * float(a["look"].get("scale", 1.0))
        a["sc"] = sc
        a["hx"] = a["wx"] + sk["head"][0] * sc * a["facing"]
        a["hy"] = gy + sk["head"][1] * sc
    focus = None
    for a in actors:
        if b.get("focus") and str(b["focus"]).lower() == str(a["name"]).lower():
            focus = a
    if focus is None and actors:
        focus = actors[0]

    # ---- camera
    framing = b["framing"] if actors else "wide"
    k = {"wide": 1.0, "medium": 1.5, "close": 2.1}[framing]
    lab = b["label"]
    side_label = bool(lab) and land and framing != "wide" and len(actors) == 1
    if framing == "wide" or not actors:
        fx = sum(a["wx"] for a in actors) / len(actors) if actors else 0.0
        wy, sy = cenas.FLOOR, (0.69 if land else 0.685)
    else:
        group = [focus] if framing == "close" else actors
        fx = sum(a["hx"] for a in group) / len(group)
        reach = max(abs(a["hx"] - fx) for a in group) + 150
        k = min(k, (W / base / 2.0) / reach) if len(group) > 1 else k
        k = max(k, 1.0)
        hy = sum(a["hy"] for a in group) / len(group)
        if framing == "close":
            wy, sy = hy, (0.47 if land else 0.4)
            fx += focus["facing"] * 30
        else:
            wy, sy = hy + 120, (0.5 if land else 0.43)
    s = base * k
    sx = 0.5
    if side_label:
        sx = 0.33 if focus["facing"] > 0 else 0.67
    if b.get("anchor") in ("left", "right") and focus:
        sx = 0.3 if b["anchor"] == "left" else 0.7
    tx, ty = W * sx - fx * s, H * sy - wy * s
    if lab and not side_label and actors:
        # keep heads (and raised hands) clear of the label at the top
        tops = []
        for a in actors:
            up = 2.0 if a["pose"] in ("cheer", "celebrate", "point_up", "wave", "open") else 1.45
            if any(f in b["fx"] for f in ("idea", "storm")) and a is focus:
                up = 3.0
            tops.append(ty + (a["hy"] - 88 * a["sc"] * up) * s)
        need = H * (0.25 if land else 0.23) - min(tops)
        if need > 0:
            ty += min(need, H * 0.16)

    surf = skia.Surface(W, H)
    canvas = surf.getCanvas()

    def world(c):
        c.save()
        c.translate(tx, ty)
        c.scale(s, s)

    # ---- background layer (optionally soft, to push the characters forward)
    bgs = skia.Surface(W, H)
    bc = bgs.getCanvas()
    bc.clear(col((240, 236, 226)))
    world(bc)
    g = cenas.draw_scene(bc, b["scene"], b["time"])
    gp = G(bc, ow=5, ink=INK)
    for p in b["props"]:
        if not p.get("front"):
            px = float(p["x"]) * span * 1.25
            objetos.PROPS[p["type"]](gp, px, gy - 30, float(p.get("scale", 1.0)), p)
    bc.restore()
    if b["time"] == "night":
        bc.drawRect(skia.Rect.MakeWH(W, H), fill_paint((16, 24, 80), 70 if b["scene"] not in cenas.OUTDOOR else 30))
    elif b["time"] == "sunset":
        bc.drawRect(skia.Rect.MakeWH(W, H), fill_paint((255, 150, 80), 34))
    bc.drawRect(skia.Rect.MakeWH(W, H), fill_paint(WHITE, 22))
    img = bgs.makeImageSnapshot()
    if framing != "wide":
        sig = (2.2 if framing == "medium" else 4.5) * W / (1920.0 if land else 1080.0)
        canvas.drawImage(img, 0, 0, skia.SamplingOptions(),
                         skia.Paint(ImageFilter=skia.ImageFilters.Blur(sig, sig, skia.TileMode.kClamp)))
    else:
        canvas.drawImage(img, 0, 0)

    if "shine" in b["fx"] and focus:
        cx, cy = tx + focus["hx"] * s, ty + focus["hy"] * s
        for i in range(16):
            a0 = math.radians(i * 22.5 + 6)
            p = skia.Path()
            p.moveTo(cx, cy)
            p.lineTo(cx + math.cos(a0) * W * 2, cy + math.sin(a0) * W * 2)
            p.lineTo(cx + math.cos(a0 + 0.17) * W * 2, cy + math.sin(a0 + 0.17) * W * 2)
            p.close()
            canvas.drawPath(p, fill_paint((255, 246, 190), 60))
    if "money_rain" in b["fx"]:
        _money_rain(canvas, W, H, seed + len(actors))

    # ---- characters
    world(canvas)
    gw = G(canvas, ow=5, ink=INK)
    order = sorted(actors, key=lambda a: (a is focus, a["wx"]))
    for a in order:
        if POSES[a["pose"]].get("sit") and a.get("seat") != "none":
            objetos.chair(gw, a["wx"] - 30 * a["facing"], gy, a["sc"] * 1.0, facing=a["facing"])
    for a in order:
        draw_actor(canvas, a["wx"], gy, a["look"], a["pose"], a["expr"], a["facing"], ACTOR_SCALE,
                   item=a["item"], draw_item=objetos.draw_item)
        if a["pose"] == "type":
            objetos.table(gw, a["wx"] + 150 * a["facing"], gy, 1.0, w=260)
            canvas.save()
            canvas.translate(a["wx"] + 140 * a["facing"], gy - 214)
            canvas.scale(a["facing"], 1)
            objetos.draw_item(canvas, "laptop")
            canvas.restore()
    for p in b["props"]:
        if p.get("front"):
            objetos.PROPS[p["type"]](gw, float(p["x"]) * span * 1.25, gy + 70, float(p.get("scale", 1.0)), p)
    if focus:
        r = 88 * focus["sc"]
        for f in b["fx"]:
            if FX.get(f):
                FX[f](gw, focus["hx"], focus["hy"], r)
    canvas.restore()

    if not b.get("anchor") and not side_label and b["scene"] != "studio" and b.get("foreground", True):
        _foreground(canvas, W, H, b["scene"], b["time"], seed)

    # ---- finish: vignette + label
    sh = skia.GradientShader.MakeRadial(center=(W / 2, H * 0.46), radius=math.hypot(W, H) * 0.62,
                                        colors=[col((0, 0, 20), 0), col((0, 0, 20), 0), col((0, 0, 20), 86)],
                                        positions=[0.0, 0.62, 1.0])
    canvas.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Shader=sh))
    # rodízio de estilos a cada 3 dias (traco/estilos.py; traco = sem mudança). O rótulo é desenhado por cima da
    # imagem já repintada, com cores e fonte do próprio estilo, para continuar legível.
    from . import estilos
    after = estilos.rotulo_depois()
    if after:
        img = estilos.finish_skia(surf.makeImageSnapshot(), seed)
        surf = skia.Surface(W, H)
        canvas = surf.getCanvas()
        canvas.drawImage(img, 0, 0)
    if lab:
        if side_label:
            _label(canvas, W, H, lab, W * (0.69 if sx < 0.5 else 0.31), H * 0.36)
        else:
            _label(canvas, W, H, lab, W / 2, H * (0.15 if land else 0.165))
    if after:
        return surf.makeImageSnapshot()
    return estilos.finish_skia(surf.makeImageSnapshot(), seed)


def render_beat(beat, out_base, characters=None, sizes=SIZES, quality=92, seed=0):
    """Write the beat in every size. Returns {"v": path, "h": path}."""
    os.makedirs(os.path.dirname(os.path.abspath(out_base)) or ".", exist_ok=True)
    out = {}
    for tag, W, H in sizes:
        img = render(beat, W, H, characters, seed)
        path = "%s_%s.jpg" % (out_base, tag)
        img.save(path, skia.kJPEG, quality)
        out[tag] = path
    return out


def render_still(beat, path, W=1920, H=1080, characters=None, seed=0):
    """Single still at an explicit size (png or jpg by extension)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    img = render(beat, W, H, characters, seed)
    if path.lower().endswith(".png"):
        img.save(path, skia.kPNG)
    else:
        img.save(path, skia.kJPEG, 92)
    return path
