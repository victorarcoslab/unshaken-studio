"""Cenas 3D grátis com o Blender (pacote `bpy` do PyPI, render Cycles na CPU), no estilo da referência:
cenários 3D estilizados e iluminados + personagens cartoon 2D (cartoon.py) recortados por cima, com sombra.

Cada tomada é descrita por uma "spec" estruturada (ver SPEC_DOC). Sem spec, ela é deduzida do texto da cena.
"""
from __future__ import annotations
import math
import random
import re
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

import config as C
from . import cartoon

ENVS = ["apartment", "night_room", "store", "street", "office", "vault", "studio", "kitchen"]
PROPS = ["tv_box", "price_tag", "clock", "phone", "cart", "coins", "cash", "piggy_bank", "chart_up", "chart_down",
         "gift", "house", "car", "laptop", "calendar", "sticky_note", "bubble", "progress_bar", "bag", "lightbulb",
         "trophy", "warning", "card", "safe"]
FRAMINGS = ["wide", "medium", "close", "top_down", "low_angle"]

SPEC_DOC = f"""Each shot may carry a "spec" object that the 3D renderer follows exactly:
{{"env": one of {ENVS}, "time": "day"|"sunset"|"night",
  "characters": [{{"name": <exact name from characters>, "expression": one of {cartoon.EXPRESSIONS},
                  "pose": one of {cartoon.POSES}, "item": null|"phone"|"money"|"note"|"coin"|"bag",
                  "x": -1..1 (left..right), "facing": 1|-1}}]  (0-3 characters),
  "props": [{{"kind": one of {PROPS}, "label": short text or "" (e.g. "$999", "SALE", "-40%"),
             "x": -1..1, "size": 0.5..3 (1 = normal, 3 = giant), "lift": 0..2 (floating height), "color": optional color word}}] (0-4),
  "framing": one of {FRAMINGS}, "focus": "character"|"prop"}}
Use giant props for visual metaphors (a size-3 price tag, a giant clock). Labels are the only text in the image: keep them 1-3 words."""

PALETTE_ENV = {
    "apartment": dict(floor=(0.55, 0.36, 0.22), wall=(0.92, 0.90, 0.86), wall2=(0.55, 0.70, 0.80), trim=(0.95, 0.95, 0.95)),
    "night_room": dict(floor=(0.35, 0.12, 0.16), wall=(0.20, 0.24, 0.48), wall2=(0.16, 0.20, 0.42), trim=(0.55, 0.60, 0.75)),
    "kitchen": dict(floor=(0.85, 0.85, 0.82), wall=(0.95, 0.93, 0.88), wall2=(0.55, 0.78, 0.72), trim=(0.95, 0.95, 0.95)),
    "store": dict(floor=(0.88, 0.88, 0.90), wall=(0.20, 0.28, 0.42), wall2=(0.92, 0.92, 0.94), trim=(0.95, 0.80, 0.20)),
    "office": dict(floor=(0.42, 0.45, 0.52), wall=(0.90, 0.92, 0.95), wall2=(0.30, 0.40, 0.55), trim=(0.95, 0.95, 0.95)),
    "vault": dict(floor=(0.80, 0.76, 0.66), wall=(0.12, 0.16, 0.30), wall2=(0.18, 0.24, 0.40), trim=(0.85, 0.68, 0.25)),
    "studio": dict(floor=(0.80, 0.70, 0.62), wall=(0.62, 0.72, 0.88), wall2=(0.70, 0.62, 0.85), trim=(1, 1, 1)),
    "street": dict(floor=(0.32, 0.33, 0.36), wall=(0.75, 0.45, 0.35), wall2=(0.85, 0.80, 0.70), trim=(0.9, 0.9, 0.85)),
}
COLOR_WORDS = {"red": (0.85, 0.2, 0.2), "green": (0.25, 0.7, 0.35), "blue": (0.2, 0.45, 0.85), "gold": (0.95, 0.72, 0.2),
               "yellow": (0.98, 0.85, 0.25), "pink": (0.95, 0.5, 0.65), "purple": (0.55, 0.35, 0.8), "orange": (0.95, 0.5, 0.15),
               "white": (0.95, 0.95, 0.95), "black": (0.1, 0.1, 0.12), "grey": (0.6, 0.6, 0.65)}


# ---------------------------------------------------------------- variação visual por vídeo
# Para o canal nunca parecer feito em série (política do YouTube contra conteúdo repetitivo), cada vídeo recebe
# uma "variante": paleta, luz e estilo de lente próprios. O video_creator escolhe evitando as últimas usadas.
VARIANTS = {
    "pastel_morning": dict(hue=0.00, sat=0.85, val=1.05, sun_rot=35, tod_bias=None, lens=1.00, sky=(0.62, 0.78, 0.98), accent=(0.62, 0.78, 0.92), wall_tint=(0.98, 0.94, 0.88)),
    "warm_golden":    dict(hue=0.04, sat=1.05, val=1.00, sun_rot=-30, tod_bias="sunset", lens=1.00, sky=(0.98, 0.70, 0.48), accent=(0.90, 0.55, 0.30), wall_tint=(0.99, 0.90, 0.75)),
    "cool_teal":      dict(hue=-0.10, sat=0.95, val=1.00, sun_rot=20, tod_bias=None, lens=0.90, sky=(0.55, 0.82, 0.85), accent=(0.25, 0.62, 0.62), wall_tint=(0.88, 0.96, 0.96)),
    "candy_pop":      dict(hue=0.12, sat=1.20, val=1.02, sun_rot=-15, tod_bias=None, lens=1.10, sky=(0.85, 0.72, 0.98), accent=(0.95, 0.45, 0.65), wall_tint=(0.98, 0.90, 0.96)),
    "night_neon":     dict(hue=0.55, sat=1.10, val=0.85, sun_rot=40, tod_bias="night", lens=0.95, sky=(0.10, 0.10, 0.28), accent=(0.45, 0.25, 0.75), wall_tint=(0.30, 0.32, 0.55)),
    "earthy_cozy":    dict(hue=0.07, sat=0.80, val=0.95, sun_rot=-40, tod_bias=None, lens=1.05, sky=(0.80, 0.78, 0.68), accent=(0.55, 0.42, 0.30), wall_tint=(0.93, 0.88, 0.80)),
    "mint_fresh":     dict(hue=-0.22, sat=0.90, val=1.05, sun_rot=10, tod_bias=None, lens=0.95, sky=(0.70, 0.92, 0.82), accent=(0.45, 0.80, 0.62), wall_tint=(0.94, 0.99, 0.95)),
    "bold_primary":   dict(hue=0.00, sat=1.30, val=1.00, sun_rot=-25, tod_bias=None, lens=1.15, sky=(0.45, 0.65, 0.98), accent=(0.20, 0.40, 0.90), wall_tint=(0.99, 0.97, 0.90)),
}
_VAR = dict(VARIANTS["pastel_morning"])


def set_variant(name: str | None):
    global _VAR
    _VAR = dict(VARIANTS.get(name or "", VARIANTS["pastel_morning"]))


def vc(rgb):
    """Aplica a variante a uma cor de cenário (gira o matiz, ajusta saturação e brilho)."""
    import colorsys
    h, s_, v = colorsys.rgb_to_hsv(*rgb)
    h = (h + _VAR["hue"]) % 1.0
    s_ = min(1.0, s_ * _VAR["sat"]); v = min(1.0, v * _VAR["val"])
    return colorsys.hsv_to_rgb(h, s_, v)


# ---------------------------------------------------------------- spec a partir de texto livre
def spec_from_text(scene: str, characters: list[dict], rng: random.Random) -> dict:
    t = scene.lower()
    env = "studio"
    for keys, e in [(("aisle", "store", "shop", "checkout", "mall", "cart", "shelf"), "store"),
                    (("street", "city", "sidewalk", "road", "outside", "snow", "town"), "street"),
                    (("bank", "vault", "gold bar", "safe"), "vault"),
                    (("office", "desk", "meeting", "boss", "laptop", "computer"), "office"),
                    (("kitchen", "fridge", "coffee"), "kitchen"),
                    (("night", "dark", "bed", "midnight"), "night_room"),
                    (("couch", "apartment", "home", "room", "sofa", "living"), "apartment")]:
        if any(k in t for k in keys):
            env = e; break
    tod = "night" if any(k in t for k in ("night", "dark", "midnight")) else ("sunset" if "sunset" in t or "evening" in t else "day")
    expr = "neutral"
    for keys, e in [(("heart",), "love"), (("grin", "big smile"), "grin"), (("happy", "smil", "cheer", "excited", "proud"), "happy"),
                    (("sweat", "worried", "nervous", "panic", "stress"), "worried"), (("shock", "amazed", "stun", "surpris", "jaw"), "shocked"),
                    (("angry", "furious", "frown", "mad"), "angry"), (("confident", "smirk", "wink", "sly"), "smirk"),
                    (("sad", "cry", "broke", "lost"), "sad"), (("clueless", "confus", "scratch"), "confused"),
                    (("tired", "sleep", "bored"), "sleepy"), (("determined", "focus", "serious"), "determined")]:
        if any(k in t for k in keys):
            expr = e; break
    pose = "stand"
    for keys, p in [(("point",), "point"), (("wav",), "wave"), (("cheer", "celebrat", "arms up"), "cheer"), (("think", "chin", "wonder"), "think"),
                    (("shrug",), "shrug"), (("hold", "grab", "carry", "hug"), "hold"), (("facepalm", "head in hand"), "facepalm"),
                    (("walk", "running", "stroll"), "walk"), (("sit", "couch", "sofa", "chair"), "sit")]:
        if any(k in t for k in keys):
            pose = p; break
    item = "phone" if "phone" in t else ("money" if "cash" in t or "bill" in t else ("note" if "note" in t else None))
    chars = []
    names = [c.get("name", "") for c in characters]
    present = [n for n in names if n and n.split(",")[0].split()[0].lower() in t]
    people = [n for n in names if not any(w in n.lower() for w in ("store", "bank", "building", "company"))]
    if not present and people:
        present = [people[0]]
    for k, n in enumerate(present[:2]):
        chars.append({"name": n, "expression": expr if k == 0 else "smirk", "pose": pose if k == 0 else "stand", "item": item if k == 0 else None,
                      "x": (-0.35 if len(present) > 1 else rng.uniform(-0.25, 0.25)) + k * 0.7, "facing": 1 if k == 0 else -1})
    props = []
    labels = re.findall(r"'([^']{1,14})'", scene) + re.findall(r"(\$[\d,.]+[kKmM]?|\d+%)", scene)
    pk = []
    for keys, kind in [(("price", "tag", "discount", "sticker"), "price_tag"), (("clock", "countdown", "timer", "minute"), "clock"),
                       (("tv",), "tv_box"), (("cart",), "cart"), (("coin",), "coins"), (("cash", "dollar bill", "money stack", "bills"), "cash"),
                       (("piggy",), "piggy_bank"), (("chart", "graph", "stock", "grow"), "chart_up"), (("crash", "drop", "falling", "melting"), "chart_down"),
                       (("gift", "reward", "present"), "gift"), (("house", "home loan", "mortgage"), "house"), (("car",), "car"),
                       (("laptop", "computer"), "laptop"), (("calendar", "march", "month"), "calendar"), (("sticky", "note"), "sticky_note"),
                       (("comment", "bubble"), "bubble"), (("progress",), "progress_bar"), (("bag",), "bag"), (("idea", "bulb"), "lightbulb"),
                       (("trophy", "win"), "trophy"), (("warning", "trap", "danger"), "warning"), (("card", "credit"), "card"), (("safe",), "safe")]:
        if any(re.search(r"\b" + k, t) for k in keys) and kind not in pk:
            pk.append(kind)
    for k, kind in enumerate(pk[:3]):
        giant = any(w in t for w in ("giant", "huge", "big ", "massive"))
        props.append({"kind": kind, "label": labels[k] if k < len(labels) else "", "x": [0.45, -0.45, 0.0][k % 3],
                      "size": 2.4 if giant and k == 0 else 1.0, "lift": 0.0, "color": None})
    framing = "close" if "close" in t else ("wide" if "wide" in t else ("top_down" if "top-down" in t or "top down" in t else "medium"))
    return {"env": env, "time": tod, "characters": chars, "props": props, "framing": framing,
            "focus": "prop" if (not chars and props) else "character"}


# ---------------------------------------------------------------- blocos do Blender
def _reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = C.BLENDER_SAMPLES
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 1
    sc.cycles.transparent_max_bounces = 8
    sc.render.resolution_x = int(C.WIDTH * C.OVERSCAN)
    sc.render.resolution_y = int(C.HEIGHT * C.OVERSCAN)
    sc.render.resolution_percentage = C.BLENDER_RES_PERCENT
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = -0.15
    sc.render.image_settings.file_format = "PNG"
    return sc


_MATS = {}


def mat(color, rough=0.6, metal=0.0, emit=0.0, name=None):
    key = (tuple(round(c, 3) for c in color), rough, metal, emit)
    if key in _MATS and _MATS[key].name in bpy.data.materials:
        return _MATS[key]
    m = bpy.data.materials.new(name or "m")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    _MATS[key] = m
    return m


def box(loc, size, color, bevel=0.04, **kw):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        mod = o.modifiers.new("b", "BEVEL"); mod.width = bevel; mod.segments = 3
    o.data.materials.append(mat(color, **kw))
    return o


def cyl(loc, r, depth, color, rot=(0, 0, 0), verts=48, **kw):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, location=loc, rotation=rot, vertices=verts)
    o = bpy.context.object
    mod = o.modifiers.new("b", "BEVEL"); mod.width = min(r, depth) * 0.08; mod.segments = 3
    bpy.ops.object.shade_smooth()
    o.data.materials.append(mat(color, **kw))
    return o


def sphere(loc, r, color, scale=(1, 1, 1), **kw):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=48, ring_count=24)
    o = bpy.context.object
    o.scale = scale
    bpy.ops.object.shade_smooth()
    o.data.materials.append(mat(color, **kw))
    return o


def text(body, loc, size, color=(0.1, 0.1, 0.1), rot=(math.pi / 2, 0, 0), extrude=0.02, emit=0.0):
    bpy.ops.object.text_add(location=loc, rotation=rot)
    o = bpy.context.object
    o.data.body = body
    o.data.size = size
    o.data.align_x = "CENTER"; o.data.align_y = "CENTER"
    o.data.extrude = extrude
    try:
        o.data.font = bpy.data.fonts.load(str(C.FONTS_DIR / "Montserrat-Black.ttf"), check_existing=True)
    except Exception:  # noqa: BLE001
        pass
    o.data.materials.append(mat(color, emit=emit))
    return o


def billboard(img_path: Path, loc, height, name="char"):
    """Plano com o personagem 2D: cores chapadas (emissão) + recorte por alfa, projeta sombra no cenário."""
    img = bpy.data.images.load(str(img_path))
    w, h = img.size
    bpy.ops.mesh.primitive_plane_add(size=1, location=(loc[0], loc[1], loc[2] + height / 2), rotation=(math.pi / 2, 0, 0))
    o = bpy.context.object
    o.name = name
    o.scale = (height * w / h, height, 1)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; tex.interpolation = "Cubic"
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = 1.0
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(tex.outputs["Alpha"], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    o.data.materials.append(m)
    return o


# ---------------------------------------------------------------- cenários
def build_env(env: str, tod: str, rng: random.Random):
    P = {k: vc(v) for k, v in PALETTE_ENV.get(env, PALETTE_ENV["studio"]).items()}
    if env not in ("street", "vault"):        # a variante pinta a parede lateral/barrado e tinge a parede do fundo
        P["wall2"] = _VAR["accent"]
        P["wall"] = tuple(0.7 * a + 0.3 * b for a, b in zip(P["wall"], _VAR["wall_tint"]))
    sc = bpy.context.scene
    world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    sky = _VAR["sky"] if (tod == "day" or tod == _VAR["tod_bias"]) else {"day": (0.55, 0.72, 0.95), "sunset": (0.95, 0.62, 0.45), "night": (0.08, 0.10, 0.25)}[tod]
    bg.inputs[0].default_value = (*sky, 1); bg.inputs[1].default_value = (0.9 if tod != "night" else 0.5) if env == "street" else 0.35
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(55), math.radians(18), math.radians(_VAR["sun_rot"] + rng.uniform(-20, 20))))
    sun = bpy.context.object.data
    sun.energy = {"day": 2.6, "sunset": 2.0, "night": 0.5}[tod]
    sun.color = {"day": (1, 0.95, 0.85), "sunset": (1, 0.7, 0.45), "night": (0.6, 0.7, 1.0)}[tod]
    sun.angle = math.radians(4)
    if env == "street":
        box((0, 4, -0.05), (40, 40, 0.1), P["floor"], bevel=0)                    # rua
        for sx in (-1, 1):
            box((sx * 4.2, 4, 0.05), (3, 40, 0.2), (0.78, 0.76, 0.72), bevel=0.02)   # calçadas
            for k in range(6):
                hgt = rng.uniform(4, 9); col = rng.choice([(0.78, 0.42, 0.32), (0.85, 0.80, 0.70), (0.55, 0.62, 0.75), (0.90, 0.72, 0.55)])
                y = 2 + k * 4.2
                box((sx * 8, y, hgt / 2), (5, 3.9, hgt), col, bevel=0.05)
                for fy in range(int(hgt // 1.4)):
                    for fx in (-1, 0, 1):
                        box((sx * 5.45, y + fx * 1.1, 1.2 + fy * 1.4), (0.08, 0.6, 0.8), (0.75, 0.85, 0.95) if tod != "night" else (1, 0.85, 0.5),
                            bevel=0, emit=0 if tod != "night" else 1.5, rough=0.2)
            for k in range(4):   # árvores
                y = 1 + k * 6
                cyl((sx * 3.3, y, 1.0), 0.09, 2.0, (0.35, 0.22, 0.14))
                sphere((sx * 3.3, y, 2.4), 0.9, (0.35, 0.62, 0.30) if tod != "night" else (0.15, 0.3, 0.2), scale=(1, 1, 0.9))
        for k in range(8):
            box((0, k * 4, 0.01), (0.15, 1.6, 0.02), (0.95, 0.9, 0.6), bevel=0)
        return
    # interiores: chão + parede do fundo + parede lateral (canto, como a cela da referência)
    box((0, 3, -0.05), (16, 16, 0.1), P["floor"], bevel=0, rough=0.45)
    if env != "studio":
        box((0, 3, 6.05), (16, 16, 0.1), (0.95, 0.95, 0.95), bevel=0)                 # teto: a luz entra pela janela
        bpy.ops.object.light_add(type="AREA", location=(0, 1.5, 5.8)); a = bpy.context.object.data
        a.energy = 380 if tod != "night" else 90; a.size = 7; a.color = (1, 0.97, 0.92) if tod != "night" else (0.6, 0.65, 1)
    box((0, 6, 3), (16, 0.2, 6), P["wall"], bevel=0)
    side = rng.choice([-1, 1])
    box((side * 4.6, 3, 3), (0.2, 16, 6), P["wall2"], bevel=0)
    box((0, 5.88, 0.6), (16, 0.06, 1.2), P["wall2"], bevel=0)                       # barrado
    box((0, 5.85, 1.22), (16, 0.08, 0.06), P["trim"], bevel=0)
    # janela com luz entrando
    wx = -side * rng.uniform(0.8, 2.6)
    if env not in ("vault", "studio"):
        box((wx, 5.86, 3.3), (1.1, 0.06, 2.0), (1, 0.98, 0.92) if tod != "night" else (0.4, 0.5, 0.9), bevel=0, emit=2.5 if tod != "night" else 0.8)
        box((wx, 5.84, 3.3), (1.25, 0.1, 2.15), P["trim"], bevel=0.01)
        bpy.ops.object.light_add(type="AREA", location=(wx, 5.4, 3.3), rotation=(math.radians(-70), 0, 0))
        a = bpy.context.object.data; a.energy = 160 if tod != "night" else 50; a.size = 1.2
        a.color = (1, 0.92, 0.75) if tod != "night" else (0.55, 0.65, 1)
    if env in ("night_room", "apartment"):
        cy0 = 4.6
        box((-side * 1.0, cy0, 0.45), (3.2, 1.1, 0.5), rng.choice([(0.35, 0.5, 0.75), (0.8, 0.45, 0.35), (0.45, 0.6, 0.45)]), bevel=0.12)
        box((-side * 1.0, cy0 + 0.45, 1.0), (3.2, 0.3, 0.9), (0.30, 0.44, 0.68), bevel=0.12)
        box((-side * 1.0, cy0 - 1.4, 0.35), (1.6, 0.8, 0.08), (0.55, 0.36, 0.22), bevel=0.02)
        cyl((side * 3.2, 4.8, 0.35), 0.3, 0.7, (0.85, 0.5, 0.35))
        sphere((side * 3.2, 4.8, 1.1), 0.55, (0.3, 0.6, 0.35))
        if env == "night_room":
            bpy.ops.object.light_add(type="POINT", location=(side * 2.5, 3.0, 2.2))
            l = bpy.context.object.data; l.energy = 250; l.color = (1, 0.7, 0.4); l.shadow_soft_size = 0.5
    elif env == "kitchen":
        box((0, 5.4, 0.5), (8, 1.0, 1.0), (0.95, 0.95, 0.95), bevel=0.03)
        box((0, 5.4, 1.03), (8.1, 1.05, 0.06), (0.35, 0.35, 0.4), bevel=0.01)
        box((-side * 3.2, 5.3, 1.6), (1.4, 1.0, 3.2), (0.85, 0.88, 0.92), bevel=0.06)
    elif env == "store":
        for sx in (-1, 1):
            for k in range(4):
                y = 0.5 + k * 2.2
                box((sx * 3.6, y, 1.4), (1.0, 2.0, 2.8), (0.85, 0.86, 0.9), bevel=0.02)
                for lvl in range(4):
                    for j in range(5):
                        col = rng.choice([(0.9, 0.3, 0.3), (0.3, 0.6, 0.9), (0.95, 0.8, 0.25), (0.4, 0.75, 0.45), (0.9, 0.5, 0.75), (0.95, 0.6, 0.2)])
                        box((sx * 3.15, y - 0.8 + j * 0.4, 0.45 + lvl * 0.65), (0.3, 0.32, rng.uniform(0.3, 0.5)), col, bevel=0.015)
        for k in range(5):
            box((0, k * 2.5, 5.95), (1.6, 0.4, 0.05), (1, 1, 1), bevel=0, emit=2)
        bpy.ops.object.light_add(type="AREA", location=(0, 2, 5.7)); a = bpy.context.object.data; a.energy = 250; a.size = 6
        box((0, 3, 0.002), (2.2, 12, 0.004), (0.95, 0.85, 0.2), bevel=0)
    elif env == "office":
        box((side * 1.5, 4.2, 0.75), (2.6, 1.2, 0.08), (0.55, 0.38, 0.25), bevel=0.02)
        for sx in (-1, 1):
            box((side * 1.5 + sx * 1.2, 4.2, 0.37), (0.08, 1.1, 0.74), (0.3, 0.3, 0.35), bevel=0.01)
        box((side * 1.5, 4.5, 1.25), (1.1, 0.06, 0.7), (0.15, 0.15, 0.2), bevel=0.01)
        box((side * 1.5, 4.46, 1.25), (1.0, 0.02, 0.6), (0.5, 0.75, 1), bevel=0, emit=1.2)
        cyl((-side * 3.0, 5.0, 0.4), 0.28, 0.8, (0.9, 0.9, 0.9)); sphere((-side * 3.0, 5.0, 1.25), 0.6, (0.3, 0.6, 0.35))
    elif env == "vault":
        cyl((0, 5.85, 3.0), 2.4, 0.4, (0.85, 0.68, 0.25), rot=(math.pi / 2, 0, 0), metal=0.8, rough=0.3)
        cyl((0, 5.6, 3.0), 1.9, 0.2, (0.95, 0.78, 0.35), rot=(math.pi / 2, 0, 0), metal=0.8, rough=0.25)
        for k in range(6):
            a = k * math.pi / 3
            box((math.cos(a) * 0.6, 5.45, 3 + math.sin(a) * 0.6), (1.2, 0.08, 0.1), (0.75, 0.75, 0.8), metal=0.9, rough=0.3)
        for sx in (-1, 1):
            for j in range(3):
                for i in range(3 - j):
                    box((sx * 3.0 + (i - (2 - j) / 2) * 0.55, 4.6, 0.12 + j * 0.2), (0.5, 0.9, 0.2), (0.98, 0.78, 0.25), metal=0.9, rough=0.25, bevel=0.03)
    elif env == "studio":
        bpy.ops.object.light_add(type="AREA", location=(-3, -2, 5)); a = bpy.context.object.data; a.energy = 220; a.size = 5


# ---------------------------------------------------------------- objetos
def build_prop(p: dict, base: Vector, rng: random.Random):
    k = p.get("kind"); s = max(0.4, min(float(p.get("size", 1) or 1), 3.2)); lab = (p.get("label") or "")[:14]
    col = COLOR_WORDS.get((p.get("color") or "").lower())
    x, y, z = base.x, base.y, base.z + float(p.get("lift", 0) or 0)

    def S(v):
        return tuple(c * s for c in v)
    if k == "tv_box":
        box((x, y, z + 0.6 * s), S((1.6, 0.4, 1.2)), (0.92, 0.85, 0.7), bevel=0.03)
        box((x, y - 0.21 * s, z + 0.62 * s), S((1.3, 0.02, 0.8)), (0.12, 0.14, 0.2), bevel=0, rough=0.2)
        box((x, y - 0.225 * s, z + 0.62 * s), S((1.2, 0.01, 0.7)), (0.4, 0.6, 1.0), bevel=0, emit=1.0)
    elif k == "price_tag":
        box((x, y, z + 0.6 * s), S((1.1, 0.06, 0.65)), col or (0.98, 0.95, 0.88), bevel=0.04)
        cyl((x - 0.42 * s, y - 0.04 * s, z + 0.6 * s), 0.06 * s, 0.08 * s, (0.3, 0.3, 0.3), rot=(math.pi / 2, 0, 0))
        if lab:
            text(lab, (x + 0.06 * s, y - 0.06 * s, z + 0.6 * s), 0.32 * s, (0.85, 0.15, 0.15))
    elif k == "clock":
        cyl((x, y, z + 0.9 * s), 0.8 * s, 0.2 * s, col or (0.92, 0.3, 0.3), rot=(math.pi / 2, 0, 0))
        cyl((x, y - 0.1 * s, z + 0.9 * s), 0.68 * s, 0.05 * s, (0.98, 0.98, 0.95), rot=(math.pi / 2, 0, 0))
        for i in range(12):
            a = i * math.pi / 6
            box((x + math.sin(a) * 0.56 * s, y - 0.14 * s, z + 0.9 * s + math.cos(a) * 0.56 * s), S((0.04, 0.02, 0.1)), (0.1, 0.1, 0.1), bevel=0)
        hand = box((x, y - 0.16 * s, z + 0.9 * s + 0.22 * s), S((0.05, 0.02, 0.45)), (0.1, 0.1, 0.1), bevel=0)
        hand2 = box((x + 0.15 * s, y - 0.17 * s, z + 0.9 * s), S((0.3, 0.02, 0.04)), (0.1, 0.1, 0.1), bevel=0)
        sphere((x - 0.5 * s, y, z + 1.75 * s), 0.18 * s, (0.95, 0.75, 0.2), metal=0.6); sphere((x + 0.5 * s, y, z + 1.75 * s), 0.18 * s, (0.95, 0.75, 0.2), metal=0.6)
        _ = (hand, hand2)
    elif k == "phone":
        box((x, y, z + 0.8 * s), S((0.8, 0.08, 1.5)), (0.12, 0.12, 0.16), bevel=0.08, rough=0.2)
        box((x, y - 0.05 * s, z + 0.8 * s), S((0.68, 0.01, 1.3)), col or (0.35, 0.75, 0.45), bevel=0, emit=1.2)
        if lab:
            text(lab, (x, y - 0.08 * s, z + 0.85 * s), 0.18 * s, (1, 1, 1), emit=1.5)
    elif k == "cart":
        box((x, y, z + 0.75 * s), S((1.1, 0.7, 0.55)), (0.75, 0.78, 0.82), metal=0.7, rough=0.35, bevel=0.03)
        for dx in (-0.4, 0.4):
            for dy in (-0.25, 0.25):
                cyl((x + dx * s, y + dy * s, z + 0.1 * s), 0.1 * s, 0.06 * s, (0.15, 0.15, 0.15), rot=(0, math.pi / 2, 0))
        for j in range(3):
            box((x + (j - 1) * 0.3 * s, y, z + 1.1 * s), S((0.25, 0.3, 0.3)), rng.choice([(0.9, 0.3, 0.3), (0.3, 0.6, 0.9), (0.95, 0.8, 0.25)]))
    elif k == "coins":
        for j in range(int(5 + 3 * s)):
            for i in range(3):
                cyl((x + (i - 1) * 0.36 * s, y + (i % 2) * 0.1, z + 0.04 * s + j * 0.08 * s * (1 - 0.2 * i)), 0.16 * s, 0.07 * s, (0.98, 0.75, 0.2), metal=0.85, rough=0.3)
    elif k == "cash":
        for j in range(int(4 + 3 * s)):
            box((x + rng.uniform(-0.03, 0.03), y, z + 0.06 * s + j * 0.12 * s), S((0.95, 0.45, 0.1)), (0.45, 0.72, 0.42), bevel=0.01)
            box((x, y, z + 0.06 * s + j * 0.12 * s), S((0.2, 0.47, 0.105)), (0.95, 0.95, 0.88), bevel=0)
    elif k == "piggy_bank":
        sphere((x, y, z + 0.6 * s), 0.55 * s, col or (0.97, 0.6, 0.7), scale=(1.25, 1, 1), rough=0.35)
        cyl((x - 0.68 * s, y, z + 0.62 * s), 0.18 * s, 0.15 * s, (0.95, 0.5, 0.62), rot=(0, math.pi / 2, 0))
        for dx in (-0.35, 0.35):
            cyl((x + dx * s, y, z + 0.12 * s), 0.09 * s, 0.25 * s, (0.95, 0.55, 0.65))
        sphere((x - 0.45 * s, y - 0.38 * s, z + 0.82 * s), 0.06 * s, (0.1, 0.1, 0.1))
    elif k in ("chart_up", "chart_down"):
        vals = [0.3, 0.55, 0.8, 1.2, 1.7] if k == "chart_up" else [1.7, 1.3, 0.9, 0.5, 0.25]
        c = col or ((0.3, 0.75, 0.4) if k == "chart_up" else (0.9, 0.3, 0.3))
        for i, v in enumerate(vals):
            box((x + (i - 2) * 0.32 * s, y, z + v * s / 2), S((0.24, 0.24, v)), c, bevel=0.02)
    elif k == "gift":
        box((x, y, z + 0.4 * s), S((0.8, 0.8, 0.8)), col or (0.85, 0.3, 0.45), bevel=0.03)
        box((x, y, z + 0.4 * s), S((0.16, 0.82, 0.82)), (0.98, 0.85, 0.3), bevel=0.01)
        box((x, y, z + 0.4 * s), S((0.82, 0.16, 0.82)), (0.98, 0.85, 0.3), bevel=0.01)
        sphere((x, y, z + 0.88 * s), 0.14 * s, (0.98, 0.85, 0.3), scale=(1.6, 0.6, 1))
    elif k == "house":
        box((x, y, z + 0.5 * s), S((1.2, 1.0, 1.0)), col or (0.95, 0.88, 0.75))
        bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=1.0 * s, depth=0.7 * s, location=(x, y, z + 1.35 * s), rotation=(0, 0, math.pi / 4))
        bpy.context.object.data.materials.append(mat((0.8, 0.3, 0.25)))
        box((x, y - 0.51 * s, z + 0.3 * s), S((0.28, 0.02, 0.6)), (0.5, 0.32, 0.2), bevel=0)
    elif k == "car":
        box((x, y, z + 0.4 * s), S((1.8, 0.85, 0.45)), col or (0.9, 0.3, 0.3), bevel=0.12, rough=0.3)
        box((x - 0.1 * s, y, z + 0.8 * s), S((1.0, 0.8, 0.4)), col or (0.9, 0.3, 0.3), bevel=0.12, rough=0.3)
        box((x - 0.1 * s, y - 0.41 * s, z + 0.8 * s), S((0.85, 0.01, 0.3)), (0.6, 0.8, 0.95), bevel=0, rough=0.1)
        for dx in (-0.6, 0.6):
            cyl((x + dx * s, y - 0.4 * s, z + 0.2 * s), 0.2 * s, 0.12 * s, (0.1, 0.1, 0.1), rot=(math.pi / 2, 0, 0))
    elif k == "laptop":
        box((x, y, z + 0.03 * s), S((1.0, 0.7, 0.05)), (0.7, 0.72, 0.76), metal=0.6, rough=0.3, bevel=0.01)
        box((x, y + 0.33 * s, z + 0.35 * s), S((1.0, 0.04, 0.65)), (0.7, 0.72, 0.76), metal=0.6, rough=0.3, bevel=0.01)
        box((x, y + 0.31 * s, z + 0.35 * s), S((0.9, 0.01, 0.55)), col or (0.4, 0.65, 1.0), bevel=0, emit=1.2)
    elif k == "calendar":
        box((x, y, z + 0.7 * s), S((1.0, 0.06, 1.2)), (0.98, 0.98, 0.96), bevel=0.02)
        box((x, y - 0.035 * s, z + 1.18 * s), S((1.0, 0.02, 0.25)), col or (0.9, 0.3, 0.3), bevel=0)
        text(lab or "31", (x, y - 0.07 * s, z + 0.6 * s), (0.5 if len(lab) < 4 else 0.24) * s, (0.15, 0.15, 0.2))
    elif k == "sticky_note":
        box((x, y, z + 0.6 * s), S((0.8, 0.02, 0.8)), (1.0, 0.88, 0.35), bevel=0)
        if lab:
            text(lab, (x, y - 0.03 * s, z + 0.6 * s), 0.16 * s, (0.15, 0.15, 0.25))
    elif k == "bubble":
        sphere((x, y, z + 1.0 * s), 0.6 * s, (0.98, 0.98, 0.98), scale=(1.4, 0.3, 1), rough=0.3)
        bpy.ops.mesh.primitive_cone_add(radius1=0.2 * s, depth=0.5 * s, location=(x - 0.3 * s, y, z + 0.4 * s), rotation=(math.pi, 0.4, 0))
        bpy.context.object.data.materials.append(mat((0.98, 0.98, 0.98)))
        for i in (-1, 0, 1):
            sphere((x + i * 0.3 * s, y - 0.2 * s, z + 1.0 * s), 0.08 * s, (0.3, 0.3, 0.35))
    elif k == "progress_bar":
        box((x, y, z + 1.0 * s), S((2.4, 0.15, 0.4)), (0.2, 0.22, 0.3), bevel=0.15)
        box((x - 0.25 * s, y - 0.05 * s, z + 1.0 * s), S((1.8, 0.1, 0.28)), col or (0.3, 0.85, 0.45), bevel=0.12, emit=1.2)
        if lab:
            text(lab, (x, y - 0.12 * s, z + 1.45 * s), 0.25 * s, (0.98, 0.85, 0.25), emit=1.0)
    elif k == "bag":
        box((x, y, z + 0.45 * s), S((0.8, 0.35, 0.9)), col or (0.92, 0.45, 0.55), bevel=0.02)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.22 * s, minor_radius=0.025 * s, location=(x, y, z + 0.92 * s), rotation=(math.pi / 2, 0, 0))
        bpy.context.object.data.materials.append(mat((0.3, 0.2, 0.15)))
    elif k == "lightbulb":
        sphere((x, y, z + 1.1 * s), 0.4 * s, (1.0, 0.9, 0.5), emit=3)
        cyl((x, y, z + 0.62 * s), 0.18 * s, 0.25 * s, (0.6, 0.6, 0.65), metal=0.8)
    elif k == "trophy":
        cyl((x, y, z + 0.1 * s), 0.35 * s, 0.2 * s, (0.3, 0.25, 0.2))
        cyl((x, y, z + 0.4 * s), 0.07 * s, 0.4 * s, (0.98, 0.78, 0.25), metal=0.9, rough=0.25)
        sphere((x, y, z + 0.9 * s), 0.4 * s, (0.98, 0.78, 0.25), scale=(1, 1, 0.9), metal=0.9, rough=0.25)
    elif k == "warning":
        bpy.ops.mesh.primitive_cone_add(vertices=3, radius1=0.9 * s, depth=0.12 * s, location=(x, y, z + 0.9 * s), rotation=(math.pi / 2, 0, 0))
        bpy.context.object.data.materials.append(mat((0.98, 0.8, 0.15)))
        text("!", (x, y - 0.08 * s, z + 0.82 * s), 0.8 * s, (0.1, 0.1, 0.1))
    elif k == "card":
        box((x, y, z + 0.6 * s), S((1.2, 0.04, 0.75)), col or (0.2, 0.35, 0.75), bevel=0.06, rough=0.3)
        box((x - 0.3 * s, y - 0.03 * s, z + 0.7 * s), S((0.25, 0.01, 0.18)), (0.95, 0.8, 0.35), bevel=0.01, metal=0.8)
        if lab:                                # o rótulo aparece no cartão (antes era ignorado)
            text(lab, (x + 0.05 * s, y - 0.045 * s, z + 0.42 * s), (0.17 if len(lab) > 7 else 0.22) * s, (1, 1, 1), emit=0.6)
    elif k == "safe":
        box((x, y, z + 0.6 * s), S((1.1, 1.0, 1.2)), (0.4, 0.42, 0.48), metal=0.6, rough=0.4, bevel=0.06)
        cyl((x, y - 0.52 * s, z + 0.65 * s), 0.25 * s, 0.08 * s, (0.85, 0.75, 0.4), rot=(math.pi / 2, 0, 0), metal=0.9)


# ---------------------------------------------------------------- câmera e render
# largura aproximada (em unidades de cena, tamanho 1) de cada objeto, para nunca pôr dois no mesmo lugar
PROP_WIDTH = {"chart_up": 1.6, "chart_down": 1.6, "card": 1.3, "progress_bar": 2.5, "car": 1.9, "house": 1.6,
              "tv_box": 1.7, "price_tag": 1.2, "cart": 1.2, "coins": 1.1, "cash": 1.0, "piggy_bank": 1.5,
              "bubble": 1.7, "safe": 1.2, "warning": 1.8, "calendar": 1.1, "laptop": 1.1}


def _spread_props(xs: list, sizes: list, kinds: list) -> list:
    """Afasta objetos que se sobrepõem no eixo x. Objetos no mesmo lugar e na mesma profundidade têm faces
    coplanares: no Cycles a face fica 100% preta (a "mancha preta" de 28/11)."""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    out = list(xs)
    for a, b in zip(order, order[1:]):
        need = (PROP_WIDTH.get(kinds[a], 1.3) * sizes[a] + PROP_WIDTH.get(kinds[b], 1.3) * sizes[b]) / 2 + 0.15
        if out[b] - out[a] < need:
            out[b] = out[a] + need
    if order:                                   # recentra o grupo onde ele estava
        shift = (sum(xs) - sum(out)) / len(xs)
        out = [x + shift for x in out]
    return out


def render_shot(spec: dict, characters: list[dict], out_png: Path, seed: int = 0, variant: str | None = None,
                depth_step: float = 0.25) -> Path:
    set_variant(variant)
    rng = random.Random(seed)
    _reset(); _MATS.clear()
    env = spec.get("env") if spec.get("env") in ENVS else "studio"
    tod = spec.get("time") if spec.get("time") in ("day", "sunset", "night") else "day"
    if env == "night_room":
        tod = "night"
    elif _VAR["tod_bias"] and tod == "day" and env != "studio" and random.Random(seed * 7).random() < 0.6:
        tod = _VAR["tod_bias"]
    build_env(env, tod, rng)
    looks = {c.get("name"): cartoon.parse_look(c.get("look", ""), i) for i, c in enumerate(characters)}
    targets = []
    tmp = Path(tempfile.mkdtemp())
    chars = spec.get("characters") or []
    for i, ch in enumerate(chars[:3]):
        name = ch.get("name")
        look = looks.get(name) or next((v for k, v in looks.items() if k and name and k.split(",")[0] in name), None) \
            or cartoon.parse_look("", i)
        sprite = cartoon.draw(look, ch.get("expression", "neutral"), ch.get("pose", "stand"), ch.get("item"),
                              height_px=1500, facing=int(ch.get("facing", 1) or 1))
        p = tmp / f"c{i}.png"; sprite.save(p)
        x = float(ch.get("x", 0) or 0) * 2.2
        y = 2.2 + i * 0.35
        hgt = 2.2 if ch.get("pose") != "sit" else 1.9
        z = 0.0 if ch.get("pose") != "sit" else 0.45
        billboard(p, (x, y, z), hgt, name=f"char{i}")
        targets.append(Vector((x, y, z + hgt * 0.72)))
    prop_t = []
    char_x = [float(c.get("x", 0) or 0) * 2.2 for c in chars[:3]]
    props = (spec.get("props") or [])[:4]
    spread = _spread_props([float(p.get("x", 0) or 0) * 2.2 for p in props],
                           [max(0.4, min(float(p.get("size", 1) or 1), 3.2)) for p in props], [p.get("kind") for p in props])
    for i, p in enumerate(props):
        x = spread[i]
        sz = float(p.get("size", 1) or 1)
        for cx in char_x:                      # objeto nunca tapa o personagem
            need = 0.9 + 0.55 * sz
            if abs(x - cx) < need:
                x = cx + (need if x >= cx else -need)
        y = (2.3 + i * 0.25) if chars else 2.4
        if sz >= 1.6 and chars:
            y = 3.4                            # metáforas gigantes ficam atrás, como cenário
        y += i * depth_step                    # profundidade própria: nunca duas faces no mesmo plano
        build_prop(p, Vector((x, y, 0)), rng)
        prop_t.append(Vector((x, y, (float(p.get("lift", 0) or 0) + 0.7) * sz)))
    framing = spec.get("framing") if spec.get("framing") in FRAMINGS else "medium"
    dist, height, lens = {"wide": (7.5, 2.6, 26), "medium": (5.0, 1.9, 30), "close": (2.9, 1.7, 35),
                          "top_down": (3.2, 5.5, 28), "low_angle": (4.0, 0.35, 24)}[framing]
    lens *= _VAR["lens"]
    span = None
    if framing == "close" or len(targets + prop_t) < 2:
        focus = (prop_t[0] if (spec.get("focus") == "prop" and prop_t) else (targets[0] if targets else
                 (prop_t[0] if prop_t else Vector((0, 2.4, 1.3)))))
    else:
        pts = targets + prop_t                 # enquadra personagem e objeto juntos
        xs = [p.x for p in pts]
        zf = (targets[0].z * 0.6 + prop_t[0].z * 0.4) if (targets and prop_t) else sum(p.z for p in pts) / len(pts)
        focus = Vector(((min(xs) + max(xs)) / 2, sum(p.y for p in pts) / len(pts), zf))   # enquadra todos
        span = max(xs) - min(xs) + 1.6
        hfov = 2 * math.atan((36 * 9 / 16) / 2 / lens)
        dist = max(dist, ((max(xs) - min(xs)) / 2 + 1.5) / math.tan(hfov / 2))
    side = rng.uniform(-0.18, 0.18) * dist
    # top-down: a câmera fica SEMPRE abaixo do teto (~5,7, painéis de luz): acima dele o quadro saía de cor lisa
    # (o teto visto de cima). Com o teto limitando a altura, chega mais perto em y para manter o ângulo de cima.
    if framing == "top_down":
        cz = min(focus.z + 4.5, 5.1)
        dist = min(dist, max(1.6, (cz - focus.z) * 0.75))
        side = rng.uniform(-0.1, 0.1) * dist
    cam_loc = Vector((focus.x + side, focus.y - dist, height if framing != "top_down" else cz))
    if framing == "top_down" and span:         # de perto e de cima: abre a lente para caber o grupo todo
        need = (36 * 9 / 16) / 2 / ((span * 1.4 / 2) / max(0.5, (focus - cam_loc).length))   # 1,4 = folga do overscan
        lens = max(14.0, min(lens, need))
    bpy.ops.object.camera_add(location=cam_loc)
    cam = bpy.context.object
    cam.data.lens = lens
    cam.data.sensor_fit = "VERTICAL"
    cam.data.sensor_width = 36
    cam.data.dof.use_dof = framing in ("close", "medium")
    cam.data.dof.focus_distance = (focus - cam_loc).length
    cam.data.dof.aperture_fstop = 2.8 if framing == "close" else 5.6
    d = focus - cam_loc
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    sc = bpy.context.scene
    sc.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)
    return out_png
