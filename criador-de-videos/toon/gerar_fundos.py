"""Biblioteca de fundos (rodar no PC com ComfyUI). Cada fundo: vista frontal, chao visivel no quinto de baixo."""
import os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import still_i2v as S  # noqa: E402

STYLE = ("flat 2D cartoon background art for an animated youtube short, clean bold dark outlines, simple flat shapes, "
         "soft pastel colors, soft cel shading, vector illustration, front view, eye level, empty floor area in the "
         "bottom fifth of the image, empty scene, no people, no characters, no text")
LIB = {
    "kitchen": "interior of a small cozy apartment kitchen with a table, fridge and window",
    "living_room": "interior of a simple living room with a sofa, tv and window, wooden floor",
    "office": "interior of a modern office with desks, computers and big windows, grey carpet floor",
    "bank": "interior of a bank lobby with a counter, teller windows and a big vault door, marble floor",
    "street": "city sidewalk in front of small shops and a coffee shop, daytime, paved sidewalk",
    "supermarket": "supermarket aisle with colorful shelves full of products, tiled floor",
    "car_dealer": "car dealership showroom with a shiny red car, glass walls, polished floor",
    "bedroom": "simple bedroom with a bed, desk with laptop and a window at night, wooden floor",
    "restaurant": "fancy restaurant interior with tables, candles and chandeliers, wooden floor",
    "park": "city park with green grass, trees, a bench and a path, sunny day",
}
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bg")
os.makedirs(out, exist_ok=True)
for name in sys.argv[1:] or LIB:
    f = os.path.join(out, name + ".png")
    if os.path.exists(f):
        continue
    p = S.run(S.still(LIB[name] + ", " + STYLE, 31, "bg_" + name), ".png")
    shutil.copy(p, f)
    print("ok", name)
